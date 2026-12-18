"""Durable exact-parent/receipt staging consolidation; no request authority."""
from __future__ import annotations
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import re

from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, label, repository_identity
from .crypto import canonical_bytes
from . import measured_jobs, provider_fact_jobs
from .originals import PROFILE as STREAM_PROFILE

KIND='assess_consolidated'
PROFILE='ha-cpswms-l1-staging-consolidated-v1'
PUBLIC_FIELDS=frozenset(('profile','measured_job_id','staging_originals','compose_original'))
PREPARED_FIELDS=frozenset(('input_binding','domain_binding'))
LEGACY_PROFILE='axiom-evidence-v1'
COMPOSE_PATH='deployment/staging/compose.yml'


def _fail(code,status=409):raise RuntimeFault('consolidated_job_'+code,status)


def _same(left,right):return canonical_json(left)==canonical_json(right)


def _cancel(application,cancelled):
    application.assert_operating_lease()
    if cancelled():raise JobCancelled(cleanup_confirmed=True)


def _request(payload,*,prepared=False):
    from .consolidated_assurance import STAGING_ROLES
    if (type(payload) is not dict or set(payload)!=(PUBLIC_FIELDS|PREPARED_FIELDS if prepared else PUBLIC_FIELDS)
            or payload.get('profile')!=PROFILE or type(payload.get('measured_job_id')) is not str
            or not re.fullmatch('job_[a-f0-9]{32}',payload['measured_job_id'])
            or type(payload.get('staging_originals')) is not dict or set(payload['staging_originals'])!=STAGING_ROLES):
        _fail('request_invalid',400)
    for value in [*payload['staging_originals'].values(),payload['compose_original']]:measured_jobs._reference(value)


def _parent(application,repo,identifier,kind):
    row=application.jobs.get(identifier)
    if row['repository_id']!=repo or row['kind']!=kind or row['state']!='succeeded':_fail('parent_invalid')
    return row


def _receipt(application,repo,reference):return measured_jobs._receipt(application,repo,reference)


def _receipt_digest(receipt):return measured_jobs._receipt_digest(receipt)


def _measured_parent(application,repo,identifier,*,cancelled=None,verify_originals=True,check=None,joined_parent=False,historical_memo=None):
    parent=_parent(application,repo,identifier,'assess_measured')
    check=check if check is not None else (None if cancelled is None else lambda:_cancel(application,cancelled))
    from .assurance_links import MEASURED as JOINED_MEASURED
    joined = joined_parent and parent['payload'].get('profile') == JOINED_MEASURED
    if joined:
        from . import assurance_join_jobs, assurance_history, assurance_history_jobs
        if historical_memo is None:
            assurance_join_jobs.validate_snapshot(application, parent)
        else:
            view = historical_memo.get(('authenticated_history_view', id(application.jobs.store)))
            if type(view) is not assurance_history.HistoryView: _fail('authenticated_parent_history_required',503)
            entry = assurance_history.find_publication(view,parent['id'])
            if entry is None: _fail('joined_parent_publication_required',503)
            assurance_history_jobs.validate_entry_children(application,entry,historical_memo,check)
            assurance_join_jobs.require_validated_job(application,parent,entry,historical_memo)
    else:
        measured_jobs.validate_snapshot(application,parent,verify_originals=verify_originals,check=check,
                                        fresh_parent=cancelled is not None)
    if check is not None:check()
    value=parent['result'];raw,receipt=application.evidence.get(repo,value['assessment_evidence_id'])
    if check is not None:check()
    if (raw!=canonical_bytes(value['assessment']) or receipt['content_digest']!=value['assessment_content_digest']
            or value.get('derivation_authorized') is not False or value.get('blocking_authorized') is not False):
        _fail('measured_result_invalid')
    assessment=value['assessment']
    if (set(assessment)!={'measured_result','governance_acceptance','blocking_authorized','official_compliance_result','production_approval','risk_acceptance'}
            or any(assessment[key] is not False for key in assessment if key!='measured_result')):_fail('measured_result_invalid')
    facts={'job_id':parent['id'],'result_digest':digest(value),'evidence_id':receipt['id'],
        'content_digest':receipt['content_digest'],'receipt_digest':_receipt_digest(receipt),'verification':receipt['verification']}
    inner = assessment['measured_result']
    return (inner['base_result'] if joined else inner),facts


def _acquisition(application,repo,receipt,reference,role,parents,cancelled):
    metadata=receipt['metadata']
    if metadata.get('origin')=='scm_source_acquisition':
        parent=_parent(application,repo,metadata.get('capture_job_id'),provider_fact_jobs.SCM_KIND)
        if parent['id'] not in parents:provider_fact_jobs.validate_snapshot(application,parent)
        result=parent['result'];source=result['source_facts']
        if (reference!=result['original_reference'] or metadata!=provider_fact_jobs.metadata(parent,source_facts=source)
                or provider_fact_jobs.receipt_projection(receipt)!={key:result[key] for key in ('original_reference','content_digest','sha256','size_bytes','receipt_digest')}
                or source['repository_id']!=repo):_fail('scm_parent_binding_invalid')
        parents[parent['id']]=digest(result)
        return {'origin':'scm_source_acquisition','capture_job_id':parent['id'],
                'capture_result_digest':digest(result),'source_facts':source}
    if role=='compose':_fail('compose_scm_source_required')
    if metadata.get('origin') not in ('ci_artifact_acquisition','ci_artifact_acquisition_stream'):_fail('provider_original_required')
    member=metadata.get('member')
    if type(member) is not str or not (member==role or member.endswith('/'+role)):_fail('ci_member_role_invalid')
    # Reviewed common CI custody verifier checks original archive, exact member,
    # immutable capture result and all native provider selector dimensions.
    custody=measured_jobs._role_custody(application,repo,receipt,reference,'staging/'+member,parents,cancelled)
    return custody


def _bundle_source(role,custody):
    if custody.get('origin')=='scm_source_acquisition':
        source=custody['source_facts'];path=source['path']
        if not path.endswith('/'+role):_fail('scm_role_path_invalid')
        prefix=path[:-len(role)]
        if not re.fullmatch(r'deployment/staging/evidence/[A-Za-z0-9._-]+/',prefix):_fail('scm_evidence_prefix_invalid')
        return {'kind':'scm_commit','commit':source['commit'],'binding':{'prefix':prefix,'repository_id':source['repository_id']}}
    member=custody['member'];ci=custody['ci'];artifact=custody['artifact']
    return {'kind':'ci_archive','commit':ci['revision'],'binding':{
        'ci':{key:ci.get(key) for key in ('provider','instance','native_id','path','run_id','attempt','revision')},
        'artifact_id':artifact['id'],'archive_sha256':custody['archive_sha256'],'member_prefix':member[:-len(role)]}}


def _budget(application):return getattr(application,'measured_small_byte_budget',64*1024**2)


def _input(application,repo,reference,facts,cancelled):
    from .measured_assurance import OriginalInput
    @contextmanager
    def reader():
        _cancel(application,cancelled)
        if reference['profile']==STREAM_PROFILE:
            with application.originals.open_verified(repo,reference['id'],check=lambda:_cancel(application,cancelled)) as original:
                yield original.stream
        else:
            raw,_=application.evidence.get(repo,reference['id'])
            with io.BytesIO(raw) as stream:yield stream
    return OriginalInput(facts,open_reader=reader)


def _load(application,repo,payload,cancelled,*,read=True,verify_parent=True,check=None,joined_parent=False,historical_memo=None):
    repository=application.jobs.repository(repo)
    if repository_identity(repository)[0]!=repo:_fail('repository_mismatch')
    parent,parent_facts=_measured_parent(application,repo,payload['measured_job_id'],
        cancelled=cancelled if read else None,verify_originals=verify_parent,check=check,joined_parent=joined_parent,historical_memo=historical_memo)
    refs={**payload['staging_originals'],'compose':payload['compose_original']}
    parents={payload['measured_job_id']:parent_facts['result_digest']};roles={};inputs={};source=None;total=0
    for role,reference in sorted(refs.items()):
        if read:_cancel(application,cancelled)
        elif cancelled():raise JobCancelled(cleanup_confirmed=True)
        receipt=_receipt(application,repo,reference);facts=measured_jobs._projection(receipt,reference)
        if reference['profile']==LEGACY_PROFILE:
            raw,_=application.evidence.get(repo,reference['id']);facts['sha256']=hashlib.sha256(raw).hexdigest()
        total+=facts['size_bytes']
        if read and total>_budget(application):_fail('small_aggregate_budget_exceeded',413)
        facts['custody']=_acquisition(application,repo,receipt,reference,role,parents,cancelled)
        if role=='compose':
            scm=facts['custody'].get('source_facts',{})
            if scm.get('path')!=COMPOSE_PATH:_fail('compose_subject_binding_invalid')
            # Hash-equal compose bytes may be captured at a later evidence commit.
            # Exact deployed-commit membership is a separate confidence dimension.
        else:
            observed=_bundle_source(role,facts['custody'])
            if source is not None and not _same(source,observed):_fail('bundle_source_mismatch')
            source=observed
        roles[role]=facts
        if read:inputs[role]=_input(application,repo,reference,facts,cancelled)
    context={'repository':repository,'measured_source':parent_facts,'roles':roles,'evidence_source':source}
    stable={'profile':payload['profile'],'repository_id':repo,'measured_source':{k:v for k,v in parent_facts.items() if k!='verification'},
        'parents':parents,'evidence_source':source,'roles':{role:{k:v for k,v in facts.items() if k!='verification'} for role,facts in roles.items()}}
    if verify_parent:
        # A retained CI archive is part of the actual custody parent graph,
        # even when its independently stored members are still intact. Prepare
        # binds metadata only; workers authenticate each distinct archive before
        # domain evaluation/publication, using the same raising abort checkpoint.
        closure=list(refs.values()) if not read else []
        closure.extend(facts['custody']['archive_reference'] for facts in roles.values()
            if facts['custody'].get('archive_reference') is not None)
        checkpoint=(lambda:_cancel(application,cancelled)) if read else (check or cancelled)
        seen=set()
        for reference in closure:
            if reference['profile']==STREAM_PROFILE and reference['id'] not in seen:
                application.originals.verify_closure(repo,reference['id'],check=checkpoint);seen.add(reference['id'])
    return inputs,parent,context,digest(stable)


def prepare(application,repository_id,payload,*,actor=None):
    _request(payload)
    if actor is None:_fail('actor_required',403)
    label(actor,maximum=1024,code='consolidated_actor_invalid')
    inputs,parent,context,binding=_load(application,repository_id,payload,lambda:False,verify_parent=False)
    from .consolidated_assurance import prepare_consolidation
    domain=prepare_consolidation(inputs,parent,context,small_byte_budget=_budget(application))
    return {**deepcopy(payload),'input_binding':binding,'domain_binding':domain}


def _metadata(job):
    return {'origin':'consolidated_assurance','assessment_job_id':job['id'],'profile':PROFILE,
        'input_binding':job['payload']['input_binding'],'domain_binding':job['payload']['domain_binding']}


def execute(application,job,cancelled):
    _request(job['payload'],prepared=True)
    actual=application.jobs.get(job['id'])
    if (actual['kind']!=KIND or actual['state'] not in ('running','cancellation_requested')
            or any(not _same(actual[key],job[key]) for key in ('id','kind','repository_id','actor','payload'))):_fail('worker_context_changed')
    authority,guard=getattr(application,'authorize',None),getattr(cancelled,'publication_guard',None)
    if not callable(authority) or not callable(guard):_fail('live_authority_or_fence_required',503)
    _cancel(application,cancelled);authority(job)
    inputs,parent,context,binding=_load(application,job['repository_id'],job['payload'],cancelled)
    if binding!=job['payload']['input_binding']:_fail('input_changed')
    from .consolidated_assurance import assess_consolidation
    result=assess_consolidation(inputs,parent,context,expected_binding=job['payload']['domain_binding'],
        verified_at=datetime.now(timezone.utc).isoformat(),small_byte_budget=_budget(application),cancelled=cancelled)
    _cancel(application,cancelled);authority(job)
    with guard():
        _cancel(application,cancelled);authority(job)
        receipt=application.evidence.put(job['repository_id'],canonical_bytes(result),_metadata(job))
    return {'assessment':result,'assessment_evidence_id':receipt['id'],'assessment_content_digest':receipt['content_digest'],
        'derivation_authorized':False,'blocking_authorized':False}


def validate_snapshot(application,job,*,verify_originals=True,check=None):
    """Immutable historical closure without new models, grants or date rules."""
    if type(verify_originals) is not bool or check is not None and not callable(check):_fail('closure_options_invalid',503)
    def checkpoint():
        if check is not None and check():raise JobCancelled(cleanup_confirmed=True)
        return False
    checkpoint()
    if job['kind']!=KIND:_fail('snapshot_kind_invalid')
    _request(job['payload'],prepared=True)
    _,_,_,binding=_load(application,job['repository_id'],job['payload'],checkpoint,read=False,
        verify_parent=verify_originals,check=checkpoint)
    if binding!=job['payload']['input_binding']:_fail('historical_input_binding_mismatch')
    if job['state']=='succeeded':
        checkpoint()
        result=job['result'];raw,receipt=application.evidence.get(job['repository_id'],result['assessment_evidence_id'])
        checkpoint()
        if (raw!=canonical_bytes(result['assessment']) or receipt['metadata']!=_metadata(job)
                or receipt['content_digest']!=result['assessment_content_digest']):_fail('historical_result_binding_mismatch')
