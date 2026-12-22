"""Explicit queue-checkpoint admission; authenticated DB gates, not session reuse.

Same-content, fresh-destination, single-host recovery only. Whole-state rollback
needs an external monotonic anchor; acknowledgement never proves remote effects.
"""
from __future__ import annotations

import base64
from contextlib import closing, contextmanager, ExitStack
from functools import lru_cache
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import types

from .contracts import RuntimeFault, digest, repository_identity, label, MUTATING_KINDS, TERMINAL_STATES
from .crypto import canonical_bytes
from .store import SCHEMA_VERSION

PROFILE = 'axiom-runtime-queue-checkpoint-v1'
ANCHOR = '_runtime_recovery'
MAX_JOBS = 10000
READONLY_ALLOWLIST = frozenset(('intake_evidence', 'intake_source', 'compare_sources',
    'inspect_ci', 'catalog_ci', 'collect_ci', 'import_original', 'capture_ci_facts',
    'capture_scm_source', 'collect_ci_originals', 'evaluate', 'assess_evidence',
    'verify_evidence', 'verify_assurance_proof', 'capture_assurance_history', 'assess_measured', 'assess_consolidated', 'prepare_proposal'))
ROOT = Path(__file__).resolve().parents[3]


def fail(code, status=409):
    raise RuntimeFault('recovery_' + code, status)


def public_repository(value):
    return {key: item for key, item in value.items() if key != ANCHOR}


def anchor(value):
    selected = value.get(ANCHOR)
    if selected is None:
        return None
    if type(selected) is dict and selected.get('profile') == 'axiom-runtime-package-update-v1':
        from .package_updates import parse_anchor
        return parse_anchor(selected)
    if (type(selected) is not dict or set(selected) != {'profile', 'checkpoint_id', 'state', 'context', 'cutover_target'}
            or selected['profile'] != PROFILE or selected['state'] not in ('blocked', 'admitted', 'retired')
            or type(selected['checkpoint_id']) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', selected['checkpoint_id'])
            or type(selected['context']) is not dict or selected['context'].get('snapshot_id') != selected['checkpoint_id']
            or selected['context'].get('profile') != PROFILE
            or selected['cutover_target'] is not None and (type(selected['cutover_target']) is not str or not re.fullmatch('[a-f0-9]{128}', selected['cutover_target']))
            or selected['state'] == 'retired' and selected['cutover_target'] is None):
        fail('anchor_integrity_failed', 503)
    return selected


def _file_hash(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        fail('package_file_invalid', 503)
    h = hashlib.sha512()
    with path.open('rb') as stream:
        while raw := stream.read(1024 * 1024):
            h.update(raw)
    after = path.stat()
    if (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        fail('package_changed', 503)
    return {'size': info.st_size, 'mode': 0o755 if info.st_mode & 0o111 else 0o644, 'sha512': h.hexdigest()}


def _manifest_entries(raw):
    """Keep only immutable paths and expected file attributes from canonical bytes."""
    from . import packaging
    manifest = packaging._json(raw)
    files = packaging._validate_manifest(manifest)
    if canonical_bytes(manifest) != raw:
        fail('package_manifest_invalid', 503)
    return tuple((name, row['size'], row['mode'], row['sha512'])
                 for name, row in sorted(files.items()))


# Cache only the parse, never the file checks or admission decision. Re-read
# the manifest every time. Different bytes always go through full validation.
_cached_manifest_entries = lru_cache(maxsize=1)(_manifest_entries)


def package_binding():
    """Content identity; installed signature authority remains external preflight."""
    from . import packaging
    manifest_path = ROOT / packaging.MANIFEST_NAME
    if manifest_path.exists():
        raw = manifest_path.read_bytes()
        entries = (_cached_manifest_entries(raw) if len(raw) <= packaging.MAX_METADATA_BYTES
                   else _manifest_entries(raw))
        names = {name: (size, mode, sha512) for name, size, mode, sha512 in entries}
        mode = 'installed-manifest-content'
        sidecars = (packaging.MANIFEST_NAME, packaging.SIGNATURE_NAME)
    else:
        try:
            raw = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            fail('package_identity_unavailable', 503)
        names = sorted({name for name in raw.decode().split('\0') if name and packaging._default_selected(name)})
        mode = 'development-content'
        sidecars = ()
    if not names or len(names) > packaging.MAX_FILES:
        fail('package_file_limit', 503)
    cached = getattr(package_binding, '_cache', {})
    records, current_cache = {}, {}
    total = 0
    for name in (*names, *sidecars):
        if mode == 'development-content':
            packaging.safe_relative(name)
        path = ROOT / name
        info = path.lstat()
        identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_mode)
        prior = cached.get(name)
        record = prior[1] if prior is not None and prior[0] == identity else _file_hash(path)
        total += record['size']
        if total > packaging.MAX_TOTAL_BYTES:
            fail('package_byte_limit', 503)
        if name not in sidecars and mode == 'installed-manifest-content':
            if (record['size'], record['mode'], record['sha512']) != names[name]:
                fail('package_content_mismatch', 503)
        records[name] = record
        current_cache[name] = (identity, record)
    package_binding._cache = current_cache
    # A module loaded before an edited source must not advertise its new bytes.
    from .evidence_assurance import _loaded_matches_source
    # V1 intentionally expands its role registry after the literal declaration.
    # Reuse the measured port's exact, data-only reconstruction, never a skip.
    registry_port = None
    if 'lib.measured_l1' in sys.modules:
        from .measured_assurance import _registry_matches
        registry_port = _registry_matches
    checked = getattr(package_binding, '_loaded', {})
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if not filename:
            continue
        path = Path(filename)
        try:
            name = path.resolve().relative_to(ROOT).as_posix()
        except (ValueError, OSError):
            continue
        if name not in records or not name.endswith('.py'):
            continue
        mark = (id(module), records[name]['sha512'])
        registry_module = name == 'scripts/lib/measured_l1.py'
        if checked.get(name) != mark or registry_module:
            raw = path.read_bytes()
            if registry_module:
                initial, valid = registry_port(raw)
                if not valid:
                    fail('helper_reload_required', 503)
                proxy = types.ModuleType(module.__name__)
                vars(proxy).update(vars(module))
                proxy.LEGACY_FILES = initial
                module = proxy
            if not _loaded_matches_source(module, raw):
                fail('helper_reload_required', 503)
            checked[name] = mark
    package_binding._loaded = checked
    return {'profile': 'axiom-runtime-content-binding-v1', 'kind': mode, 'digest': digest(records)}


def assert_package(expected):
    if package_binding() != expected:
        fail('package_changed', 503)


def source_binding(config, lease):
    lease.assert_current()
    info = os.fstat(lease.root_fd)
    key = base64.b64decode(config['evidence_key_base64'], validate=True)
    return hmac.new(key, canonical_bytes({'purpose': PROFILE, 'root_inode': [info.st_dev, info.st_ino],
        'database': config['database']}), hashlib.sha512).hexdigest()


def _repository_document(jobs, session, repository_id):
    row = session.execute('SELECT document FROM axiom_runtime_repositories WHERE id=?', (repository_id,)).fetchone()
    if row is None:
        fail('repository_missing', 503)
    return jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=repository_id)


def _marker(jobs, session, row):
    markers = [event for event in jobs._events(session, row) if event['kind'] == 'recovery_required']
    return markers[-1]['data'] if markers else None


def job_recovery(jobs, session, row, *, executing=False):
    assert_anchor_closure(jobs, session)
    record = session._recovery_anchors.get(row['repository_id'])
    if record is not None and record.get('profile') == 'axiom-runtime-package-update-v1':
        from .package_updates import job_recovery as update_job_recovery
        return update_job_recovery(jobs, session, row, record, executing=executing)
    marker = _marker(jobs, session, row)
    if marker is not None and (record is None or marker != {'checkpoint_id': record['checkpoint_id'], 'context_digest': digest(record['context'])}):
        fail('anchor_history_mismatch', 503)
    if record is None:
        return None
    if executing:
        assert_package(record['context']['package_binding'])
    state = record['state']
    if state != 'admitted':
        return {'state': 'blocked', 'reason': 'recovery_source_retired' if state == 'retired' else 'recovery_resume_required',
                'checkpoint_id': record['checkpoint_id']}
    if row['state'] == 'outcome_unknown':
        reason = 'recovery_uncertain_outcome'
    elif row['kind'] == 'record_source_review' and marker is not None:
        reason = 'recovery_human_decision_required'
    elif row['kind'] in MUTATING_KINDS and marker is not None:
        events = jobs._events(session, row)
        releases = [event for event in events if event['kind'] == 'recovery_review_released'
            and event['data'] == {'checkpoint_id': record['checkpoint_id'], 'plan_digest': row['plan_digest']}]
        if releases:
            return None
        reason = 'recovery_fresh_review_required'
    elif marker is not None and row['kind'] not in READONLY_ALLOWLIST and row['kind'] not in MUTATING_KINDS:
        reason = 'recovery_human_decision_required'
    else:
        return None
    return {'state': 'held', 'reason': reason, 'checkpoint_id': record['checkpoint_id']}


def assert_execution(jobs, session, row, *, held_ok=False):
    value = job_recovery(jobs, session, row, executing=True)
    if value is not None:
        if held_ok and value['state'] == 'held':
            return False
        raise RuntimeFault(value['reason'], 409)
    return True


@contextmanager
def _anchor_rows(jobs, session):
    with closing(session.connection.cursor()) as cursor:
        if session.dialect == 'postgresql':
            # One statement snapshot, one job at a time. A live stream owns the
            # connection, so all event checks must use the projected chain.
            query = jobs._anchor_query()
            with closing(cursor.stream(query, size=1)) as rows:
                yield rows
        else:
            columns = ('id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
                       'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
            cursor.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs ORDER BY id')
            yield iter(cursor.fetchone, None)


def assert_anchor_closure(jobs, session):
    """Authenticate every header/event before declaring recovery history absent.

    SQL kind/repository/state columns are not a trusted absence index. Stream
    one job row at a time; cache only within the same transaction. Anchored PG
    repository records are locked before a following admission/write.
    """
    if getattr(session, '_recovery_closure_checked', False):
        return
    rows = session.execute('SELECT id,document FROM axiom_runtime_repositories ORDER BY id').fetchall()
    documents = {row['id']: jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id']) for row in rows}
    if session.dialect == 'postgresql' and any(anchor(value) is not None for value in documents.values()):
        rows = session.execute('SELECT id,document FROM axiom_runtime_repositories ORDER BY id FOR UPDATE').fetchall()
        documents = {row['id']: jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id']) for row in rows}
    anchors={}
    for identifier, document in documents.items():
        if repository_identity(public_repository(document))[0] != identifier:
            fail('repository_integrity_failed', 503)
        anchors[identifier]=anchor(document)
    seen_update_jobs=set()
    with _anchor_rows(jobs, session) as rows:
        for row in rows:
            if session.dialect == 'postgresql' and '_snapshot_events' not in row:
                raise RuntimeFault('job_event_integrity_failed', 503)
            jobs._validate_identity_header(row); jobs._validate_metadata_state(session, row)
            events = jobs._event_headers(session, row)
            markers = [event['data'] for event in events if event['kind'] == 'recovery_required']
            seen_update_jobs.add(row['id'])
            update_markers = [event for event in events if event['kind'] == 'package_update_required']
            document = documents.get(row['repository_id'])
            selected = anchors.get(row['repository_id'])
            if update_markers or selected is not None and selected.get('profile') == 'axiom-runtime-package-update-v1':
                from .package_updates import marker_valid
                if selected is None or selected.get('profile') != 'axiom-runtime-package-update-v1' or not marker_valid(selected, events,row['id']):
                    fail('anchor_history_mismatch', 503)
            elif markers:
                document = documents.get(row['repository_id'])
                selected = anchors.get(row['repository_id'])
                if selected is None or markers[-1] != {'checkpoint_id': selected['checkpoint_id'], 'context_digest': digest(selected['context'])}:
                    fail('anchor_history_mismatch', 503)
    for document in documents.values():
        selected=anchor(document)
        if selected is not None and selected.get('profile')=='axiom-runtime-package-update-v1' and set(selected['source_job_ids'])-seen_update_jobs:
            fail('anchor_history_mismatch',503)
    session._recovery_anchors=anchors
    session._recovery_closure_checked = True


def assert_all_admitted(jobs, session):
    assert_anchor_closure(jobs, session)
    rows = session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall()
    for row in rows:
        value = jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id'])
        selected = anchor(value)
        if selected is not None and selected.get('profile') == 'axiom-runtime-package-update-v1':
            assert_package(selected['target_binding'])
            if selected['phase'] != 'admitted':
                raise RuntimeFault('package_update_admission_required', 409)
        elif selected is not None:
            assert_package(selected['context']['package_binding'])
            if selected['state'] != 'admitted':
                fail('source_retired' if selected['state'] == 'retired' else 'resume_required')


def install_gate(jobs, context, *, state='blocked', cutover_target=None):
    """Called under private staging or exclusive operator lease, never bootstrap."""
    selected = {'profile': PROFILE, 'checkpoint_id': context['snapshot_id'], 'state': state, 'context': context, 'cutover_target': cutover_target}
    with jobs.store.transaction() as session:
        rows = session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall()
        for row in rows:
            value = jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id'])
            value[ANCHOR] = selected
            encoded = jobs.store.encode_document(value, table='repositories', column='document', record_id=row['id'])
            session.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?', (encoded, row['id']))
        rows = session.execute('SELECT * FROM axiom_runtime_jobs ORDER BY id').fetchmany(MAX_JOBS + 1)
        if len(rows) > MAX_JOBS:
            fail('job_inventory_limit', 413)
        for row in rows:
            jobs._validate_header(row); jobs._validate_state(session, row); jobs._approval(session, row)
            jobs._event(session, row['id'], 'recovery_required', 'runtime-recovery',
                {'checkpoint_id': selected['checkpoint_id'], 'context_digest': digest(context)})


def existing_schema_version(config, lease):
    """Explicit offline operator inspection only; no create/repair/version guess."""
    from .snapshots import _private
    lease.assert_current()
    if config['database']['driver'] == 'sqlite':
        from .snapshots import _readonly_sqlite
        with _readonly_sqlite(config,lease) as db:
            rows=db.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
    else:
        import psycopg
        with psycopg.connect(config['database']['dsn'],autocommit=True,connect_timeout=10) as db:
            rows=db.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
    if len(rows)!=1 or rows[0][0]!=1 or type(rows[0][1]) is not int or rows[0][1] not in (2,3,4):
        fail('schema_mismatch',503)
    return rows[0][1]



class ExistingStore:
    """Existing schema only; no migrate/repair or nested advisory SH under EX."""
    def __new__(cls, config, lease, *, schema_version=SCHEMA_VERSION, writable=True):
        from .store import BaseStore, Session
        from .snapshots import _check_database_layout, _private
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        class Adapter(BaseStore):
            dialect = config['database']['driver']
            runtime_lease = None
            def _connect(self):
                if self.dialect == 'sqlite':
                    selected = str(lease.root / 'runtime.sqlite3') if writable else (lease.root / 'runtime.sqlite3').as_uri() + '?mode=ro'
                    db = sqlite3.connect(selected, uri=not writable, isolation_level=None, timeout=1)
                    db.row_factory = sqlite3.Row
                    return db
                import psycopg
                from psycopg.rows import dict_row
                return psycopg.connect(config['database']['dsn'], autocommit=True, row_factory=dict_row, connect_timeout=10)
            @contextmanager
            def transaction(self, *, write=True):
                if write and not writable: fail('readonly_operator', 503)
                lease.assert_current()
                if self.dialect=='sqlite' and not write and not writable:
                    from .snapshots import _readonly_sqlite
                    with _readonly_sqlite(config,lease) as db:
                        db.row_factory=sqlite3.Row;db.execute('BEGIN')
                        yield Session(db,'sqlite')
                    return
                with super().transaction(write=write) as session:
                    yield session
                    lease.assert_current()
            def close(self): pass
        value = Adapter()
        value.schema_version = schema_version
        value._recovery_operator_lease = lease
        key = HKDF(algorithm=hashes.SHA512(), length=32, salt=None, info=b'axiom-runtime/database/v1').derive(base64.b64decode(config['evidence_key_base64'], validate=True))
        value._configure_codec(key)
        if value.dialect == 'sqlite':
            _private((lease.root / 'runtime.sqlite3').lstat())
        with value.transaction(write=False) as session:
            row=session.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
            values=tuple(row[0].values() if hasattr(row[0],'values') else row[0]) if len(row)==1 else None
            if values in ((1, 2), (1, 3)) and schema_version > values[1]:
                raise RuntimeFault('runtime_state_migration_required',503)
            if values!=(1,schema_version):fail('schema_mismatch',503)
            _check_database_layout(session.connection,value.dialect,schema_version)
        return value


def stage_gate(config, folder, context):
    from types import SimpleNamespace
    from .jobs import RuntimeJobs
    lease = SimpleNamespace(root=Path(folder), assert_current=lambda: None)
    selected = {**config, 'database': {'driver': 'sqlite'}}
    store = ExistingStore(selected, lease, schema_version=context['schema_version'])
    try:
        install_gate(RuntimeJobs(store), context)
    finally:
        store.close()


def bootstrap_admission(config, lease):
    """Existing raw schema must be complete before an initializing store opens."""
    from .snapshots import _check_database_layout, _private
    driver = config['database']['driver']
    if driver == 'sqlite':
        path = lease.root / 'runtime.sqlite3'
        if not path.exists():
            _assert_fresh_state_footprint(lease)
            return
        _private(path.lstat())
        db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    else:
        import psycopg
        db = psycopg.connect(config['database']['dsn'], autocommit=True, connect_timeout=10)
    has_runtime_tables = True
    try:
        if driver == 'postgresql':
            has_runtime_tables = db.execute("SELECT 1 FROM pg_tables WHERE schemaname=current_schema() AND tablename LIKE 'axiom_runtime_%' LIMIT 1").fetchone() is not None
        if has_runtime_tables:
            versions = db.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
            if versions in ([(1, 2)], [(1, 3)]):
                from .contracts import RuntimeFault
                raise RuntimeFault('runtime_state_migration_required', 503)
            _check_database_layout(db, driver)
            if versions != [(1, SCHEMA_VERSION)]:
                fail('schema_mismatch', 503)
            if driver == 'sqlite' and (db.execute('PRAGMA quick_check').fetchall() != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone()):
                fail('database_integrity_failed', 503)
    finally: db.close()
    if not has_runtime_tables:
        _assert_fresh_state_footprint(lease)
        return
    from .package_updates import assert_bootstrap
    assert_bootstrap(config,lease)


def assert_not_retired(jobs, session):
    assert_anchor_closure(jobs, session)
    for row in session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall():
        document = jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id'])
        selected = anchor(document)
        if selected is not None and selected.get('profile') == 'axiom-runtime-package-update-v1':
            assert_package(selected['target_binding'])
            if selected['phase'] != 'admitted':raise RuntimeFault('package_update_admission_required',409)
        elif selected is not None and selected['state'] == 'retired':
            fail('source_retired')


def _current(config):
    if config.get('_config_path'):
        from .bootstrap import load_config
        current = load_config(config['_config_path'])
        for field in ('state_root', 'database', 'evidence_key_base64', 'originals', 'repositories'):
            if current.get(field) != config.get(field):
                fail('configuration_changed', 403)
        if current['oidc']['issuer'] != config['oidc']['issuer']:
            fail('configuration_changed', 403)
        return current
    return config


def _authority(config, subject):
    from .bootstrap import configured_policy
    current = _current(config)
    label(subject, maximum=1024, code='recovery_operator_subject_required')
    principal = configured_policy(current).principal({'sub': subject}, current['oidc']['issuer'])
    if not all(principal.permits(repository_identity(repo)[0], 'operator') for repo in current['repositories']):
        fail('operator_authority_required', 403)
    return principal


@contextmanager
def _operator(config, subject, *, writable=False, schema_version=SCHEMA_VERSION):
    from types import SimpleNamespace
    from .jobs import RuntimeJobs
    from .snapshots import RuntimeLease, RESTORE_MARKER
    from .streaming_snapshots import _original_options
    from .originals import OriginalStore
    from .evidence import EvidenceStore
    _authority(config, subject)
    root = Path(config['state_root'])
    if not root.is_dir() or root.is_symlink():
        fail('existing_private_root_required', 404)
    with RuntimeLease(root, exclusive=True, database=config['database'], create=False) as lease:
        if RESTORE_MARKER in os.listdir(lease.root_fd):
            fail('restore_incomplete')
        selected_version = existing_schema_version(config, lease) if schema_version == 'existing' else schema_version
        store = ExistingStore(config, lease, schema_version=selected_version, writable=writable)
        key = base64.b64decode(config['evidence_key_base64'], validate=True)
        originals = records = None
        try:
            originals = OriginalStore(root / 'originals', key, create=False, writable=writable, **_original_options(config))
            records = EvidenceStore(root / 'evidence', key, create=False, writable=writable)
            jobs = RuntimeJobs(store)
            actual = {repo['id'] for repo in jobs.repositories()}
            configured = {repository_identity(repo)[0] for repo in _current(config)['repositories']}
            if actual != configured:
                fail('configuration_repository_mismatch', 403)
            _authority(config, subject)
            app = SimpleNamespace(jobs=jobs, evidence=records, originals=originals,
                runtime_lease=lease, assert_operating_lease=lease.assert_current)
            yield app, lease
            _authority(config, subject); lease.assert_current()
        finally:
            if originals is not None: originals.close()
            if records is not None: records.close()
            store.close()


def _checkpoint(jobs):
    with jobs.store.transaction(write=False) as session:
        assert_anchor_closure(jobs, session)
        values = []
        for row in session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall():
            document = jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id'])
            values.append(anchor(document))
        if not values or all(value is None for value in values):
            return None
        if any(value != values[0] for value in values) or values[0] is None:
            fail('anchor_integrity_failed', 503)
        return values[0]


def _inventory(app, *, verify_bodies=False):
    checkpoint = _checkpoint(app.jobs)
    rows = []
    with app.jobs.store.transaction(write=False) as session:
        ids = session.execute('SELECT id FROM axiom_runtime_jobs ORDER BY id').fetchmany(MAX_JOBS + 1)
    if len(ids) > MAX_JOBS:
        fail('job_inventory_limit', 413)
    for selected in ids:
        app.assert_operating_lease()
        job = app.jobs.get(selected['id'])
        if job['kind'] == 'intake_native_result' and job['state'] not in ('succeeded', 'failed', 'cancelled', 'outcome_unknown'):
            fail('native_manual_pending_checkpoint_unsupported', 409)
        events = app.jobs.events(job['id'])
        rows.append({key: job[key] for key in ('id', 'kind', 'repository_id', 'actor', 'state', 'plan_digest', 'attempt')}
            | {'event_sequence': events[-1]['sequence'] if events else 0,
               'recovery': job.get('recovery'), 'approval': job['approval']})
    pending = app.originals.checkpoint_inventory([repo['id'] for repo in app.jobs.repositories()],
        verify_bodies=verify_bodies, check=app.assert_operating_lease)
    value = {'profile': PROFILE, 'checkpoint_id': checkpoint['checkpoint_id'] if checkpoint else None,
        'state': checkpoint['state'] if checkpoint else 'normal', 'jobs': rows, 'pending_inputs': pending,
        'unknown_job_ids': [row['id'] for row in rows if row['state'] == 'outcome_unknown'],
        'held_job_ids': [row['id'] for row in rows if row['recovery'] and row['recovery']['state'] == 'held'],
        'source_retired': bool(checkpoint and checkpoint['state'] == 'retired'),
        'reauthentication_required': True}
    value['inventory_digest'] = digest({'context': checkpoint['context'] if checkpoint else None, **value})
    return value


def inventory(config, *, subject):
    with _operator(config, subject) as (app, _):
        return _inventory(app)


def require_terminal_snapshot(config):
    """Older profiles never transport a recovery admission as ordinary state."""
    from .snapshots import RuntimeLease
    from .jobs import RuntimeJobs
    root = Path(config['state_root'])
    if not root.is_dir(): return
    with RuntimeLease(root, exclusive=True, database=config['database']) as lease:
        store = ExistingStore(config, lease)
        try:
            if _checkpoint(RuntimeJobs(store)) is not None:
                fail('queue_checkpoint_profile_required')
        finally: store.close()


def _set_state(jobs, state):
    checkpoint = _checkpoint(jobs)
    if checkpoint is None:
        fail('checkpoint_required')
    with jobs.store.transaction() as session:
        for row in session.execute('SELECT id,document FROM axiom_runtime_repositories').fetchall():
            document = jobs.store.decode_document(row['document'], table='repositories', column='document', record_id=row['id'])
            document[ANCHOR] = {**checkpoint, 'state': state}
            raw = jobs.store.encode_document(document, table='repositories', column='document', record_id=row['id'])
            session.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?', (raw, row['id']))


def resume(config, *, source_config, subject, checkpoint_id, inventory_digest,
           reconcile_unknown_job_ids=(), _after_source_retired=None):
    """Explicit local operator acknowledgement; never replay unknown outcomes."""
    if Path(config['state_root']).resolve() == Path(source_config['state_root']).resolve():
        fail('source_target_overlap')
    if config['database']['driver'] == 'postgresql' and config['database'] == source_config['database']:
        fail('source_target_overlap')
    target_actor = _authority(config, subject).actor
    _authority(source_config, subject)
    with _operator(config, subject, writable=True) as (target, target_lease):
        checkpoint = _checkpoint(target.jobs)
        if checkpoint is None or checkpoint['checkpoint_id'] != checkpoint_id or checkpoint['state'] == 'retired':
            fail('checkpoint_mismatch')
        if checkpoint['state'] == 'admitted':
            fail('already_admitted')
        current = _inventory(target, verify_bodies=True)
        if current['inventory_digest'] != inventory_digest:
            fail('inventory_changed')
        context = checkpoint['context']
        assert_package(context['package_binding'])
        if any(item['needs_reconciliation'] for item in current['pending_inputs']['entries']):
            fail('pending_input_reconciliation_required')
        if _authority(config, subject).actor != target_actor:
            fail('operator_identity_changed', 403)
        with _operator(source_config, subject, writable=True) as (source, source_lease):
            if source_binding(source_config, source_lease) != context['source_binding']:
                fail('source_identity_mismatch')
            old = _checkpoint(source.jobs)
            if old is not None and old['state'] == 'retired' and old['checkpoint_id'] != checkpoint_id:
                fail('source_already_retired')
            target_identity = source_binding(config, target_lease)
            if old is not None and old['state'] == 'retired':
                if old['cutover_target'] != target_identity or old['context'] != context:
                    fail('source_retired_for_another_target')
            else:
                from .streaming_snapshots import source_state_digest
                if source_state_digest(source_config, source_lease) != context['source_state_digest']:
                    fail('source_changed_since_checkpoint')
            # Source writes after the checkpoint cannot be declared absent.
            # Nonterminal mutating claims are not replayed; acknowledgement is
            # an audit fact, never evidence that a remote side effect did not occur.
            _authority(config, subject); _authority(source_config, subject)
            target.jobs.recover(_recovery_lease=target_lease)
            refreshed = _inventory(target)
            active = [row['id'] for row in refreshed['jobs'] if row['state'] in ('running', 'cancellation_requested')]
            if active:
                fail('unexpired_claims_present')
            acknowledged = tuple(reconcile_unknown_job_ids)
            if (len(set(acknowledged)) != len(acknowledged)
                    or set(acknowledged) != set(refreshed['unknown_job_ids'])):
                fail('unknown_outcomes_acknowledgement_required')
            invalidated = []
            for row in refreshed['jobs']:
                if row['kind'] in MUTATING_KINDS and row['state'] not in TERMINAL_STATES:
                    if row['approval'] is not None and not row['approval']['revoked']:
                        _authority(config, subject); _authority(source_config, subject)
                        target.jobs.revoke(row['id'], actor=target_actor)
                        invalidated.append(row['id'])
            _authority(config, subject); _authority(source_config, subject)
            assert_package(context['package_binding'])
            if old is None or old['state'] != 'retired':
                install_gate(source.jobs, context, state='retired', cutover_target=target_identity)
            if _after_source_retired is not None:
                _after_source_retired()
            _authority(config, subject); _authority(source_config, subject)
            target_lease.assert_current(); source_lease.assert_current()
            with target.jobs.store.transaction() as session:
                for row in session.execute('SELECT * FROM axiom_runtime_jobs ORDER BY id').fetchall():
                    target.jobs._event(session, row['id'], 'recovery_resumed', target_actor,
                        {'checkpoint_id': checkpoint_id, 'uncertain_outcome_acknowledged': row['id'] in acknowledged})
            _set_state(target.jobs, 'admitted')
            final = _inventory(target)
            return {'profile': PROFILE, 'checkpoint_id': checkpoint_id, 'state': 'admitted',
                'source_retired': True, 'old_approvals_invalidated': invalidated,
                'independent_review_required_job_ids': [row['id'] for row in final['jobs'] if row['kind'] in MUTATING_KINDS and row['state'] == 'awaiting_approval'],
                'held_job_ids': final['held_job_ids'], 'unknown_job_ids': final['unknown_job_ids'],
                'resumable_job_ids': [row['id'] for row in final['jobs'] if row['state'] == 'queued' and row['recovery'] is None]}


def discard_attempt(config, *, subject, checkpoint_id, inventory_digest, repository_id,
                    actor, idempotency_key, attempt_id):
    with _operator(config, subject, writable=True) as (app, lease):
        checkpoint = _checkpoint(app.jobs)
        if checkpoint is None or checkpoint['state'] != 'blocked' or checkpoint['checkpoint_id'] != checkpoint_id:
            fail('blocked_checkpoint_required')
        before = _inventory(app)
        if before['inventory_digest'] != inventory_digest:
            fail('inventory_changed')
        selected = [item for item in before['pending_inputs']['entries'] if item['repository_id'] == repository_id
            and item['actor'] == actor and item['idempotency_key'] == idempotency_key and item['attempt_id'] == attempt_id]
        if len(selected) != 1 or selected[0]['published']:
            fail('unpublished_attempt_not_found', 404)
        # A queued import still needs its stage; require an explicit existing
        # cancellation before discarding that job's selected input.
        staged_id = selected[0]['staged_id']
        for row in before['jobs']:
            if row['kind'] == 'import_original' and row['state'] not in TERMINAL_STATES:
                job = app.jobs.get(row['id'])
                if job['payload']['staged_facts']['staged_id'] == staged_id:
                    fail('pending_job_references_input')
        expected = [item for item in app.originals.incomplete_inputs(repository_id, actor=actor,
            idempotency_key=idempotency_key, check=lease.assert_current) if item['attempt_id'] == attempt_id]
        from contextlib import contextmanager
        @contextmanager
        def guard():
            _authority(config, subject); lease.assert_current(); yield
            _authority(config, subject); lease.assert_current()
        audit = {'operation': 'recovery_discard_attempt', 'checkpoint_id': checkpoint_id,
            'repository_id': repository_id, 'attempt_id': attempt_id, 'inventory_digest': inventory_digest}
        _authority(config, subject); lease.assert_current()
        intent = app.evidence.put(repository_id, canonical_bytes(audit), {'origin': 'queue_recovery', 'phase': 'intent'})
        app.originals.discard_attempt(attempt_id, repository_id=repository_id, actor=actor,
            idempotency_key=idempotency_key, expectedfacts=expected, publish_guard=guard, check=lease.assert_current)
        _authority(config, subject); lease.assert_current()
        completed = app.evidence.put(repository_id, canonical_bytes({**audit, 'intent_evidence_id': intent['id']}),
            {'origin': 'queue_recovery', 'phase': 'completed'})
        return {'profile': PROFILE, 'checkpoint_id': checkpoint_id, 'discarded': True,
            'intent_evidence_id': intent['id'], 'completed_evidence_id': completed['id']}


def _assert_fresh_state_footprint(lease):
    """No fresh DB initialization over retained local bytes; never cleanup.

    This is a local-footprint witness, not remote DB history/rollback detection.
    Only exact known empty store directories and zero-length lock files pass.
    """
    from .snapshots import LEASE_NAME, _private
    allowed={'':{'evidence','originals'},'evidence':{'blobs','receipts'},
        'originals':{'objects','receipts','staging'}}
    def walk(directory,prefix):
        names=os.listdir(directory)
        if len(names)>10000:fail('existing_state_database_missing',503)
        for name in names:
            relative=prefix+'/'+name if prefix else name
            info=os.stat(name,dir_fd=directory,follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                permitted=name in allowed.get(prefix,set()) or prefix in ('evidence/receipts','originals/receipts') and re.fullmatch('[a-f0-9]{128}',name)
                if not permitted:fail('existing_state_database_missing',503)
                _private(info,directory=True)
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|getattr(os,'O_NOFOLLOW',0),dir_fd=directory)
                try:
                    opened=os.fstat(child)
                    if (opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino):fail('existing_state_database_missing',503)
                    walk(child,relative)
                    current=os.stat(name,dir_fd=directory,follow_symlinks=False)
                    if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):fail('existing_state_database_missing',503)
                finally:os.close(child)
            else:
                lock=(relative==LEASE_NAME or relative=='originals/.quota.lock' or relative=='evidence/blobs/.write.lock'
                    or re.fullmatch(r'evidence/receipts/[a-f0-9]{128}/\.write\.lock',relative))
                if not lock or info.st_size!=0:fail('existing_state_database_missing',503)
                _private(info)
    lease.assert_current();walk(lease.root_fd,'');lease.assert_current()
