"""Local operator file boundary for streaming import; never used by HTTP jobs."""
import os
from pathlib import Path
import stat
from .contracts import RuntimeFault
from .original_intake import begin_intake
from .originals import CHUNK_BYTES


def stage_file(application, repository_id, path, *, actor, idempotency_key):
    path = Path(path)
    if not path.is_absolute():
        raise RuntimeFault('original_operator_absolute_path_required')
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise RuntimeFault('original_operator_regular_file_required')
        with os.fdopen(descriptor, 'rb') as stream:
            descriptor = None
            with begin_intake(application, repository_id, actor=actor, idempotency_key=idempotency_key,
                              expected_size=before.st_size) as writer:
                while True:
                    chunk = stream.read(CHUNK_BYTES)
                    if not chunk: break
                    writer.write(chunk)
                after = os.fstat(stream.fileno())
                if any(getattr(before, field) != getattr(after, field) for field in
                       ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')):
                    raise RuntimeFault('original_operator_source_changed', 409)
                return writer.finish()
    except RuntimeFault:
        raise
    except (OSError, ValueError, TypeError):
        raise RuntimeFault('original_operator_file_unavailable', 503) from None
    finally:
        if descriptor is not None: os.close(descriptor)



def discard_stage(config, repository_id, *, subject, idempotency_key, staged_id):
    return _reconcile_inputs(config, repository_id, subject=subject, idempotency_key=idempotency_key,
                             staged_id=staged_id, operation='discard_stage')


def recover_attempts(config, repository_id, *, subject, idempotency_key):
    return _reconcile_inputs(config, repository_id, subject=subject,
                             idempotency_key=idempotency_key, operation='list_attempts')


def discard_incomplete_attempt(config, repository_id, *, subject, idempotency_key, attempt_id):
    return _reconcile_inputs(config, repository_id, subject=subject, idempotency_key=idempotency_key,
                             attempt_id=attempt_id, operation='discard_attempt')


def _reconcile_inputs(config, repository_id, *, subject, idempotency_key,
                      operation, staged_id=None, attempt_id=None):
    """Explicit local reconciliation under exclusive host/database exclusion.

    All jobs must be terminal. The operator can discard only a finished input
    bound to their own actor/key. Authenticated intent and completion remain as
    v1 audit evidence; no published original or historical job is deleted.
    """
    import base64
    from contextlib import contextmanager
    from datetime import datetime, timezone
    import sqlite3
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from .bootstrap import configured_policy, load_config
    from .contracts import TERMINAL_STATES, digest, repository_identity
    from .crypto import canonical_bytes
    from .evidence import EvidenceStore
    from .jobs import RuntimeJobs
    from .originals import OriginalStore
    from .snapshots import RuntimeLease, RESTORE_MARKER, _check_database_layout
    from .store import BaseStore, SCHEMA_VERSION
    from .streaming_snapshots import _original_options
    if repository_id not in {repository_identity(row)[0] for row in config['repositories']}:
        raise RuntimeFault('repository_not_found', 404)
    original_options = dict(_original_options(config))
    initial_issuer = config['oidc']['issuer']
    def current_actor():
        current = load_config(config['_config_path']) if config.get('_config_path') else config
        if current['oidc']['issuer'] != initial_issuer:
            raise RuntimeFault('identity_configuration_changed', 403)
        actor = configured_policy(current).principal({'sub': subject}, initial_issuer)
        if not actor.permits(repository_id, 'operator'):
            raise RuntimeFault('operator_authority_required', 403)
        if any(current.get(field) != config.get(field) for field in ('state_root', 'database', 'evidence_key_base64')):
            raise RuntimeFault('original_operator_configuration_changed', 409)
        if current.get('originals') != original_options:
            raise RuntimeFault('original_operator_configuration_changed', 409)
        return actor.actor
    actor = current_actor()
    root = Path(config['state_root'])
    key = base64.b64decode(config['evidence_key_base64'], validate=True)
    dbkey = HKDF(algorithm=hashes.SHA512(), length=32, salt=None,
                 info=b'axiom-runtime/database/v1').derive(key)
    with RuntimeLease(root, exclusive=True, database=config['database']) as lease:
        if (root / RESTORE_MARKER).exists():
            raise RuntimeFault('snapshot_restore_incomplete', 409)
        class ReadState(BaseStore):
            dialect = 'sqlite' if config['database']['driver'] == 'sqlite' else 'postgresql'
            def _connect(self):
                lease.assert_current()
                if self.dialect == 'sqlite':
                    connection = sqlite3.connect((root / 'runtime.sqlite3').as_uri() + '?mode=ro', uri=True,
                                                 isolation_level=None, timeout=10)
                    connection.row_factory = sqlite3.Row
                    return connection
                import psycopg
                from psycopg.rows import dict_row
                return psycopg.connect(config['database']['dsn'], autocommit=True, row_factory=dict_row, connect_timeout=10)
        state = ReadState(); state._configure_codec(dbkey)
        # Raw schema validation precedes codecs and cannot migrate/repair state.
        if state.dialect == 'sqlite':
            raw = sqlite3.connect((root / 'runtime.sqlite3').as_uri() + '?mode=ro', uri=True)
        else:
            import psycopg
            raw = psycopg.connect(config['database']['dsn'], autocommit=True, connect_timeout=10)
        try:
            _check_database_layout(raw, state.dialect)
            if raw.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall() != [(1, SCHEMA_VERSION)]:
                raise RuntimeFault('original_operator_schema_invalid', 409)
        finally: raw.close()
        jobs = RuntimeJobs(state)
        jobs.repository(repository_id)
        with state.transaction(write=False) as session:
            identifiers = [row['id'] for row in session.execute('SELECT id FROM axiom_runtime_jobs ORDER BY id').fetchall()]
        for identifier in identifiers:
            job = jobs.get(identifier); jobs.events(identifier)
            if job['state'] not in TERMINAL_STATES:
                raise RuntimeFault('original_operator_active_jobs_present', 409)
        def checkpoint():
            lease.assert_current()
            if current_actor() != actor:
                raise RuntimeFault('original_operator_actor_changed', 403)
        @contextmanager
        def guard():
            checkpoint(); yield; checkpoint()
        with OriginalStore(root / 'originals', key, create=False,
                           writable=operation != 'list_attempts', **original_options) as originals:
            if operation in ('list_attempts', 'discard_attempt'):
                inventory = originals.incomplete_inputs(repository_id, actor=actor,
                    idempotency_key=idempotency_key, check=checkpoint)
                if operation == 'list_attempts':
                    return {'unfinished_inputs': [facts for facts in inventory
                        if not facts['finished'] and not facts['published']],
                        'authority': 'unpublished_input', 'scope': 'exclusive_local_operator'}
                selected = [facts for facts in inventory if facts['attempt_id'] == attempt_id]
                if not selected:
                    raise RuntimeFault('original_attempt_not_found', 404)
                if any(facts['finished'] or facts['published'] for facts in selected):
                    raise RuntimeFault('original_operator_attempt_not_incomplete', 409)
                with EvidenceStore(root / 'evidence', key) as evidence:
                    intent = {'operation': 'discard_unfinished_original_attempt', 'reservation_facts': selected,
                        'actor': actor, 'repository_id': repository_id, 'requested_at': datetime.now(timezone.utc).isoformat(),
                        'authority': 'local_operator_reconciliation', 'published_originals_deleted': False}
                    before = evidence.put(repository_id, canonical_bytes(intent), {'origin': 'original_attempt_reconciliation', 'phase': 'intent'})
                    originals.discard_attempt(attempt_id, repository_id=repository_id, actor=actor,
                        idempotency_key=idempotency_key, expectedfacts=selected, check=checkpoint, publish_guard=guard)
                    result = {'operation': 'discard_unfinished_original_attempt', 'attempt_id': attempt_id,
                        'intent_evidence_id': before['id'], 'intent_digest': digest(intent), 'actor': actor,
                        'status': 'completed', 'published_originals_deleted': False}
                    after = evidence.put(repository_id, canonical_bytes(result), {'origin': 'original_attempt_reconciliation', 'phase': 'completed'})
                    return {**result, 'audit_evidence_id': after['id']}
            found = [facts for facts in originals.staged_inputs(repository_id, actor=actor,
                idempotency_key=idempotency_key, check=checkpoint) if facts['staged_id'] == staged_id]
            if len(found) != 1: raise RuntimeFault('original_stage_not_found', 404)
            facts = found[0]
            with EvidenceStore(root / 'evidence', key) as evidence:
                intent = {'operation': 'discard_unpublished_original_stage', 'stage_facts': facts,
                    'actor': actor, 'repository_id': repository_id, 'requested_at': datetime.now(timezone.utc).isoformat(),
                    'authority': 'local_operator_reconciliation', 'published_originals_deleted': False}
                before = evidence.put(repository_id, canonical_bytes(intent), {'origin': 'original_stage_reconciliation', 'phase': 'intent'})
                originals.discard_staged(repository_id, staged_id, expectedfacts=facts, check=checkpoint, publish_guard=guard)
                result = {'operation': 'discard_unpublished_original_stage', 'staged_id': staged_id,
                    'intent_evidence_id': before['id'], 'intent_digest': digest(intent), 'actor': actor,
                    'status': 'completed', 'published_originals_deleted': False}
                after = evidence.put(repository_id, canonical_bytes(result), {'origin': 'original_stage_reconciliation', 'phase': 'completed'})
                return {**result, 'audit_evidence_id': after['id']}



def read_request_file(path):
    """Bounded local CLI JSON input; the job never receives the selected path."""
    from .application import strict_json
    selected = Path(path)
    if not selected.is_absolute(): raise RuntimeFault('request_operator_absolute_path_required')
    descriptor = None
    try:
        descriptor = os.open(selected, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024**2:
            raise RuntimeFault('request_operator_file_invalid')
        with os.fdopen(descriptor, 'rb') as stream:
            descriptor = None; raw = stream.read(1024**2 + 1)
        if len(raw) > 1024**2: raise RuntimeFault('request_operator_file_invalid')
        value = strict_json(raw)
        if type(value) is not dict: raise RuntimeFault('request_operator_json_invalid')
        return value
    except RuntimeFault: raise
    except (OSError, ValueError, UnicodeError):
        raise RuntimeFault('request_operator_file_unavailable', 503) from None
    finally:
        if descriptor is not None: os.close(descriptor)
