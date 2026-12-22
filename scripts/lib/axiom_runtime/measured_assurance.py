"""Receipt-bound ha-CPsWMS measured L1 and shared 16-control assurance.

The loader supplies authenticated originals and independent provider facts.
Request JSON cannot select code, paths, Trust or approval. Selected-file scope
and full five-image verification are separate explicit processing profiles.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import importlib
import json
import math
import tarfile
import types
from pathlib import Path
import re
from types import SimpleNamespace

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError, SchemaError
from referencing.exceptions import Unresolvable

from lib import control_evidence_assurance as assurance
from lib import container_typed_evidence as containers
from lib import evidence_trust
from lib import measured_l1, measured_security
from . import evidence_assurance as scanner
from .assessments import _source_profile
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
PROFILE = measured_l1.PROFILE
SCHEMA = 'schemas/axiom-measured-l1-assurance.schema.json'
SMALL_LIMIT = 32 * 1024**2
DEFAULT_SMALL_BUDGET = 64 * 1024**2
LARGE_LIMIT = containers.MAX_IMAGE
REFERENCE_PROFILES = frozenset(('axiom-evidence-v1', 'axiom-original-stream-v1'))
CONTEXT_FIELDS = frozenset(('profile', 'scope', 'repository', 'run', 'report_artifact',
                           'artifacts', 'roles', 'confidence', 'baseline_run'))
ROLE_FIELDS = frozenset(('reference', 'content_digest', 'sha256', 'size_bytes', 'receipt_digest',
                        'verification', 'custody'))
SCOPES = frozenset(('selected_measured', 'container_verified'))
SELECTED_ROLES = frozenset(('report/l1-coverage.json', 'repository/quality/traceability.json',
    *(group + '/' + name for group, names in measured_l1.FILES.items() for name in ('manifest.json', *names))))
CONTAINER_ROLES = SELECTED_ROLES | {'report/typed-evidence-manifest.json'} | {
    'image-' + service + '/' + name for service in measured_security.SERVICES
    for name in ('trivy-version.execution.json', 'image.tar')}
LARGE_ROLES = frozenset('image-' + service + '/image.tar' for service in measured_security.SERVICES)
CODE_FILES = (
    'scripts/lib/axiom_runtime/measured_assurance.py', 'scripts/lib/control_evidence_assurance.py',
    'scripts/lib/container_typed_evidence.py', 'scripts/lib/evidence_trust.py',
    'scripts/lib/measured_l1.py', 'scripts/lib/measured_security.py',
    'scripts/lib/axiom_runtime/evidence_assurance.py', 'scripts/lib/axiom_runtime/evidence_assurance_jobs.py',
    'scripts/lib/axiom_runtime/originals.py', 'scripts/lib/axiom_runtime/evidence.py',
    'scripts/lib/axiom_runtime/crypto.py', 'scripts/lib/axiom_runtime/contracts.py',
    'scripts/lib/axiom_runtime/recovery.py',
    'scripts/lib/axiom_runtime/jobs.py', 'scripts/lib/axiom_runtime/store.py',
    'scripts/lib/axiom_runtime/application.py', 'scripts/lib/axiom_runtime/assessments.py', 'scripts/lib/axiom_runtime/ci.py',
    'scripts/lib/axiom_runtime/ci_providers.py', 'scripts/lib/axiom_runtime/ci_artifacts.py',
    'scripts/lib/axiom_runtime/ci_profile_facts.py', 'scripts/lib/axiom_runtime/original_jobs.py',
    'scripts/lib/axiom_runtime/measured_jobs.py', 'scripts/lib/axiom_runtime/scm_sources.py',
    'scripts/lib/axiom_runtime/archive_streaming.py', 'scripts/lib/axiom_runtime/providers.py',
    'scripts/lib/axiom_runtime/bootstrap.py', 'scripts/lib/axiom_runtime/provider_fact_jobs.py',
    'scripts/lib/axiom_runtime/ci_original_jobs.py', 'scripts/lib/axiom_runtime/original_custody.py',
    'scripts/lib/axiom_runtime/snapshot_closure.py',
)
SOURCE_FILES = (*CODE_FILES, SCHEMA, 'schemas/measured-l1-assessment.schema.json',
    'schemas/measured-container-security.schema.json', 'schemas/control-evidence-assurance.schema.json',
    'model/evidence/control-evidence-assurance-profile.yaml', 'model/evidence/evidence-types.yaml',
    'model/evidence/evidence-trust-model.yaml', 'model/evidence/evidence-freshness-policies.yaml',
    'releases/l1/v1.1.3/checksums.sha256', 'requirements-validation.lock',
    'services/control-center-api/requirements-runtime.lock')


@dataclass(frozen=True)
class OriginalInput:
    """Trusted loader composition; factories are never deserialized from JSON.

    open_reader must authenticate the complete immutable original before yielding
    a read-only seekable plaintext stream. content is only for bounded originals.
    Receipt metadata are pinned before reading; actual bytes are checked at work.
    """
    receipt_facts: dict
    open_reader: object = None
    content: bytes | None = None


def _cancel(cancelled):
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _read(name):
    try:
        return scanner._read(name) if ROOT == scanner.ROOT else _read_at_root(name)
    except RuntimeFault:
        raise RuntimeFault('measured_source_invalid', 503) from None


def _read_at_root(name):
    path = ROOT / name
    if (path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve())
            or any((ROOT / Path(*path.relative_to(ROOT).parts[:index])).is_symlink()
                   for index in range(1, len(path.relative_to(ROOT).parts)))
            or not path.is_file() or path.stat().st_size > SMALL_LIMIT):
        raise RuntimeFault('measured_source_invalid', 503)
    return path.read_bytes()


_LOADED_CODE = {name: hashlib.sha256(_read(name)).hexdigest() for name in CODE_FILES}


def _source_binding(cancelled):
    result = {}
    for name in SOURCE_FILES:
        _cancel(cancelled)
        try: result[name] = hashlib.sha256(_read(name)).hexdigest()
        except OSError: raise RuntimeFault('measured_source_unavailable', 503) from None
    if (not _LOADED_MATCHES or not _registry_matches(_read('scripts/lib/measured_l1.py'))[1]
            or any(result[name] != value for name, value in _LOADED_CODE.items())):
        raise RuntimeFault('measured_helper_reload_required', 503)
    _, controls, _, release = _source_profile('devsecops', 'released-l1')
    if len(controls) != 16 or release['baseline']['id'] != measured_l1.BASELINE:
        raise RuntimeFault('measured_baseline_binding_invalid', 503)
    return {'source_digest': digest(result), 'source_files': result, 'loaded_helper_digest': digest(_LOADED_CODE),
            'released_baseline': release}


def _hex(value, size):
    return type(value) is str and re.fullmatch('[a-f0-9]{' + str(size) + '}', value) is not None


def _reference(value):
    return (type(value) is dict and set(value) == {'profile', 'id'}
            and value['profile'] in REFERENCE_PROFILES and _hex(value['id'], 32))


def _json(raw):
    # The V1 per-file contract permits32MiB. Do not silently use the smaller
    # HTTP/strict-serializer budget when parsing an authenticated original.
    def pairs(rows):
        output = {}
        for key, value in rows:
            if key in output: raise ValueError()
            output[key] = value
        return output
    def invalid(_): raise ValueError()
    try:
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
        pending = [(result, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 64: raise ValueError()
            if type(value) is dict: pending.extend((child, depth + 1) for child in value.values())
            elif type(value) is list: pending.extend((child, depth + 1) for child in value)
            elif type(value) is float and not math.isfinite(value): raise ValueError()
        return result
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise RuntimeFault('measured_json_invalid') from None


def _schema():
    value = _json(_read(SCHEMA))
    pending = [value]
    while pending:
        item = pending.pop()
        if type(item) is dict:
            if '$ref' in item and (type(item['$ref']) is not str or not item['$ref'].startswith('#/')):
                raise RuntimeFault('measured_schema_invalid', 503)
            pending.extend(item.values())
        elif type(item) is list: pending.extend(item)
    try: Draft202012Validator.check_schema(value)
    except SchemaError: raise RuntimeFault('measured_schema_invalid', 503) from None
    return value


def _admit(inputs, context, small_byte_budget):
    if type(small_byte_budget) is not int or not SMALL_LIMIT <= small_byte_budget <= 1024**3:
        raise RuntimeFault('measured_operator_budget_invalid', 503)
    if type(context) is not dict or set(context) != CONTEXT_FIELDS:
        raise RuntimeFault('measured_context_invalid')
    try:
        frozen = json.loads(canonical_json(context))
        if frozen['profile'] != PROFILE or frozen['scope'] not in SCOPES:
            raise RuntimeFault('measured_profile_unsupported')
        expected = CONTAINER_ROLES if frozen['scope'] == 'container_verified' else SELECTED_ROLES
        if (type(inputs) is not dict or set(inputs) != expected or type(frozen['roles']) is not dict
                or set(frozen['roles']) != expected):
            raise RuntimeFault('measured_role_set_invalid')
        identity, normalized = repository_identity(frozen['repository'])
        if (normalized['provider'] != 'github' or frozen['repository'].get('path') != measured_security.REPOSITORY
                or frozen['repository'].get('id', identity) != identity):
            raise RuntimeFault('measured_repository_profile_mismatch', 409)
        run = frozen['run']
        measured_security.check_run(run, measured_security.REPOSITORY, run['id'])
        if (str(run['repository']['id']) != normalized['native_id'] or not _hex(run['head_sha'], 40)
                or type(run['run_attempt']) is not int or run['run_attempt'] < 1):
            raise RuntimeFault('measured_run_context_invalid', 409)
        confidence = frozen['confidence']
        if type(confidence) is not dict or set(confidence) != {'run', 'traceability', 'typed', 'checks'}:
            raise RuntimeFault('measured_confidence_invalid')
        run_proof = confidence['run']
        if (type(run_proof) is not dict or set(run_proof) != {'receipt_ref', 'capture_job_id', 'capture_result_digest', 'observed_facts'}
                or not _reference(run_proof['receipt_ref']) or not _hex(run_proof['capture_result_digest'], 128)
                or type(run_proof['capture_job_id']) is not str or not re.fullmatch('job_[a-f0-9]{32}', run_proof['capture_job_id'])
                or type(run_proof['observed_facts']) is not dict or run_proof['observed_facts'].get('run') != run):
            raise RuntimeFault('measured_run_proof_invalid', 409)
        observed = run_proof['observed_facts']
        ci = observed.get('ci', {})
        if (observed.get('profile') != 'github-actions-run-facts-v1'
                or evidence_trust._parse_timestamp(observed.get('captured_at')) is None or type(ci) is not dict
                or ci.get('provider') != 'github-actions' or ci.get('instance') != normalized['instance']
                or str(ci.get('native_id')) != normalized['native_id'] or ci.get('path') != measured_security.REPOSITORY
                or str(ci.get('run_id')) != str(run['id']) or ci.get('attempt') != run['run_attempt']
                or ci.get('revision') != run['head_sha'] or ci.get('state') != 'completed'):
            raise RuntimeFault('measured_native_run_facts_invalid', 409)
        trace = confidence['traceability']
        if (type(trace) is not dict or set(trace) != {'receipt_ref', 'commit', 'git_blob_sha1', 'content_sha512'}
                or trace['receipt_ref'] != frozen['roles']['repository/quality/traceability.json']['reference']
                or trace['commit'] != run['head_sha'] or not _hex(trace['git_blob_sha1'], 40)
                or not _hex(trace['content_sha512'], 128)):
            raise RuntimeFault('measured_traceability_proof_invalid', 409)
        if type(confidence['checks']) is not dict or type(confidence['typed']) is not list:
            raise RuntimeFault('measured_confidence_invalid')
        # Imported normalized typed JSON is not an independently verified join.
        if confidence['typed']:
            raise RuntimeFault('measured_external_typed_join_unsupported')
        if type(frozen['artifacts']) is not dict or set(frozen['artifacts']) != set(measured_l1.FILES):
            raise RuntimeFault('measured_artifact_set_invalid')
        measured_l1.artifact_binding(frozen['report_artifact'], run, 'l1-control-coverage')
        for group, artifact in frozen['artifacts'].items():
            measured_l1.artifact_binding(artifact, run, 'l1-' + group)
        observed_artifacts = observed.get('artifacts')
        if type(observed_artifacts) is not list:
            raise RuntimeFault('measured_artifact_facts_invalid', 409)
        for artifact in [frozen['report_artifact'], *frozen['artifacts'].values()]:
            matches = [row for row in observed_artifacts if str(row.get('id')) == str(artifact['id'])]
            if len(matches) != 1 or any(canonical_json(matches[0].get(key)) != canonical_json(artifact.get(key))
                                       for key in ('name', 'expired', 'workflow_run', 'digest', 'size_in_bytes')):
                raise RuntimeFault('measured_artifact_facts_invalid', 409)
            size = artifact.get('size_in_bytes')
            if size is not None and (type(size) is not int or size < 0):
                raise RuntimeFault('measured_artifact_facts_invalid', 409)
            checksum = artifact.get('digest')
            verified = artifact.get('verified_zip_sha256')
            if checksum is not None and (type(checksum) is not str or not re.fullmatch(r'sha256:[a-f0-9]{64}', checksum)
                                         or verified is not None and checksum[7:] != verified):
                raise RuntimeFault('measured_artifact_facts_invalid', 409)
        facts, references, total = {}, set(), 0
        for role in sorted(expected):
            value, declared = inputs[role], frozen['roles'][role]
            if not isinstance(value, OriginalInput) or type(declared) is not dict or set(declared) != ROLE_FIELDS:
                raise RuntimeFault('measured_original_invalid')
            if canonical_json(value.receipt_facts) != canonical_json(declared):
                raise RuntimeFault('measured_original_binding_mismatch', 409)
            reference = declared['reference']
            if not _reference(reference) or (reference['profile'], reference['id']) in references:
                raise RuntimeFault('measured_duplicate_original_reference')
            references.add((reference['profile'], reference['id']))
            size = declared['size_bytes']; limit = LARGE_LIMIT if role in LARGE_ROLES else SMALL_LIMIT
            if reference['profile'] == 'axiom-evidence-v1': limit = min(limit, 16 * 1024**2)
            if (type(size) is not int or not 0 <= size <= limit or not _hex(declared['sha256'], 64)
                    or type(declared['content_digest']) is not dict
                    or declared['content_digest'].get('algorithm') != 'sha512'
                    or set(declared['content_digest']) != {'algorithm', 'value'}
                    or not _hex(declared['content_digest']['value'], 128) or not _hex(declared['receipt_digest'], 128)
                    or type(declared['verification']) is not dict or type(declared['custody']) is not dict):
                raise RuntimeFault('measured_original_metadata_invalid')
            if (value.content is None) == (value.open_reader is None):
                raise RuntimeFault('measured_original_reader_invalid')
            if value.content is not None:
                if type(value.content) is not bytes or role in LARGE_ROLES or len(value.content) != size:
                    raise RuntimeFault('measured_original_reader_invalid')
            elif not callable(value.open_reader):
                raise RuntimeFault('measured_original_reader_invalid')
            if role in LARGE_ROLES and reference['profile'] != 'axiom-original-stream-v1':
                raise RuntimeFault('measured_large_profile_required')
            if role not in LARGE_ROLES: total += size
            facts[role] = deepcopy(declared)
        if total > small_byte_budget:
            raise RuntimeFault('measured_small_aggregate_budget_exceeded', 413)
        return frozen, facts
    except RuntimeFault as error:
        if error.code.startswith('measured_'): raise
        raise RuntimeFault('measured_context_invalid') from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RuntimeFault('measured_context_invalid') from None


def prepare_measured(inputs_by_role, context, *, small_byte_budget=DEFAULT_SMALL_BUDGET, cancelled=lambda: False):
    """Bind immutable receipt facts; large decryption/read work belongs to worker."""
    _cancel(cancelled)
    source = _source_binding(cancelled)
    frozen, facts = _admit(inputs_by_role, context, small_byte_budget)
    _schema()
    if _source_binding(cancelled) != source:
        raise RuntimeFault('measured_binding_changed', 409)
    return {'version': 1, 'profile': PROFILE, 'scope': frozen['scope'],
        'repository_id': repository_identity(frozen['repository'])[0], 'input_digest': digest(facts),
        'context_digest': digest(frozen), 'originals': facts,
        'role_registry': {role: {'kind': 'seekable_image' if role in LARGE_ROLES else 'bounded_bytes',
            'required': True, 'maximum_bytes': LARGE_LIMIT if role in LARGE_ROLES else SMALL_LIMIT,
            'allowed_profiles': ['axiom-original-stream-v1'] if role in LARGE_ROLES else sorted(REFERENCE_PROFILES)}
            for role in sorted(facts)},
        'budgets': {'small_per_original': SMALL_LIMIT, 'legacy_per_original': 16 * 1024**2,
                    'small_aggregate': small_byte_budget, 'image_per_original': LARGE_LIMIT}, **source}


@contextmanager
def _open(value, cancelled):
    _cancel(cancelled)
    if value.content is not None:
        from io import BytesIO
        with BytesIO(value.content) as stream: yield stream
    else:
        with value.open_reader() as stream:
            if not stream.readable() or not stream.seekable():
                raise RuntimeFault('measured_original_reader_invalid')
            stream.seek(0)
            yield stream


def _verify_original(value, facts, *, keep, cancelled):
    sha256, sha512, count, chunks = hashlib.sha256(), hashlib.sha512(), 0, []
    with _open(value, cancelled) as stream:
        while True:
            _cancel(cancelled)
            chunk = stream.read(1024 * 1024)
            if type(chunk) is not bytes:
                raise RuntimeFault('measured_original_reader_invalid')
            if not chunk: break
            count += len(chunk)
            if count > facts['size_bytes']:
                raise RuntimeFault('measured_original_size_mismatch', 409)
            sha256.update(chunk); sha512.update(chunk)
            if keep: chunks.append(chunk)
    if (count != facts['size_bytes'] or sha256.hexdigest() != facts['sha256']
            or sha512.hexdigest() != facts['content_digest']['value']):
        raise RuntimeFault('measured_original_digest_mismatch', 409)
    return b''.join(chunks) if keep else None


class _OriginalPath:
    """Fixed role adapter for existing V1 readers, never a request pathname."""
    def __init__(self, value, facts, cancelled):
        self.value, self.facts, self.cancelled = value, facts, cancelled

    def stat(self): return SimpleNamespace(st_size=self.facts['size_bytes'])

    def open(self, mode='rb'):
        if mode != 'rb': raise RuntimeFault('measured_original_reader_invalid')
        return _open(self.value, self.cancelled)

    def read_text(self):
        if self.facts['size_bytes'] > SMALL_LIMIT:
            raise RuntimeFault('measured_small_original_too_large', 413)
        return _verify_original(self.value, self.facts, keep=True, cancelled=self.cancelled).decode('utf-8')


class _OriginalDirectory:
    def __init__(self, group, inputs, facts, cancelled):
        self.group, self.inputs, self.facts, self.cancelled = group, inputs, facts, cancelled

    def __truediv__(self, name):
        role = self.group + '/' + name
        if role not in self.inputs: raise RuntimeFault('measured_role_set_invalid')
        return _OriginalPath(self.inputs[role], self.facts[role], self.cancelled)


def _checks(context):
    """Only resolved server-side facts can satisfy an explicit confidence check."""
    run = context['confidence']['run']; trace = context['confidence']['traceability']
    known = {'confidence.run', 'confidence.run.observed_facts', 'confidence.traceability',
             run['capture_job_id']}
    for reference in [run['receipt_ref'], trace['receipt_ref'], *(row['reference'] for row in context['roles'].values())]:
        known.update((reference['id'], reference['profile'] + ':' + reference['id']))
    known.update(context['roles'])
    result = {}
    allowed = set(evidence_trust.CHECK_IDS) | {'subject_binding_' + value for value in (
        'commit', 'artifact', 'repository_state', 'pipeline_run', 'runtime_environment', 'release_candidate')}
    for name in allowed:
        row = context['confidence']['checks'].get(name)
        check = {'id': name, 'result': 'not_evaluated', 'evidence_refs': [], 'reason': 'Independent bound proof is unavailable.'}
        if row is not None:
            if (type(row) is not dict or set(row) - {'result', 'evidence_refs', 'reason'}
                    or row.get('result') not in ('pass', 'fail', 'not_evaluated')
                    or type(row.get('evidence_refs')) is not list
                    or any(type(ref) is not str for ref in row['evidence_refs'])):
                raise RuntimeFault('measured_confidence_check_invalid')
            if row['evidence_refs'] and all(ref in known for ref in row['evidence_refs']):
                check.update(deepcopy(row))
        result[name] = check
    ci = run['observed_facts'].get('ci', {})
    if ci.get('revision_role') != 'tested' or ci.get('revision') != context['run']['head_sha']:
        result['commit_matches_run'].update(result='not_evaluated', reason='Provider source revision does not prove a tested checkout.')
    # The current GitHub artifact model supplies no independently observed
    # artifact job/attempt. Do not repair that from producer manifest strings.
    for role, facts in context['roles'].items():
        if role.startswith('repository/'): continue
        binding = facts['custody'].get('binding', {})
        if binding.get('artifact_attempt') in (None, 'unavailable'):
            result['artifact_belongs_to_run'].update(result='not_evaluated', reason='Artifact attempt association is not independently observed.')
            break
    for name in ('replay_key_unique', 'attestation_signature_valid', 'attestation_issuer_trusted', 'attestation_subject_matches'):
        result[name].update(result='not_evaluated', reason='This profile does not independently verify historical replay or issuer attestation.')
    return result


def _derive_level(rows):
    with scanner._MODEL_LOCK:
        evidence_trust._trust_levels.cache_clear()
        try: level = evidence_trust.derive_effective_level(rows)
        finally: evidence_trust._trust_levels.cache_clear()
    if level not in ('unverified', 'integrity_verified'):
        raise RuntimeFault('measured_model_scope_unsupported', 503)
    return level


def _scan_time(value):
    # fromisoformat alone accepts incomplete clocks and normalizes invalid offsets.
    if isinstance(value, str) and re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}'
            r'(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])', value):
        if evidence_trust._parse_timestamp(value) is not None:
            return value
    return None


def _scan_freshness(policy, times, verified_at):
    """Report the limiting check. A known failure outranks an unknown clock."""
    checks = [evidence_trust.evaluate_freshness(policy, produced_at=_scan_time(value), evaluated_at=verified_at)
              for value in times or [None]]

    def priority(check):
        value = check['produced_at']
        rank = {'fail': 0, 'not_evaluated': 1, 'pass': 2}[check['result']]
        if value is None:
            return (rank,)
        return rank, evidence_trust._parse_timestamp(value), evidence_trust._submicrosecond_digits(value)

    return min(checks, key=priority)


def _native_present_factory(context, verified_at, typed):
    verified = _checks(context)
    def present(mapping, control, measured, matching_typed, at):
        policy = evidence_trust.load_freshness_policy(assurance.POLICY_PATH, mapping['freshness_policy'])
        kind = mapping['subject_binding']
        subject_check = verified['subject_binding_' + kind]
        subject = True if subject_check['result'] == 'pass' else False if subject_check['result'] == 'fail' else None
        image_groups = {'image-' + name for name in measured_security.SERVICES}
        image_subject_verified = (typed is not None and bool(control['evidence_refs'])
            and all(ref.split('/', 1)[0] in image_groups for ref in control['evidence_refs']))
        # A mixed row can include dependency SBOM/audit originals whose subject
        # was not verified by the five-image join. Never transfer its typed
        # freshness/confidence to those additional source originals.
        if matching_typed is not None and not image_subject_verified:
            matching_typed = None
        if kind == 'artifact' and image_subject_verified:
            subject = True  # This complete row refers only to verified images.
        # Production time is a producer manifest claim, never capture/now.
        times = [context['_manifest_times'].get(ref.split('/', 1)[0]) for ref in control['evidence_refs']]
        if policy['id'] == 'freshness-vulnerability-scan-24h':
            fresh = _scan_freshness(policy, times, verified_at)
        else:
            valid = [value for value in times if evidence_trust._parse_timestamp(value) is not None]
            produced = min(valid, key=evidence_trust._parse_timestamp, default=None)
            fresh = evidence_trust.evaluate_freshness(policy, produced_at=produced, evaluated_at=verified_at,
                                                       subject_bound=subject)
        if policy['evaluation_mode'] == 'release_candidate_bound':
            fresh.update(result='not_evaluated', reason='Exact release candidate approval is not established.')
        proofs = [verified[name]['result'] for name in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run')]
        provenance = 'pass' if all(value == 'pass' for value in proofs) else 'fail' if 'fail' in proofs else 'not_evaluated'
        if matching_typed is not None:
            type_checks = {row['id']: row for row in matching_typed['trust']['checks']}
            fresh = type_checks['freshness_evaluated']
            proofs = [type_checks[name]['result'] for name in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run')]
            provenance = 'pass' if all(value == 'pass' for value in proofs) else 'fail' if 'fail' in proofs else 'not_evaluated'
        trust_rows = [deepcopy(verified[name]) for name in evidence_trust.CHECK_IDS]
        for row in trust_rows:
            if row['id'] in ('subject_identity_complete', 'content_digest_verified'):
                row.update(result='pass', evidence_refs=list(control['evidence_refs']))
        trust_rows = [fresh if row['id'] == 'freshness_evaluated' else row for row in trust_rows]
        level = matching_typed['trust']['effective_level'] if matching_typed is not None else _derive_level(trust_rows)
        item = {'evidence_type': mapping['evidence_type'], 'status': 'present', 'required': True,
            'evidence_refs': list(control['evidence_refs']), 'effective_level': level,
            'content_integrity': 'pass', 'provenance': provenance, 'freshness': assurance._freshness_projection(fresh, policy, verified_at),
            'replay': verified['replay_key_unique']['result'], 'custody': verified['custody_recorded']['result'],
            'attestation': 'not_evaluated'}
        if matching_typed is not None:
            item['typed_result_pointer'] = '/container_evidence/typed/' + matching_typed['evidence_type']
        return item
    return present


def _typed_results(domain, context, verified_at, image_times):
    checks = _checks(context)
    output = {}
    for kind in ('sbom', 'vulnerability_scan'):
        rows = [deepcopy(checks[name]) for name in evidence_trust.CHECK_IDS]
        for row in rows:
            if row['id'] in ('subject_identity_complete', 'content_digest_verified'):
                row.update(result='pass', evidence_refs=list(context['roles']), reason='Actual immutable original identities and bytes were verified.')
        policy_id = 'freshness-sbom-subject-bound' if kind == 'sbom' else 'freshness-vulnerability-scan-24h'
        policy = evidence_trust.load_freshness_policy(assurance.POLICY_PATH, policy_id)
        if kind == 'vulnerability_scan':
            fresh = _scan_freshness(policy, image_times, verified_at)
        else:
            fresh = evidence_trust.evaluate_freshness(policy, produced_at=domain['produced_at'],
                                                       evaluated_at=verified_at, subject_bound=True)
        rows = [fresh if row['id'] == 'freshness_evaluated' else row for row in rows]
        level = _derive_level(rows)
        observation = deepcopy(domain['observations'][kind])
        observation['subject_binding']['mode'] = 'verified_original_profile_set'
        output[kind] = {'evidence_type': kind, 'repository_id': measured_security.REPOSITORY,
            'pipeline': {'pipeline_run_id': str(context['run']['id']), 'run_attempt': context['run']['run_attempt']},
            'repository': {'commit_id': context['run']['head_sha']}, 'observations': observation,
            'subjects': domain['subjects'][kind], 'produced_at': fresh['produced_at'],
            'baseline_resolution': domain['baseline_resolution'],
            'trust': {'model_id': evidence_trust.MODEL_ID, 'effective_level': level, 'checks': rows,
                      'producer_provenance': 'unverified'}, 'verified_at': verified_at}
    return output


def assess_measured(inputs_by_role, context, *, expected_binding=None, verified_at,
                    small_byte_budget=DEFAULT_SMALL_BUDGET, cancelled=lambda: False):
    """Read and verify every original, then execute both shared 16-control cores."""
    binding = prepare_measured(inputs_by_role, context, small_byte_budget=small_byte_budget, cancelled=cancelled)
    if expected_binding is not None and binding != expected_binding:
        raise RuntimeFault('measured_binding_changed', 409)
    if evidence_trust._parse_timestamp(verified_at) is None:
        raise RuntimeFault('measured_verification_time_invalid')
    frozen, facts = _admit(inputs_by_role, context, small_byte_budget)
    try:
        raw = {}
        for role in sorted(inputs_by_role):
            value = _verify_original(inputs_by_role[role], facts[role], keep=role not in LARGE_ROLES, cancelled=cancelled)
            if role not in LARGE_ROLES: raw[role] = value
        trace = raw['repository/quality/traceability.json']
        proof = frozen['confidence']['traceability']
        blob = b'blob ' + str(len(trace)).encode('ascii') + b'\0' + trace
        if (hashlib.sha1(blob, usedforsecurity=False).hexdigest() != proof['git_blob_sha1']
                or hashlib.sha512(trace).hexdigest() != proof['content_sha512']):
            raise RuntimeFault('measured_traceability_binding_mismatch', 409)
        # Strict JSON is checked before invoking legacy parsers. Unknown fields
        # never become independent confidence or authority.
        for role, value in raw.items():
            if role.endswith('.json'): _json(value)
        bundles = {group: ({name: raw[group + '/' + name] for name in ('manifest.json', *names)}, frozen['artifacts'][group])
                   for group, names in measured_l1.FILES.items()}
        measured = measured_l1.normalize(frozen['run'], raw['report/l1-coverage.json'], frozen['report_artifact'], bundles, trace)
        times = {group: _json(raw[group + '/manifest.json'])['context'].get('observed_at') for group in measured_l1.FILES}
        typed = None
        if frozen['scope'] == 'container_verified':
            image_times = [times['image-' + service] for service in measured_security.SERVICES]
            if any(_scan_time(value) is None for value in image_times):
                raise RuntimeFault('measured_evidence_invalid', 409)
            paths = {service: _OriginalDirectory('image-' + service, inputs_by_role, facts, cancelled)
                     for service in measured_security.SERVICES}
            container_bundles = {service: bundles['image-' + service] for service in measured_security.SERVICES}
            domain = containers.verify_domain_bundle(frozen['run'], _json(raw['report/l1-coverage.json']),
                _json(raw['report/typed-evidence-manifest.json']), container_bundles, paths, verified_at,
                coverage_artifact=frozen['report_artifact'], baseline_run=frozen['baseline_run'], cancelled=cancelled)
            typed = _typed_results(domain, frozen, verified_at, image_times)
        factory_context = {**frozen, '_manifest_times': times}
        core = assurance.build_assurance_core(measured, list(typed.values()) if typed else [], verified_at=verified_at,
            present_item_factory=_native_present_factory(factory_context, verified_at, typed))
        _cancel(cancelled)
        if prepare_measured(inputs_by_role, frozen, small_byte_budget=small_byte_budget, cancelled=cancelled) != binding:
            raise RuntimeFault('measured_binding_changed', 409)
        result = {'schema_version': 1, 'result_type': 'axiom-measured-l1-assurance', 'profile': PROFILE,
            'scope': frozen['scope'], 'repository': frozen['repository'], 'verified_at': verified_at,
            'measured_assessment': measured,
            'control_assurance': {'profile': assurance.PROFILE_ID,
                'source_assessment': {'result_pointer': '/measured_assessment', 'evidence_binding': measured['evidence_binding'],
                    'original_receipts': {role: row['reference'] for role, row in facts.items()}}, **core},
            'container_evidence': {'status': 'verified_domain_bytes' if typed is not None else 'not_evaluated',
                                   'typed': typed or {}},
            'originals': facts, 'confidence': {'checks': list(_checks(frozen).values()),
                'producer_provenance': 'unverified', 'tested_revision': 'not_independently_established'},
            'coverage': {'original_count': len(facts), 'technical_controls': len(measured['controls']),
                'assurance_rows': len(core['controls']), 'all_selected_originals_verified': True,
                'full_container_branch_executed': typed is not None, 'full_baseline_assessment': False},
            'scope_unknowns': ['scanner_execution_and_origin_unattested', 'production_and_risk_approval_not_established',
                'staging_consolidation_not_executed', 'artifact_attempt_not_independently_observed',
                'tested_checkout_not_independently_established'],
            'binding': binding, 'enforcement': 'report-only', 'official_compliance_result': False,
            'production_approval': False, 'risk_acceptance': False, 'governance_acceptance': False,
            'blocking_authorized': False}
        result['result_digest'] = digest(result)
        schema = _schema()
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(result)
        return {'measured_result': result, 'governance_acceptance': False, 'blocking_authorized': False,
                'official_compliance_result': False, 'production_approval': False, 'risk_acceptance': False}
    except (JobCancelled, RuntimeFault):
        raise
    except containers.ContainerVerificationCancelled:
        raise JobCancelled(cleanup_confirmed=True) from None
    except (ValidationError, Unresolvable):
        raise RuntimeFault('measured_result_invalid', 503) from None
    except (ValueError, KeyError, TypeError, AttributeError, OSError, UnicodeError, RecursionError, tarfile.TarError):
        raise RuntimeFault('measured_evidence_invalid') from None


def _registry_matches(raw):
    """Strict data-only reconstruction of V1's intentional dictionary updates."""
    nodes = ast.parse(raw).body
    assignments = {node.targets[0].id: node.value for node in nodes if isinstance(node, ast.Assign)
                   and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)}
    def data(node, names):
        if isinstance(node, ast.Name) and node.id in names: return names[node.id]
        if isinstance(node, ast.Tuple):
            values = []
            for item in node.elts:
                value = data(item.value if isinstance(item, ast.Starred) else item, names)
                values.extend(value) if isinstance(item, ast.Starred) else values.append(value)
            return tuple(values)
        if isinstance(node, ast.JoinedStr):
            text = ''
            for item in node.values:
                if isinstance(item, ast.Constant) and type(item.value) is str: text += item.value
                elif isinstance(item, ast.FormattedValue) and item.conversion == -1 and item.format_spec is None:
                    value = data(item.value, names)
                    if type(value) is not str: raise ValueError()
                    text += value
                else: raise ValueError()
            return text
        if isinstance(node, ast.GeneratorExp):
            output = []
            def expand(index, variables):
                if index == len(node.generators):
                    output.append(data(node.elt, variables))
                    if len(output) > 256: raise ValueError()
                    return
                generator = node.generators[index]
                if generator.is_async or generator.ifs or not isinstance(generator.target, ast.Name): raise ValueError()
                values = data(generator.iter, variables)
                if type(values) is not tuple or len(values) > 32: raise ValueError()
                for value in values: expand(index + 1, {**variables, generator.target.id: value})
            expand(0, names)
            return tuple(output)
        return ast.literal_eval(node)
    try:
        initial = data(assignments['LEGACY_FILES'], {})
        image = data(assignments['IMAGE_FILES'], {})
        profiles = data(assignments['DEPENDENCY_PROFILES'], {})
        # Bind services freshly from their actual source, not a stale imported list.
        security = ast.parse(_read('scripts/lib/measured_security.py')).body
        services = next(ast.literal_eval(node.value) for node in security if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == 'SERVICES' for target in node.targets))
        legacy = {**initial, **{'image-' + service: image for service in services}}
        dependencies = data(assignments['DEPENDENCY_FILES'], {'DEPENDENCY_PROFILES': profiles})
        files = dict(legacy)
        for node in nodes:
            if (isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Subscript)
                    and isinstance(node.target.value, ast.Name) and node.target.value.id == 'FILES'):
                if not isinstance(node.op, ast.Add): raise ValueError()
                key = ast.literal_eval(node.target.slice)
                files[key] += data(node.value, {'DEPENDENCY_FILES': dependencies})
        return initial, (legacy == measured_l1.LEGACY_FILES and files == measured_l1.FILES
            and image == measured_l1.IMAGE_FILES and dependencies == measured_l1.DEPENDENCY_FILES
            and profiles == measured_l1.DEPENDENCY_PROFILES and services == measured_security.SERVICES
            and containers.SERVICES == services and len(services) == 5
            and SELECTED_ROLES == frozenset(('report/l1-coverage.json', 'repository/quality/traceability.json',
                *(group + '/' + name for group, names in files.items() for name in ('manifest.json', *names))))
            and CONTAINER_ROLES == (SELECTED_ROLES | {'report/typed-evidence-manifest.json'}
                | {'image-' + service + '/' + name for service in services
                   for name in ('trivy-version.execution.json', 'image.tar')})
            and LARGE_ROLES == frozenset('image-' + service + '/image.tar' for service in services))
    except (ValueError, KeyError, TypeError, StopIteration, SyntaxError):
        return {}, False


def _loaded_matches():
    for name in CODE_FILES:
        module = importlib.import_module(name.removeprefix('scripts/').removesuffix('.py').replace('/', '.'))
        raw = _read(name)
        if name == 'scripts/lib/measured_l1.py':
            initial, valid = _registry_matches(raw)
            if not valid: return False
            proxy = types.ModuleType(module.__name__)
            vars(proxy).update(vars(module))
            proxy.LEGACY_FILES = initial
            module = proxy
        if not scanner._loaded_matches_source(module, raw): return False
    return True


_LOADED_MATCHES = _loaded_matches()
