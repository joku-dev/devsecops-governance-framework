"""Bounded receipt-pair scanner verification; Trust never implies acceptance.

Only trusted receipt loaders construct context. Raw scans supply observations,
not producer proof. This stage verifies selected originals and provisional age;
it does not implement full measured L1, replay, baseline or attestation custody.
"""
from __future__ import annotations

from datetime import datetime
import ast
import importlib
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import threading
import types
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from referencing.exceptions import Unresolvable
import yaml

from collect_vulnerability_scan_evidence import scan_observations
from lib import evidence_trust
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
PROFILE = 'vulnerability-scan-v1'
MAX_ORIGINAL_BYTES = 16 * 1024 * 1024
MAX_FINDINGS = 100000
MAX_CONTEXT_BYTES = 64 * 1024
ROLES = ('scan', 'subject')
CODE_FILES = (
    'scripts/lib/axiom_runtime/evidence_assurance.py',
    'scripts/lib/axiom_runtime/contracts.py',
    'scripts/collect_vulnerability_scan_evidence.py',
    'scripts/lib/evidence_trust.py',
    'scripts/lib/axiom_runtime/evidence_assurance_jobs.py',
    'scripts/lib/axiom_runtime/evidence.py',
    'scripts/lib/axiom_runtime/ci_artifacts.py',
    'scripts/lib/axiom_runtime/crypto.py',
    'scripts/lib/axiom_runtime/recovery.py',
    'scripts/lib/axiom_runtime/jobs.py',
    'scripts/lib/axiom_runtime/store.py',
    'scripts/lib/axiom_runtime/application.py',
)
MODEL = 'model/evidence/evidence-trust-model.yaml'
FRESHNESS = 'model/evidence/evidence-freshness-policies.yaml'
SCHEMA = 'schemas/vulnerability-scan-input.schema.json'
SOURCE_FILES = (*CODE_FILES, MODEL, FRESHNESS, SCHEMA, 'requirements-validation.lock',
                'services/control-center-api/requirements-runtime.lock')
_CONTEXT_FIELDS = {'repository', 'revision', 'receipts', 'acquisitions'}
_RECEIPT_FIELDS = {'evidence_id', 'content_digest', 'receipt_digest', 'verification'}
_ACQUISITION_FIELDS = {'capture_job_id', 'capture_result_digest', 'archive_evidence_id',
    'archive_receipt_digest', 'member', 'ci', 'artifact', 'requested_job', 'binding', 'archive_sha256'}
_MODEL_LOCK = threading.RLock()


def _cancel(cancelled):
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _read(name):
    path = ROOT / name
    try:
        if (path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve())
                or any((ROOT / Path(*path.relative_to(ROOT).parts[:index])).is_symlink()
                       for index in range(1, len(path.relative_to(ROOT).parts)))
                or not path.is_file() or path.stat().st_size > MAX_ORIGINAL_BYTES):
            raise RuntimeFault('assurance_source_invalid', 503)
        raw = path.read_bytes()
        if len(raw) > MAX_ORIGINAL_BYTES:
            raise RuntimeFault('assurance_source_invalid', 503)
        return raw
    except (OSError, ValueError) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('assurance_source_unavailable', 503) from None


# File identity is frozen when the evaluator/helpers are imported. A live file
# replacement cannot relabel already-loaded Python code; restart after upgrades.
_LOADED_CODE = {name: hashlib.sha256(_read(name)).hexdigest() for name in CODE_FILES}


def _json(raw, code):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise RuntimeFault(code)
            result[key] = value
        return result
    def invalid(_):
        raise RuntimeFault(code)
    try:
        value = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
        canonical_json(value)
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise RuntimeFault(code) from None


def _label(value, *, maximum=1024):
    return (type(value) is str and 0 < len(value) <= maximum
            and not any(ord(char) < 32 or ord(char) == 127 for char in value))


def _hex(value, length):
    return type(value) is str and re.fullmatch('[a-f0-9]{' + str(length) + '}', value) is not None


def _revision(value):
    return _hex(value, 40) or _hex(value, 64)


def _display_name(value):
    if (not _label(value, maximum=255) or value in ('.', '..')
            or any(char in value for char in ('/', '\\', ':'))):
        raise RuntimeFault('assurance_display_name_invalid')
    return value


def _safe_member(value):
    return (_label(value, maximum=512) and not any(char in value for char in ('\\', ':', '%'))
            and not PurePosixPath(value).is_absolute()
            and all(part not in ('', '.', '..') for part in value.split('/')))


def _source_binding(cancelled):
    files = {}
    for name in SOURCE_FILES:
        _cancel(cancelled)
        files[name] = hashlib.sha256(_read(name)).hexdigest()
    if not _LOADED_MATCHES_SOURCE or any(files[name] != checksum for name, checksum in _LOADED_CODE.items()):
        raise RuntimeFault('assurance_helper_reload_required', 503)
    # The helper's LRU reads this exact model, not an independently selected path.
    if evidence_trust.TRUST_MODEL_PATH != ROOT / MODEL:
        raise RuntimeFault('assurance_model_path_mismatch', 503)
    return {'source_digest': digest(files), 'source_files': files,
            'loaded_helper_digest': digest(_LOADED_CODE)}


def _sources():
    try:
        model = yaml.safe_load(_read(MODEL))
        schema = _json(_read(SCHEMA), 'assurance_source_invalid')
        # Never allow a changed source schema to fetch references over a network.
        def local_refs(value):
            if type(value) is dict:
                if '$ref' in value and (type(value['$ref']) is not str or not value['$ref'].startswith('#/')):
                    raise RuntimeFault('assurance_source_invalid', 503)
                for child in value.values(): local_refs(child)
            elif type(value) is list:
                for child in value: local_refs(child)
        local_refs(schema)
        Draft202012Validator.check_schema(schema)
        check_ids = [row['id'] for row in model['verification_checks']]
        if (model['model_id'] != evidence_trust.MODEL_ID or set(check_ids) != set(evidence_trust.CHECK_IDS)
                or len(check_ids) != len(set(check_ids))):
            raise ValueError()
        levels = model['trust_levels']
        if ([row['id'] for row in sorted(levels, key=lambda row: row['rank'])]
                != ['unverified', 'integrity_verified', 'provenance_verified', 'attested']
                or any(type(row['required_checks']) is not list
                       or set(row['required_checks']) - set(check_ids) for row in levels)):
            raise ValueError()
        policy = evidence_trust.load_freshness_policy(ROOT / FRESHNESS, 'freshness-vulnerability-scan-24h')
        if (policy['evaluation_mode'] != 'max_age' or type(policy['maximum_age_seconds']) is not int
                or policy['maximum_age_seconds'] < 1
                or policy['defaults']['missing_metadata_result'] != 'not_evaluated'
                or policy['defaults']['expired_result'] != 'fail'
                or policy['defaults']['future_timestamp_result'] != 'fail'):
            raise ValueError()
        return schema, policy
    except RuntimeFault:
        raise
    except (ValueError, TypeError, KeyError, yaml.YAMLError, RecursionError, SchemaError):
        raise RuntimeFault('assurance_source_invalid', 503) from None


def _acquisition(value):
    if value is None:
        return
    if type(value) is not dict or set(value) != _ACQUISITION_FIELDS:
        raise RuntimeFault('assurance_context_invalid')
    if (not (type(value['capture_job_id']) is str and re.fullmatch(r'job_[a-f0-9]{32}', value['capture_job_id']))
            or not _hex(value['capture_result_digest'], 128)
            or not _hex(value['archive_evidence_id'], 32)
            or not _hex(value['archive_receipt_digest'], 128)
            or not _hex(value['archive_sha256'].removeprefix('sha256:') if type(value['archive_sha256']) is str else None, 64)
            or not _safe_member(value['member'])):
        raise RuntimeFault('assurance_context_invalid')
    ci, artifact, job, binding = (value[key] for key in ('ci', 'artifact', 'requested_job', 'binding'))
    if (any(type(item) is not dict for item in (ci, artifact, job, binding))
            or not {'provider', 'instance', 'native_id', 'path', 'run_id', 'attempt', 'revision',
                    'revision_role', 'state', 'conclusion', 'attempt_semantics'} <= ci.keys()
            or not {'id', 'name', 'job_id', 'run_id', 'revision', 'expired', 'digest'} <= artifact.keys()
            or set(job) != {'id', 'name', 'status'}
            or set(binding) != {'run_revision', 'artifact_job', 'artifact_attempt'}):
        raise RuntimeFault('assurance_context_invalid')
    for field in ('provider', 'instance', 'native_id', 'path', 'run_id', 'attempt_semantics'):
        if not _label(ci[field], maximum=2048):
            raise RuntimeFault('assurance_context_invalid')
    parsed = urlsplit(ci['instance'])
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or not _revision(ci['revision'])
            or type(ci['attempt']) is not int or ci['attempt'] < 1
            or ci['revision_role'] not in ('source', 'tested', 'unknown') or ci['state'] != 'completed'
            or ci['conclusion'] not in ('success', 'failure', 'cancelled', 'skipped', 'unknown')
            or type(artifact['expired']) is not bool or artifact['expired']
            or artifact['run_id'] != ci['run_id'] or artifact['revision'] != ci['revision']
            or not all(_label(artifact[field], maximum=512) for field in ('id', 'name'))
            or not all(_label(job[field], maximum=512) for field in ('id', 'name', 'status'))
            or binding['run_revision'] != 'provider_observed'
            or binding['artifact_job'] not in ('provider_observed', 'unavailable')
            or binding['artifact_attempt'] not in ('specific_run_attempt', 'current_pipeline_snapshot', 'unavailable')
            or artifact['digest'] is not None and not (
                type(artifact['digest']) is str and artifact['digest'].startswith('sha256:')
                and _hex(artifact['digest'][7:], 64))):
        raise RuntimeFault('assurance_context_invalid')
    if ((binding['artifact_job'] == 'provider_observed' and artifact['job_id'] != job['id'])
            or binding['artifact_job'] == 'unavailable' and artifact['job_id'] is not None
            or binding['artifact_attempt'] != 'unavailable' and (
                binding['artifact_job'] != 'provider_observed'
                or binding['artifact_attempt'] != ci['attempt_semantics'])):
        raise RuntimeFault('assurance_context_invalid')


def _admit(inputs, context):
    if type(inputs) is not dict or set(inputs) != set(ROLES):
        raise RuntimeFault('assurance_inputs_invalid')
    originals = {}
    for role in ROLES:
        row = inputs[role]
        if type(row) is not dict or set(row) != {'content', 'name'} or type(row['content']) is not bytes:
            raise RuntimeFault('assurance_inputs_invalid')
        if len(row['content']) > MAX_ORIGINAL_BYTES:
            raise RuntimeFault('assurance_original_byte_limit', 413)
        originals[role] = {'name': _display_name(row['name']), 'size_bytes': len(row['content']),
            'sha256': hashlib.sha256(row['content']).hexdigest(),
            'sha512': hashlib.sha512(row['content']).hexdigest()}
    if type(context) is not dict or set(context) != _CONTEXT_FIELDS:
        raise RuntimeFault('assurance_context_invalid')
    try:
        encoded = canonical_json(context)
        if len(encoded.encode('utf-8')) > MAX_CONTEXT_BYTES:
            raise RuntimeFault('assurance_context_invalid')
        frozen = json.loads(encoded)
        identity, normalized = repository_identity(frozen['repository'])
        path = frozen['repository'].get('path')
        if (not _safe_member(path) or not _revision(frozen['revision'])
                or frozen['repository'].get('id', identity) != identity
                or set(frozen['receipts']) != set(ROLES) or set(frozen['acquisitions']) != set(ROLES)):
            raise RuntimeFault('assurance_context_invalid')
        # Extra deployment repository labels never become public provenance.
        frozen['repository'] = {**normalized, 'path': path, 'id': identity}
        for role in ROLES:
            receipt = frozen['receipts'][role]
            if (type(receipt) is not dict or set(receipt) != _RECEIPT_FIELDS
                    or not _hex(receipt['evidence_id'], 32) or not _hex(receipt['receipt_digest'], 128)
                    or receipt['content_digest'] != {'algorithm': 'sha512', 'value': originals[role]['sha512']}):
                raise RuntimeFault('assurance_receipt_binding_mismatch', 409)
            verification = receipt['verification']
            if (type(verification) is not dict or not {'content', 'signature', 'provenance'} <= verification.keys()
                    or set(verification) - {'content', 'signature', 'provenance', 'algorithm', 'profile', 'key_id', 'reason'}
                    or not all(_label(item, maximum=2048) for item in verification.values())
                    or verification['content'] != 'sha512_verified'
                    or verification['signature'] not in ('verified', 'unsigned', 'invalid', 'verifier_unavailable')
                    or verification['provenance'] not in ('unverified', 'not_established')):
                raise RuntimeFault('assurance_context_invalid')
            _acquisition(frozen['acquisitions'][role])
            acquisition = frozen['acquisitions'][role]
            if (acquisition and acquisition['ci']['revision_role'] == 'tested'
                    and acquisition['ci']['revision'] != frozen['revision']):
                raise RuntimeFault('assurance_tested_revision_mismatch', 409)
        return originals, frozen
    except RuntimeFault as error:
        if error.code.startswith('assurance_'):
            raise
        raise RuntimeFault('assurance_context_invalid') from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RuntimeFault('assurance_context_invalid') from None


def _scan(inputs, context, schema):
    scan = _json(inputs['scan']['content'], 'assurance_scan_invalid')
    try:
        invalid = type(scan) is not dict or next(Draft202012Validator(schema).iter_errors(scan), None) is not None
    except Unresolvable:
        raise RuntimeFault('assurance_source_invalid', 503) from None
    if invalid:
        raise RuntimeFault('assurance_scan_schema_invalid')
    if len(scan['findings']) > MAX_FINDINGS:
        raise RuntimeFault('assurance_finding_limit', 413)
    try:
        observations = scan_observations(scan, Path(inputs['subject']['name']))
    except (ValueError, TypeError, KeyError):
        raise RuntimeFault('assurance_scan_semantics_invalid') from None
    # The legacy helper says co_collected for caller-selected paths. Two native
    # receipts only establish a selected pair unless their capture is identical.
    acquisitions = context['acquisitions']
    common = all(acquisitions.values()) and (
        acquisitions['scan']['capture_job_id'] == acquisitions['subject']['capture_job_id'])
    if common and any(acquisitions['scan'][key] != acquisitions['subject'][key]
                      for key in _ACQUISITION_FIELDS - {'member'}):
        raise RuntimeFault('assurance_capture_binding_mismatch', 409)
    observations['subject_binding']['mode'] = 'shared_acquisition' if common else 'selected_receipt_pair'
    observations['subject_binding']['scanner_attested'] = False
    return scan, observations


def prepare_verification(inputs, context, *, cancelled=lambda: False):
    """Freeze originals, loader-owned context and actual effective source bytes."""
    _cancel(cancelled)
    sources = _source_binding(cancelled)
    originals, frozen = _admit(inputs, context)
    schema, _ = _sources()
    _scan(inputs, frozen, schema)
    if _source_binding(cancelled) != sources:
        raise RuntimeFault('assurance_binding_changed', 409)
    return {'version': 1, 'profile': PROFILE, 'repository_id': frozen['repository']['id'],
            'revision': frozen['revision'], 'input_digest': digest(originals),
            'context_digest': digest(frozen), 'originals': originals, **sources}


def _checks(context, policy, scan, verified_at):
    checks = {name: {'id': name, 'result': 'not_evaluated', 'evidence_refs': [],
                     'reason': 'Independent proof is unavailable in this verification profile.'}
              for name in evidence_trust.CHECK_IDS}
    def set_check(name, result, reason):
        checks[name] = {'id': name, 'result': result, 'reason': reason,
                        'evidence_refs': ['originals', 'receipt_context']}
    set_check('subject_identity_complete', 'pass', 'Repository, declared tested revision and both original receipt identities are bound.')
    set_check('content_digest_verified', 'pass', 'Both originals match their receipt SHA-512; SHA-256 and sizes were recomputed.')
    acquisitions = context['acquisitions']
    complete = all(acquisitions.values())
    same_run = complete and len({(row['ci']['provider'], row['ci']['instance'], row['ci']['native_id'],
                                 row['ci']['run_id'], row['ci']['attempt']) for row in acquisitions.values()}) == 1
    if same_run:
        set_check('producer_run_resolved', 'pass', 'Both originals have independently captured provider observations of the same run context; producer identity remains unverified.')
        if all(row['ci']['revision_role'] == 'tested' for row in acquisitions.values()):
            set_check('commit_matches_run', 'pass', 'Provider-tested revisions of both original acquisitions match the declared tested revision.')
        if all(row['binding']['artifact_job'] == 'provider_observed'
               and row['binding']['artifact_attempt'] != 'unavailable' for row in acquisitions.values()):
            set_check('artifact_belongs_to_run', 'pass', 'Both original artifacts are independently associated with their observed job and pipeline snapshot/attempt semantics.')
    freshness = evidence_trust.evaluate_freshness(policy,
        produced_at=scan.get('produced_at'), evaluated_at=verified_at)
    produced = evidence_trust._parse_timestamp(scan.get('produced_at'))
    if produced is not None:
        age = (datetime.fromisoformat(verified_at.replace('Z', '+00:00')) - produced).total_seconds()
        # Preserve the scanner-specific diagnostic for out-of-window ages.
        # Never turn a more precise failure from the shared check into a pass.
        if age < 0 or age > policy['maximum_age_seconds']:
            freshness.update(result='fail', age_seconds_precise=age,
                reason='Production time is later than verification time.' if age < 0
                else 'Evidence exceeds the provisional maximum age.')
    checks['freshness_evaluated'] = freshness
    return list(checks.values())


def verify(inputs, context, *, expected_binding=None, verified_at, cancelled=lambda: False):
    """Verify bounded originals; never inherit a scan's claimed Trust or approval."""
    binding = prepare_verification(inputs, context, cancelled=cancelled)
    if expected_binding is not None and binding != expected_binding:
        raise RuntimeFault('assurance_binding_changed', 409)
    try:
        timestamp = datetime.fromisoformat(verified_at.replace('Z', '+00:00'))
        if type(verified_at) is not str or timestamp.tzinfo is None:
            raise ValueError()
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise RuntimeFault('assurance_verification_time_invalid') from None
    _, frozen = _admit(inputs, context)
    schema, policy = _sources()
    scan, observations = _scan(inputs, frozen, schema)
    _cancel(cancelled)
    checks = _checks(frozen, policy, scan, verified_at)
    # The model helper caches YAML globally. Clear under our lock for every real
    # derivation, and check its actual source/model again after the derivation.
    with _MODEL_LOCK:
        evidence_trust._trust_levels.cache_clear()
        try:
            level = evidence_trust.derive_effective_level(checks)
        finally:
            evidence_trust._trust_levels.cache_clear()
    if level not in ('unverified', 'integrity_verified'):
        raise RuntimeFault('assurance_model_scope_unsupported', 503)
    if prepare_verification(inputs, frozen, cancelled=cancelled) != binding:
        raise RuntimeFault('assurance_binding_changed', 409)
    unknowns = ['scanner_subject_relationship_unattested', 'declared_production_time_unattested',
                'producer_identity_unverified', 'governance_baseline_not_verified', 'replay_not_evaluated',
                'attestation_not_evaluated', 'full_timed_normalized_custody_not_evaluated',
                'full_measured_l1_not_implemented', 'large_image_archive_verification_not_implemented']
    if observations['subject_binding']['mode'] == 'selected_receipt_pair':
        unknowns.append('common_acquisition_not_established')
    for role, acquisition in frozen['acquisitions'].items():
        if acquisition is None:
            unknowns.append(role + '_provider_acquisition_not_established')
        else:
            if acquisition['ci']['revision_role'] != 'tested':
                unknowns.append(role + '_tested_revision_not_provider_verified')
            for field in ('artifact_job', 'artifact_attempt'):
                if acquisition['binding'][field] == 'unavailable':
                    unknowns.append(role + '_' + field + '_not_provider_verified')
    findings = [{'code': 'verification_scope_unknown', 'scope': item} for item in unknowns]
    if not observations['severity_consistent']:
        findings.append({'code': 'scan_severity_mismatch', 'message': 'Declared maximum severity differs from the original findings.'})
    freshness = next(row for row in checks if row['id'] == 'freshness_evaluated')
    if freshness['result'] != 'pass':
        findings.append({'code': 'scan_freshness_' + freshness['result'], 'message': freshness['reason']})
    result = {'schema_version': 1, 'result_type': 'typed-vulnerability-verification', 'profile': PROFILE,
        'repository': frozen['repository'], 'revision': frozen['revision'], 'revision_provenance': 'declared_tested_revision',
        'originals': binding['originals'], 'receipt_context': frozen,
        'observations': observations, 'produced_at': scan.get('produced_at'), 'produced_at_provenance': 'declared_unattested',
        'verified_at': verified_at, 'trust': {'model_id': evidence_trust.MODEL_ID, 'effective_level': level,
            'checks': checks, 'producer_provenance': 'unverified', 'finding_effect': 'report_only'},
        'receipt_verification': {role: row['verification'] for role, row in frozen['receipts'].items()},
        'findings': findings, 'scope_unknowns': unknowns, 'binding': binding,
        'enforcement': 'report-only', 'official_compliance_result': False, 'production_approval': False,
        'risk_acceptance': False, 'full_measured_assessment': False}
    result['result_digest'] = digest(result)
    _cancel(cancelled)
    return {'typed_result': result, 'evidence_trust': level, 'provenance': 'declared_input_with_verified_original_integrity',
            'governance_acceptance': False, 'blocking_authorized': False,
            'official_compliance_result': False, 'production_approval': False, 'risk_acceptance': False}


def _loaded_matches_source(module, raw):
    """Compare preimported helper bodies with their claimed source, without exec.

    This covers modules imported before this verifier. A path SHA sampled here
    cannot by itself establish which code Python previously imported from it.
    Declared functions/methods, safe static globals and literal/arithmetic
    defaults/KWDefaults are inspected;
    dependency binary integrity remains the signed installation's responsibility.
    """
    def bodies(code, namespace):
        for child in code.co_consts:
            if not isinstance(child, types.CodeType) or child.co_name.startswith('<'):
                continue
            actual = vars(namespace).get(child.co_name)
            if isinstance(actual, type):
                if not bodies(child, actual): return False
                continue
            candidates = ([actual.fget, actual.fset, actual.fdel] if isinstance(actual, property) else [actual])
            matched = False
            for candidate in candidates:
                if isinstance(candidate, (classmethod, staticmethod)): candidate = candidate.__func__
                while hasattr(candidate, '__wrapped__'): candidate = candidate.__wrapped__
                if getattr(candidate, '__code__', None) == child:
                    matched = True
                    break
            if not matched: return False
        return True
    try:
        code = compile(raw, module.__file__, 'exec', dont_inherit=True)
        if not bodies(code, module): return False
        constants = {}
        def constant(node):
            # Static expressions used for actual budgets/field sets, without
            # evaluating arbitrary source calls or fetching external state.
            if isinstance(node, ast.Name) and node.id in constants:
                return constants[node.id]
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == 'frozenset' and len(node.args) == 1 and not node.keywords):
                return frozenset(constant(node.args[0]))
            if isinstance(node, ast.BinOp):
                left, right = constant(node.left), constant(node.right)
                if isinstance(node.op, ast.BitOr) and isinstance(left, (set, frozenset)) and isinstance(right, (set, frozenset)):
                    return left | right
                if type(left) is int and type(right) is int and max(abs(left), abs(right)) <= 2**63:
                    if isinstance(node.op, ast.Mult): return left * right
                    if isinstance(node.op, ast.Add): return left + right
                    if isinstance(node.op, ast.Pow) and 0 <= right <= 16: return left ** right
                raise ValueError()
            return ast.literal_eval(node)
        for node in ast.parse(raw).body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            name = node.targets[0].id
            try:
                expected = constant(node.value)
            except (ValueError, TypeError, SyntaxError):
                continue
            constants[name] = expected
            actual = vars(module).get(name)
            if type(actual) is not type(expected) or actual != expected: return False
        def default_values(nodes, namespace):
            for node in nodes:
                if isinstance(node, ast.ClassDef):
                    actual = vars(namespace).get(node.name)
                    if not isinstance(actual, type) or not default_values(node.body, actual): return False
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    actual = vars(namespace).get(node.name)
                    candidates = [actual.fget, actual.fset, actual.fdel] if isinstance(actual, property) else [actual]
                    functions = []
                    first_line = min([node.lineno, *(item.lineno for item in node.decorator_list)])
                    for candidate in candidates:
                        if isinstance(candidate, (classmethod, staticmethod)): candidate = candidate.__func__
                        while hasattr(candidate, '__wrapped__'): candidate = candidate.__wrapped__
                        if getattr(getattr(candidate, '__code__', None), 'co_firstlineno', None) == first_line:
                            functions.append(candidate)
                    if len(functions) != 1: return False
                    function = functions[0]
                    positional = function.__defaults__ or ()
                    keywords = function.__kwdefaults__ or {}
                    expected_keywords = {arg.arg: value for arg, value in zip(node.args.kwonlyargs, node.args.kw_defaults)
                                         if value is not None}
                    if len(positional) != len(node.args.defaults) or set(keywords) != set(expected_keywords): return False
                    for actual_value, expression in [*zip(positional, node.args.defaults),
                            *((keywords[key], value) for key, value in expected_keywords.items())]:
                        try:
                            expected_value = constant(expression)
                        except (ValueError, TypeError, SyntaxError):
                            continue  # Nonliteral dependency defaults belong to the immutable installation boundary.
                        if type(actual_value) is not type(expected_value) or actual_value != expected_value: return False
            return True
        return default_values(ast.parse(raw).body, module)
    except (ValueError, TypeError, AttributeError, SyntaxError, RecursionError):
        return False


def _loaded_modules_match():
    for name in CODE_FILES:
        module_name = name.removeprefix('scripts/').removesuffix('.py').replace('/', '.')
        module = importlib.import_module(module_name)
        if not _loaded_matches_source(module, _read(name)):
            return False
    return True


# Evaluate only after this module's complete function definitions exist. Imported
# loaders may already be live; their actual code must match their current bytes.
_LOADED_MATCHES_SOURCE = _loaded_modules_match()
