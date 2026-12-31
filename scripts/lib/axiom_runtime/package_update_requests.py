"""B request projection through an actor-bound, kernel-owned capability."""
from abc import ABC, abstractmethod
from contextlib import contextmanager
from copy import deepcopy
import re

from lib import package_update_work as work
from .original_intake import restage_retained


class VerifiedUpdateContext(ABC):
    """Internal interface, not proof by itself; the kernel implements live checks.

    No JSON request may construct/select this object. Submission, durable intent
    and replacement-link recovery remain the kernel's responsibility.
    """
    @property
    @abstractmethod
    def dependency_map(self): pass
    @abstractmethod
    def authorize_old_job(self, job_id, actor): pass
    @abstractmethod
    def target_identity(self): pass
    @abstractmethod
    def submit_replacement(self, old_job_id, public_request, new_key, dependency_map): pass


def _reference_key(row):
    if row['kind']=='original': return 'original:'+row['profile']+':'+row['id']
    return row['kind']+':'+row['id']


def _map_reference(application, repo, row, target):
    if type(target) is not dict or target.get('kind')!=row['kind']: work.fail('dependency_map_invalid')
    allowed={'kind','id','profile'} if row['kind']=='original' else {'kind','id'}
    if set(target)!=allowed:work.fail('dependency_map_invalid')
    identifier=target['id']
    if row['kind']=='job':
        if not work._job_id(identifier):work.fail('dependency_map_invalid')
        parent=application.jobs.get(identifier)
        if parent['repository_id']!=repo or parent['state']!='succeeded':work.fail('replacement_parent_invalid')
        return identifier
    if type(identifier) is not str or not re.fullmatch('[a-f0-9]{32}',identifier):work.fail('dependency_map_invalid')
    if row['kind']=='evidence':
        application.evidence.get(repo,identifier)
        return identifier
    if row['kind']=='original':
        profile=target['profile']
        if profile=='axiom-original-stream-v1':application.originals.get_receipt(repo,identifier)
        elif profile=='axiom-evidence-v1':application.evidence.get(repo,identifier)
        else:work.fail('dependency_map_invalid')
        return {'profile':profile,'id':identifier}
    work.fail('dependency_map_invalid')


def prepare_replacement(application, old_job_id, actor, idempotency_key, *, update_context):
    """Return the kernel submission result, never hand out enriched B payloads."""
    if not isinstance(update_context,VerifiedUpdateContext):work.fail('verified_context_required',403)
    if (not work._job_id(old_job_id) or type(actor) is not str or not actor
            or type(idempotency_key) is not str or not 1<=len(idempotency_key)<=128
            or any(ord(v)<33 or ord(v)>126 for v in idempotency_key)):
        work.fail('replacement_request_invalid',400)
    target=update_context.target_identity()
    if (type(target) is not dict or set(target)!={'update_id','release_id'}
            or type(target['update_id']) is not str or not re.fullmatch('[a-f0-9]{32}',target['update_id'])
            or type(target['release_id']) is not str or not re.fullmatch('[a-f0-9]{128}',target['release_id'])):
        work.fail('target_identity_invalid')
    job=update_context.authorize_old_job(old_job_id,actor)
    if type(job) is not dict or job.get('id')!=old_job_id:work.fail('source_job_invalid')
    expected={k:deepcopy(job[k]) for k in ('id','repository_id','kind','payload','actor','attempt','state')}
    source_markers={k:deepcopy(job.get(k)) for k in ('_update_source_state','_update_disposition')}
    def checkpoint():
        application.assert_operating_lease()
        current=update_context.authorize_old_job(old_job_id,actor)
        actual=application.jobs.get(old_job_id)
        if (update_context.target_identity()!=target or any(current.get(k)!=v or actual.get(k)!=v for k,v in expected.items())
                or any(current.get(k)!=v for k,v in source_markers.items())):
            work.fail('source_job_changed')
    checkpoint()
    if job.get('idempotency_key')==idempotency_key:work.fail('new_operation_key_required')
    source_state=job.get('_update_source_state',job['state'])
    projected_job={**job,'state':source_state}
    projection=work.project_request(projected_job)
    if job.get('_update_disposition',projection['disposition'])!=projection['disposition']:
        work.fail('source_disposition_invalid')
    if source_state!=job['state']:
        projection.update(state=job['state'],source_state=source_state)
        work.validate_disposition(projection)
    if projection['disposition'] in ('retained_history','held_unknown','refused'):
        return work.public_work(projection)
    mapping=deepcopy(update_context.dependency_map)
    if type(mapping) is not dict or len(mapping)>256:work.fail('dependency_map_invalid')
    request=deepcopy(projection['public_request']);repo=job['repository_id']
    for row in projection['dependencies']:
        if row['kind']=='stage':continue
        key=_reference_key(row)
        if key not in mapping:continue
        checkpoint();value=_map_reference(application,repo,row,mapping[key]);path=row['field']
        if len(path)==1:request['payload'][path[0]]=value
        else:request['payload'][path[0]][path[1]]=value
    if projection['disposition']=='input_revision':
        # A verified dependency replacement is explicit new input, not a rewrite
        # of the old portable context. Without it retain the held requirement.
        if 'evidence:'+job['payload']['evidence_id'] not in mapping:return work.public_work(projection)
    if projection['disposition']=='restage_required':
        facts=job['payload']['staged_facts'];key='stage:'+facts['staged_id']
        if key in mapping:
            target_stage=mapping[key]
            if type(target_stage) is not dict or set(target_stage)!={'kind','id','staged_facts','linkage'} or target_stage['kind']!='stage':
                work.fail('stage_mapping_invalid')
            fresh=target_stage['staged_facts'];link=target_stage['linkage']
            if (type(fresh) is not dict or type(link) is not dict or fresh.get('staged_id')!=target_stage['id'] or fresh.get('actor')!=actor
                    or fresh.get('idempotency_key')!=idempotency_key
                    or link.get('source_stage_id')!=facts['staged_id'] or link.get('source_stage_digest')!=facts['stage_digest']
                    or link.get('source_content_digest')!=facts['content_digest']
                    or link.get('fresh_stage_id')!=fresh['staged_id'] or link.get('fresh_stage_digest')!=fresh['stage_digest']):
                work.fail('stage_mapping_invalid')
            current_old=application.originals.staged_facts(repo,facts['staged_id'])
            private=application.originals._load_stage(repo,fresh['staged_id'],'.stage')
            parent={k:link[k] for k in ('source_stage_id','source_stage_digest','source_content_digest')}
            if current_old!=facts or private.get('retained_stage')!=parent:work.fail('stage_mapping_invalid')
            from .original_jobs import prepare
            prepare(application,repo,{'staged_facts':fresh},actor=actor,idempotency_key=idempotency_key)
        else:
            @contextmanager
            def fence():
                checkpoint();yield;checkpoint()
            staged=restage_retained(application,repo,facts['staged_id'],expected_stage_digest=facts['stage_digest'],
                actor=actor,new_idempotency_key=idempotency_key,check=checkpoint,publish_guard=fence)
            fresh=staged['staged_facts'];mapping[key]={'kind':'stage','id':fresh['staged_id'],**staged}
        request['payload']={'staged_facts':fresh}
    checkpoint()
    # The capability performs fresh B prepare_submission and exact submit/link
    # reconciliation. Passing an A server-prepared payload here is forbidden.
    return update_context.submit_replacement(old_job_id,request,idempotency_key,mapping)
