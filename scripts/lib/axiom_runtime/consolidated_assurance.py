"""Receipt-bound, report-only staging contribution to all sixteen L1 controls.

This fixed consumer profile evaluates technical original consistency. It never
turns approval text, transport hashes or a framework VM into deployment authority.
"""
from __future__ import annotations

import ast
from copy import deepcopy
from datetime import datetime
import hashlib
import importlib
import json
from pathlib import Path
import re

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError, SchemaError

from lib import consolidated_l1, control_evidence_assurance as assurance, staging_deployment
from . import measured_assurance as measured
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
PROFILE = 'ha-cpswms-l1-staging-consolidated-v1'
SCHEMA = 'schemas/axiom-consolidated-l1-assurance.schema.json'
STAGING_FILES = ('SHA256SUMS', 'deployment-receipt.json', 'deployment-approval.json', 'checks.txt',
    'capabilities.json', 'query-api.log', 'neo4j.log', 'health.json', 'health-after-api-restart.json',
    'health-after-recovery.json', 'health-during-db-outage.json', 'simulation-readiness.json', 'what-if-zigbee.json')
EXPECTED_CHECKS = ('health', 'capabilities', 'simulation_readiness', 'what_if_integration', 'database_query', 'create_persistence_probe', 'neo4j_restart_healthy', 'persistence_after_restart', 'cleanup_persistence_probe', 'database_outage_detected', 'database_recovery', 'query_api_restart_healthy', 'health_after_api_restart', 'query_image_identity', 'neo4j_image_identity', 'query_runtime_hardening', 'neo4j_runtime_hardening', 'loopback_only', 'neo4j_not_published')  # Descriptive fixed-profile check IDs, not copied raw logs.
STAGING_ROLES = frozenset(STAGING_FILES)
ORIGINAL_ROLES = STAGING_ROLES | {'compose'}
CONTEXT_FIELDS = frozenset(('repository', 'measured_source', 'roles', 'evidence_source'))
CODE_FILES = tuple(dict.fromkeys((*measured.CODE_FILES,
    'scripts/lib/staging_deployment.py', 'scripts/lib/consolidated_l1.py',
    'scripts/lib/axiom_runtime/consolidated_assurance.py', 'scripts/lib/axiom_runtime/consolidated_jobs.py')))
SOURCE_FILES = tuple(dict.fromkeys((*measured.SOURCE_FILES, *CODE_FILES, SCHEMA,
    'schemas/staging-deployment-result.schema.json', 'schemas/consolidated-l1-assessment.schema.json')))
MAX_COMPOSE_BYTES = 1024 * 1024


def _fault(code, status=409): raise RuntimeFault('consolidated_' + code, status)


def _cancel(cancelled):
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)


def _read(name):
    try:
        path = ROOT / name
        if (path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve())
                or any((ROOT / Path(*Path(name).parts[:index])).is_symlink() for index in range(1, len(Path(name).parts)))
                or not path.is_file() or path.stat().st_size > measured.SMALL_LIMIT): _fault('source_invalid', 503)
        return path.read_bytes()
    except OSError: _fault('source_unavailable', 503)


_LOADED_CODE = {name: hashlib.sha256(_read(name)).hexdigest() for name in CODE_FILES}


def _registries_match():
    node = ast.parse(_read('scripts/lib/axiom_runtime/consolidated_assurance.py'))
    values = {row.targets[0].id: row.value for row in node.body if isinstance(row, ast.Assign)
              and len(row.targets) == 1 and isinstance(row.targets[0], ast.Name)}
    try:
        files = ast.literal_eval(values['STAGING_FILES']); checks = ast.literal_eval(values['EXPECTED_CHECKS'])
        return (files == STAGING_FILES and len(files) == len(set(files)) == 13
            and checks == EXPECTED_CHECKS and len(checks) == len(set(checks)) == 19
            and STAGING_ROLES == frozenset(files) and ORIGINAL_ROLES == frozenset((*files, 'compose')))
    except (ValueError, KeyError, TypeError): return False


def _source_binding(cancelled):
    _cancel(cancelled)
    parent = measured._source_binding(cancelled)
    values = {name: hashlib.sha256(_read(name)).hexdigest() for name in SOURCE_FILES}
    if (not _LOADED_MATCHES or not _registries_match()
            or any(values[name] != value for name, value in _LOADED_CODE.items())):
        _fault('helper_reload_required', 503)
    return {'source_files': values, 'source_digest': digest(values), 'loaded_helper_digest': digest(_LOADED_CODE),
            'released_baseline': parent['released_baseline']}


def _schema():
    value = measured._json(_read(SCHEMA)); pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if '$ref' in node and (type(node['$ref']) is not str or not node['$ref'].startswith('#/')):
                _fault('schema_invalid', 503)
            pending.extend(node.values())
        elif isinstance(node, list): pending.extend(node)
    try: Draft202012Validator.check_schema(value)
    except SchemaError: _fault('schema_invalid', 503)
    return value


def _admit(inputs, parent, context, budget):
    if type(budget) is not int or not measured.SMALL_LIMIT <= budget <= 1024**3: _fault('operator_budget_invalid', 503)
    if type(context) is not dict or set(context) != CONTEXT_FIELDS: _fault('context_invalid', 400)
    try:
        frozen = json.loads(canonical_json(context)); p = json.loads(canonical_json(parent))
        repo, identity = repository_identity(frozen['repository'])
        if identity['provider'] != 'github' or frozen['repository']['path'] != staging_deployment.REPOSITORY:
            _fault('repository_profile_mismatch')
        if (p['profile'] != measured.PROFILE or p['repository'] != frozen['repository']
                or p['result_type'] != 'axiom-measured-l1-assurance' or p['result_digest'] != digest({k:v for k,v in p.items() if k != 'result_digest'})):
            _fault('measured_parent_invalid')
        Draft202012Validator(measured._schema(), format_checker=FormatChecker()).validate(p)
        source = frozen['measured_source']
        if (type(source) is not dict or set(source) != {'job_id','result_digest','evidence_id','content_digest','receipt_digest','verification'}
                or not re.fullmatch('job_[a-f0-9]{32}', source['job_id']) or not measured._hex(source['result_digest'],128)
                or not measured._hex(source['receipt_digest'],128) or not measured._hex(source['evidence_id'],32)
                or source['content_digest'].get('algorithm') != 'sha512' or not measured._hex(source['content_digest'].get('value'),128)
                or type(source['verification']) is not dict): _fault('measured_source_invalid')
        if (type(inputs) is not dict or set(inputs) != ORIGINAL_ROLES or type(frozen['roles']) is not dict
                or set(frozen['roles']) != ORIGINAL_ROLES): _fault('role_set_invalid', 400)
        seen=set(); total=0
        for role in sorted(ORIGINAL_ROLES):
            value, facts = inputs[role], frozen['roles'][role]
            if (not isinstance(value, measured.OriginalInput) or type(facts) is not dict or set(facts) != measured.ROLE_FIELDS
                    or canonical_json(value.receipt_facts) != canonical_json(facts) or not measured._reference(facts['reference'])):
                _fault('original_binding_invalid')
            ref=(facts['reference']['profile'],facts['reference']['id'])
            if ref in seen: _fault('duplicate_original_reference',400)
            seen.add(ref); size=facts['size_bytes']; limit=16*1024**2 if ref[0]=='axiom-evidence-v1' else measured.SMALL_LIMIT
            if role=='compose': limit=min(limit,MAX_COMPOSE_BYTES)
            if (type(size) is not int or not 0 < size <= limit or not measured._hex(facts['sha256'],64)
                    or facts['content_digest'].get('algorithm')!='sha512' or not measured._hex(facts['content_digest'].get('value'),128)
                    or set(facts['content_digest'])!={'algorithm','value'} or not measured._hex(facts['receipt_digest'],128)
                    or type(facts['verification']) is not dict or type(facts['custody']) is not dict): _fault('original_metadata_invalid')
            if (value.content is None)==(value.open_reader is None): _fault('original_reader_invalid')
            if value.content is not None and (type(value.content) is not bytes or len(value.content)!=size): _fault('original_reader_invalid')
            if value.open_reader is not None and not callable(value.open_reader): _fault('original_reader_invalid')
            total+=size
        if total>budget:_fault('small_aggregate_budget_exceeded',413)
        evidence=frozen['evidence_source']
        if (type(evidence) is not dict or evidence.get('kind') not in ('scm_commit','ci_archive')
                or not measured._hex(evidence.get('commit'),40) or type(evidence.get('binding')) is not dict):
            _fault('evidence_source_invalid')
        if p['measured_assessment']['reference_baseline']!=staging_deployment.BASELINE: _fault('baseline_mismatch')
        return p,frozen
    except RuntimeFault: raise
    except (ValidationError,ValueError,TypeError,KeyError,AttributeError): _fault('context_invalid',400)


def prepare_consolidation(inputs_by_role, measured_result, context, *,
                          small_byte_budget=measured.DEFAULT_SMALL_BUDGET, cancelled=lambda:False):
    source=_source_binding(cancelled);parent,frozen=_admit(inputs_by_role,measured_result,context,small_byte_budget);_schema()
    if _source_binding(cancelled)!=source:_fault('binding_changed')
    return {'version':1,'profile':PROFILE,'repository_id':repository_identity(frozen['repository'])[0],
        'input_digest':digest(frozen['roles']),'context_digest':digest(frozen),'measured_result_digest':parent['result_digest'],
        'originals':frozen['roles'],'role_registry':{role:{'required':True,'kind':'bounded_bytes',
            'maximum_bytes':MAX_COMPOSE_BYTES if role=='compose' else measured.SMALL_LIMIT} for role in sorted(ORIGINAL_ROLES)},
        'budgets':{'small_per_original':measured.SMALL_LIMIT,'legacy_per_original':16*1024**2,
                   'compose_metadata':MAX_COMPOSE_BYTES,'small_aggregate':small_byte_budget},**source}


class _ComposeLoader(yaml.SafeLoader):
    """Bound metadata nodes/aliases before constructing untrusted YAML objects."""
    def compose_node(self,parent,index):
        if self.check_event(yaml.AliasEvent): raise ValueError('Compose aliases are not admitted')
        self._axiom_nodes=getattr(self,'_axiom_nodes',0)+1
        self._axiom_depth=getattr(self,'_axiom_depth',0)+1
        if self._axiom_nodes>10000 or self._axiom_depth>64: raise ValueError('Compose metadata exceeds limits')
        try:return super().compose_node(parent,index)
        finally:self._axiom_depth-=1


def _compose_facts(raw,receipt):
    if len(raw)>MAX_COMPOSE_BYTES:_fault('compose_byte_limit',413)
    value=yaml.load(raw.decode('utf-8'),Loader=_ComposeLoader)
    if type(value) is not dict or set(value.get('services',{}))!={'query-api','neo4j'}:_fault('compose_scope_invalid')
    api,db=value['services']['query-api'],value['services']['neo4j']; networks=value.get('networks',{})
    if any(type(x) is not dict for x in (api,db,networks)):_fault('compose_scope_invalid')
    def string_list(value):
        return type(value) is list and all(type(item) is str for item in value)
    def names(value):
        if string_list(value): return set(value)
        if type(value) is dict and all(type(key) is str and (item is None or type(item) is dict) for key,item in value.items()): return set(value)
        return set()
    def non_root(value):
        # bool is an int subclass; strings are parsed as actual user[:group],
        # never coerced from YAML objects. A numeric zero UID stays root.
        if type(value) is int:return value>0
        if type(value) is not str or re.fullmatch(r'(?:[0-9]+|[A-Za-z_][A-Za-z0-9_.-]*)(?::(?:[0-9]+|[A-Za-z_][A-Za-z0-9_.-]*))?',value) is None:return False
        user=value.split(':',1)[0]
        return int(user)>0 if user.isascii() and user.isdigit() else user!='root'
    def unprivileged(service):
        return service.get('privileged',False) is False and service.get('network_mode') is None
    def no_new_privileges(service):
        options=service.get('security_opt')
        return (string_list(options) and any(item in ('no-new-privileges','no-new-privileges:true') for item in options)
            and not any(item.startswith('no-new-privileges') and item not in ('no-new-privileges','no-new-privileges:true') for item in options)
            and unprivileged(service))
    dropped=api.get('cap_drop');added=api.get('cap_add',[]);ports=api.get('ports')
    shared=names(api.get('networks')) & names(db.get('networks'))
    binding=receipt['deployment']['api_binding']
    facts={'query_api_non_root':non_root(api.get('user')) and unprivileged(api),
        'query_api_read_only_rootfs':api.get('read_only') is True,
        'capabilities_dropped':string_list(dropped) and 'ALL' in dropped and string_list(added) and not added and unprivileged(api),
        'no_new_privileges':all(no_new_privileges(service) for service in (api,db)),
        'api_loopback_only':string_list(ports) and bool(ports) and all(re.fullmatch(re.escape(binding)+r':([0-9]{1,5})(?:/tcp)?',item) is not None and 1<=int(item[len(binding)+1:].split('/',1)[0])<=65535 for item in ports) and unprivileged(api),
        'neo4j_not_published':db.get('ports',[])==[] and type(db.get('ports',[])) is list and unprivileged(db),
        'backend_network_internal':bool(shared) and all(type(networks.get(name)) is dict and networks[name].get('internal') is True and networks[name].get('external',False) is False for name in shared)}
    if not all(facts.values()) or any(row.get('pull_policy')!='never' for row in (api,db)):
        _fault('compose_boundary_conflict')
    if hashlib.sha256(raw).hexdigest()!=receipt['deployment']['compose_sha256']:_fault('compose_digest_mismatch')
    return {'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'static_boundaries':facts,
            'pull_policy_never':True,'runtime_execution_observed':False}


def _time(value):
    parsed=measured.evidence_trust._parse_timestamp(value)
    if parsed is None:_fault('timestamp_invalid')
    return parsed


def staging_facts(originals, measured_snapshot, *, evidence_commit, verified_at):
    """Pure technical core also usable for explicitly historical calibration.

    This function establishes no native parent, actor or live-host authority.
    HTTP workers supply current server time; no public historical clock exists.
    """
    if set(originals)!=ORIGINAL_ROLES:_fault('role_set_invalid',400)
    for name in STAGING_FILES:
        if type(originals[name]) is not bytes:_fault('original_reader_invalid')
    receipt=measured._json(originals['deployment-receipt.json']);approval=measured._json(originals['deployment-approval.json'])
    for name in STAGING_FILES:
        if name.endswith('.json'):measured._json(originals[name])
    approved=_time(approval.get('approved_at'));started=_time(receipt['deployment']['started_at']);finished=_time(receipt['deployment']['finished_at']);verified=_time(verified_at)
    if approved>started or started>finished or verified<finished:_fault('timestamp_order_invalid')
    if (verified-finished).total_seconds()>7*86400:_fault('staging_stale')
    if type(receipt['context'].get('source_attempt')) is not int or receipt['context']['source_attempt']<1:_fault('source_attempt_invalid')
    attempt=approval.get('subject',{}).get('evidence_run_attempt')
    if attempt is not None and (type(attempt) is not int or attempt!=receipt['context']['source_attempt']):_fault('approval_attempt_conflict')
    risk=approval.get('risk_context',{})
    counts=measured_snapshot['observations']['vulnerability_counts']
    if any(type(risk.get(field)) is not int or risk[field]!=counts[severity]
           for field,severity in (('critical_findings','CRITICAL'),('high_findings','HIGH'))):
        _fault('acknowledged_findings_conflict')
    if (risk.get('risk_acceptance') is not False or receipt.get('approval',{}).get('risk_acceptance') is not False):
        _fault('staging_scope_conflict')
    component_set={'query-api','neo4j'}
    if (set(receipt.get('components',{}))!=component_set or set(approval.get('components',{}))!=component_set):_fault('component_scope_invalid')
    checks=originals['checks.txt'].decode('utf-8').splitlines();labels=[];passes=fails=0
    for line in checks:
        match=re.fullmatch('(PASS|FAIL) ([a-z0-9_]+)',line)
        if match is None:_fault('checks_format_invalid')
        labels.append(match.group(2));passes+=match.group(1)=='PASS';fails+=match.group(1)=='FAIL'
    if len(labels)!=len(set(labels)) or set(labels)!=set(EXPECTED_CHECKS):_fault('checks_scope_invalid')
    if passes!=receipt['tests']['pass'] or fails!=receipt['tests']['fail'] or fails:_fault('runtime_checks_inconsistent')
    for name in ('health.json','health-after-recovery.json','health-after-api-restart.json'):
        if measured._json(originals[name]).get('status')!='ok':_fault('runtime_health_conflict')
    outage=measured._json(originals['health-during-db-outage.json'])
    if any(type(outage.get(name)) is not str or not outage[name] for name in ('error','detail')):_fault('outage_evidence_missing')
    for name,key in (('capabilities.json','capabilities'),('simulation-readiness.json','readiness_assessments'),('what-if-zigbee.json','impacted_entities')):
        if type(measured._json(originals[name]).get(key)) is not list:_fault('runtime_json_shape_invalid')
    scenario=measured._json(originals['what-if-zigbee.json']).get('scenario')
    if type(scenario) is not str or not scenario:_fault('runtime_json_shape_invalid')
    for name in ('query-api.log','neo4j.log'):
        if not originals[name].decode('utf-8').strip():_fault('runtime_log_missing')
    if set(receipt.get('artifacts',{}))!=STAGING_ROLES-{'SHA256SUMS','deployment-receipt.json'}:_fault('artifact_set_incomplete')
    if any(type(row) is not dict or set(row)!={'sha256','bytes'} or type(row['bytes']) is not int for row in receipt['artifacts'].values()):_fault('artifact_record_invalid')
    compose=_compose_facts(originals['compose'],receipt)
    core=staging_deployment.normalize_core({name:originals[name] for name in STAGING_FILES},measured_snapshot,
        evidence_repository_commit=evidence_commit,verified_at=verified_at)
    # Schema admission of old technical facts without fabricating source paths or
    # its fixed Trust fields. The native result schema supplies its own facts view.
    schema=json.loads(_read('schemas/staging-deployment-result.schema.json'))
    fields={'trust','source_file','evidence_binding'}
    schema['required']=[name for name in schema['required'] if name not in fields]
    for name in fields:schema['properties'].pop(name,None)
    schema['properties']['evidence_repository']['required']=['commit']
    schema['properties']['evidence_repository']['properties'].pop('path',None)
    Draft202012Validator(schema,format_checker=FormatChecker()).validate(core)
    if not consolidated_l1._same_subject(measured_snapshot,core):_fault('subject_mismatch')
    core['compose']=compose;core['check_counts']={'pass':passes,'fail':fails,'unique_checks':len(labels)}
    core['approval_claims']={'approved_by':approval.get('approved_by'),'approval_basis':approval.get('approval_basis'),
        'source_attempt':attempt,'actor_authenticated':False,'baseline_explicit':approval.get('subject',{}).get('baseline')}
    observations={
        'DSCB-L1-REQ-013':'The approval and receipt consistently claim the same staging subject, target, runtime IDs and acknowledged findings; authenticated approver authority is not established by these documents.',
        'DSCB-L1-REQ-014':'The receipt claims healthy deployment of the approved runtime IDs. Retained checks, health and exact compose bytes are internally consistent; actual target execution and build-config/runtime-transport equivalence are not independently established.',
        'DSCB-L1-REQ-016':'Application logs and health/recovery/restart check records are retained as producer evidence. Durable production retention, backup, monitoring and incident ownership remain open.',
    }
    for row in core['controls']:
        row['observation']=observations[row['control_id']]
        if row['control_id']=='DSCB-L1-REQ-014':row['evidence_refs'].append('compose')
        if row['control_id']=='DSCB-L1-REQ-016':
            row['evidence_refs'].extend(('health.json','health-after-recovery.json','health-after-api-restart.json','health-during-db-outage.json'))
    return core


def _checks(stage):
    return [
        {'id':'original_content_integrity','result':'pass','evidence_refs':list(STAGING_FILES)+['compose']},
        {'id':'exact_measured_subject','result':'pass','evidence_refs':['measured_parent','deployment-receipt.json']},
        {'id':'approval_runtime_id_claims_match','result':'pass','evidence_refs':['deployment-approval.json','deployment-receipt.json']},
        {'id':'approval_attempt_claim_matches','result':'pass' if stage['approval_claims']['source_attempt'] is not None else 'not_evaluated','evidence_refs':['deployment-approval.json']},
        {'id':'compose_hash_and_static_boundaries','result':'pass','evidence_refs':['compose','deployment-receipt.json']},
        {'id':'runtime_check_document_consistency','result':'pass','evidence_refs':['checks.txt','deployment-receipt.json']},
        {'id':'seven_day_intake_window','result':'pass','evidence_refs':['deployment-receipt.json']},
        *({'id':name,'result':'not_evaluated','evidence_refs':[]} for name in (
            'approval_actor_authority','live_target_execution','build_config_to_runtime_transport_equivalence',
            'producer_provenance','producer_replay_uniqueness','independent_attestation','release_candidate_approval'))]


def _factory(parent,stage,verified_at):
    parent_rows={row['control_id']:row for row in parent['control_assurance']['controls']}
    def present(mapping,control,assessment,typed,at):
        if control['control_id'] not in consolidated_l1.STAGING_CONTROLS:
            row=deepcopy(next(item for item in parent_rows[control['control_id']]['evidence'] if item['status']=='present'))
            row['evidence_refs']=['measured:'+ref for ref in row['evidence_refs']]
            if 'typed_result_pointer' in row:row['typed_result_pointer']='/measured_result'+row['typed_result_pointer']
            return row
        policy=measured.evidence_trust.load_freshness_policy(assurance.POLICY_PATH,mapping['freshness_policy'])
        fresh=measured.evidence_trust.evaluate_freshness(policy,produced_at=stage['deployment']['finished_at'],evaluated_at=verified_at,subject_bound=None)
        if policy['evaluation_mode']=='release_candidate_bound':fresh.update(result='not_evaluated',reason='Staging-only approval is not exact release-candidate approval.')
        trust=[{'id':name,'result':'pass' if name in ('subject_identity_complete','content_digest_verified') else 'not_evaluated','evidence_refs':list(control['evidence_refs']) if name in ('subject_identity_complete','content_digest_verified') else []} for name in measured.evidence_trust.CHECK_IDS]
        trust=[fresh if row['id']=='freshness_evaluated' else row for row in trust]
        level=measured._derive_level(trust)
        return {'evidence_type':mapping['evidence_type'],'status':'present','required':True,'evidence_refs':list(control['evidence_refs']),
            'effective_level':level,'content_integrity':'pass','provenance':'not_evaluated',
            'freshness':assurance._freshness_projection(fresh,policy,verified_at),'replay':'not_evaluated','custody':'not_evaluated','attestation':'not_evaluated'}
    return present


def assess_consolidation(inputs_by_role, measured_result, context, *, expected_binding=None, verified_at,
                         small_byte_budget=measured.DEFAULT_SMALL_BUDGET,cancelled=lambda:False):
    binding=prepare_consolidation(inputs_by_role,measured_result,context,small_byte_budget=small_byte_budget,cancelled=cancelled)
    if expected_binding is not None and expected_binding!=binding:_fault('binding_changed')
    parent,frozen=_admit(inputs_by_role,measured_result,context,small_byte_budget)
    try:
        raw={role:measured._verify_original(inputs_by_role[role],frozen['roles'][role],keep=True,cancelled=cancelled) for role in sorted(ORIGINAL_ROLES)}
        for role,facts in frozen['roles'].items():
            scm=facts['custody'].get('source_facts')
            if scm is not None:
                blob=hashlib.sha1(b'blob '+str(len(raw[role])).encode()+b'\0'+raw[role],usedforsecurity=False).hexdigest()
                if scm.get('git_blob_sha1')!=blob:_fault('scm_blob_mismatch')
        stage=staging_facts(raw,parent['measured_assessment'],evidence_commit=frozen['evidence_source']['commit'],verified_at=verified_at)
        compose_source=frozen['roles']['compose']['custody'].get('source_facts',{})
        stage['compose']['captured_source_commit']=compose_source.get('commit')
        stage['compose']['deployed_commit_membership']=('same_captured_commit' if compose_source.get('commit')==parent['measured_assessment']['run']['commit'] else 'not_evaluated')
        # The producer revision of a CI archive is not a Git commit of the
        # evidence files. Preserve the actual authenticated acquisition kind.
        stage.pop('evidence_repository')
        stage['evidence_source']=deepcopy(frozen['evidence_source'])
        technical=consolidated_l1.build_consolidated_core(parent['measured_assessment'],stage)
        core=assurance.build_consolidated_assurance_core(technical,[],verified_at=verified_at,present_item_factory=_factory(parent,stage,verified_at))
        _cancel(cancelled)
        if prepare_consolidation(inputs_by_role,parent,frozen,small_byte_budget=small_byte_budget,cancelled=cancelled)!=binding:_fault('binding_changed')
        result={'schema_version':1,'result_type':'axiom-consolidated-l1-assurance','profile':PROFILE,
            'repository':frozen['repository'],'verified_at':verified_at,'measured_result':parent,
            'technical_consolidation':technical,'staging_result':stage,
            'control_assurance':{'profile':assurance.PROFILE_ID,'source_assessment':{'result_pointer':'/technical_consolidation',
                'measured_source':frozen['measured_source'],'original_receipts':{role:row['reference'] for role,row in frozen['roles'].items()}},**core},
            'originals':frozen['roles'],'confidence':{'qualification':'technical_candidate','checks':_checks(stage)},
            'scope_unknowns':['approval_actor_authority','actual_target_execution','build_config_to_runtime_transport_equivalence',
                'producer_provenance','producer_replay_uniqueness','independent_attestation','production_operating_scope'],
            'coverage':{'staging_original_count':13,'compose_original_count':1,'technical_controls':len(technical['controls']),
                'assurance_rows':len(core['controls']),'all_selected_originals_verified':True,'supplemented_controls':sorted(consolidated_l1.STAGING_CONTROLS)},
            'binding':binding,'enforcement':'report-only','official_compliance_result':False,'production_approval':False,
            'risk_acceptance':False,'governance_acceptance':False,'blocking_authorized':False}
        result['result_digest']=digest(result)
        Draft202012Validator(_schema(),format_checker=FormatChecker()).validate(result)
        return {'consolidated_result':result,'official_compliance_result':False,'production_approval':False,
            'risk_acceptance':False,'governance_acceptance':False,'blocking_authorized':False}
    except (JobCancelled,RuntimeFault):raise
    except (ValidationError,ValueError,TypeError,KeyError,AttributeError,OSError,UnicodeError,RecursionError,yaml.YAMLError):
        _fault('evidence_invalid',400)


def _loaded_matches():
    for name in CODE_FILES:
        if name in measured.CODE_FILES:continue  # Reviewed parent guard includes the intentional V1 registry proxy.
        module=importlib.import_module(name.removeprefix('scripts/').removesuffix('.py').replace('/','.'))
        if not measured.scanner._loaded_matches_source(module,_read(name)):return False
    return True


_LOADED_MATCHES=_loaded_matches()
