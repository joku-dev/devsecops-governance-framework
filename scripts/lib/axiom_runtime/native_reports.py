"""Deterministic recorded native reports and an explicit public projection.

Derived output is not an original, producer attestation, current freshness check
or acceptance. Public bytes are built from a new allowlisted value, never from
private report text. This fixed profile does not feed the portable status index.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError, SchemaError

from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
PROFILE = 'ha-cpswms-l1-native-report-v1'
DOMAIN_PROFILE = 'governance-domain-native-report-v1'
JOINED_PROFILE = 'axiom-native-joined-assurance-report-v1'
REPORT_PROFILES = (PROFILE, DOMAIN_PROFILE, JOINED_PROFILE)
SCHEMA = 'schemas/axiom-native-report-projection.schema.json'
PARENT_PROFILES = {'assess_measured': ('ha-cpswms-l1-measured-v2', 'measured_result',
    'schemas/axiom-measured-l1-assurance.schema.json'),
    'assess_consolidated': ('ha-cpswms-l1-staging-consolidated-v1', 'consolidated_result',
    'schemas/axiom-consolidated-l1-assurance.schema.json')}
AUTHORITY_FLAGS = ('governance_acceptance', 'blocking_authorized', 'official_compliance_result',
                   'production_approval', 'risk_acceptance')
CONTROL_IDS = tuple('DSCB-L1-REQ-' + str(index).zfill(3) for index in range(1, 17))
PUBLIC_TOTAL_BYTES = 128 * 1024
PUBLIC_FILE_BYTES = 128 * 1024
PRIVATE_JSON_BYTES = 17 * 1024 * 1024
PRIVATE_TEXT_BYTES = 32 * 1024 * 1024
ARTIFACT_NAMES = ('assessment.json', 'report.md')
DESCRIPTION = 'Recorded native L1 assessment candidate; redacted report-only projection. No acceptance or authority promotion.'
EXTRA_CODE_FILES = ('scripts/lib/axiom_runtime/native_reports.py',
    'scripts/lib/axiom_runtime/native_report_jobs.py', 'scripts/lib/axiom_runtime/original_custody.py')
FACETS = ('content_integrity', 'provenance', 'replay', 'custody', 'attestation')


def fail(code, status=409):
    raise RuntimeFault('native_report_' + code, status)


def checkpoint(check=None):
    if check is not None and check():
        raise JobCancelled(cleanup_confirmed=True)


def _read(name):
    try:
        path = ROOT / name
        if (path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve())
                or any((ROOT / Path(*Path(name).parts[:index])).is_symlink()
                       for index in range(1, len(Path(name).parts)))
                or not path.is_file() or path.stat().st_size > PRIVATE_JSON_BYTES):
            fail('source_invalid', 503)
        return path.read_bytes()
    except OSError:
        fail('source_unavailable', 503)


GENERAL_CODE_FILES = ('scripts/lib/axiom_runtime/domain_reports.py',
    'scripts/lib/axiom_runtime/domain_report_parents.py', 'scripts/lib/axiom_runtime/assessments.py',
    'scripts/lib/axiom_runtime/evidence_context.py', 'scripts/lib/axiom_runtime/evidence_assurance_jobs.py',
    'scripts/lib/axiom_runtime/source_lineage.py', 'scripts/lib/requirement_owner.py',
    'scripts/lib/requirement_derivation.py', 'scripts/lib/requirement_artifacts.py',
    'scripts/lib/requirement_lifecycle.py', 'scripts/control_evaluation.py', 'scripts/generate_architecture_governance_report.py')
_LOADED_CODE = {name: hashlib.sha256(_read(name)).hexdigest() for name in (*EXTRA_CODE_FILES, *GENERAL_CODE_FILES)}


def source_binding(check=None, *, profile=PROFILE):
    """Current exporter/loader semantics, distinct from historical parent binding."""
    if profile == JOINED_PROFILE:
        from .native_joined_reports import source_binding as joined_binding
        return joined_binding(check)
    from . import consolidated_assurance
    from .evidence_assurance import _loaded_matches_source
    parent = consolidated_assurance._source_binding(lambda: (checkpoint(check), False)[1])
    files = dict(parent['source_files'])
    extra = ()
    if profile == DOMAIN_PROFILE:
        from . import domain_reports
        extra = (*GENERAL_CODE_FILES, domain_reports.SCHEMA, *domain_reports.source_files())
    elif profile != PROFILE:
        fail('profile_unsupported', 400)
    for name in (*EXTRA_CODE_FILES, SCHEMA, *extra):
        checkpoint(check)
        raw = _read(name); files[name] = hashlib.sha256(raw).hexdigest()
        if name in _LOADED_CODE:
            module = importlib.import_module(name.removeprefix('scripts/').removesuffix('.py').replace('/', '.'))
            if files[name] != _LOADED_CODE[name] or not _loaded_matches_source(module, raw):
                fail('helper_reload_required', 503)
    return {'source_files': files, 'source_digest': digest(files),
            'loaded_helper_digest': digest({**{name: _LOADED_CODE[name] for name in EXTRA_CODE_FILES + (GENERAL_CODE_FILES if profile == DOMAIN_PROFILE else ())}, 'parent': parent['loaded_helper_digest']})}


def _schema(name):
    value = json.loads(_read(name)); pending = [value]
    while pending:
        row = pending.pop()
        if type(row) is dict:
            if '$ref' in row and (type(row['$ref']) is not str or not row['$ref'].startswith('#/')):
                fail('schema_invalid', 503)
            pending.extend(row.values())
        elif type(row) is list: pending.extend(row)
    try: Draft202012Validator.check_schema(value)
    except SchemaError: fail('schema_invalid', 503)
    return value


def validate(value):
    try:
        Draft202012Validator(_schema(SCHEMA), format_checker=FormatChecker()).validate(value)
    except ValidationError: fail('projection_invalid')
    for key in ('technical', 'assurance'):
        if sorted(row['control_id'] for row in value[key]) != list(CONTROL_IDS):
            fail('control_set_invalid')
    if any(left['assessment'] != right['assessment'] for left, right in
           zip(sorted(value['technical'], key=lambda row: row['control_id']),
               sorted(value['assurance'], key=lambda row: row['control_id']))):
        fail('control_rating_mismatch')


def native(parent_result, kind, repository):
    """Admit actual native result shape, not an arbitrary result with similar rows."""
    try:
        profile, key, schema = PARENT_PROFILES[kind]
        if (type(parent_result) is not dict or set(parent_result) != {'assessment', 'assessment_evidence_id',
                'assessment_content_digest', 'derivation_authorized', 'blocking_authorized'}
                or parent_result['derivation_authorized'] is not False or parent_result['blocking_authorized'] is not False
                or not re.fullmatch('[a-f0-9]{32}', parent_result['assessment_evidence_id'])):
            fail('parent_result_invalid')
        wrapper = parent_result['assessment']
        if (set(wrapper) != {key, *AUTHORITY_FLAGS}
                or any(wrapper[flag] is not False for flag in AUTHORITY_FLAGS)
                or parent_result['assessment_content_digest'] != {'algorithm': 'sha512', 'value': digest(wrapper)}):
            fail('parent_result_invalid')
        result = wrapper[key]
        Draft202012Validator(_schema(schema), format_checker=FormatChecker()).validate(result)
        if (result['profile'] != profile or repository_identity(result['repository'])[0] != repository_identity(repository)[0]
                or result['repository']['path'] != repository['path']
                or result['result_digest'] != digest({name: value for name, value in result.items() if name != 'result_digest'})
                or any(result[flag] is not False for flag in AUTHORITY_FLAGS) or result['enforcement'] != 'report-only'):
            fail('parent_result_invalid')
        measured = result if kind == 'assess_measured' else result['measured_result']
        if measured['result_digest'] != digest({name: value for name, value in measured.items() if name != 'result_digest'}):
            fail('parent_result_invalid')
        technical = result['measured_assessment'] if kind == 'assess_measured' else result['technical_consolidation']
        assurance = result['control_assurance']
        for rows in (technical['controls'], assurance['controls']):
            if sorted(row['control_id'] for row in rows) != list(CONTROL_IDS): fail('control_set_invalid')
        if any(row['assessment'] != next(item['assessment'] for item in technical['controls']
                    if item['control_id'] == row['control_id']) for row in assurance['controls']): fail('control_rating_mismatch')
        return result, measured, technical, assurance
    except (ValidationError, KeyError, TypeError, ValueError, AttributeError) as error:
        if isinstance(error, RuntimeFault): raise
        fail('parent_result_invalid')


def parent_commitments(parent):
    kind = parent['kind']; key = PARENT_PROFILES[kind][1]; value = parent['result']
    return {'job_id': parent['id'], 'kind': kind, 'result_digest': digest(value),
        'assessment_content_digest': deepcopy(value['assessment_content_digest']),
        'native_result_digest': value['assessment'][key]['result_digest']}


def _freshness(value):
    result = {'result': value['result'], 'recorded_evaluated_at': value['evaluated_at']}
    for key in ('produced_at', 'age_seconds', 'maximum_age_seconds'):
        if key in value: result['recorded_' + key if key == 'produced_at' else key] = value[key]
    return result


def _ratings(row):
    return {**{key: row[key] for key in FACETS}, 'recorded_effective_level': row['effective_level'],
            'freshness': _freshness(row['freshness'])}


def viewmodel(parent_result, kind, repository, export_id):
    result, measured, technical, assurance = native(parent_result, kind, repository)
    _, identity = repository_identity(repository)
    run = technical['run']
    rows = []
    for item in sorted(assurance['controls'], key=lambda row: row['control_id']):
        evidence = [{'ordinal': index, 'status': entry['status'], 'required': entry['required'], **_ratings(entry)}
                    for index, entry in enumerate(item['evidence'], 1)]
        rows.append({'control_id': item['control_id'], 'assessment': item['assessment'], 'coverage': item['coverage'],
            **_ratings(item), 'decision_context': item['decision_context'], 'subject_binding': item['subject_binding'],
            'missing_scope_count': len(item['missing_scope']), 'evidence': evidence})
    value = {'schema_version': 1, 'record_type': 'axiom-native-assessment-candidate', 'export_profile': PROFILE,
        'export_id': export_id, 'projection': 'redacted_recorded_assessment',
        'source_kind': kind, 'source_profile': result['profile'], 'source_scope': measured['scope'],
        'repository': {**identity, 'path': repository['path']},
        'parent_result_digest': digest(parent_result), 'assessment_content_digest': parent_result['assessment_content_digest'],
        'native_result_digest': result['result_digest'], 'recorded_assessed_at': result['verified_at'],
        'recorded_context': {key: run[key] for key in ('id', 'attempt', 'commit', 'branch', 'event')},
        'context_authority': 'recorded_assessment', 'baseline_ref': technical['reference_baseline'],
        'baseline_binding_digest': digest(measured['binding']['released_baseline']),
        'coverage': {'technical_controls': 16, 'assurance_rows': 16, 'measured_original_count': measured['coverage']['original_count'],
            'staging_original_count': 13 if kind == 'assess_consolidated' else 0,
            'compose_original_count': 1 if kind == 'assess_consolidated' else 0},
        'technical': [{'control_id': item['control_id'], 'assessment': item['assessment']}
                      for item in sorted(technical['controls'], key=lambda row: row['control_id'])],
        'assurance': rows, 'summary': {
            'technical': {rating: sum(row['assessment'] == rating for row in rows) for rating in ('measured', 'partial', 'findings', 'gap')},
            'coverage': {rating: sum(row['coverage'] == rating for row in rows) for rating in ('complete', 'partial', 'missing')},
            'recorded_effective_levels': {rating: sum(row['recorded_effective_level'] == rating for row in rows)
                                         for rating in ('unverified', 'integrity_verified', 'provenance_verified', 'attested')}},
        'scope_unknown_count': len(result['scope_unknowns']), 'enforcement': 'report-only',
        **{key: False for key in AUTHORITY_FLAGS}, 'producer_authority': False, 'freshness_renewed': False}
    validate(value)
    return value


def bytes_facts(raw):
    return {'size_bytes': len(raw), 'content_digest': {'algorithm': 'sha512', 'value': hashlib.sha512(raw).hexdigest()},
            'sha256': hashlib.sha256(raw).hexdigest()}


def _inert_json(value):
    # All user strings are inert within an indented text block. Escape HTML and
    # all non-ASCII/control characters even if a future client previews Markdown.
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
    raw = raw.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return ('\n'.join('    ' + line for line in raw.splitlines()) + '\n').encode('ascii')


def _overview(value):
    lines = ['## Recorded technical controls', '', '| Control | Assessment |', '| --- | --- |']
    lines.extend('| ' + row['control_id'] + ' | ' + row['assessment'] + ' |' for row in value['technical'])
    lines.extend(['', '## Recorded assurance', '',
        '| Control | Coverage | Level | Integrity | Provenance | Freshness | Replay | Custody | Attestation |',
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- |'])
    for row in value['assurance']:
        fields = [row['control_id'], row['coverage'], row['recorded_effective_level'], row['content_integrity'],
            row['provenance'], row['freshness']['result'], row['replay'], row['custody'], row['attestation']]
        lines.append('| ' + ' | '.join(fields) + ' |')
    lines.extend(['', 'Scope unknowns: ' + str(value['scope_unknown_count']) + '.',
        'Ratings and times are recorded values; this export does not renew freshness or authority.', ''])
    return ('\n'.join(lines) + '\n').encode('ascii')


def render(parent_result, kind, repository, export_id, *, check=None):
    checkpoint(check)
    public = viewmodel(parent_result, kind, repository, export_id)
    full_json = canonical_json(parent_result).encode('utf-8')
    private_text = (b'# Private recorded native assessment\n\n'
        b'Server-generated derived report. No original, producer, current-freshness or acceptance authority.\n\n'
        + _overview(public) + b'## Complete recorded statements and details (inert text)\n\n' + _inert_json(parent_result))
    public_text = (b'# Recorded native L1 candidate\n\n'
        b'Redacted historical assessment, report-only. No authority or acceptance promotion.\n\n'
        + _overview(public) + b'## Full redacted facets (inert text)\n\n' + _inert_json(public))
    public_json = (canonical_json(public) + '\n').encode('utf-8')
    if len(full_json) > PRIVATE_JSON_BYTES or len(private_text) > PRIVATE_TEXT_BYTES: fail('private_byte_limit', 413)
    if (max(len(public_json), len(public_text)) > PUBLIC_FILE_BYTES
            or len(public_json) + len(public_text) > PUBLIC_TOTAL_BYTES): fail('public_byte_limit', 413)
    checkpoint(check)
    return {'private': {'assessment.json': full_json, 'report.md': private_text},
            'public': {'assessment.json': public_json, 'report.md': public_text}}
