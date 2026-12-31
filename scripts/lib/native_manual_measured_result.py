"""Versioned retained measured/consolidated candidate history, without authority.

Historical validation uses this fixed protocol and recorded values. It never
calls the current assessment, report renderer, model catalog or provider.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from lib import native_manual_result as legacy
from lib.axiom_runtime.contracts import canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'native-manual-measured-l1-intake-v1'
HISTORY_PROFILE = 'axiom-native-manual-measured-history-v1'
SCHEMA = 'schemas/axiom-native-manual-measured-result.schema.json'
EXPORT_PROFILE = 'ha-cpswms-l1-native-report-v1'
PARENTS = {'assess_measured': ('ha-cpswms-l1-measured-v2', 'measured_result'),
           'assess_consolidated': ('ha-cpswms-l1-staging-consolidated-v1', 'consolidated_result')}
AUTHORITY = legacy.AUTHORITY
BASELINE = legacy.BASELINE
CONTROL_IDS = legacy.CONTROL_IDS
CAPS = {'record': 256 * 1024, 'attempt': 16 * 1024, 'conflict': 32 * 1024,
        'job_result': 128 * 1024, 'history': 5 * 1024 * 1024}
ASSESSMENT_BYTES = 17 * 1024 * 1024  # Fixed v1 retained-parent ceiling, not a current renderer default.
key = legacy.key
fail = legacy.fail
FACETS = ('content_integrity', 'provenance', 'replay', 'custody', 'attestation')
AUTHORITY_FLAGS = ('governance_acceptance', 'blocking_authorized', 'official_compliance_result',
                   'production_approval', 'risk_acceptance')


def encoded(value, maximum):
    if maximum <= 256 * 1024:
        return legacy.encoded(value, maximum)
    # A page may contain twenty complete 16+16 projections. Keep a distinct
    # bounded aggregate rather than silently dropping assurance evidence rows.
    remaining, nodes = maximum, 0
    def visit(item, depth=0):
        nonlocal remaining, nodes
        nodes += 1
        if nodes > 200000 or depth > 32: fail('structure_limit', 413)
        if type(item) is dict:
            remaining -= 2 + max(0, len(item)-1)
            for name, child in item.items():
                if type(name) is not str: fail('contract_invalid')
                visit(name, depth+1); remaining -= 1; visit(child, depth+1)
        elif type(item) is list:
            remaining -= 2 + max(0, len(item)-1)
            for child in item: visit(child, depth+1)
        elif type(item) is str: remaining -= len(item.encode('utf-8'))+2
        elif type(item) in (int, float, bool, type(None)): remaining -= len(str(item))
        else: fail('contract_invalid')
        if remaining < 0: fail('byte_limit', 413)
    visit(value)
    raw = canonical_json(value).encode('utf-8')
    if len(raw) > maximum: fail('byte_limit', 413)
    return raw


def identity(repository_id, report_job_id):
    legacy.identity(repository_id, report_job_id)
    return {'processing_key': key([PROFILE, repository_id, report_job_id])}


def _validate(value, definition):
    encoded(value, CAPS[definition])
    try:
        schema = json.loads((ROOT/SCHEMA).read_text())
        Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'],
            '$ref': '#/$defs/'+definition}, format_checker=FormatChecker()).validate(value)
    except (ValidationError, ValueError, OSError, TypeError, RecursionError): fail('contract_invalid')
    return value


def _assessment(value):
    for name in ('technical', 'assurance'):
        if sorted(row['control_id'] for row in value[name]) != list(CONTROL_IDS): fail('control_set_invalid')
    rows = {row['control_id']: row for row in value['technical']}
    if any(row['assessment'] != rows[row['control_id']]['assessment'] for row in value['assurance']): fail('control_rating_mismatch')
    summary = {'technical': {rating: sum(row['assessment'] == rating for row in value['assurance'])
        for rating in ('measured', 'partial', 'findings', 'gap')},
        'coverage': {rating: sum(row['coverage'] == rating for row in value['assurance'])
        for rating in ('complete', 'partial', 'missing')},
        'recorded_effective_levels': {rating: sum(row['recorded_effective_level'] == rating for row in value['assurance'])
        for rating in ('unverified', 'integrity_verified', 'provenance_verified', 'attested')}}
    if value['summary'] != summary: fail('summary_invalid')
    if value['source_profile'] != PARENTS[value['source_kind']][0]: fail('source_profile_invalid')


def validate_record(value):
    _validate(value, 'record'); projection = value['assessment']; source = value['source']
    _assessment(projection)
    if (repository_identity(value['repository'])[0] != value['repository_id']
            or projection['repository'] != value['repository']
            or value['recorded_context'] != projection['recorded_context']): fail('repository_mismatch')
    if identity(value['repository_id'], source['report_job_id'])['processing_key'] != value['processing_key']: fail('processing_key_invalid')
    for name in ('export_id', 'parent_result_digest', 'native_result_digest', 'assessment_content_digest'):
        if source[name] != projection[name]: fail('projection_binding_invalid')
    if source['source_kind'] != projection['source_kind']: fail('projection_binding_invalid')
    if hashlib.sha512((canonical_json(projection)+'\n').encode()).hexdigest() != source['projection_sha512']: fail('projection_binding_invalid')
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
        projection = row['recorded_projection']; _assessment(projection)
        if (row['repository_id'] != value['repository_id']
                or repository_identity(projection['repository'])[0] != row['repository_id']): fail('repository_mismatch')
        for field in ('parent_result_digest', 'native_result_digest', 'assessment_content_digest'):
            if row['commitments'][field] != projection[field]: fail('projection_binding_invalid')
        if row['commitments']['projection_sha512'] != hashlib.sha512((canonical_json(projection)+'\n').encode()).hexdigest():
            fail('projection_binding_invalid')
    return value


def _projection(parent, repository, export_id):
    """Frozen v1 semantic fold; not the mutable native report renderer."""
    profile, name = PARENTS[parent['kind']]; result = parent['result']
    if (set(result) != {'assessment', 'assessment_evidence_id', 'assessment_content_digest', 'derivation_authorized', 'blocking_authorized'}
            or result['derivation_authorized'] is not False or result['blocking_authorized'] is not False
            or set(result['assessment']) != {name, *AUTHORITY_FLAGS}
            or any(result['assessment'][flag] is not False for flag in AUTHORITY_FLAGS)
            or result['assessment_content_digest'] != {'algorithm': 'sha512', 'value': digest(result['assessment'])}): fail('parent_result_invalid')
    inner = result['assessment'][name]
    if (inner['profile'] != profile or inner['enforcement'] != 'report-only'
            or any(inner[flag] is not False for flag in AUTHORITY_FLAGS)
            or inner['result_digest'] != digest({k: v for k, v in inner.items() if k != 'result_digest'})
            or inner['binding'] != parent['payload']['domain_binding']): fail('parent_result_invalid')
    measured = inner if parent['kind'] == 'assess_measured' else inner['measured_result']
    if measured['result_digest'] != digest({k: v for k, v in measured.items() if k != 'result_digest'}): fail('parent_result_invalid')
    technical = inner['measured_assessment'] if parent['kind'] == 'assess_measured' else inner['technical_consolidation']
    _, identity = repository_identity(repository)
    if repository_identity(inner['repository'])[0] != repository_identity(repository)[0] or inner['repository']['path'] != repository['path']:
        fail('repository_mismatch')
    def ratings(row):
        freshness = row['freshness']; f = {'result': freshness['result'], 'recorded_evaluated_at': freshness['evaluated_at']}
        for field in ('produced_at', 'age_seconds', 'maximum_age_seconds'):
            if field in freshness: f['recorded_'+field if field == 'produced_at' else field] = freshness[field]
        return {**{field: row[field] for field in FACETS}, 'recorded_effective_level': row['effective_level'], 'freshness': f}
    rows = [{ 'control_id': row['control_id'], 'assessment': row['assessment'], 'coverage': row['coverage'], **ratings(row),
        'decision_context': row['decision_context'], 'subject_binding': row['subject_binding'], 'missing_scope_count': len(row['missing_scope']),
        'evidence': [{'ordinal': i, 'status': entry['status'], 'required': entry['required'], **ratings(entry)}
            for i, entry in enumerate(row['evidence'], 1)]} for row in sorted(inner['control_assurance']['controls'], key=lambda row: row['control_id'])]
    return {'schema_version': 1, 'record_type': 'axiom-native-assessment-candidate', 'export_profile': EXPORT_PROFILE,
        'export_id': export_id, 'projection': 'redacted_recorded_assessment', 'source_kind': parent['kind'], 'source_profile': profile,
        'source_scope': measured['scope'], 'repository': {**identity, 'path': repository['path']},
        'parent_result_digest': digest(result), 'assessment_content_digest': result['assessment_content_digest'], 'native_result_digest': inner['result_digest'],
        'recorded_assessed_at': inner['verified_at'], 'recorded_context': {k: technical['run'][k] for k in ('id', 'attempt', 'commit', 'branch', 'event')},
        'context_authority': 'recorded_assessment', 'baseline_ref': technical['reference_baseline'],
        'baseline_binding_digest': digest(measured['binding']['released_baseline']),
        'coverage': {'technical_controls': 16, 'assurance_rows': 16, 'measured_original_count': measured['coverage']['original_count'],
            'staging_original_count': 13 if parent['kind'] == 'assess_consolidated' else 0, 'compose_original_count': 1 if parent['kind'] == 'assess_consolidated' else 0},
        'technical': [{'control_id': row['control_id'], 'assessment': row['assessment']} for row in sorted(technical['controls'], key=lambda row: row['control_id'])],
        'assurance': rows, 'summary': {'technical': {v: sum(row['assessment'] == v for row in rows) for v in ('measured', 'partial', 'findings', 'gap')},
            'coverage': {v: sum(row['coverage'] == v for row in rows) for v in ('complete', 'partial', 'missing')},
            'recorded_effective_levels': {v: sum(row['recorded_effective_level'] == v for row in rows) for v in ('unverified', 'integrity_verified', 'provenance_verified', 'attested')}},
        'scope_unknown_count': len(inner['scope_unknowns']), 'enforcement': 'report-only',
        **{flag: False for flag in AUTHORITY_FLAGS}, 'producer_authority': False, 'freshness_renewed': False}


def build_record(*, report, parent, parent_binding, projection, projection_sha512):
    if parent['kind'] not in PARENTS: fail('source_profile_invalid')
    expected = _projection(parent, projection['repository'], report['result']['native_export']['export_id'])
    if (projection != expected or parent_binding['kind'] != parent['kind'] or parent_binding['job_id'] != parent['id']
            or parent_binding['result_digest'] != digest(parent['result'])
            or parent_binding['assessment_content_digest'] != parent['result']['assessment_content_digest']
            or parent_binding['native_result_digest'] != projection['native_result_digest']): fail('projection_binding_invalid')
    inner = parent['result']['assessment'][PARENTS[parent['kind']][1]]
    value = {'schema_version': 1, 'profile': PROFILE, 'classification': 'recorded_manual_result',
        **identity(report['repository_id'], report['id']), 'repository_id': report['repository_id'], 'repository': deepcopy(projection['repository']),
        'source': {'report_job_id': report['id'], 'parent_job_id': parent['id'], 'source_kind': parent['kind'],
            'report_recorded_at': report['updated_at'], 'export_profile': EXPORT_PROFILE, 'export_id': projection['export_id'],
            'report_result_digest': digest(report['result']), 'report_binding_digest': digest(report['payload']['export_binding']),
            'parent_result_digest': parent_binding['result_digest'], 'assessment_content_digest': deepcopy(parent_binding['assessment_content_digest']),
            'native_result_digest': projection['native_result_digest'], 'assessment_binding_digest': digest(inner['binding']),
            'input_binding_digest': digest(parent['payload']['input_binding']), 'model_source_digest': inner['binding']['source_digest'],
            'projection_sha512': projection_sha512, 'baseline': deepcopy(BASELINE)},
        'assessment': deepcopy(projection), 'recorded_context': deepcopy(projection['recorded_context']), 'authority': deepcopy(AUTHORITY)}
    value['source']['semantic_digest'] = digest(value)
    return validate_record(value)


def build_attempt(**kwargs):
    value = deepcopy(legacy.build_attempt(**kwargs)); value['profile'] = PROFILE
    return validate_attempt(value)


def build_conflict(existing, incoming):
    validate_record(existing); validate_record(incoming)
    if existing['processing_key'] != incoming['processing_key'] or existing['repository_id'] != incoming['repository_id']: fail('conflict_identity_invalid')
    return validate_conflict({'schema_version': 1, 'profile': PROFILE, 'classification': 'manual_result_conflict',
        'repository_id': existing['repository_id'], 'processing_key': existing['processing_key'], 'source_report_job_id': incoming['source']['report_job_id'],
        'existing_record_digest': digest(existing), 'incoming_record_digest': digest(incoming),
        'existing_semantic_digest': existing['source']['semantic_digest'], 'incoming_semantic_digest': incoming['source']['semantic_digest'],
        'governance_acceptance': False, 'blocking_authorized': False})


def project_record(record, record_ref, intake_job_id, *, conflict_ref=None):
    validate_record(record)
    return {'entry_kind': 'conflict' if conflict_ref is not None else 'recorded_manual', 'repository_id': record['repository_id'],
        'intake_job_id': intake_job_id, 'record_reference': deepcopy(record_ref), 'conflict_reference': deepcopy(conflict_ref),
        'recorded_report_at': record['source']['report_recorded_at'], 'source_report_job_id': record['source']['report_job_id'],
        'source_parent_job_id': record['source']['parent_job_id'], 'baseline_id': BASELINE['id'],
        'recorded_projection': deepcopy(record['assessment']), 'source_graph_verification': 'recorded_at_intake',
        'commitments': {k: deepcopy(record['source'][k]) for k in ('semantic_digest', 'report_result_digest', 'parent_result_digest',
            'native_result_digest', 'assessment_content_digest', 'projection_sha512', 'input_binding_digest', 'model_source_digest')}}


def project_history(records, *, repository_id, next_cursor=None):
    return validate_history({'schema_version': 1, 'profile': HISTORY_PROFILE, 'repository_id': repository_id,
        'entries': list(records), 'next_cursor': next_cursor, 'scope': 'retained_manual_candidates',
        'history_completeness': 'not_established', 'official_latest': False, 'governance_acceptance': False,
        'blocking_authorized': False, 'freshness_renewed': False})
