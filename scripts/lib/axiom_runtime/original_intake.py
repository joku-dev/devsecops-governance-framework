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
