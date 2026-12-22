"""Pure retained joined candidates. Typed inputs are not authentication capabilities.

The receiving adapter owns SQL/receipt/original/actor/source closure. This fixed
protocol preserves recorded values and never reevaluates roots, models or time.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from lib import native_manual_result as legacy
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'native-manual-joined-assurance-intake-v1'
HISTORY_PROFILE = 'axiom-native-manual-joined-assurance-history-v1'
EXPORT_PROFILE = 'axiom-native-joined-assurance-report-v1'
PROJECTION_PROFILE = 'axiom-native-joined-assurance-projection-v1'
SCHEMA = 'schemas/axiom-native-manual-joined-result.schema.json'
PARENTS = {'verify_evidence': ('native-typed-assurance-joined-v2', 'typed_result'),
           'assess_measured': ('ha-cpswms-l1-measured-joined-v3', 'measured_result'),
           'assess_consolidated': ('ha-cpswms-l1-staging-consolidated-joined-v2', 'consolidated_result')}
AUTHORITY = deepcopy(legacy.AUTHORITY)
PUBLIC_AUTHORITY = {name: False for name in ('official_latest', 'official_acceptance',
    'governance_acceptance', 'blocking_authorized', 'producer_authority', 'freshness_renewed')}
CAPS = {'record': 524288, 'attempt': 16384, 'conflict': 32768, 'job_result': 131072,
        'history': 5242880, 'history_row': 524288, 'projection': 524288,
        'assessment': 524288, 'linked': 524288, 'internal_row': 524288, 'parent_binding': 16384}
ASSESSMENT_BYTES = 25165824
key = legacy.key


def fail(code, status=409):
    raise RuntimeFault('native_manual_joined_' + code, status)


def encoded(value, maximum):
    """Exact bounded canonical preflight before allocating a serialized body."""
    if type(maximum) is not int or maximum < 0 or maximum > ASSESSMENT_BYTES:
        fail('byte_limit', 413)
    remaining, nodes, active = maximum, 0, set()
    node_limit = 200000 if maximum <= 524288 else 2000000
    def visit(item, depth=0):
        nonlocal remaining, nodes
        nodes += 1
        if nodes > node_limit or depth > 32: fail('structure_limit', 413)
        if type(item) in (dict, list):
            if id(item) in active: fail('structure_limit', 413)
            active.add(id(item)); remaining -= 2 + max(0, len(item)-1)
            if type(item) is dict:
                for name, child in item.items():
                    if type(name) is not str: fail('contract_invalid')
                    visit(name, depth+1); remaining -= 1; visit(child, depth+1)
            else:
                for child in item: visit(child, depth+1)
            active.remove(id(item))
        elif type(item) is str:
            if len(item) > remaining: fail('byte_limit', 413)
            remaining -= 2
            for char in item:
                try: size = 2 if char in '\"\\\b\f\n\r\t' else 6 if ord(char) < 32 else len(char.encode('utf-8'))
                except UnicodeError: fail('contract_invalid')
                remaining -= size
                if remaining < 0: fail('byte_limit', 413)
        elif type(item) in (int, float, bool, type(None)):
            if type(item) is float and not math.isfinite(item): fail('contract_invalid')
            if type(item) is int and item.bit_length() > maximum*4: fail('byte_limit', 413)
            try: remaining -= len(json.dumps(item, allow_nan=False))
            except (ValueError, OverflowError): fail('contract_invalid')
        else: fail('contract_invalid')
        if remaining < 0: fail('byte_limit', 413)
    visit(value)
    try: raw = canonical_json(value).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError): fail('contract_invalid')
    if len(raw) > maximum: fail('byte_limit', 413)
    return raw


def identity(repository_id, report_job_id):
    legacy.identity(repository_id, report_job_id)
    return {'processing_key': key([PROFILE, repository_id, report_job_id])}


def _validate(value, definition, maximum=None):
    encoded(value, CAPS[definition] if maximum is None else maximum)
    try:
        schema = json.loads((ROOT/SCHEMA).read_text())
        Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'],
            '$ref': '#/$defs/'+definition}, format_checker=FormatChecker()).validate(value)
    except (ValidationError, ValueError, TypeError, OSError, RecursionError): fail('contract_invalid')
    return value


def _shape(value, fields):
    if type(value) is not dict or set(value) != set(fields): fail('contract_invalid')


def _hash(value, length=128):
    if type(value) is not str or re.fullmatch('[a-f0-9]{'+str(length)+'}', value) is None:
        fail('digest_invalid')


def _path(value, *, prefix=False):
    if type(value) is not str or not value or len(value) > 1024: fail('path_invalid')
    path = value[:-1] if prefix and value.endswith('/') else value
    if prefix and not value.endswith('/'): fail('path_invalid')
    parts = PurePosixPath(path)
    if (parts.is_absolute() or '\\' in path or ':' in path or '%' in path or '?' in path or '#' in path
            or any(c.isspace() or ord(c) < 32 for c in path)
            or any(p in ('', '.', '..', '.git') for p in path.split('/'))): fail('path_invalid')


def _roles(profile):
    # The role catalogue is fixed in this own schema, not loaded from a current
    # model/provider. No caller may enlarge it via counts or authority flags.
    schema = json.loads((ROOT/SCHEMA).read_text())
    all_roles = set(schema['$defs']['role']['properties']['role']['enum'])
    measured = {r for r in all_roles if r.startswith('measured:')}
    full = {r[len('measured:'):] for r in measured}
    # The explicit selected set is recorded separately in this versioned schema.
    selected = set(schema['$defs']['selected_roles']['enum'])
    own = set(schema['$defs']['consolidated_roles']['enum'])
    if profile == PARENTS['verify_evidence'][0]: return ({'scan', 'subject'},)
    if profile == PARENTS['assess_measured'][0]: return (selected, full)
    if profile == PARENTS['assess_consolidated'][0]:
        return ({'measured:'+r for r in selected}|own, measured|own)
    fail('source_profile_invalid')


def _linked1_semantics(value, source_profile):
    if len({r['role'] for r in value['roles']}) != len(value['roles']): fail('role_set_invalid')
    if set(r['role'] for r in value['roles']) not in _roles(source_profile): fail('role_set_invalid')
    if len({r['id'] for r in value['technical_summary']}) != len(value['technical_summary']): fail('summary_invalid')
    for role in value['roles']:
        recorded = role['recorded_checks']; current = role['current_policy_checks']
        ids = [r['id'] for r in recorded]; current_ids = [r['id'] for r in current]
        if len(set(ids)) != len(ids) or len(set(current_ids)) != len(current_ids): fail('check_set_invalid')
        legacy_ids = {n for n in ids if n.startswith('legacy.')}
        producer_ids = {n for n in ids if n.startswith('producer.')}
        if len(legacy_ids) not in (0,6) or len(producer_ids) not in (0,10): fail('check_set_invalid')
        if len(current_ids) != (6 if producer_ids else 0): fail('check_set_invalid')
        count = bool(legacy_ids)+bool(producer_ids)
        if len(role['proof_job_ids']) != count or len(role['proof_ids']) != count: fail('check_set_invalid')
        replay = role['replay']; statuses = []
        for name in ('raw_v1_check', 'logical_execution_check'):
            check = replay[name]
            reasons = ('Replay identity is incomplete and cannot be evaluated.',
                'The same run context was previously recorded with different subject digests.',
                'A subject digest was reused across an incompatible repository, commit, or artifact context.',
                'An identical replay key already exists; intake is idempotent.',
                'Digest reuse is confined to the same repository, commit, and artifact context.',
                'No prior replay key or incompatible digest reuse was found.')
            position = reasons.index(check['reason'])
            if check['result'] != ('not_evaluated' if position == 0 else 'fail' if position in (1,2) else 'pass'):
                fail('replay_semantics_invalid')
            statuses.append(check['result'])
        result = replay['check']['result']
        reason = {'pass':'declared_frontier_no_conflict','fail':'declared_frontier_conflict','not_evaluated':'declared_frontier_incomplete'}[result]
        if replay['check']['reason_code'] != reason: fail('replay_semantics_invalid')
        if 'fail' in statuses and result != 'fail': fail('replay_semantics_invalid')
        allowed_outcomes = {'pass': ('new','duplicate'), 'fail': ('conflict',), 'not_evaluated': ('not_evaluated',)}
        if replay['outcome'] not in allowed_outcomes[result] or (replay['coverage_gap_count'] and result == 'pass'):
            fail('replay_semantics_invalid')
        if replay['reservation_eligible'] and (result != 'pass' or replay['coverage_gap_count'] or role['effective_level'] != 'attested'):
            fail('replay_semantics_invalid')
    return value


# These protocol constants are fixed source, not a loaded current Trust model.
MODEL_CHECK_IDS = ('subject_identity_complete', 'content_digest_verified', 'producer_run_resolved',
    'commit_matches_run', 'artifact_belongs_to_run', 'baseline_ref_resolved', 'freshness_evaluated',
    'replay_key_unique', 'custody_recorded', 'attestation_signature_valid',
    'attestation_issuer_trusted', 'attestation_subject_matches')
LEGACY_CHECK_IDS = ('trust_root_known', 'attestation_signature_valid', 'attestation_subject_matches',
    'attestation_context_matches', 'unsigned_time_plausible', 'root_eligible_at_observed_and_current_time')
PRODUCER_CHECK_IDS = ('signature_valid', 'context_matches', 'subject_matches', 'job_association',
    'tested_checkout_consistent', 'authority_known', 'authority_scope',
    'authority_valid_at_capture_and_verification', 'independent_capture_time', 'issued_time_plausible')
CURRENT_CHECK_IDS = ('authority_known', 'authority_scope', 'authority_valid_at_capture_and_verification',
    'record_admissible', 'same_verified_public_key', 'current_action_not_before_record')
RAW_REPLAY_REASONS = (
    'Replay identity is incomplete and cannot be evaluated.',
    'The same run context was previously recorded with different subject digests.',
    'A subject digest was reused across an incompatible repository, commit, or artifact context.',
    'An identical replay key already exists; intake is idempotent.',
    'Digest reuse is confined to the same repository, commit, and artifact context.',
    'No prior replay key or incompatible digest reuse was found.')


def _status_and(values):
    return 'fail' if 'fail' in values else 'not_evaluated' if not values or 'not_evaluated' in values else 'pass'


def _check_ids(rows, identifiers):
    ids = [row['id'] for row in rows]
    if len(ids) != len(identifiers) or set(ids) != set(identifiers): fail('check_set_invalid')


def _group_decision(group):
    value = group['decision']; states = []
    raw_name = 'raw_v1_check' if group['category'] == 'ci_v1_aggregate' else 'kernel_v1_input_set_check'
    for name in (raw_name, 'logical_execution_check'):
        row = value[name]; pos = RAW_REPLAY_REASONS.index(row['reason'])
        expected = 'not_evaluated' if pos == 0 else 'fail' if pos in (1, 2) else 'pass'
        if row['result'] != expected: fail('replay_semantics_invalid')
        states.append(row['result'])
    result = value['check']['result']
    reason = {'pass':'declared_frontier_no_conflict', 'fail':'declared_frontier_conflict',
              'not_evaluated':'declared_frontier_incomplete'}[result]
    if value['check']['reason_code'] != reason: fail('replay_semantics_invalid')
    if 'fail' in states and result != 'fail': fail('replay_semantics_invalid')
    outcomes = {'pass': ('new', 'duplicate'), 'fail': ('conflict',), 'not_evaluated': ('not_evaluated',)}
    if value['outcome'] not in outcomes[result] or (value['coverage_gap_count'] and result == 'pass'):
        fail('replay_semantics_invalid')
    if value['reservation_eligible'] and (result != 'pass' or value['coverage_gap_count']):
        fail('replay_semantics_invalid')


def _linked2_semantics(value, source_profile):
    roles = value['roles']
    if len({r['role'] for r in roles}) != len(roles): fail('role_set_invalid')
    if {r['role'] for r in roles} not in _roles(source_profile): fail('role_set_invalid')
    if len({r['id'] for r in value['technical_summary']}) != len(value['technical_summary']): fail('summary_invalid')
    groups = {g['reference']: g for g in value['replay_groups']}
    if len(groups) != len(value['replay_groups']): fail('group_reference_invalid')
    for group in groups.values(): _group_decision(group)
    for role in roles:
        diagnostics = role['proof_diagnostics']
        if (role['proof_job_ids'] != [p['job_id'] for p in diagnostics]
                or role['proof_ids'] != [p['proof_id'] for p in diagnostics]): fail('proof_identity_invalid')
        _check_ids(role['model_checks'], MODEL_CHECK_IDS)
        for proof in diagnostics:
            is_legacy = proof['scope'] == 'legacy_statement_only'
            prefix, expected = ('legacy.', LEGACY_CHECK_IDS) if is_legacy else ('producer.', PRODUCER_CHECK_IDS)
            _check_ids(proof['recorded_checks'], tuple(prefix + n for n in expected))
            current = proof['current_policy_checks']
            if current: _check_ids(current, tuple('current.' + n for n in CURRENT_CHECK_IDS))
        references = role['replay']['ci_group_references']
        for name, category in [('ci_group_references', 'ci_v1_aggregate'),
                               ('input_group_references', 'native_composite_inputs')]:
            refs = references if name == 'ci_group_references' else role[name]
            if any(ref not in groups or groups[ref]['category'] != category for ref in refs):
                fail('group_reference_invalid')
        result = _status_and([groups[ref]['decision']['check']['result'] for ref in references])
        if role['replay']['base_check_result'] == 'fail': result = 'fail'
        reason = {'pass':'ci_groups_no_conflict', 'fail':'ci_groups_conflict',
                  'not_evaluated':'ci_groups_incomplete'}[result]
        if role['replay']['check']['result'] != result or role['replay']['check']['reason_code'] != reason:
            fail('replay_semantics_invalid')
        model_replay = next(c for c in role['model_checks'] if c['id'] == 'replay_key_unique')
        if model_replay['result'] != result: fail('replay_semantics_invalid')
    for ref, group in groups.items():
        if not group['decision']['reservation_eligible']: continue
        # Composite groups are schema-fixed false; no input-set to CI promotion.
        contributors = [r for r in roles if ref in r['replay']['ci_group_references']]
        if not contributors: fail('replay_eligibility_invalid')
        for role in contributors:
            if role['effective_level'] != 'attested' or any(c['result'] != 'pass' for c in role['model_checks']):
                fail('replay_eligibility_invalid')
            producers = [p for p in role['proof_diagnostics'] if p['scope'] != 'legacy_statement_only']
            if not producers: fail('replay_eligibility_invalid')
            for proof in role['proof_diagnostics']:
                if any(c['result'] != 'pass' for c in proof['recorded_checks']): fail('replay_eligibility_invalid')
                if proof['scope'] != 'legacy_statement_only' and (len(proof['current_policy_checks']) != 6
                        or any(c['result'] != 'pass' for c in proof['current_policy_checks'])):
                    fail('replay_eligibility_invalid')
    return value


def _linked(value, source_profile):
    _validate(value, 'linked')
    return _linked_semantics(value, source_profile)


def _linked_semantics(value, source_profile):
    # The enclosing schema already selects exactly one linked representation.
    # Standalone parent inputs enter through _linked and get their own validation.
    if value['profile'] == 'axiom-native-linked-assurance-v1':
        return _linked1_semantics(value, source_profile)
    if value['profile'] == 'axiom-native-linked-assurance-v2':
        return _linked2_semantics(value, source_profile)
    fail('contract_invalid')


def _assessment_semantics(value):
    # Each record, projection and row validates the full assessment via $ref.
    # Their byte and structure limits also bound every contained subtree.
    _linked_semantics(value['linked_assurance'], value['source_profile'])
    if (value['technical_summary'] != value['linked_assurance']['technical_summary']
            or value['evidence_trust'] != value['linked_assurance']['evidence_trust']): fail('projection_duplicate_mismatch')
    return value


def validate_projection(value):
    _validate(value, 'projection')
    _assessment_semantics(value['recorded_projection'])
    if value['source_profile'] != PARENTS[value['source_kind']][0] or value['recorded_projection']['source_profile'] != value['source_profile']:
        fail('source_profile_invalid')
    if value['declared_replay_cutoff'] != value['recorded_projection']['linked_assurance']['history']:
        fail('projection_binding_invalid')
    if value['publication']['sequence'] < value['declared_replay_cutoff']['sequence']: fail('projection_binding_invalid')
    if value['publication']['sequence'] == value['declared_replay_cutoff']['sequence'] and value['publication'] != value['declared_replay_cutoff']:
        fail('projection_binding_invalid')
    return value


def _repository(repository):
    identifier, normalized = repository_identity(repository)
    normalized['path'] = repository['path']
    _validate(normalized, 'repository', 16384)
    _path(normalized['path'])
    if repository.get('id', identifier) != identifier: fail('repository_mismatch')
    return identifier, normalized


def _parent(parent, repository):
    encoded(parent, ASSESSMENT_BYTES)
    try:
        kind = parent['kind']; profile, name = PARENTS[kind]
        identity(parent['repository_id'], parent['id'])
        if parent['state'] != 'succeeded': fail('parent_invalid')
        repo, normalized = _repository(repository)
        if parent['repository_id'] != repo: fail('repository_mismatch')
        result = parent['result']; field = 'verification' if kind == 'verify_evidence' else 'assessment'
        content = field+'_content_digest'; inner = result[field][name]
        if (result['derivation_authorized'] is not False or result['blocking_authorized'] is not False
                or inner['profile'] != profile or inner['enforcement'] != 'report-only'
                or result[content] != {'algorithm':'sha512','value':digest(result[field])}
                or inner['result_digest'] != digest({k:v for k,v in inner.items() if k != 'result_digest'})):
            fail('parent_result_invalid')
        for section in (result[field], inner):
            for flag in ('governance_acceptance','blocking_authorized','official_compliance_result','production_approval','risk_acceptance','producer_authority','freshness_renewed'):
                if flag in section and section[flag] is not False: fail('parent_result_invalid')
        if _repository(inner['repository']) != (repo, normalized): fail('repository_mismatch')
        linked = inner['linked_assurance']; _linked(linked, profile)
        if kind == 'assess_measured' and 'scope' in inner:
            expected = _roles(profile)[0 if inner['scope']=='selected_measured' else 1 if inner['scope']=='container_verified' else 2]
            if {r['role'] for r in linked['roles']} != expected: fail('role_set_invalid')
        _validate(result['assurance_history'], 'history_ref', 16384)
        binding = {'job_id':parent['id'],'kind':kind,'repository_id':repo,'result_digest':digest(result),
            'result_content_digest':deepcopy(result[content]),'native_result_digest':inner['result_digest'],
            'input_binding_digest':digest(parent['payload']['input_binding']),
            'join_binding_digest':parent['payload']['join_binding'],'source_digest':inner['binding']['source_digest']}
        _validate(binding, 'parent_binding')
        return binding, inner, normalized
    except (KeyError, TypeError, IndexError, AttributeError): fail('parent_invalid')


def _projection(parent, repository, export_id):
    _hash(export_id); binding, inner, repository = _parent(parent, repository)
    return _projection_from_parent(parent, binding, inner, repository, export_id)


def _projection_from_parent(parent, binding, inner, repository, export_id):
    """Use this call's checked parent; retain _projection as the validating entry."""
    linked = inner['linked_assurance']
    public = {'profile':PROJECTION_PROFILE,'source_profile':PARENTS[parent['kind']][0],
        'technical_summary':deepcopy(linked['technical_summary']),'evidence_trust':linked['evidence_trust'],
        'linked_assurance':deepcopy(linked)}
    return validate_projection({'schema_version':1,'record_type':'axiom-native-joined-assurance-candidate',
        'export_profile':EXPORT_PROFILE,'export_id':export_id,'repository':repository,'source_kind':parent['kind'],
        'source_profile':public['source_profile'],'parent_result_digest':binding['result_digest'],
        'result_content_digest':binding['result_content_digest'],'native_result_digest':binding['native_result_digest'],
        'declared_replay_cutoff':deepcopy(linked['history']),'publication':deepcopy(parent['result']['assurance_history']),
        'recorded_projection':public,'authority':deepcopy(AUTHORITY)})


def _export_binding(value, parent_binding, repository):
    _shape(value, ('schema_version','profile','parent','source','publication'))
    if type(value['schema_version']) is not int or value['schema_version'] != 1 or value['profile'] != EXPORT_PROFILE or value['parent'] != parent_binding:
        fail('report_binding_invalid')
    source = value['source']; _shape(source, ('source_files','source_digest','loaded_helper_digest'))
    if type(source['source_files']) is not dict or not 1 <= len(source['source_files']) <= 10000: fail('report_binding_invalid')
    for path, sha in source['source_files'].items(): _path(path); _hash(sha, 64)
    if source['source_digest'] != digest(source['source_files']): fail('report_binding_invalid')
    _hash(source['loaded_helper_digest'])
    publication = value['publication']
    _shape(publication, ('repository_id','repository','target_branch','candidate_prefix','allowed_prefixes','api_base',
        'original_max_bytes','original_quota_bytes','public_file_bytes','public_total_bytes','private_json_bytes','private_text_bytes','description'))
    repo, normalized = _repository(repository)
    if publication['repository_id'] != repo or publication['repository'] != normalized: fail('repository_mismatch')
    for key in ('target_branch','description'):
        if type(publication[key]) is not str or not publication[key] or len(publication[key]) > 4096 or any(ord(c)<32 for c in publication[key]): fail('report_binding_invalid')
    if publication['description'] != 'Recorded joined assurance candidate; recorded evidence and replay cutoff. No acceptance or authority promotion.': fail('report_binding_invalid')
    _path(publication['candidate_prefix'], prefix=True)
    if type(publication['allowed_prefixes']) is not list or not 1 <= len(publication['allowed_prefixes']) <= 32: fail('report_binding_invalid')
    for prefix in publication['allowed_prefixes']: _path(prefix, prefix=True)
    if len(set(publication['allowed_prefixes'])) != len(publication['allowed_prefixes']) or not any(publication['candidate_prefix'].startswith(p) for p in publication['allowed_prefixes']): fail('report_binding_invalid')
    url = publication['api_base']
    if url is not None:
        if type(url) is not str or len(url)>2048: fail('report_binding_invalid')
        try: parsed = urlsplit(url)
        except ValueError: fail('report_binding_invalid')
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment: fail('report_binding_invalid')
    for name in ('original_max_bytes','original_quota_bytes'):
        if type(publication[name]) is not int or not 1 <= publication[name] <= (1<<53)-1: fail('report_binding_invalid')
    for name, amount in [('public_file_bytes',524288),('public_total_bytes',2097152),('private_json_bytes',ASSESSMENT_BYTES),('private_text_bytes',33554432)]:
        if type(publication[name]) is not int or publication[name] != amount: fail('report_binding_invalid')


def build_record(*, report, parent, parent_binding, projection, projection_sha512):
    encoded(report, ASSESSMENT_BYTES)
    try:
        _validate(parent_binding, 'parent_binding')
        actual, inner, repository = _parent(parent, projection['repository'])
        if actual != parent_binding: fail('projection_binding_invalid')
        repo = report['repository_id']; identity(repo, report['id'])
        if repo != actual['repository_id'] or report['kind'] != 'prepare_proposal' or report['state'] != 'succeeded': fail('report_invalid')
        export = report['payload']['export_binding']; _export_binding(export, actual, repository)
        expected_id = digest(export)
        expected = _projection_from_parent(parent, actual, inner, repository, expected_id)
        manifest = report['result']['native_export']
        if (projection != expected or report['payload']['evaluation_job_id'] != parent['id']
                or report['payload']['export_profile'] != EXPORT_PROFILE
                or report['payload']['parent_result_digest'] != actual['result_digest']
                or report['result']['evaluation_job_id'] != parent['id']
                or report['result']['parent_result_digest'] != actual['result_digest']
                or manifest['profile'] != EXPORT_PROFILE or manifest['export_id'] != expected_id
                or manifest['binding'] != export or manifest['parent'] != actual
                or projection_sha512 != hashlib.sha512(encoded(projection, CAPS['projection'])+b'\n').hexdigest()):
            fail('projection_binding_invalid')
        source = {'report_job_id':report['id'],'parent_job_id':parent['id'],'source_kind':parent['kind'],
            'report_recorded_at':report['updated_at'],'export_profile':EXPORT_PROFILE,'export_id':expected_id,
            'report_result_digest':digest(report['result']),'report_binding_digest':digest(export),
            'parent_result_digest':actual['result_digest'],'result_content_digest':deepcopy(actual['result_content_digest']),
            'native_result_digest':actual['native_result_digest'],'input_binding_digest':actual['input_binding_digest'],
            'join_binding_digest':actual['join_binding_digest'],'model_source_digest':actual['source_digest'],'projection_sha512':projection_sha512}
        value = {'schema_version':1,'profile':PROFILE,'classification':'recorded_manual_result',**identity(repo,report['id']),
            'repository_id':repo,'repository':deepcopy(repository),'source':source,'assessment':deepcopy(projection['recorded_projection']),
            'recorded_context':{'declared_replay_cutoff':deepcopy(projection['declared_replay_cutoff']),'publication':deepcopy(projection['publication'])},'authority':deepcopy(AUTHORITY)}
        value['source']['semantic_digest'] = digest(value)
        return validate_record(value)
    except (KeyError, TypeError, AttributeError): fail('report_invalid')


def validate_record(value):
    _validate(value, 'record')
    _assessment_semantics(value['assessment'])
    source = value['source']
    if (_repository(value['repository']) != (value['repository_id'],value['repository'])
            or source['source_kind'] not in PARENTS or value['assessment']['source_profile'] != PARENTS[source['source_kind']][0]
            or identity(value['repository_id'], source['report_job_id'])['processing_key'] != value['processing_key']
            or value['recorded_context']['declared_replay_cutoff'] != value['assessment']['linked_assurance']['history']): fail('projection_binding_invalid')
    projection = {'schema_version':1,'record_type':'axiom-native-joined-assurance-candidate','export_profile':EXPORT_PROFILE,
        'export_id':source['export_id'],'repository':value['repository'],'source_kind':source['source_kind'],
        'source_profile':value['assessment']['source_profile'],'parent_result_digest':source['parent_result_digest'],
        'result_content_digest':source['result_content_digest'],'native_result_digest':source['native_result_digest'],
        'declared_replay_cutoff':value['recorded_context']['declared_replay_cutoff'],
        'publication':value['recorded_context']['publication'],'recorded_projection':value['assessment'],'authority':value['authority']}
    validate_projection(projection)
    if hashlib.sha512(encoded(projection,CAPS['projection'])+b'\n').hexdigest()!=source['projection_sha512']: fail('projection_binding_invalid')
    semantic=deepcopy(value); claimed=semantic['source'].pop('semantic_digest')
    if digest(semantic)!=claimed: fail('semantic_digest_invalid')
    return value


def validate_attempt(value): return _validate(value,'attempt')
def validate_conflict(value):
    _validate(value,'conflict')
    if value['existing_record_digest']==value['incoming_record_digest'] or value['existing_semantic_digest']==value['incoming_semantic_digest']: fail('conflict_invalid')
    return value

def validate_job_result(value):
    _validate(value,'job_result')
    if (value['conflict'] is None)!=(value['outcome']!='conflict'): fail('conflict_invalid')
    return value

def build_attempt(*,job,processing_key,claim_time,phase,outcome=None):
    return validate_attempt({'schema_version':1,'profile':PROFILE,'classification':'local_native_intake_attempt',
        'repository_id':job['repository_id'],'processing_key':processing_key,'job_id':job['id'],
        'actor':job['actor'],'runtime_attempt':job['attempt'],'claim_time':claim_time,'phase':phase,'outcome':outcome})

def build_conflict(existing,incoming):
    validate_record(existing);validate_record(incoming)
    if existing['processing_key']!=incoming['processing_key'] or existing['repository_id']!=incoming['repository_id']: fail('conflict_identity_invalid')
    return validate_conflict({'schema_version':1,'profile':PROFILE,'classification':'manual_result_conflict',
        'repository_id':existing['repository_id'],'processing_key':existing['processing_key'],'source_report_job_id':incoming['source']['report_job_id'],
        'existing_record_digest':digest(existing),'incoming_record_digest':digest(incoming),
        'existing_semantic_digest':existing['source']['semantic_digest'],'incoming_semantic_digest':incoming['source']['semantic_digest'],
        'governance_acceptance':False,'blocking_authorized':False})


def project_record(record,record_ref,intake_job_id,*,conflict_ref=None,recorded_intake_at):
    validate_record(record)
    _validate(record_ref, 'internal_ref', 16384)
    if conflict_ref is not None: _validate(conflict_ref, 'internal_ref', 16384)
    if record_ref.get('content_digest')!={'algorithm':'sha512','value':digest(record)}: fail('record_reference_invalid')
    commitments={n:deepcopy(v)for n,v in record['source'].items() if n not in ('report_job_id','parent_job_id','source_kind','report_recorded_at','export_profile')}
    row={'entry_kind':'conflict' if conflict_ref is not None else 'recorded_manual','record_reference':deepcopy(record_ref),
        'conflict_reference':deepcopy(conflict_ref),'recorded_report_at':record['source']['report_recorded_at'],
        'recorded_intake_at':recorded_intake_at,'source_kind':record['source']['source_kind'],
        'source_parent_job_id':record['source']['parent_job_id'],'source_report_job_id':record['source']['report_job_id'],
        'recorded_projection':deepcopy(record['assessment']),'authority':deepcopy(PUBLIC_AUTHORITY),
        'repository_id':record['repository_id'],'intake_job_id':intake_job_id,'source_graph_verification':'recorded_at_intake','commitments':commitments}
    _validate(row,'internal_row');_history_row(row)
    return row


def _history_row(row):
    _assessment_semantics(row['recorded_projection'])
    if row['recorded_projection']['source_profile']!=PARENTS[row['source_kind']][0]: fail('source_profile_invalid')
    conflict=row['conflict_reference'];record=row['record_reference']
    if (conflict is None)!=(row['entry_kind']=='recorded_manual') or (conflict is not None and conflict['id']==record['id']): fail('conflict_invalid')


def validate_history(value):
    _validate(value,'history');seen=set()
    for row in value['entries']:
        _validate(row,'history_row');_history_row(row)
        pair=(row['record_reference']['id'], None if row['conflict_reference'] is None else row['conflict_reference']['id'])
        if pair in seen: fail('history_duplicate')
        seen.add(pair)
    return value


def project_history(records,*,repository_id,next_cursor=None):
    if type(records) not in (list,tuple) or len(records)>20: fail('history_limit',413)
    entries=[]
    for row in records:
        _validate(row,'internal_row');_history_row(row)
        if row['repository_id']!=repository_id: fail('repository_mismatch')
        public={k:deepcopy(v)for k,v in row.items() if k not in ('repository_id','intake_job_id','source_graph_verification','commitments')}
        for name in ('record_reference','conflict_reference'):
            if public[name] is not None: public[name].pop('receipt_digest')
        entries.append(public)
    return validate_history({'schema_version':1,'profile':HISTORY_PROFILE,'repository_id':repository_id,'entries':entries,'next_cursor':next_cursor})
