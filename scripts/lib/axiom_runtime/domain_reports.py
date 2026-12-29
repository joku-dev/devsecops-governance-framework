"""General DevSecOps/architecture recorded-report profile, not new assessment.

Only fresh fixed allowlist data becomes public. All original decision prose is
retained privately as inert text; exporting never renews authority/freshness.
"""
from copy import deepcopy
import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from . import native_reports as common
from .contracts import RuntimeFault, canonical_json, digest, repository_identity

PROFILE = 'governance-domain-native-report-v1'
SCHEMA = 'schemas/axiom-domain-report-projection.schema.json'
DESCRIPTION = 'Recorded general governance assessment candidate; redacted report-only projection. No acceptance or authority promotion.'
STATUSES = ('pass', 'fail', 'not_tested', 'not_applicable')
GATE_IDS = ('architecture_readiness', 'integration_readiness', 'operation_readiness', 'release_readiness')
ADVICE = {'threat_model': 'security_evidence', 'interface_contract': 'release_compatibility_declaration',
          'deployment_manifest': 'deployment_evidence', 'model_based_architecture': 'solution_baseline'}
EXTRA_CODE_FILES = ('scripts/lib/axiom_runtime/domain_reports.py',
    'scripts/lib/axiom_runtime/domain_report_parents.py', 'scripts/lib/axiom_runtime/assessments.py',
    'scripts/lib/axiom_runtime/evidence_context.py', 'scripts/lib/axiom_runtime/evidence_assurance_jobs.py',
    'scripts/lib/axiom_runtime/source_lineage.py', 'scripts/lib/requirement_owner.py',
    'scripts/lib/requirement_derivation.py', 'scripts/lib/requirement_artifacts.py',
    'scripts/lib/requirement_lifecycle.py', 'scripts/control_evaluation.py', 'scripts/generate_architecture_governance_report.py')



def source_files():
    """All actual current identity catalogs/render vocabularies, not OPA reruns."""
    from .assessments import RELEASES, HELPERS
    files = set(HELPERS)
    for domain in ('devsecops', 'architecture'):
        for profile in ('released-l1', 'repository-model'):
            prefix = Path(RELEASES[domain][0]) / 'source' if profile == 'released-l1' else Path('.')
            directory = prefix / ('model/controls' if domain == 'devsecops' else 'architecture')
            pattern = 'dscb-*.yaml' if domain == 'devsecops' else 'arch-l*.yaml'
            files.update(str(path.relative_to(common.ROOT)) for path in (common.ROOT / directory).glob(pattern))
            if domain == 'architecture':
                files.add(str(prefix / 'architecture/remediation-actions.yaml'))
    return tuple(sorted(files))


def _catalog(domain, profile):
    from control_evaluation import REPOSITORY_CONTROL_COUNT
    from .assessments import RELEASES
    prefix = Path(RELEASES[domain][0]) / 'source' if profile == 'released-l1' else Path('.')
    directory = prefix / ('model/controls' if domain == 'devsecops' else 'architecture')
    pattern = 'dscb-*.yaml' if domain == 'devsecops' else 'arch-l*.yaml'
    rows = []
    for path in sorted((common.ROOT / directory).glob(pattern)):
        value = yaml.safe_load(common._read(str(path.relative_to(common.ROOT))))
        rows.extend(item['id'] for item in value['requirements'])
    if len(rows) != len(set(rows)) or not rows: common.fail('domain_catalog_invalid', 503)
    expected = (16 if profile == 'released-l1' else REPOSITORY_CONTROL_COUNT) if domain == 'devsecops' else (4 if profile == 'released-l1' else 11)
    if len(rows) != expected: common.fail('domain_scope_unsupported')
    return sorted(rows)


def native(parent_result, kind, repository):
    """Strict complete parent decision shape; never infer producer authority."""
    try:
        from .domain_report_parents import RESULT_FIELDS, validate_binding
        if (kind != 'assess_evidence' or type(parent_result) is not dict or set(parent_result) != RESULT_FIELDS
                or parent_result['provenance'] != 'declared_input' or parent_result['evidence_trust'] != 'unverified'
                or parent_result['blocking_authorized'] is not False or parent_result['governance_acceptance'] is not False):
            common.fail('domain_parent_invalid')
        value = parent_result['evaluation']; binding = value['binding']; domain, profile = value['domain'], value['profile']
        if (domain not in ('devsecops', 'architecture') or profile not in ('released-l1', 'repository-model')
                or binding['domain'] != domain or binding['profile'] != profile
                or binding['repository_id'] != repository_identity(repository)[0]
                or type(value['schema_version']) is not int or value['schema_version'] != 1 or value['execution'] != 'complete'
                or value['requested_enforcement'] != 'report-only' or value['opa'] != binding['opa']
                or value['full_baseline_assessment'] is not False or value['governance_acceptance'] is not False
                or value['decision'] != ('findings' if value['findings'] else 'no_findings_in_declared_input')):
            common.fail('domain_parent_invalid')
        validate_binding(binding)
        ids = _catalog(domain, profile)
        if binding['selected_item_count'] != len(ids): common.fail('domain_scope_invalid')
        if domain == 'devsecops':
            rows = value['controls']
            if sorted(row['control_id'] for row in rows) != ids or any(row['status'] not in STATUSES for row in rows):
                common.fail('domain_control_set_invalid')
            summary = {'total_controls': len(rows), **{status: sum(row['status'] == status for row in rows) for status in STATUSES}}
            summary.update(applicable_controls=len(rows) - summary['not_applicable'], tested_controls=summary['pass'] + summary['fail'])
            if any(type(number) is not int for number in value['summary'].values()) or value['summary'] != summary: common.fail('domain_summary_invalid')
            scope = value['scope_coverage']
            if (scope['selected_controls'] != len(ids) or scope['processed_controls'] != len(ids)
                    or scope['machine_tested_controls'] != summary['tested_controls']
                    or scope['not_tested_controls'] != summary['not_tested']
                    or scope['not_applicable_controls'] != summary['not_applicable']
                    or scope['all_selected_items_processed'] is not True or scope['full_baseline_assessment'] is not False):
                common.fail('domain_scope_invalid')
        else:
            rows = value['gates']
            if sorted(row['id'] for row in rows) != sorted(GATE_IDS): common.fail('domain_gate_set_invalid')
            for row in rows:
                if (type(row['findings']) is not list or row['status'] != ('findings' if row['findings'] else 'pass')
                        or any(type(message) is not str for message in row['findings'])):
                    common.fail('domain_gate_invalid')
            expected = {'gate_count': 4, 'passed': sum(not row['findings'] for row in rows),
                'with_findings': sum(bool(row['findings']) for row in rows),
                'finding_count': sum(len(row['findings']) for row in rows)}
            if any(type(number) is not int for number in value['summary'].values()) or value['summary'] != expected: common.fail('domain_summary_invalid')
            if (sorted(row['requirement_id'] for row in value['requirements']) != ids
                    or any(row['status'] != 'not_individually_assessed' for row in value['requirements'])):
                common.fail('domain_requirement_set_invalid')
            scope = value['scope_coverage']
            if (scope['selected_requirements'] != len(ids) or scope['executed_gates'] != 4
                    or scope['all_v1_gates_executed'] is not True or scope['individually_assessed_requirements'] != 0
                    or scope['full_baseline_assessment'] is not False): common.fail('domain_scope_invalid')
        return value
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        if isinstance(error, RuntimeFault): raise
        common.fail('domain_parent_invalid')


def _remediation_ids(value):
    from .assessments import RELEASES
    prefix = Path(RELEASES['architecture'][0]) / 'source' if value['profile'] == 'released-l1' else Path('.')
    source = yaml.safe_load(common._read(str(prefix / 'architecture/remediation-actions.yaml')))
    known = {row['id']: row for row in source['remediations']}
    result = {}
    for gate in value['gates']:
        ids = []
        for row in gate['remediations']:
            if row['id'] not in known or row != known[row['id']]: common.fail('domain_remediation_invalid')
            ids.append(row['id'])
        if len(set(ids)) != len(ids): common.fail('domain_remediation_invalid')
        result[gate['id']] = sorted(ids)
    return result


def viewmodel(parent_result, kind, repository, export_id):
    value = native(parent_result, kind, repository); binding = value['binding']
    _, identity = repository_identity(repository)
    public = {'schema_version': 1, 'record_type': 'axiom-domain-assessment-candidate', 'export_profile': PROFILE,
        'export_id': export_id, 'source_kind': kind, 'domain': value['domain'], 'source_profile': value['profile'],
        'repository': {**identity, 'path': repository['path']}, 'revision': binding['revision'],
        'context_authority': 'declared_input', 'source_evidence_trust': 'unverified',
        'parent_result_digest': digest(parent_result),
        'result_content_digest': {'algorithm': 'sha512', 'value': digest(parent_result)},
        'evaluation_digest': digest(value), 'input_binding_digest': binding['input_digest'],
        'baseline': {'id': binding['baseline']['id'] if binding['baseline'] else None,
                     'authority': binding['authority'], 'source_digest': binding['source_digest']},
        'controls': [], 'policies': [], 'release_gate': None, 'gates': [], 'advice': [], 'requirements': [],
        'summary': deepcopy(value['summary']), 'enforcement': 'report-only',
        **{key: False for key in common.AUTHORITY_FLAGS}, 'producer_authority': False, 'freshness_renewed': False}
    if value['domain'] == 'devsecops':
        public['controls'] = [{'control_id': row['control_id'], 'status': row['status']}
                              for row in sorted(value['controls'], key=lambda row: row['control_id'])]
        # Policy IDs come from the trusted evaluator registry, never raw messages.
        from control_evaluation import POLICY_QUERIES
        known = set(POLICY_QUERIES) | {'devsecops_release_readiness'}
        for identifier, row in sorted(value['policy_results'].items()):
            if (identifier not in known or type(row['deny_count']) is not int
                    or type(row['deny_messages']) is not list or any(type(message) is not str for message in row['deny_messages'])
                    or row['deny_count'] != len(row['deny_messages'])
                    or row['status'] != ('fail' if row['deny_messages'] else 'pass')):
                common.fail('domain_policy_invalid')
            public['policies'].append({'id': identifier, 'status': row['status'], 'deny_count': row['deny_count']})
        gate = value['release_gate']
        if gate is not None:
            if gate['id'] != 'devsecops_release_readiness' or gate['status'] != ('findings' if gate['findings'] else 'pass'):
                common.fail('domain_gate_invalid')
            public['release_gate'] = {'id': gate['id'], 'status': gate['status'], 'finding_count': len(gate['findings'])}
    else:
        remediations = _remediation_ids(value)
        public['gates'] = [{'id': row['id'], 'status': row['status'], 'finding_count': len(row['findings']),
            'remediation_ids': remediations[row['id']]} for row in value['gates']]
        for row in value['advisories']:
            if (row['severity'] != 'info' or row['mode'] != 'report_only' or row['evidence_type'] not in ADVICE
                    or row['coarse_type'] != ADVICE[row['evidence_type']]): common.fail('domain_advice_invalid')
            public['advice'].append({'severity': 'info', 'evidence_type': row['evidence_type'], 'coarse_type': row['coarse_type']})
        public['requirements'] = [{'requirement_id': row['requirement_id'], 'status': 'not_individually_assessed'}
                                  for row in value['requirements']]
    validate(public)
    return public


def validate(value):
    try:
        Draft202012Validator(common._schema(SCHEMA), format_checker=FormatChecker()).validate(value)
    except ValidationError: common.fail('domain_projection_invalid')
    key, identifier = ('controls', 'control_id') if value['domain'] == 'devsecops' else ('requirements', 'requirement_id')
    if sorted(row[identifier] for row in value[key]) != _catalog(value['domain'], value['source_profile']):
        common.fail('domain_projection_scope_invalid')
    if value['domain'] == 'architecture' and sorted(row['id'] for row in value['gates']) != sorted(GATE_IDS):
        common.fail('domain_projection_scope_invalid')


def descriptor(export_id, binding, public):
    parent = binding['parent']
    return {'schema_version': 1, 'kind': 'axiom-domain-report-candidate-descriptor', 'profile': PROFILE,
        'export_id': export_id, 'parent_result_digest': parent['result_digest'],
        'result_content_digest': deepcopy(parent['result_content_digest']), 'evaluation_digest': parent['evaluation_digest'],
        'input_content_digest': deepcopy(parent['input']['content_digest']), 'public_manifest_digest': digest(public),
        'official_acceptance': False, 'blocking_authorized': False, 'producer_authority': False}


def _overview(value):
    if value['domain'] == 'devsecops':
        lines = ['## Recorded control decisions', '', '| Control | Status |', '| --- | --- |']
        lines.extend('| ' + row['control_id'] + ' | ' + row['status'] + ' |' for row in value['controls'])
    else:
        lines = ['## Recorded architecture gates', '', '| Gate | Status | Findings | Remediations |', '| --- | --- | --- | --- |']
        lines.extend('| ' + row['id'] + ' | ' + row['status'] + ' | ' + str(row['finding_count']) + ' | '
                     + ', '.join(row['remediation_ids']) + ' |' for row in value['gates'])
        lines.extend(['', 'Individual requirements remain not_individually_assessed; gate coverage is not full compliance.', '',
                      '## Recorded report-only advice', ''])
        lines.extend('- ' + row['evidence_type'] + ' (' + row['coarse_type'] + ')' for row in value['advice'])
    lines.extend(['', 'Declared input, unverified producer authority. No freshness or acceptance renewal.', ''])
    return ('\n'.join(lines) + '\n').encode('ascii')


def render(parent_result, kind, repository, export_id, *, check=None):
    common.checkpoint(check); public = viewmodel(parent_result, kind, repository, export_id)
    full_json = canonical_json(parent_result).encode('utf-8'); value = parent_result['evaluation']
    if len(full_json) > common.PRIVATE_JSON_BYTES: common.fail('private_byte_limit', 413)
    detail = b''
    if value['domain'] == 'devsecops':
        for row in value['controls']:
            detail += ('### ' + row['control_id'] + '\n\n').encode('ascii') + common._inert_json({'status': row['status'], 'message': row['message'], 'decision_basis': row['decision_basis']}) + b'\n'
    else:
        for row in value['gates']:
            detail += ('### ' + row['id'] + '\n\n').encode('ascii') + common._inert_json({'findings': row['findings'], 'remediations': row['remediations']}) + b'\n'
        detail += b'## Complete recorded advice\n\n' + common._inert_json(value['advisories'])
    private_text = (b'# Private recorded governance assessment\n\nServer-generated derived report; no producer or acceptance authority.\n\n'
        + _overview(public) + b'## Recorded decisions and explanations\n\n' + detail
        + b'## Complete recorded statements and details (inert text)\n\n' + common._inert_json(parent_result))
    public_text = (b'# Recorded governance candidate\n\nRedacted report-only projection; no authority promotion.\n\n'
        + _overview(public) + b'## Full redacted view (inert text)\n\n' + common._inert_json(public))
    public_json = (canonical_json(public) + '\n').encode('utf-8')
    if len(full_json) > common.PRIVATE_JSON_BYTES or len(private_text) > common.PRIVATE_TEXT_BYTES:
        common.fail('private_byte_limit', 413)
    if max(len(public_json), len(public_text)) > common.PUBLIC_FILE_BYTES or len(public_json) + len(public_text) > common.PUBLIC_TOTAL_BYTES:
        common.fail('public_byte_limit', 413)
    common.checkpoint(check)
    return {'private': {'assessment.json': full_json, 'report.md': private_text},
            'public': {'assessment.json': public_json, 'report.md': public_text}}
