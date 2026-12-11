"""Shared uncommitted streaming intake; only a worker publishes a receipt.

No local path is accepted here. The CLI alone opens its operator-selected file;
HTTP supplies bounded body chunks. Staging preserves input custody without
claiming completed runtime work, producer provenance or governance approval.
"""
import uuid
from .contracts import RuntimeFault, label


def begin_intake(application, repository_id, *, actor, idempotency_key, expected_size=None):
    application.assert_operating_lease()
    application.jobs.repository(repository_id)
    store = application.originals
    if store is None:
        raise RuntimeFault('original_store_not_configured', 503)
    label(actor, maximum=1024, code='original_actor_required')
    if (type(idempotency_key) is not str or not 1 <= len(idempotency_key) <= 128
            or any(ord(char) < 33 or ord(char) > 126 for char in idempotency_key)):
        raise RuntimeFault('idempotency_key_required')
    if expected_size is not None and (type(expected_size) is not int or not 0 <= expected_size <= store.max_original_bytes):
        raise RuntimeFault('original_content_length_invalid', 413)
    def checkpoint():
        application.assert_operating_lease()
        if application.authorize is not None:
            application.authorize({'kind': 'import_original', 'actor': actor, 'repository_id': repository_id})
    checkpoint()
    return store.begin(repository_id, maximum_bytes=expected_size if expected_size is not None else store.max_original_bytes,
        expected_size=expected_size, attempt_id='upload-' + uuid.uuid4().hex,
        actor=actor, idempotency_key=idempotency_key, check=checkpoint)


def recover_inputs(application, repository_id, *, actor, idempotency_key):
    # Reuse the same authority check as upload without reserving any new space.
    application.assert_operating_lease()
    application.jobs.repository(repository_id)
    store = application.originals
    if store is None: raise RuntimeFault('original_store_not_configured', 503)
    if application.authorize is not None:
        application.authorize({'kind': 'import_original', 'actor': actor, 'repository_id': repository_id})
    return store.staged_inputs(repository_id, actor=actor, idempotency_key=idempotency_key,
                               check=application.assert_operating_lease)


def restage_retained(application,repository_id,staged_id,*,expected_stage_digest,
                     actor,new_idempotency_key,check,publish_guard):
    """Create/recover a new same-owner stage from complete authenticated bytes.

    This is trusted update composition, not a path/old-key/caller-authority API.
    No receipt is published here; failed adoption keeps a recoverable stage.
    """
    import re
    from copy import deepcopy
    from .crypto import canonical_bytes
    from .originals import CHUNK_BYTES
    if (not callable(check) or not callable(publish_guard) or type(expected_stage_digest) is not str
            or not re.fullmatch('[a-f0-9]{128}',expected_stage_digest)):
        raise RuntimeFault('original_restage_contract_invalid',400)
    store=application.originals
    if store is None:raise RuntimeFault('original_store_not_configured',503)
    def checkpoint():
        application.assert_operating_lease()
        if check() is True:raise RuntimeFault('original_restage_cancelled',409)
        if not callable(application.authorize):raise RuntimeFault('original_restage_authority_required',503)
        application.authorize({'kind':'import_original','actor':actor,'repository_id':repository_id})
    checkpoint();application.jobs.repository(repository_id)
    old=store.staged_facts(repository_id,staged_id)
    if old['stage_digest']!=expected_stage_digest:raise RuntimeFault('original_restage_source_changed',409)
    if actor!=old['actor']:raise RuntimeFault('original_restage_owner_required',403)
    if new_idempotency_key==old['idempotency_key']:raise RuntimeFault('original_restage_new_key_required',409)
    label(actor,maximum=1024,code='original_actor_required')
    if (type(new_idempotency_key) is not str or not 1<=len(new_idempotency_key)<=128
            or any(ord(c)<33 or ord(c)>126 for c in new_idempotency_key)):
        raise RuntimeFault('idempotency_key_required')
    parent={'source_stage_id':staged_id,'source_stage_digest':old['stage_digest'],
            'source_content_digest':deepcopy(old['content_digest'])}
    def result(fresh):
        return {'staged_facts':fresh,'linkage':{**deepcopy(parent),'fresh_stage_id':fresh['staged_id'],
                                             'fresh_stage_digest':fresh['stage_digest']}}
    matches=store.staged_inputs(repository_id,actor=actor,idempotency_key=new_idempotency_key,check=checkpoint)
    if matches:
        if len(matches)!=1:raise RuntimeFault('original_restage_key_conflict',409)
        fresh=matches[0];private=store._load_stage(repository_id,fresh['staged_id'],'.stage')
        if (private.get('retained_stage')!=parent or any(fresh[k]!=old[k] for k in ('content_digest','sha256','size_bytes'))):
            raise RuntimeFault('original_restage_key_conflict',409)
        # Authenticate sequentially on retry: never hold two plaintext scratches.
        with store.open_verified_stage(repository_id,staged_id,expectedfacts=old,check=checkpoint):pass
        with store.open_verified_stage(repository_id,fresh['staged_id'],expectedfacts=fresh,check=checkpoint):pass
        with publish_guard():
            checkpoint()
            if canonical_bytes(store.staged_facts(repository_id,staged_id))!=canonical_bytes(old):
                raise RuntimeFault('original_restage_source_changed',409)
            return result(fresh)
    with store.open_verified_stage(repository_id,staged_id,expectedfacts=old,check=checkpoint) as original:
        with begin_intake(application,repository_id,actor=actor,idempotency_key=new_idempotency_key,
                          expected_size=old['size_bytes']) as writer:
            while True:
                checkpoint();chunk=original.stream.read(CHUNK_BYTES)
                if not chunk:break
                writer.write(chunk)
            checkpoint()
            if canonical_bytes(store.staged_facts(repository_id,staged_id))!=canonical_bytes(old):
                raise RuntimeFault('original_restage_source_changed',409)
            fresh=writer.finish(retained_stage=parent)
        with publish_guard():
            checkpoint()
            if canonical_bytes(store.staged_facts(repository_id,staged_id))!=canonical_bytes(old):
                raise RuntimeFault('original_restage_source_changed',409)
            return result(fresh)
