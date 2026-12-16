"""Bounded provider facts, retained separately from normalized CI status.

Only trusted adapters read these API resources. Missing provider fields remain
missing; raw run facts neither attest a tested checkout nor approve governance.
Signed storage URLs and credentials are never part of the persisted projection.
"""
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from urllib.parse import quote

from .contracts import JobCancelled, RuntimeFault, canonical_json

MAX_FACT_BYTES = 4 * 1024 * 1024


def _project(value, fields):
    if type(value) is not dict:
        raise RuntimeFault('ci_profile_facts_invalid', 502)
    return {key: deepcopy(value[key]) for key in fields if key in value}


def _bounded(value):
    try:
        raw=canonical_json(value).encode('utf-8')
    except (ValueError,TypeError,RecursionError):
        raise RuntimeFault('ci_profile_facts_invalid',502) from None
    if len(raw)>MAX_FACT_BYTES:
        raise RuntimeFault('ci_profile_facts_byte_limit',413)
    return value


def github_facts(adapter, profile, selector, *, cancelled):
    from .ci_providers import ReadClient, _native_id
    before=adapter.catalog(profile,selector,cancelled=cancelled)
    client=ReadClient(profile,adapter.transport,cancelled,github=True)
    route='/repos/'+'/'.join(quote(part,safe='') for part in profile['path'].split('/'))
    run=client.get(route+'/actions/runs/'+selector['run_id']+'/attempts/'+str(selector['attempt']))
    if (_native_id(run.get('id'))!=selector['run_id'] or run.get('run_attempt')!=selector['attempt']
            or type(run.get('run_attempt')) is not int or run.get('head_sha')!=selector['revision']
            or _native_id(run.get('repository',{}).get('id'))!=profile['native_id']
            or run.get('repository',{}).get('full_name')!=profile['path']):
        raise RuntimeFault('ci_profile_facts_context_mismatch',409)
    projected=_project(run,('id','run_attempt','head_sha','head_branch','event','path','name','status','conclusion',
        'created_at','updated_at','run_started_at','referenced_workflows'))
    if 'workflow_id' in run:
        if type(run['workflow_id']) is not int or run['workflow_id'] <= 0:
            raise RuntimeFault('ci_profile_facts_invalid', 502)
        projected['workflow_id'] = run['workflow_id']
    for key in ('repository','head_repository'):
        if key in run and run[key] is not None:
            projected[key]=_project(run[key],('id','full_name','default_branch'))
    if 'referenced_workflows' in projected:
        rows=projected['referenced_workflows']
        if type(rows) is not list or len(rows)>256:
            raise RuntimeFault('ci_profile_facts_invalid',502)
        projected['referenced_workflows']=[_project(row,('path','ref','sha')) for row in rows]
    artifacts=[]
    observed={row.id:row for row in before.artifacts}
    for row in client.pages(route+'/actions/runs/'+selector['run_id']+'/artifacts',field='artifacts'):
        identity=_native_id(row.get('id')); known=observed.get(identity)
        bound=row.get('workflow_run',{})
        if (known is None or _native_id(bound.get('id'))!=selector['run_id']
                or _native_id(bound.get('repository_id'))!=profile['native_id']
                or bound.get('head_sha')!=selector['revision'] or row.get('name')!=known.name
                or row.get('expired')!=known.expired or row.get('digest')!=known.digest):
            raise RuntimeFault('ci_profile_facts_context_mismatch',409)
        value=_project(row,('id','name','expired','digest','size_in_bytes','created_at','updated_at'))
        value['workflow_run']=_project(bound,('id','repository_id','head_repository_id','head_branch','head_sha'))
        artifacts.append(value)
    if len(artifacts)!=len(observed) or len({_native_id(row['id']) for row in artifacts})!=len(artifacts):
        raise RuntimeFault('ci_profile_facts_context_mismatch',409)
    after=adapter.catalog(profile,selector,cancelled=cancelled)
    if before!=after:
        raise RuntimeFault('ci_profile_facts_changed',409)
    if cancelled():raise JobCancelled(cleanup_confirmed=True)
    return _bounded({'schema_version':1,'profile':'github-actions-run-facts-v1','ci':asdict(before.observation),
        'run':projected,'artifacts':artifacts,'jobs':[asdict(row) for row in before.jobs],
        'captured_at':datetime.now(timezone.utc).isoformat(),'tested_checkout':'not_verified',
        'artifact_job':'unavailable','artifact_attempt':'unavailable','producer_attestation':'not_verified',
        'governance_assessment':False,'blocking_authorized':False})


def gitlab_facts(adapter, profile, selector, *, cancelled):
    from .ci_providers import ReadClient, _native_id
    before=adapter.catalog(profile,selector,cancelled=cancelled)
    client=ReadClient(profile,adapter.transport,cancelled)
    route='/projects/'+quote(profile['native_id'],safe='')
    run=client.get(route+'/pipelines/'+selector['run_id'])
    if (_native_id(run.get('id'))!=selector['run_id'] or _native_id(run.get('project_id'))!=profile['native_id']
            or run.get('sha')!=selector['revision']):
        raise RuntimeFault('ci_profile_facts_context_mismatch',409)
    projected=_project(run,('id','project_id','sha','ref','source','status','created_at','updated_at','started_at','finished_at'))
    artifacts=[];observed={row.id:row for row in before.artifacts}
    for row in client.pages(route+'/pipelines/'+selector['run_id']+'/jobs?include_retried=true'):
        identity=_native_id(row.get('id'))
        known=observed.get(identity)
        if known is None:continue
        pipeline=row.get('pipeline',{})
        if (_native_id(pipeline.get('id'))!=selector['run_id'] or row.get('commit',{}).get('id')!=selector['revision']):
            raise RuntimeFault('ci_profile_facts_context_mismatch',409)
        value=_project(row,('id','name','status','ref','created_at','started_at','finished_at','artifacts_expire_at'))
        value['pipeline']=_project(pipeline,('id','project_id','sha','ref','status'))
        value['commit']=_project(row['commit'],('id',))
        value['artifacts_file']=_project(row.get('artifacts_file',{}),('filename','size'))
        artifacts.append(value)
    if len(artifacts)!=len(observed):raise RuntimeFault('ci_profile_facts_context_mismatch',409)
    after=adapter.catalog(profile,selector,cancelled=cancelled)
    if before!=after:raise RuntimeFault('ci_profile_facts_changed',409)
    if cancelled():raise JobCancelled(cleanup_confirmed=True)
    return _bounded({'schema_version':1,'profile':'gitlab-pipeline-facts-v1','ci':asdict(before.observation),
        'run':projected,'artifacts':artifacts,'jobs':[asdict(row) for row in before.jobs],
        'captured_at':datetime.now(timezone.utc).isoformat(),'source_ref_kind':'not_verified',
        'producer_attestation':'not_verified','governance_assessment':False,'blocking_authorized':False})
