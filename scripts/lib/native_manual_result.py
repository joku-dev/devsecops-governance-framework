"""V2.1 manual native L1 business records; no producer or latest authority.

The fixed protocol binds complete semantic results rather than the V1 Trust
identity shortcut. Actor and intake time belong exclusively to local attempts.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'native-manual-devsecops-l1-intake-v1'
HISTORY_PROFILE = 'axiom-native-manual-result-history-v1'
SCHEMA = 'schemas/axiom-native-manual-result.schema.json'
BASELINE_ID = 'l1-baseline-v1.1.3'
BASELINE_SHA256 = '8af833f2786e176544e2e73ed7dcb594d2af7c988a56208fb0fef986b9486b7d'
BASELINE = {'id': BASELINE_ID, 'manifest_sha256': BASELINE_SHA256,
    'authority': 'integrity_bound_release_snapshot_not_runtime_approval'}
CONTROL_IDS = tuple('DSCB-L1-REQ-' + str(i).zfill(3) for i in range(1, 17))
STATUSES = ('pass', 'fail', 'not_tested', 'not_applicable')
AUTHORITY = {'official_latest': False, 'official_acceptance': False,
    'governance_acceptance': False, 'blocking_authorized': False,
    'producer_authority': False, 'freshness_renewed': False,
    'full_baseline_assessment': False, 'blocks_merge': None}
CAPS = {'record': 128 * 1024, 'attempt': 16 * 1024, 'conflict': 32 * 1024,
        'job_result': 128 * 1024, 'history': 128 * 1024}


def fail(code, status=409):
    raise RuntimeFault('native_manual_' + code, status)


def encoded(value, maximum):
    # Cumulative conservative preflight before JSON allocates an output buffer.
    remaining, nodes = maximum, 0
    def visit(item, depth=0):
        nonlocal remaining, nodes
        nodes += 1
        if nodes > 20000 or depth > 32: fail('structure_limit', 413)
        if type(item) is dict:
            remaining -= 2 + max(0, len(item) - 1)
            for key, child in item.items():
                if type(key) is not str: fail('contract_invalid')
                visit(key, depth + 1); remaining -= 1; visit(child, depth + 1)
        elif type(item) is list:
            remaining -= 2 + max(0, len(item) - 1)
            for child in item: visit(child, depth + 1)
        elif type(item) is str:
            remaining -= len(item.encode('utf-8')) + 2
        elif type(item) in (int, float, bool, type(None)):
            remaining -= len(str(item))
        else: fail('contract_invalid')
        if remaining < 0: fail('byte_limit', 413)
    visit(value)
    raw = canonical_json(value).encode('utf-8')
    if len(raw) > maximum: fail('byte_limit', 413)
    return raw


def key(parts):
    return hashlib.sha256(canonical_json(parts).encode('utf-8')).hexdigest()


def identity(repository_id, report_job_id):
    if (type(repository_id) is not str or not re.fullmatch('repo_[a-f0-9]{128}', repository_id)
            or type(report_job_id) is not str or not re.fullmatch('job_[a-f0-9]{32}', report_job_id)):
        fail('identity_invalid')
    return {'processing_key': key([PROFILE, repository_id, report_job_id])}


def _validate(value, definition):
    encoded(value, CAPS[definition])
    try:
        schema = json.loads((ROOT / SCHEMA).read_text(encoding='utf-8'))
        Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'],
            '$ref': '#/$defs/' + definition}, format_checker=FormatChecker()).validate(value)
    except (ValidationError, ValueError, OSError, TypeError, RecursionError):
        fail('contract_invalid')
    return value


def _assessment(value):
    controls = value['controls']
    if sorted(row['control_id'] for row in controls) != list(CONTROL_IDS): fail('control_set_invalid')
    summary = {'total_controls': 16, **{s: sum(row['status'] == s for row in controls) for s in STATUSES}}
    summary.update(applicable_controls=16 - summary['not_applicable'], tested_controls=summary['pass'] + summary['fail'])
    if value['summary'] != summary or any(type(n) is not int for n in value['summary'].values()): fail('summary_invalid')


def validate_record(value):
    _validate(value, 'record'); _assessment(value['assessment'])
    if repository_identity(value['repository'])[0] != value['repository_id']: fail('repository_mismatch')
    if identity(value['repository_id'], value['source']['report_job_id'])['processing_key'] != value['processing_key']:
        fail('processing_key_invalid')
    semantic = deepcopy(value); claimed = semantic['source'].pop('semantic_digest')
    if digest(semantic) != claimed: fail('semantic_digest_invalid')
    return value


def validate_attempt(value): return _validate(value, 'attempt')
def validate_conflict(value):
    _validate(value, 'conflict')
    if value['existing_record_digest'] == value['incoming_record_digest']: fail('conflict_invalid')
    return value

def validate_job_result(value):
    _validate(value, 'job_result')
    if (value['conflict'] is None) != (value['outcome'] != 'conflict'): fail('conflict_invalid')
    return value


def validate_history(value):
    _validate(value, 'history')
    for row in value['entries']:
        _assessment(row)
        if row['repository_id'] != value['repository_id']: fail('repository_mismatch')
    return value


def build_record(*, report, parent, parent_binding, projection, projection_sha512):
    evaluation = parent['result']['evaluation']; binding = evaluation['binding']
    if (binding['domain'] != 'devsecops' or binding['profile'] != 'released-l1'
            or type(binding['selected_item_count']) is not int or binding['selected_item_count'] != 16
            or binding['baseline'] != BASELINE or binding['authority'] != 'released_snapshot'
            or projection['export_profile'] != 'governance-domain-native-report-v1'
            or projection['domain'] != 'devsecops' or projection['source_profile'] != 'released-l1'
            or parent_binding['result_digest'] != digest(parent['result'])
            or projection['parent_result_digest'] != parent_binding['result_digest']
            or projection['evaluation_digest'] != digest(evaluation)
            or projection['input_binding_digest'] != binding['input_digest']
            or projection['result_content_digest'] != parent_binding['result_content_digest']
            or projection['export_id'] != report['result']['native_export']['export_id']
            or projection['controls'] != [{'control_id': row['control_id'], 'status': row['status']}
                for row in sorted(evaluation['controls'], key=lambda row: row['control_id'])]
            or projection['summary'] != evaluation['summary']): fail('source_profile_invalid')
    repo = report['repository_id']
    _, repository = repository_identity(projection['repository'])
    repository['path'] = projection['repository']['path']
    value = {'schema_version': 1, 'profile': PROFILE, 'classification': 'recorded_manual_result',
        **identity(repo, report['id']), 'repository_id': repo, 'repository': repository,
        'source': {'report_job_id': report['id'], 'parent_job_id': parent['id'],
            'report_recorded_at': report['updated_at'], 'export_profile': projection['export_profile'],
            'export_id': projection['export_id'], 'report_result_digest': digest(report['result']),
            'report_binding_digest': digest(report['payload']['export_binding']),
            'parent_result_digest': parent_binding['result_digest'],
            'result_content_digest': deepcopy(parent_binding['result_content_digest']),
            'evaluation_digest': digest(evaluation), 'assessment_binding_digest': digest(binding),
            'input_binding_digest': binding['input_digest'], 'model_source_digest': binding['source_digest'],
            'projection_sha512': projection_sha512, 'input': deepcopy(parent_binding['input']),
            'baseline': deepcopy(BASELINE)},
        'assessment': {'domain': 'devsecops', 'profile': 'released-l1',
            'controls': deepcopy(projection['controls']), 'summary': deepcopy(evaluation['summary']),
            'decision': evaluation['decision'], 'requested_enforcement': 'report-only'},
        'recorded_context': {'revision': binding['revision'], 'authority': 'declared_input', 'producer_verification': 'unverified'},
        'authority': deepcopy(AUTHORITY)}
    value['source']['semantic_digest'] = digest(value)
    return validate_record(value)


def build_attempt(*, job, processing_key, claim_time, phase, outcome=None):
    value = {'schema_version': 1, 'profile': PROFILE, 'classification': 'local_native_intake_attempt',
        'repository_id': job['repository_id'], 'processing_key': processing_key,
        'job_id': job['id'], 'actor': job['actor'], 'runtime_attempt': job['attempt'],
        'claim_time': claim_time, 'phase': phase, 'outcome': outcome}
    return validate_attempt(value)


def build_conflict(existing, incoming):
    validate_record(existing); validate_record(incoming)
    if (existing['processing_key'] != incoming['processing_key']
            or existing['repository_id'] != incoming['repository_id']): fail('conflict_identity_invalid')
    value = {'schema_version': 1, 'profile': PROFILE, 'classification': 'manual_result_conflict',
        'repository_id': existing['repository_id'], 'processing_key': existing['processing_key'],
        'source_report_job_id': incoming['source']['report_job_id'],
        'existing_record_digest': digest(existing), 'incoming_record_digest': digest(incoming),
        'existing_semantic_digest': existing['source']['semantic_digest'],
        'incoming_semantic_digest': incoming['source']['semantic_digest'],
        'governance_acceptance': False, 'blocking_authorized': False}
    return validate_conflict(value)


def project_record(record, record_ref, intake_job_id, *, conflict_ref=None):
    validate_record(record)
    return {'entry_kind': 'conflict' if conflict_ref is not None else 'recorded_manual',
        'repository_id': record['repository_id'], 'intake_job_id': intake_job_id,
        'record_reference': deepcopy(record_ref), 'conflict_reference': deepcopy(conflict_ref),
        'recorded_report_at': record['source']['report_recorded_at'],
        'source_report_job_id': record['source']['report_job_id'], 'source_parent_job_id': record['source']['parent_job_id'],
        'baseline_id': BASELINE_ID, **deepcopy(record['assessment']),
        'commitments': {key: deepcopy(record['source'][key]) for key in ('semantic_digest', 'report_result_digest',
            'parent_result_digest', 'result_content_digest', 'evaluation_digest', 'projection_sha512')},
        'source_graph_verification': 'recorded_at_intake'}
