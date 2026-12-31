"""Pure update-work protocol: stored A inputs are never B execution authority."""
from copy import deepcopy
import json
from pathlib import Path
import re
import math

from jsonschema import Draft202012Validator, ValidationError
from lib.axiom_runtime.contracts import JOB_KINDS, RuntimeFault, canonical_json, digest

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'axiom-runtime-package-update-v1'
CHECKPOINT_PROFILE = 'axiom-runtime-package-update-checkpoint-v1'
STATES = frozenset(('queued', 'awaiting_approval', 'running', 'cancellation_requested',
                    'succeeded', 'failed', 'cancelled', 'outcome_unknown'))
PHASES = ('blocked', 'captured', 'restore_verified', 'activated', 'admitted', 'held', 'aborted')
TRANSITIONS = {'blocked': ('captured', 'held', 'aborted'), 'captured': ('restore_verified', 'held', 'aborted'),
               'restore_verified': ('activated', 'held', 'aborted'), 'activated': ('admitted', 'held', 'aborted'),
               'admitted': ('held',), 'held': ('captured', 'restore_verified', 'activated', 'admitted', 'aborted'),
               'aborted': ()}
DISPOSITIONS = ('retained_history', 'held_unknown', 'reprepare', 'fresh_capture',
                'input_revision', 'restage_required', 'refused')
JOINED_PROFILES = {'verify_evidence':'native-typed-assurance-joined-v2',
    'assess_measured':'ha-cpswms-l1-measured-joined-v3',
    'assess_consolidated':'ha-cpswms-l1-staging-consolidated-joined-v2'}
JOIN_FIELDS = ('history_capture_job_id','proof_jobs','producer_context_jobs')
# Versioned input allowlist for the update reader, checked against the proof service.
PRODUCER_PROOF = 'native-producer-context-proof-v1'
PRODUCER_CLAIMS = ('axiom-native-producer-semantic-claim-v2', 'axiom-native-producer-dependency-claim-v3')
PUBLIC_FIELDS = {
    'capture_assurance_history': (('source_id','revision'),()),
    'verify_assurance_proof': (('profile', 'subject_kind', 'run_facts_job_id', 'source_job_id', 'attestation', 'subject'), ('service',)),
    'intake_evidence': (('content_base64', 'metadata'), ('signature',)),
    'intake_source': (('source_id', 'format', 'content_base64'), ('version', 'source_path')),
    'compare_sources': (('old_source_job_id', 'new_source_job_id'), ()),
    'record_source_review': (('comparison_job_id', 'comparison_digest', 'decision', 'rationale'), ('decision_ref',)),
    'evaluate': (('evidence_id',), ()), 'assess_evidence': (('evidence_id',), ()),
    'verify_evidence': (('profile', 'scan_evidence_id', 'subject_evidence_id', 'revision'), ()),
    'inspect_ci': (('run_id', 'attempt', 'revision'), ()), 'catalog_ci': (('run_id', 'attempt', 'revision'), ()),
    'collect_ci': (('run_id', 'attempt', 'revision', 'job_id', 'artifact_id'), ()),
    'capture_ci_facts': (('run_id', 'attempt', 'revision'), ()),
    'capture_scm_source': (('commit', 'path'), ()),
    'collect_ci_originals': (('run_id', 'attempt', 'revision', 'job_id', 'artifact_id'), ()),
    'import_original': (('staged_facts',), ()),
    'assess_measured': (('profile', 'scope', 'run_facts_job_id', 'source_job_id', 'originals'), ('baseline_run_facts_job_id',)),
    'assess_consolidated': (('profile', 'measured_job_id', 'staging_originals', 'compose_original'), ()),
    'prepare_proposal': (('evaluation_job_id', 'description'), ()),
    'apply_proposal': (('proposal_job_id',), ()),
    'intake_native_result': (('profile', 'report_job_id'), ()),
}
SERVER_FIELDS = {
    'capture_assurance_history': {'source_binding','domain_binding'},
    'verify_assurance_proof': {'input_binding', 'domain_binding'},
    'compare_sources': {'source_bindings'}, 'record_source_review': {'comparison_binding'},
    'evaluate': {'binding'}, 'assess_evidence': {'binding'},
    'verify_evidence': {'input_binding', 'domain_binding'},
    'assess_measured': {'input_binding', 'domain_binding'},
    'assess_consolidated': {'input_binding', 'domain_binding'},
    'prepare_proposal': {'parent_result_digest', 'export_binding'},
    'apply_proposal': {'parent_result_digest'}, 'intake_native_result': {'intake_binding'},
}
FRESH_CAPTURE = frozenset(('capture_assurance_history', 'inspect_ci', 'catalog_ci', 'collect_ci', 'capture_ci_facts',
                           'capture_scm_source', 'collect_ci_originals'))
REASONS = ('terminal_record', 'uncertain_outcome', 'active_claim', 'requires_current_context',
           'requires_fresh_capture', 'requires_owned_stage', 'public_request_ready')


def fail(code, status=409):
    raise RuntimeFault('package_update_' + code, status)


def _bounded(value):
    # Count canonical UTF-8 bytes before allocating the complete serialization.
    nodes = size = 0
    def add(amount):
        nonlocal size
        size += amount
        if size > 24*1024**2: fail('request_byte_limit', 413)
    def visit(item, depth=0):
        nonlocal nodes
        nodes += 1
        if nodes > 200000 or depth > 64: fail('request_complexity', 413)
        if type(item) is str:
            add(2)
            for char in item:
                code=ord(char)
                if 0xD800<=code<=0xDFFF:fail('request_invalid')
                add(2 if char in ('"', '\\', '\b', '\f', '\n', '\r', '\t') else 6 if code<32 else len(char.encode('utf-8')))
        elif type(item) is dict:
            add(2+max(0,len(item)-1)+len(item))
            for key, child in item.items():
                if type(key) is not str: fail('request_invalid')
                visit(key,depth+1);visit(child,depth+1)
        elif type(item) is list:
            add(2+max(0,len(item)-1))
            for child in item:visit(child,depth+1)
        elif item is None:add(4)
        elif type(item) is bool:add(4 if item else 5)
        elif type(item) in (int,float):
            if type(item) is float and not math.isfinite(item):fail('request_invalid')
            try:add(len(str(item)))
            except ValueError:fail('request_invalid')
        else:fail('request_invalid')
    visit(value)
    return json.loads(canonical_json(value))


def _schema(value, definition):
    raw = json.loads((ROOT/'schemas/axiom-runtime-package-update.schema.json').read_text())
    try:
        Draft202012Validator({'$ref': '#/$defs/'+definition, '$defs': raw['$defs']}).validate(value)
    except ValidationError:fail('contract_invalid')
    return value


def _job_id(value):
    return type(value) is str and re.fullmatch(r'job_[a-f0-9]{32}', value) is not None


def _dependency(field, kind, value, profile=None):
    if not (_job_id(value) if kind == 'job' else type(value) is str and re.fullmatch('[a-f0-9]{32}',value)):
        fail('dependency_invalid')
    row = {'field': field, 'kind': kind, 'id': value}
    if profile is not None:
        if profile not in ('axiom-evidence-v1', 'axiom-original-stream-v1'): fail('dependency_invalid')
        row['profile'] = profile
    return row


def _fields(kind, payload):
    required, optional = PUBLIC_FIELDS[kind]
    if kind == 'prepare_proposal' and 'export_profile' in payload:
        return ('evaluation_job_id','export_profile'), (), SERVER_FIELDS.get(kind,set())
    server = SERVER_FIELDS.get(kind,set())
    if kind == 'verify_assurance_proof' and 'claim_profile' in payload:
        # A recorded the claim selector. B derives it again from fresh inputs.
        if (payload.get('profile') != PRODUCER_PROOF or payload['claim_profile'] not in PRODUCER_CLAIMS
                or not server.issubset(payload)):
            fail('request_fields_invalid')
        server = server | {'claim_profile'}
    if kind in JOINED_PROFILES and payload.get('profile') == JOINED_PROFILES[kind]:
        required = (*required,*JOIN_FIELDS)
        if kind == 'verify_evidence': required += ('run_facts_job_id','source_job_id')
        server = server | {'join_binding'}
    return required, optional, server


def project_request(job):
    """Project strict public fields from one authenticated private A job row."""
    if (type(job) is not dict or not _job_id(job.get('id')) or job.get('kind') not in JOB_KINDS
            or job.get('state') not in STATES or type(job.get('repository_id')) is not str
            or not re.fullmatch('repo_[a-f0-9]{128}',job['repository_id']) or type(job.get('payload')) is not dict):
        fail('work_invalid')
    kind, state = job['kind'], job['state']; payload = _bounded(job['payload'])
    required, optional, server = _fields(kind,payload)
    if not set(required)<=set(payload) or set(payload)-set(required)-set(optional)-server:
        fail('request_fields_invalid')
    request = {key: deepcopy(payload[key]) for key in (*required,*optional) if key in payload}
    dependencies = []
    for key in ('old_source_job_id','new_source_job_id','comparison_job_id','run_facts_job_id',
                'source_job_id','history_capture_job_id','baseline_run_facts_job_id','measured_job_id','evaluation_job_id','proposal_job_id','report_job_id'):
        if key in request: dependencies.append(_dependency([key],'job',request[key]))
    for key in ('evidence_id','scan_evidence_id','subject_evidence_id'):
        if key in request: dependencies.append(_dependency([key],'evidence',request[key]))
    for key in ('originals','staging_originals'):
        if key in request:
            if type(request[key]) is not dict or len(request[key])>128: fail('dependency_invalid')
            for role, ref in request[key].items():
                if type(ref) is not dict or set(ref)!={'profile','id'}: fail('dependency_invalid')
                dependencies.append(_dependency([key,role],'original',ref['id'],ref['profile']))
    for key in ('compose_original', 'attestation', 'subject'):
        if key in request:
            ref=request[key]
            if type(ref) is not dict or set(ref)!={'profile','id'}: fail('dependency_invalid')
            dependencies.append(_dependency([key],'original',ref['id'],ref['profile']))
    for key in ('proof_jobs','producer_context_jobs'):
        if key in request:
            if type(request[key]) is not dict or len(request[key]) > 128: fail('dependency_invalid')
            for role, identifier in sorted(request[key].items()):
                if type(role) is not str or not 1 <= len(role) <= 512: fail('dependency_invalid')
                dependencies.append(_dependency([key,role],'job',identifier))
    if kind=='import_original':
        facts=request['staged_facts']
        if type(facts) is not dict: fail('dependency_invalid')
        dependencies.append(_dependency(['staged_facts'],'stage',facts.get('staged_id')))
    disposition,reason=_disposition(kind,state)
    result={'job_id':job['id'],'repository_id':job['repository_id'],'kind':kind,'state':state,
        'disposition':disposition,'reason_code':reason,'dependencies':dependencies,
        'public_request':{'kind':kind,'payload':request} if disposition not in ('retained_history','held_unknown','refused') else None,
        'source_payload_digest':digest(payload)}
    return validate_disposition(result)


def _disposition(kind,state):
    if state in ('succeeded','failed','cancelled'):return 'retained_history','terminal_record'
    if state=='outcome_unknown':return 'held_unknown','uncertain_outcome'
    if state in ('running','cancellation_requested'):return 'refused','active_claim'
    if kind=='import_original':return 'restage_required','requires_owned_stage'
    if kind=='evaluate':return 'input_revision','requires_current_context'
    if kind in FRESH_CAPTURE:return 'fresh_capture','requires_fresh_capture'
    return 'reprepare','public_request_ready'


def validate_disposition(value):
    value=_bounded(value); _schema(value,'work')
    source=value.get('source_state',value['state'])
    if source!=value['state'] and not (source in ('queued','awaiting_approval') and value['state']=='cancelled'):
        fail('disposition_state_invalid')
    if (value['disposition'],value['reason_code'])!=_disposition(value['kind'],source):fail('disposition_state_invalid')
    request=value['public_request']
    if value['disposition'] in ('retained_history','held_unknown','refused'):
        if request is not None:fail('request_forbidden')
    else:
        if request is None or request['kind']!=value['kind']:fail('request_kind_invalid')
        payload=request['payload'];required,optional,_=_fields(value['kind'],payload)
        if not set(required)<=set(payload) or set(payload)-set(required)-set(optional):fail('request_fields_invalid')
    for row in value['dependencies']:
        _dependency(row['field'],row['kind'],row['id'],row.get('profile'))
        if (row['kind']=='original')!=('profile' in row):fail('dependency_invalid')
    return value


def public_work(value):
    value=validate_disposition(value)
    result={k:value[k] for k in ('job_id','kind','state','disposition','reason_code')}
    result['dependencies']=[{k:v for k,v in row.items() if k!='field'} for row in value['dependencies']]
    if 'new_job_id' in value:result['new_job_id']=value['new_job_id']
    _schema(result,'public_work')
    if len(canonical_json(result).encode())>128*1024:fail('public_byte_limit',413)
    return result


def validate_update_record(value):
    value=_bounded(value);_schema(value,'record')
    if value['pair']['source']['release_id']==value['pair']['target']['release_id']:fail('distinct_packages_required')
    if value['record_type']=='intent':
        if any(value[k] is not None for k in ('phase','s1_digest','intent_reference','previous_reference','checkpoint','restore')):fail('intent_invalid')
    else:
        if value['phase'] is None or value['intent_reference'] is None or value['previous_reference'] is None:fail('transition_invalid')
        if value['phase']=='blocked' and any(value[k] is not None for k in ('s1_digest','checkpoint','restore')):fail('blocked_self_binding')
        if value['phase'] in ('captured','restore_verified','activated','admitted') and (value['s1_digest'] is None or value['checkpoint'] is None):fail('checkpoint_required')
        if value['phase']=='captured' and value['restore'] is not None:fail('premature_restore')
        if value['phase'] in ('restore_verified','activated','admitted') and value['restore'] is None:fail('restore_required')
    if value['restore'] is not None:
        if value['checkpoint'] is None or value['restore']['checkpoint_digest']!=value['checkpoint']['content_digest'] or value['restore']['s1_digest']!=value['s1_digest']:fail('restore_binding_invalid')
    return value
