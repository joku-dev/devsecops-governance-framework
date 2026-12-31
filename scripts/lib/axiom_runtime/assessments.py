"""Shared, source-bound V1 domain assessment for native runtime jobs.

Every selected V1 control evaluator and architecture gate is executed. A
processed inventory item is not proof of compliance: manual controls, unverified
producer claims and individual architecture requirements retain their limits.
No code, paths, OPA arguments, authorities or enforcement modes come from input.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from jsonschema import Draft202012Validator
import yaml

from control_evaluation import (
    CONTROL_POLICY_MAP, POLICY_QUERIES, ControlInventoryError, evaluate_single_control, repository_controls,
)
from generate_architecture_governance_report import (
    GATES, detailed_evidence_advisories, match_remediations,
)
from lib.portable.runtime import approved_opa_hashes
from lib.requirement_publication import Publication
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
PROFILE_VERSION = 1
RELEASES = {
    'devsecops': ('releases/l1/v1.1.3', 'l1-baseline-v1.1.3',
                  '8af833f2786e176544e2e73ed7dcb594d2af7c988a56208fb0fef986b9486b7d'),
    'architecture': ('releases/architecture/l1/v0.1.0', 'architecture-baseline-l1-v0.1.0',
                     '55070535fd3a7f82b693d423b660dbe42351ac71736a97419b6a7536a55464df'),
}
BUNDLE_FIELDS = {'schema_version', 'domain', 'profile', 'repository', 'revision', 'payload'}
MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_OPA_OUTPUT_BYTES = 4 * 1024 * 1024
HELPERS = ('scripts/lib/axiom_runtime/assessments.py', 'scripts/lib/axiom_runtime/contracts.py',
           'scripts/control_evaluation.py', 'scripts/generate_architecture_governance_report.py',
           'scripts/lib/portable/runtime.py', 'scripts/validation-toolchain.env',
           'config/portable-runtime-compatibility.json', 'services/control-center-api/requirements-runtime.lock',
           'requirements-validation.lock', 'scripts/lib/requirement_publication.py',
           'scripts/lib/axiom_runtime/source_lineage.py', 'scripts/lib/requirement_owner.py',
           'scripts/lib/requirement_derivation.py', 'scripts/lib/requirement_artifacts.py',
           'scripts/lib/requirement_lifecycle.py')


@contextmanager
def _publication_read(profile):
    """Keep working-tree reads inside the existing authoring transaction boundary."""
    if profile == 'released-l1':
        yield
        return
    reader = Publication(ROOT, read_only=True)
    with ExitStack() as stack:
        try:
            reader.path(reader.state / 'lock')
            present = reader.state.exists()
            if present:
                stack.enter_context(reader)
        except BlockingIOError:
            raise RuntimeFault('assessment_authoring_writer_active', 409) from None
        except (OSError, ValueError):
            raise RuntimeFault('assessment_authoring_state_invalid', 503) from None
        if present:
            try:
                reader.require_clean()
            except (OSError, ValueError):
                raise RuntimeFault('assessment_authoring_incomplete', 409) from None
        yield
        try:
            reader.path(reader.state / 'lock')
            if present:
                reader.require_clean()
            appeared = not present and reader.state.exists()
        except (OSError, ValueError):
            raise RuntimeFault('assessment_authoring_state_invalid', 503) from None
        if appeared:
            raise RuntimeFault('assessment_authoring_state_changed', 409)


def _cancel(cancelled):
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _read(path):
    try:
        relative = path.relative_to(ROOT)
        if (path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve())
                or any((ROOT / Path(*relative.parts[:index])).is_symlink()
                       for index in range(1, len(relative.parts)))
                or not path.is_file() or path.stat().st_size > MAX_SOURCE_BYTES):
            raise RuntimeFault('assessment_source_invalid', 503)
        raw = path.read_bytes()
        if len(raw) > MAX_SOURCE_BYTES:
            raise RuntimeFault('assessment_source_invalid', 503)
        return raw
    except (OSError, ValueError) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('assessment_source_unavailable', 503) from None


def _sha(path):
    return hashlib.sha256(_read(path)).hexdigest()


def _json(path):
    try:
        return json.loads(_read(path))
    except (ValueError, UnicodeError):
        raise RuntimeFault('assessment_source_invalid', 503) from None


def _yaml(path):
    try:
        value = yaml.safe_load(_read(path))
        if type(value) is not dict:
            raise ValueError()
        return value
    except (ValueError, yaml.YAMLError, UnicodeError):
        raise RuntimeFault('assessment_source_invalid', 503) from None


def _source_profile(domain, profile):
    baseline = None
    if profile == 'released-l1':
        relative, identity, expected = RELEASES[domain]
        package = ROOT / relative
        manifest = package / 'checksums.sha256'
        manifest_bytes = _read(manifest)
        if hashlib.sha256(manifest_bytes).hexdigest() != expected:
            raise RuntimeFault('assessment_baseline_manifest_mismatch', 503)
        seen = set()
        try:
            for row in manifest_bytes.decode('utf-8').splitlines():
                checksum, name = row.split('  ', 1)
                path = ROOT / name
                if (name in seen or not re.fullmatch('[a-f0-9]{64}', checksum)
                        or not path.resolve().is_relative_to(package.resolve()) or _sha(path) != checksum):
                    raise RuntimeFault('assessment_baseline_content_mismatch', 503)
                seen.add(name)
            if not seen or _json(package / 'release-metadata.json')['release_id'] != identity:
                raise RuntimeFault('assessment_baseline_identity_mismatch', 503)
        except RuntimeFault:
            # RuntimeFault derives from ValueError. Preserve authenticated read and integrity failures.
            raise
        except (ValueError, KeyError, TypeError):
            raise RuntimeFault('assessment_baseline_manifest_invalid', 503) from None
        source = package / 'source'
        baseline = {'id': identity, 'manifest_sha256': expected,
                    'authority': 'integrity_bound_release_snapshot_not_runtime_approval'}
        files = [ROOT / name for name in sorted(seen)] + [manifest]
    else:
        source = ROOT
        files = []
    policy_dir = source / 'policies/opa'
    model_dir = source / ('model/controls' if domain == 'devsecops' else 'architecture')
    pattern = 'dscb-*.yaml' if domain == 'devsecops' else 'arch-l*.yaml'
    models = sorted(model_dir.glob(pattern))
    if not models:
        raise RuntimeFault('assessment_model_unavailable', 503)
    full_controls = domain == 'devsecops' and profile == 'repository-model'
    if full_controls:
        coverage = model_dir / 'control-coverage.yaml'
        files.append(coverage)
    files.extend(models)
    files.extend(sorted(policy_dir.glob('*.rego')))
    schema = source / 'schemas' / ('governance-run-input.schema.json' if domain == 'devsecops'
                                  else 'architecture-release-candidate.schema.json')
    files.append(schema)
    if domain == 'architecture':
        files.extend(source / 'architecture' / name for name in ('remediation-actions.yaml', 'review-gates.yaml', 'quality-markers.yaml'))
    files.extend(ROOT / name for name in HELPERS)
    fingerprints = {str(path.relative_to(ROOT)): _sha(path) for path in sorted(set(files))}
    if full_controls:
        try:
            controls = repository_controls({path.name: _yaml(path) for path in models}, _yaml(coverage))
        except ControlInventoryError:
            raise RuntimeFault('assessment_model_invalid', 503) from None
    else:
        controls = []
        for path in models:
            model = _yaml(path)
            for control in model.get('requirements', []):
                if type(control) is not dict or type(control.get('id')) is not str:
                    raise RuntimeFault('assessment_model_invalid', 503)
                controls.append({**control, '_level_file': model['level'], '_source_file': str(path.relative_to(ROOT))})
    if not controls or len({row['id'] for row in controls}) != len(controls):
        raise RuntimeFault('assessment_model_invalid', 503)
    return source, controls, schema, {
        'baseline': baseline, 'source_digest': digest(fingerprints), 'source_file_count': len(fingerprints),
        'authority': 'released_snapshot' if baseline else 'repository_source_snapshot_not_released_baseline',
    }


def _admit(bundle, repository):
    if type(bundle) is not dict or set(bundle) != BUNDLE_FIELDS or type(bundle.get('schema_version')) is not int or bundle['schema_version'] != 1:
        raise RuntimeFault('assessment_bundle_invalid')
    # Strict serializer enforces JSON types, nesting, finite values and byte budget.
    normalized = json.loads(canonical_json(bundle))
    if (type(normalized['domain']) is not str or type(normalized['profile']) is not str
            or normalized['domain'] not in RELEASES or normalized['profile'] not in ('released-l1', 'repository-model')):
        raise RuntimeFault('assessment_profile_unsupported')
    if (type(normalized['revision']) is not str or not re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', normalized['revision'])
            or type(normalized['payload']) is not dict):
        raise RuntimeFault('assessment_bundle_invalid')
    identity, _ = repository_identity(repository)
    declared, _ = repository_identity(normalized['repository'])
    path = repository.get('path')
    if (identity != declared or type(path) is not str or not path
            or normalized['repository'].get('path') != path):
        raise RuntimeFault('assessment_repository_mismatch', 409)
    payload = normalized['payload']
    target = payload.get('target_repository')
    if target is not None and (type(target) is not dict or target.get('path') != path or target.get('commit') != normalized['revision']):
        raise RuntimeFault('assessment_payload_subject_mismatch', 409)
    if normalized['domain'] == 'devsecops':
        if (type(payload.get('repository')) is not dict or payload['repository'].get('repository_id') != path
                or type(payload.get('pipeline')) is not dict or payload['pipeline'].get('commit_id') != normalized['revision']):
            raise RuntimeFault('assessment_payload_subject_mismatch', 409)
        if normalized['profile'] == 'released-l1' and payload.get('required_platform_level') != 'PRA-Level 1':
            raise RuntimeFault('assessment_profile_platform_mismatch')
    elif target is None:
        raise RuntimeFault('assessment_payload_subject_mismatch', 409)
    return normalized, identity


def verify_domain_acquisition(bundle, receipt, jobs):
    """Check live run claims only against facts bound to this captured member."""
    from .evidence_context import verify_acquired_context
    proof = verify_acquired_context(bundle, receipt, jobs)
    if proof['origin'] != 'provider_observed_acquisition' or bundle.get('domain') != 'devsecops':
        return proof
    context = bundle.get('payload', {}).get('run_context')
    if not isinstance(context, dict):
        return proof  # The domain schema handles absent or malformed context.
    observed = receipt['metadata']['ci']
    if 'run_id' in context and context['run_id'] != observed['run_id']:
        raise RuntimeFault('evaluation_ci_payload_run_mismatch', 409)
    if 'run_attempt' in context and proof['artifact_attempt'] != 'unavailable':
        attempt = context['run_attempt']
        if type(attempt) not in (int, str) or str(attempt) != str(observed['attempt']):
            raise RuntimeFault('evaluation_ci_attempt_mismatch', 409)
    return proof


def _check_run_context(payload):
    # Compare overlapping declarations without treating them as producer proof.
    context = payload.get('run_context', {})
    pipeline = payload['pipeline']
    if (('repository_id' in context and context['repository_id'] != payload['repository']['repository_id'])
            or ('commit_id' in context and context['commit_id'] != pipeline['commit_id'])
            or ('run_id' in context and 'pipeline_run_id' in pipeline and context['run_id'] != pipeline['pipeline_run_id'])
            or ('event' in context and 'event' in pipeline and context['event'] != pipeline['event'])):
        raise RuntimeFault('assessment_run_context_mismatch', 409)


def prepare_assessment(bundle, repository, *, opa, cancelled=lambda: False, lineage_store=None):
    normalized, _ = _admit(bundle, repository)
    with _publication_read(normalized['profile']):
        return _prepare_assessment(normalized, repository, opa=opa, cancelled=cancelled,
                                   lineage_store=lineage_store, capture_lineage=True)


def _prepare_assessment(bundle, repository, *, opa, cancelled, lineage_store=None, capture_lineage=False):
    """Admit declared input and freeze all effective model/policy/evaluator bytes."""
    normalized, identity = _admit(bundle, repository)
    _, controls, schema, source = _source_profile(normalized['domain'], normalized['profile'])
    try:
        validator = Draft202012Validator(_json(schema))
        if next(validator.iter_errors(normalized['payload']), None) is not None:
            raise RuntimeFault('assessment_payload_schema_invalid')
        if normalized['domain'] == 'devsecops':
            _check_run_context(normalized['payload'])
        else:
            markers = normalized['payload']['architecture']['marker_assessments']
            if len({item['id'] for item in markers}) != len(markers):
                raise RuntimeFault('assessment_duplicate_marker')
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('assessment_payload_schema_invalid') from None
    binding = {'version': PROFILE_VERSION, 'repository_id': identity, 'domain': normalized['domain'],
            'profile': normalized['profile'], 'revision': normalized['revision'], 'input_digest': digest(normalized),
            'selected_item_count': len(controls), 'opa': _opa_identity(opa, cancelled), **source}
    if lineage_store is not None and normalized['profile'] == 'repository-model':
        from . import source_lineage
        artifacts = {row['_source_file'] for row in controls}
        artifacts.update(str(path.relative_to(ROOT)) for path in (ROOT / 'policies/opa').glob('*.rego'))
        artifacts.add(str(schema.relative_to(ROOT)))
        if normalized['domain'] == 'architecture':
            artifacts.update('architecture/' + name for name in ('remediation-actions.yaml','review-gates.yaml','quality-markers.yaml'))
        manifest, bodies = source_lineage.collect(ROOT, identity, normalized['domain'], artifacts,
                                                  {row['id'] for row in controls}, check=cancelled)
        binding['version'] = 2
        binding['lineage'] = (source_lineage.capture(lineage_store, manifest, bodies, check=cancelled)
                              if capture_lineage else source_lineage.summary(manifest))
    return binding


def _process(arguments, *, cancelled, timeout):
    """Fixed trusted OPA command; bounded output and cancellable child lifetime."""
    _cancel(cancelled)
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        child = None
        try:
            child = subprocess.Popen(arguments, stdout=output, stderr=errors)
            deadline = time.monotonic() + timeout
            while child.poll() is None:
                if cancelled():
                    child.kill(); child.wait(timeout=5)
                    raise JobCancelled(cleanup_confirmed=True)
                if time.monotonic() >= deadline:
                    child.kill(); child.wait(timeout=5)
                    raise RuntimeFault('assessment_opa_timeout', 503)
                if output.tell() > MAX_OPA_OUTPUT_BYTES or errors.tell() > 65536:
                    child.kill(); child.wait(timeout=5)
                    raise RuntimeFault('assessment_opa_output_limit', 503)
                try:
                    child.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
            if output.tell() > MAX_OPA_OUTPUT_BYTES or errors.tell() > 65536:
                raise RuntimeFault('assessment_opa_output_limit', 503)
            if child.returncode != 0:
                raise RuntimeFault('assessment_opa_failed', 503)
            output.seek(0)
            return output.read(MAX_OPA_OUTPUT_BYTES + 1)
        except (OSError, subprocess.SubprocessError):
            if child is not None and child.poll() is None:
                child.kill(); child.wait(timeout=5)
            raise RuntimeFault('assessment_opa_unavailable', 503) from None
        finally:
            if child is not None and child.poll() is None:
                child.kill(); child.wait(timeout=5)


def _opa_identity(opa, cancelled):
    try:
        selected = Path(opa)
        if not selected.is_absolute() or not selected.is_file():
            raise RuntimeFault('assessment_opa_unavailable', 503)
        checksum = hashlib.sha256(selected.read_bytes()).hexdigest()
        expected = re.search(r'^OPA_VERSION=(.+)$', _read(ROOT / 'scripts/validation-toolchain.env').decode(), re.M).group(1)
        if checksum not in approved_opa_hashes(expected):
            raise RuntimeFault('assessment_opa_checksum_mismatch', 503)
        version = _process([str(selected), 'version'], cancelled=cancelled, timeout=15).decode('utf-8')
        if not re.search(r'^Version:\s*' + re.escape(expected) + r'\s*$', version, re.M):
            raise RuntimeFault('assessment_opa_version_mismatch', 503)
        return {'version': expected, 'sha256': checksum}
    except (OSError, TypeError, UnicodeError, AttributeError, ValueError) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('assessment_opa_unavailable', 503) from None


def _query(opa, directory, input_path, query, cancelled):
    raw = _process([str(opa), 'eval', '-f', 'json', '-d', str(directory), '-i', str(input_path), query],
                   cancelled=cancelled, timeout=60)
    try:
        messages = json.loads(raw)['result'][0]['expressions'][0]['value']
        if type(messages) is not list or any(type(message) is not str for message in messages):
            raise ValueError()
        return messages
    except (ValueError, KeyError, IndexError, TypeError, UnicodeError):
        raise RuntimeFault('assessment_opa_result_invalid', 503) from None


# Only these current queries have a reviewed, control-prefixed message contract.
# Some siblings use direct evidence checks instead of a CONTROL_POLICY_MAP entry.
_SHARED_DENIALS = {
    'vulnerability_gate': ('DSCB-L1-REQ-009', 'DSCB-L1-REQ-010'),
    'access_control': ('DSCB-L2-REQ-003', 'DSCB-L2-REQ-004'),
    'artifact_signing': ('DSCB-L2-REQ-007', 'DSCB-L2-REQ-008'),
    'iac': ('DSCB-L2-REQ-009', 'DSCB-L2-REQ-010'),
    'pipeline_security_gates': ('DSCB-L2-REQ-011', 'DSCB-L2-REQ-012'),
}


def _control_policies(control_id, policies):
    policy_id = CONTROL_POLICY_MAP.get(control_id)
    pair = _SHARED_DENIALS.get(policy_id, ())
    if control_id not in pair or policy_id not in policies:
        return policies
    messages = policies[policy_id]['deny_messages']
    own = []
    for message in messages:
        # A vulnerability identifier can itself contain a control ID. Inspect
        # only the leading token. Preserve the aggregate failure on format drift.
        subject, _, detail = message.partition(': ')
        if subject not in pair or not detail.strip():
            return policies
        if subject == control_id:
            own.append(message)
    if len(own) == len(messages):
        return policies
    return {**policies, policy_id: {'status': 'fail' if own else 'pass',
                                    'deny_count': len(own), 'deny_messages': own}}


def _devsecops(payload, controls, queries, *, profile):
    policy_results = {name: {'status': 'fail' if messages else 'pass', 'deny_count': len(messages),
                              'deny_messages': messages} for name, messages in queries.items() if name in POLICY_QUERIES}
    decisions = []
    for control in controls:
        selected = (_control_policies(control['id'], policy_results)
                    if profile == 'repository-model' else policy_results)
        decision = evaluate_single_control(control, payload, selected)
        if selected is not policy_results and decision['status'] in ('pass', 'fail'):
            name = decision['policy_id']
            count = selected[name]['deny_count']
            decision['message'] = f"Mapped policy `{name}` returned {count} denials for {control['id']}."
        decisions.append(decision)
    counts = Counter(item['status'] for item in decisions)
    summary = {'total_controls': len(decisions), **{status: counts[status] for status in ('pass', 'fail', 'not_tested', 'not_applicable')},
               'applicable_controls': len(decisions) - counts['not_applicable'], 'tested_controls': counts['pass'] + counts['fail']}
    gate = None
    if 'devsecops_release_readiness' in queries:
        findings = queries['devsecops_release_readiness']
        gate = {'id': 'devsecops_release_readiness', 'status': 'findings' if findings else 'pass', 'findings': findings}
    findings = [{'control_id': row['control_id'], 'message': row['message'], 'decision_basis': row['decision_basis']}
                for row in decisions if row['status'] == 'fail']
    findings.extend({'policy_id': name, 'message': message} for name, messages in queries.items() for message in messages)
    return {'controls': decisions, 'policy_results': policy_results, 'release_gate': gate, 'summary': summary,
            'findings': findings, 'scope_coverage': {'selected_controls': len(controls), 'processed_controls': len(decisions),
                'machine_tested_controls': summary['tested_controls'], 'not_tested_controls': counts['not_tested'],
                'not_applicable_controls': counts['not_applicable'], 'all_selected_items_processed': True,
                'full_baseline_assessment': False, 'limitation': 'Declared machine-readable V1 decisions; manual and producer/evidence authority are not established.'}}


def _architecture(payload, controls, queries, source):
    remediations = _yaml(source / 'architecture/remediation-actions.yaml').get('remediations', [])
    gates = [{'id': gate['id'], 'title': gate['title'], 'status': 'findings' if queries[gate['id']] else 'pass',
              'findings': queries[gate['id']], 'remediations': match_remediations(queries[gate['id']], remediations)} for gate in GATES]
    architecture = payload['architecture']
    detailed = architecture.get('detailed_evidence', {'report_only': True, 'declared_types': [], 'by_type': {}, 'by_coarse_type': {}})
    advisories = detailed_evidence_advisories(architecture, detailed)
    inventory = [{'requirement_id': row['id'], 'title': row['title'], 'level': row['_level_file'],
                  'source_file': row['_source_file'], 'status': 'not_individually_assessed',
                  'mapped_policy': row.get('policy_as_code', {}).get('rule'),
                  'message': 'V1 evaluates aggregate gates; a gate pass does not prove this complete individual requirement.'} for row in controls]
    return {'target': payload['target_repository'], 'gates': gates, 'detailed_evidence': detailed,
            'advisories': advisories, 'requirements': inventory,
            'findings': [{'gate_id': gate['id'], 'message': message} for gate in gates for message in gate['findings']],
            'summary': {'gate_count': len(gates), 'passed': sum(not gate['findings'] for gate in gates),
                        'with_findings': sum(bool(gate['findings']) for gate in gates), 'finding_count': sum(len(gate['findings']) for gate in gates)},
            'scope_coverage': {'selected_requirements': len(controls), 'executed_gates': len(gates),
                'all_v1_gates_executed': len(gates) == len(GATES), 'individually_assessed_requirements': 0,
                'full_baseline_assessment': False, 'limitation': 'Aggregate V1 gate/evidence advice; individual requirement and human authority assessment remains separate.'}}


def assess(bundle, repository, *, opa, expected_binding=None, cancelled=lambda: False, lineage_store=None):
    """Execute every selected V1 evaluator without granting Trust or approval."""
    _cancel(cancelled)
    normalized, _ = _admit(bundle, repository)
    with _publication_read(normalized['profile']):
        return _assess(normalized, repository, opa=opa, expected_binding=expected_binding, cancelled=cancelled, lineage_store=lineage_store)


def _assess(bundle, repository, *, opa, expected_binding, cancelled, lineage_store=None):
    binding = _prepare_assessment(bundle, repository, opa=opa, cancelled=cancelled, lineage_store=lineage_store)
    if expected_binding is not None and binding != expected_binding:
        raise RuntimeFault('assessment_binding_changed', 409)
    if binding['version'] == 2:
        from .source_lineage import validate_binding_retained
        validate_binding_retained(lineage_store, binding['repository_id'], binding, check=cancelled)
    normalized, _ = _admit(bundle, repository)
    source, controls, _, _ = _source_profile(binding['domain'], binding['profile'])
    identity = binding['opa']
    queries = POLICY_QUERIES if binding['domain'] == 'devsecops' else {gate['id']: gate['query'] for gate in GATES}
    queries = dict(queries)
    if binding['domain'] == 'devsecops' and binding['profile'] == 'repository-model':
        queries['artifact_signing'] = 'data.devsecops.artifact_signing.report_only'
    if binding['domain'] == 'devsecops' and (source / 'policies/opa/devsecops_release_readiness.rego').is_file():
        queries['devsecops_release_readiness'] = 'data.devsecops.release_readiness.deny'
    with tempfile.TemporaryDirectory(prefix='axiom-domain-assess-') as temporary:
        input_path = Path(temporary) / 'input.json'
        input_path.write_text(canonical_json(normalized['payload']), encoding='utf-8')
        input_path.chmod(0o600)
        observed = {name: _query(opa, source / 'policies/opa', input_path, query, cancelled) for name, query in queries.items()}
    _cancel(cancelled)
    # Source, model, input and operator-selected OPA bytes must remain the same
    # throughout the assessment. This also prevents post-prepare profile drift.
    if _prepare_assessment(normalized, repository, opa=opa, cancelled=cancelled, lineage_store=lineage_store) != binding:
        raise RuntimeFault('assessment_binding_changed', 409)
    if binding['version'] == 2:
        validate_binding_retained(lineage_store, binding['repository_id'], binding, check=cancelled)
    try:
        result = (_devsecops(normalized['payload'], controls, observed, profile=binding['profile']) if binding['domain'] == 'devsecops'
                  else _architecture(normalized['payload'], controls, observed, source))
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('assessment_input_semantics_invalid') from None
    result.update({'schema_version': 1, 'domain': binding['domain'], 'profile': binding['profile'],
                   'binding': binding, 'opa': identity, 'execution': 'complete', 'requested_enforcement': 'report-only',
                   'decision': 'findings' if result['findings'] else 'no_findings_in_declared_input',
                   'full_baseline_assessment': False, 'governance_acceptance': False})
    return {'evaluation': result, 'provenance': 'declared_input', 'evidence_trust': 'unverified',
            'blocking_authorized': False, 'governance_acceptance': False}
