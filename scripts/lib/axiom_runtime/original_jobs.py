"""Durable publication of authenticated original stages; declared input only.

Request bodies carry small stage facts, never paths, bytes, provider claims or
receipt metadata. The finished input stage may outlive cancellation and must be
explicitly reconciled before terminal-only snapshots. Publication uses the live
worker's nonserializable claim fence after full original authentication.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import re

from .contracts import JobCancelled, RuntimeFault, digest
from .crypto import canonical_bytes
from .originals import PROFILE

KIND='import_original'
_FACTS={'staged_id','reference','size_bytes','content_digest','sha256','actor','idempotency_key','stage_digest'}


def _same(left,right):return canonical_bytes(left)==canonical_bytes(right)


def _request(payload):
    if type(payload) is not dict or set(payload)!={'staged_facts'}:_fail('request_invalid',400)
    facts=payload['staged_facts']
    if (type(facts) is not dict or set(facts)!=_FACTS
            or type(facts['staged_id']) is not str or not re.fullmatch('[a-f0-9]{32}',facts['staged_id'])
            or facts['reference']!={'profile':PROFILE,'id':facts['staged_id']}
            or type(facts['size_bytes']) is not int or facts['size_bytes']<0
            or type(facts['content_digest']) is not dict or set(facts['content_digest'])!={'algorithm','value'}
            or facts['content_digest']['algorithm']!='sha512'
            or type(facts['content_digest']['value']) is not str or not re.fullmatch('[a-f0-9]{128}',facts['content_digest']['value'])
            or any(type(facts[name]) is not str or not re.fullmatch('[a-f0-9]{'+str(size)+'}',facts[name]) for name,size in [('sha256',64),('stage_digest',128)])
            or any(type(facts[name]) is not str or not facts[name] or len(facts[name])>1024 or any(ord(char)<32 for char in facts[name]) for name in ('actor','idempotency_key'))):
        _fail('stage_facts_invalid',400)
    return facts


def _fail(code,status=409):raise RuntimeFault('original_job_'+code,status)


def _store(application):
    store=getattr(application,'originals',None)
    if store is None:_fail('store_unavailable',503)
    return store


def _existing_stage_or_receipt(application,repository_id,facts):
    originals=_store(application)
    try:actual=originals.staged_facts(repository_id,facts['staged_id'])
    except RuntimeFault as error:
        if error.code!='original_stage_not_found':raise
        receipt=originals.get_receipt(repository_id,facts['staged_id'])
        metadata=receipt['metadata']
        if (set(metadata)!={'origin','import_job_id','actor','authority'} or metadata['origin']!='original_intake'
                or metadata['actor']!=facts['actor'] or metadata['authority']!='declared_input'
                or type(metadata['import_job_id']) is not str or not re.fullmatch('job_[a-f0-9]{32}',metadata['import_job_id'])):
            _fail('published_context_mismatch')
        actual=receipt['stage_facts']
    if not _same(actual,facts):_fail('stage_changed')


def prepare(application,repository_id,payload,*,actor,idempotency_key):
    facts=_request(payload)
    application.jobs.repository(repository_id)
    if actor is None or idempotency_key is None:_fail('server_binding_required',400)
    if facts['actor']!=actor:_fail('actor_mismatch',403)
    if facts['idempotency_key']!=idempotency_key:_fail('idempotency_mismatch')
    _existing_stage_or_receipt(application,repository_id,facts)
    return json.loads(canonical_bytes(payload))


def _metadata(job):
    return {'origin':'original_intake','import_job_id':job['id'],'actor':job['actor'],'authority':'declared_input'}


def _result(receipt):
    stable={key:value for key,value in receipt.items() if key!='verification'}
    return {'original_reference':{'profile':PROFILE,'id':receipt['id']},
        'content_digest':receipt['content_digest'],'sha256':receipt['sha256'],'size_bytes':receipt['size_bytes'],
        'receipt_digest':digest(stable),'authority':'declared_input',
        'derivation_authorized':False,'blocking_authorized':False}


def _job_binding(application,job,facts):
    current=application.jobs.get(job['id'])
    if any(not _same(current[key],job[key]) for key in ('id','kind','repository_id','actor','payload')):_fail('context_changed')
    if job['kind']!=KIND or facts['actor']!=job['actor']:_fail('actor_mismatch',403)
    # The public DTO intentionally excludes this authenticated header claim.
    # Read it once before the body pass/fence, never through a nested transaction.
    with application.jobs.store.transaction(write=False) as session:
        row=session.execute('SELECT idempotency_key FROM axiom_runtime_jobs WHERE id=?',(job['id'],)).fetchone()
        if row is None or row['idempotency_key']!=facts['idempotency_key']:_fail('idempotency_mismatch')
    return current


def execute(application,job,cancelled):
    facts=_request(job['payload']);current=_job_binding(application,job,facts)
    if current['state'] not in ('running','cancellation_requested'):_fail('not_running')
    authority=getattr(application,'authorize',None)
    guard=getattr(cancelled,'publication_guard',None)
    if not callable(authority) or not callable(guard):_fail('live_authority_or_fence_required',503)
    def checkpoint():
        application.assert_operating_lease()
        if cancelled():raise JobCancelled(cleanup_confirmed=True)
    checkpoint();authority(job)
    @contextmanager
    def publication_guard():
        # OriginalStore reaches this only after its complete body/tag/hash pass.
        checkpoint();authority(job)
        with guard():
            checkpoint();authority(job)
            yield
    receipt=_store(application).publish_staged(job['repository_id'],facts['staged_id'],_metadata(job),
        expectedfacts=facts,check=checkpoint,publish_guard=publication_guard)
    return _result(receipt)


def validate_snapshot(application,job):
    """Historical successful-original closure; no live grants or new assessment."""
    if job['kind']!=KIND or job['state']!='succeeded':return
    facts=_request(job['payload']);_job_binding(application,job,facts)
    receipt=_store(application).verify_closure(job['repository_id'],facts['staged_id'])
    if (not _same(receipt['stage_facts'],facts) or not _same(receipt['metadata'],_metadata(job))
            or not _same(job['result'],_result(receipt))):_fail('historical_binding_mismatch')
