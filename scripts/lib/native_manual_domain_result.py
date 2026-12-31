"""V2.1 recorded working/architecture manual results; retained catalogs, no authority.

Historical validation is pure protocol validation. It does not import today's
control/architecture catalog, evaluator or report renderer.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from lib import native_manual_result as legacy
from lib.axiom_runtime.contracts import canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'native-manual-domain-intake-v1'
HISTORY_PROFILE = 'axiom-native-manual-domain-history-v1'
SCHEMA = 'schemas/axiom-native-manual-domain-result.schema.json'
CAPS = legacy.CAPS
AUTHORITY = legacy.AUTHORITY
STATUSES = legacy.STATUSES
GATE_IDS = ('architecture_readiness', 'integration_readiness', 'operation_readiness', 'release_readiness')
BASELINE = {'id': 'architecture-baseline-l1-v0.1.0', 'manifest_sha256': '55070535fd3a7f82b693d423b660dbe42351ac71736a97419b6a7536a55464df', 'authority': 'integrity_bound_release_snapshot_not_runtime_approval'}
ADVICE = {'threat_model': 'security_evidence', 'interface_contract': 'release_compatibility_declaration', 'deployment_manifest': 'deployment_evidence', 'model_based_architecture': 'solution_baseline'}
encoded = legacy.encoded
key = legacy.key
fail = legacy.fail


def identity(repository_id, report_job_id):
    legacy.identity(repository_id, report_job_id)
    return {'processing_key': key([PROFILE, repository_id, report_job_id])}


def _validate(value, definition):
    encoded(value, CAPS[definition])
    try:
        schema = json.loads((ROOT / SCHEMA).read_text())
        Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/' + definition}, format_checker=FormatChecker()).validate(value)
    except (ValidationError, ValueError, OSError, TypeError, RecursionError): fail('contract_invalid')
    return value


def _catalog(value, catalog, baseline):
    pair = value['domain'], value['profile']
    if pair not in (('devsecops', 'repository-model'), ('architecture', 'released-l1'), ('architecture', 'repository-model')): fail('source_profile_invalid')
    ids = sorted(row['control_id'] for row in value['controls']) if pair[0] == 'devsecops' else sorted(row['requirement_id'] for row in value['requirements'])
    count = 46 if pair[0] == 'devsecops' else 4 if pair[1] == 'released-l1' else 11
    if len(ids) != count or len(set(ids)) != count or catalog['ids'] != ids or catalog['domain'] != pair[0] or catalog['source_profile'] != pair[1]: fail('catalog_invalid')
    retained = deepcopy(catalog); claimed = retained.pop('catalog_digest')
    if digest(retained) != claimed: fail('catalog_digest_invalid')
    expected_baseline = BASELINE['id'] if pair == ('architecture', 'released-l1') else None
    if baseline != expected_baseline: fail('baseline_invalid')
    positives = 0
    if pair[0] == 'devsecops':
        summary = {'total_controls': 46, **{s: sum(row['status'] == s for row in value['controls']) for s in STATUSES}}
        summary.update(applicable_controls=46-summary['not_applicable'], tested_controls=summary['pass']+summary['fail'])
        positives += summary['fail']
        policies = value['policies']
        if len({row['id'] for row in policies}) != len(policies): fail('policy_invalid')
        for row in policies:
            if row['status'] != ('fail' if row['deny_count'] else 'pass') or type(row['deny_count']) is not int: fail('policy_invalid')
            positives += row['deny_count']
        gate = value['release_gate']
        if gate is not None:
            if gate['id'] != 'devsecops_release_readiness' or gate['status'] != ('findings' if gate['finding_count'] else 'pass') or type(gate['finding_count']) is not int: fail('gate_invalid')
            positives += gate['finding_count']
    else:
        if sorted(row['id'] for row in value['gates']) != sorted(GATE_IDS): fail('gate_invalid')
        for gate in value['gates']:
            if gate['status'] != ('findings' if gate['finding_count'] else 'pass') or type(gate['finding_count']) is not int or len(set(gate['remediation_ids'])) != len(gate['remediation_ids']): fail('gate_invalid')
        summary = {'gate_count': 4, 'passed': sum(row['status'] == 'pass' for row in value['gates']), 'with_findings': sum(row['status'] == 'findings' for row in value['gates']), 'finding_count': sum(row['finding_count'] for row in value['gates'])}
        positives += summary['finding_count']
        for advice in value['advice']:
            if ADVICE[advice['evidence_type']] != advice['coarse_type']: fail('advice_invalid')
    if value['summary'] != summary or any(type(n) is not int for n in value['summary'].values()): fail('summary_invalid')
    if positives and value['decision'] != 'findings': fail('decision_invalid')


def validate_record(value):
    _validate(value, 'record')
    baseline = value['source']['baseline']
    if baseline is not None and baseline != BASELINE: fail('baseline_invalid')
    _catalog(value['assessment'], value['source']['catalog'], baseline['id'] if baseline else None)
    if value['source']['catalog']['model_source_digest'] != value['source']['model_source_digest']: fail('catalog_invalid')
    if repository_identity(value['repository'])[0] != value['repository_id']: fail('repository_mismatch')
    if identity(value['repository_id'], value['source']['report_job_id'])['processing_key'] != value['processing_key']: fail('processing_key_invalid')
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
        _catalog(row, row['catalog'], row['baseline_id'])
        if row['repository_id'] != value['repository_id']: fail('repository_mismatch')
    return value


def build_record(*, report, parent, parent_binding, projection, projection_sha512):
    evaluation = parent['result']['evaluation']; binding = evaluation['binding']
    domain, profile = binding['domain'], binding['profile']
    count = 46 if domain == 'devsecops' else 4 if profile == 'released-l1' else 11
    if (domain, profile) not in (('devsecops', 'repository-model'), ('architecture', 'released-l1'), ('architecture', 'repository-model')): fail('source_profile_invalid')
    expected_base = BASELINE if (domain, profile) == ('architecture', 'released-l1') else None
    if (type(binding['selected_item_count']) is not int or binding['selected_item_count'] != count or binding['baseline'] != expected_base
            or binding['authority'] != ('released_snapshot' if expected_base else 'repository_source_snapshot_not_released_baseline')
            or projection['domain'] != domain or projection['source_profile'] != profile
            or projection['export_profile'] != 'governance-domain-native-report-v1'
            or parent_binding['result_digest'] != digest(parent['result']) or projection['parent_result_digest'] != parent_binding['result_digest']
            or projection['evaluation_digest'] != digest(evaluation) or projection['input_binding_digest'] != binding['input_digest']
            or projection['result_content_digest'] != parent_binding['result_content_digest']
            or projection['export_id'] != report['result']['native_export']['export_id']
            or projection['baseline'] != {'id': expected_base['id'] if expected_base else None, 'authority': binding['authority'], 'source_digest': binding['source_digest']}
            or projection['summary'] != evaluation['summary']): fail('source_profile_invalid')
    if domain == 'devsecops':
        expected_controls = [{'control_id': row['control_id'], 'status': row['status']} for row in sorted(evaluation['controls'], key=lambda row: row['control_id'])]
        expected_policies = [{'id': identifier, 'status': row['status'], 'deny_count': row['deny_count']} for identifier, row in sorted(evaluation['policy_results'].items())]
        gate = evaluation['release_gate']; expected_gate = None if gate is None else {'id': gate['id'], 'status': gate['status'], 'finding_count': len(gate['findings'])}
        if projection['controls'] != expected_controls or projection['policies'] != expected_policies or projection['release_gate'] != expected_gate: fail('projection_invalid')
    else:
        expected_gates = [{'id': row['id'], 'status': row['status'], 'finding_count': len(row['findings']), 'remediation_ids': sorted(item['id'] for item in row['remediations'])} for row in evaluation['gates']]
        expected_requirements = [{'requirement_id': row['requirement_id'], 'status': 'not_individually_assessed'} for row in evaluation['requirements']]
        expected_advice = [{'severity': row['severity'], 'evidence_type': row['evidence_type'], 'coarse_type': row['coarse_type']} for row in evaluation['advisories']]
        if projection['gates'] != expected_gates or projection['requirements'] != expected_requirements or projection['advice'] != expected_advice: fail('projection_invalid')
    repo = report['repository_id']; _, repository = repository_identity(projection['repository']); repository['path'] = projection['repository']['path']
    assessment = {name: deepcopy(projection[name]) for name in ('domain','controls','policies','release_gate','gates','advice','requirements','summary')}
    assessment.update(profile=profile, decision=evaluation['decision'], requested_enforcement='report-only')
    ids = sorted(row['control_id'] for row in assessment['controls']) if domain == 'devsecops' else sorted(row['requirement_id'] for row in assessment['requirements'])
    catalog = {'domain': domain, 'source_profile': profile, 'model_source_digest': binding['source_digest'], 'ids': ids}; catalog['catalog_digest'] = digest(catalog)
    value = {'schema_version': 1, 'profile': PROFILE, 'classification': 'recorded_manual_result', **identity(repo, report['id']), 'repository_id': repo, 'repository': repository,
        'source': {'report_job_id': report['id'], 'parent_job_id': parent['id'], 'report_recorded_at': report['updated_at'], 'export_profile': projection['export_profile'], 'export_id': projection['export_id'],
            'report_result_digest': digest(report['result']), 'report_binding_digest': digest(report['payload']['export_binding']), 'parent_result_digest': parent_binding['result_digest'],
            'result_content_digest': deepcopy(parent_binding['result_content_digest']), 'evaluation_digest': digest(evaluation), 'assessment_binding_digest': digest(binding), 'input_binding_digest': binding['input_digest'],
            'model_source_digest': binding['source_digest'], 'projection_sha512': projection_sha512, 'input': deepcopy(parent_binding['input']), 'baseline': deepcopy(expected_base), 'catalog': catalog},
        'assessment': assessment, 'recorded_context': {'revision': binding['revision'], 'authority': 'declared_input', 'producer_verification': 'unverified'}, 'authority': deepcopy(AUTHORITY)}
    value['source']['semantic_digest'] = digest(value)
    return validate_record(value)


def build_attempt(*, job, processing_key, claim_time, phase, outcome=None):
    value = deepcopy(legacy.build_attempt(job=job, processing_key=processing_key, claim_time=claim_time, phase=phase, outcome=outcome))
    value['profile'] = PROFILE
    return validate_attempt(value)


def build_conflict(existing, incoming):
    validate_record(existing); validate_record(incoming)
    if existing['processing_key'] != incoming['processing_key'] or existing['repository_id'] != incoming['repository_id']: fail('conflict_identity_invalid')
    return validate_conflict({'schema_version': 1, 'profile': PROFILE, 'classification': 'manual_result_conflict', 'repository_id': existing['repository_id'], 'processing_key': existing['processing_key'],
        'source_report_job_id': incoming['source']['report_job_id'], 'existing_record_digest': digest(existing), 'incoming_record_digest': digest(incoming),
        'existing_semantic_digest': existing['source']['semantic_digest'], 'incoming_semantic_digest': incoming['source']['semantic_digest'], 'governance_acceptance': False, 'blocking_authorized': False})


def project_record(record, record_ref, intake_job_id, *, conflict_ref=None):
    validate_record(record)
    return {'entry_kind': 'conflict' if conflict_ref is not None else 'recorded_manual', 'repository_id': record['repository_id'], 'intake_job_id': intake_job_id,
        'record_reference': deepcopy(record_ref), 'conflict_reference': deepcopy(conflict_ref), 'recorded_report_at': record['source']['report_recorded_at'],
        'source_report_job_id': record['source']['report_job_id'], 'source_parent_job_id': record['source']['parent_job_id'], 'baseline_id': record['source']['baseline']['id'] if record['source']['baseline'] else None,
        **deepcopy(record['assessment']), 'catalog': deepcopy(record['source']['catalog']),
        'commitments': {key: deepcopy(record['source'][key]) for key in ('semantic_digest','report_result_digest','parent_result_digest','result_content_digest','evaluation_digest','projection_sha512')}, 'source_graph_verification': 'recorded_at_intake'}
