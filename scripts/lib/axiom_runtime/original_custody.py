"""Trusted acquisition retention with job/slot idempotence and physical custody.

Only server composition supplies metadata, slot and a seekable binary reader.
Every reuse checks the current reader and the retained original physically.
Identical content in another job/slot never imports that receipt's authority.
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import partial
import hashlib
import json
import re

from .contracts import JobCancelled, RuntimeFault, digest
from .crypto import canonical_bytes
from .originals import CHUNK_BYTES, MAX_RECEIPT_BYTES


def _fail(code,status=409):raise RuntimeFault('original_custody_'+code,status)


def _same(left,right):return canonical_bytes(left)==canonical_bytes(right)


def custody_key(job_id,slot):
    if (type(job_id) is not str or not re.fullmatch('job_[a-f0-9]{32}',job_id)
            or type(slot) is not str or not slot or len(slot)>4096 or any(ord(char)<32 for char in slot)):
        _fail('slot_invalid',400)
    return 'custody-v1:'+digest({'job_id':job_id,'slot':slot})


def _expected(originals,size_bytes,content_digest,sha256,metadata):
    if (type(size_bytes) is not int or not 0<=size_bytes<=originals.max_original_bytes
            or type(content_digest) is not dict or set(content_digest)!={'algorithm','value'}
            or content_digest['algorithm']!='sha512' or type(content_digest['value']) is not str
            or not re.fullmatch('[a-f0-9]{128}',content_digest['value'])
            or type(sha256) is not str or not re.fullmatch('[a-f0-9]{64}',sha256)
            or type(metadata) is not dict):_fail('expected_input_invalid',400)
    encoded=canonical_bytes(metadata)
    if len(encoded)>MAX_RECEIPT_BYTES-16384:_fail('metadata_limit',413)
    return json.loads(encoded)


def _matches(value,size_bytes,content_digest,sha256):
    return (type(value['size_bytes']) is int and value['size_bytes']==size_bytes
        and _same(value['content_digest'],content_digest) and value['sha256']==sha256)


def _read(reader,*,size_bytes,content_digest,sha256,check,sink=None):
    reader.seek(0);total=0;h512=hashlib.sha512();h256=hashlib.sha256()
    while True:
        check();chunk=reader.read(CHUNK_BYTES)
        if type(chunk) is not bytes or len(chunk)>CHUNK_BYTES:_fail('reader_chunk_invalid',400)
        if not chunk:break
        total+=len(chunk)
        if total>size_bytes:_fail('reader_size_mismatch')
        h512.update(chunk);h256.update(chunk)
        if sink is not None:sink(chunk)
    if total!=size_bytes or h512.hexdigest()!=content_digest['value'] or h256.hexdigest()!=sha256:_fail('reader_digest_mismatch')
    check()


def retain_stream(application,job,reader,*,size_bytes,content_digest,sha256,metadata,slot,cancelled):
    originals=getattr(application,'originals',None)
    authority=getattr(application,'authorize',None);baseguard=getattr(cancelled,'publication_guard',None)
    if originals is None or not callable(authority) or not callable(baseguard):_fail('live_authority_or_fence_required',503)
    metadata=_expected(originals,size_bytes,content_digest,sha256,metadata)
    key=custody_key(job['id'],slot)
    current=application.jobs.get(job['id'])
    if (any(not _same(current[field],job[field]) for field in ('id','kind','repository_id','actor','payload'))
            or current['state'] not in ('running','cancellation_requested')):_fail('job_context_changed')
    if not callable(getattr(reader,'read',None)) or not callable(getattr(reader,'seek',None)) or not callable(getattr(reader,'tell',None)):_fail('seekable_reader_required',400)
    try:position=reader.tell();reader.seek(position)
    except (OSError,ValueError,TypeError):_fail('seekable_reader_required',400)
    def checkpoint():
        application.assert_operating_lease()
        if cancelled():raise JobCancelled(cleanup_confirmed=True)
    @contextmanager
    def publication_guard():
        checkpoint();authority(job)
        with baseguard():
            checkpoint();authority(job)
            yield
    try:
        checkpoint();authority(job);repository_id=job['repository_id'];retained=[]
        # functools.wraps copies callback attributes. Never bypass a wrapper's
        # own stop condition by invoking the inner worker directly.
        scan = getattr(cancelled, 'receipt_scan', None)
        if not isinstance(scan, partial) or scan.func is not cancelled:
            scan = cancelled
        for identifier in originals.receipt_ids(repository_id):
            application.assert_operating_lease()
            if scan():raise JobCancelled(cleanup_confirmed=True)
            receipt=originals.get_receipt(repository_id,identifier)
            facts=receipt.get('stage_facts')
            if type(facts) is not dict:_fail('receipt_binding_invalid')
            if facts.get('idempotency_key')!=key:continue
            if (facts.get('actor')!=job['actor'] or not _same(receipt['metadata'],metadata)
                    or not _matches(receipt,size_bytes,content_digest,sha256)):_fail('slot_changed')
            retained.append(receipt)
        if len(retained)>1:_fail('slot_ambiguous')
        if retained:
            _read(reader,size_bytes=size_bytes,content_digest=content_digest,sha256=sha256,check=checkpoint)
            verified=originals.verify_closure(repository_id,retained[0]['id'],check=checkpoint)
            if not _same({key:value for key,value in verified.items() if key!='verification'},
                         {key:value for key,value in retained[0].items() if key!='verification'}):_fail('receipt_changed')
            with publication_guard():return verified
        ready=originals.staged_inputs(repository_id,actor=job['actor'],idempotency_key=key,check=checkpoint)
        if len(ready)>1:_fail('stage_ambiguous')
        if ready:
            facts=ready[0]
            if not _matches(facts,size_bytes,content_digest,sha256):_fail('stage_changed')
            _read(reader,size_bytes=size_bytes,content_digest=content_digest,sha256=sha256,check=checkpoint)
            return originals.publish_staged(repository_id,facts['staged_id'],metadata,expectedfacts=facts,
                check=checkpoint,publish_guard=publication_guard)
        attempt=job['id']+'-'+str(job['attempt'])
        with originals.begin(repository_id,maximum_bytes=size_bytes,expected_size=size_bytes,attempt_id=attempt,
                actor=job['actor'],idempotency_key=key,check=checkpoint,publish_guard=publication_guard) as stage:
            # Check the supplied reader against expected facts before sealing a
            # ready stage, so a failed hash has no durable finished-input claim.
            _read(reader,size_bytes=size_bytes,content_digest=content_digest,sha256=sha256,check=checkpoint,sink=stage.write)
            facts=stage.finish()
            if not _matches(facts,size_bytes,content_digest,sha256):_fail('stage_changed')
            return stage.publish(metadata)
    finally:
        reader.seek(position)
