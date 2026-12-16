"""Controlled native snapshots into fresh destinations; no in-place recovery.

Every cooperating API/worker holds a shared local/DB lease for its lifetime.
Capture/restore hold the matching exclusive lease. PostgreSQL also locks all
runtime tables during capture; arbitrary uncooperative clients are not leased.
Keys/configuration are operator provisioned separately. Native login sessions
are excluded and must reauthenticate. Only terminal jobs may be captured.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile

from .backups import BackupError, MAX_CONTENT_BYTES, open_snapshot, seal_snapshot
from .contracts import canonical_json, repository_identity
from .store import SCHEMA, SCHEMA_V2, SCHEMA_V3, SCHEMA_VERSION

LEASE_NAME = '.runtime-operations.lock'
RESTORE_MARKER = '.restore-incomplete'
LEASE_LOCK_KEY = (19800817, 4)
SNAPSHOT_PROFILE = 'axiom-quiesced-runtime-state-v1'
LINEAGE_CLOSURE_PROFILE = 'axiom-native-source-lineage-v1'
HISTORY_CLOSURE_PROFILE = 'axiom-native-assurance-history-v1'
SOURCE_BLOCK_CLOSURE_PROFILE = 'axiom-native-source-block-import-v2'
PRODUCER_CLAIM_CLOSURE_PROFILE = 'axiom-native-producer-semantic-claim-v2'
DEPENDENCY_CLAIM_CLOSURE_PROFILE = 'axiom-native-producer-dependency-claim-v3'
PRIOR_CLOSURE_PROFILES = (LINEAGE_CLOSURE_PROFILE, HISTORY_CLOSURE_PROFILE, SOURCE_BLOCK_CLOSURE_PROFILE, PRODUCER_CLAIM_CLOSURE_PROFILE)
DEFAULT_CLOSURE_PROFILES = (*PRIOR_CLOSURE_PROFILES, DEPENDENCY_CLAIM_CLOSURE_PROFILE)
KNOWN_CLOSURE_PROFILE_SETS = (PRIOR_CLOSURE_PROFILES, (), (LINEAGE_CLOSURE_PROFILE,),
    (LINEAGE_CLOSURE_PROFILE, SOURCE_BLOCK_CLOSURE_PROFILE),
    (LINEAGE_CLOSURE_PROFILE, HISTORY_CLOSURE_PROFILE),
    (LINEAGE_CLOSURE_PROFILE, HISTORY_CLOSURE_PROFILE, PRODUCER_CLAIM_CLOSURE_PROFILE),
    (LINEAGE_CLOSURE_PROFILE, HISTORY_CLOSURE_PROFILE, SOURCE_BLOCK_CLOSURE_PROFILE), DEFAULT_CLOSURE_PROFILES)
_TABLE_NAMES_V2 = ('axiom_runtime_schema','axiom_runtime_repositories','axiom_runtime_jobs',
                       'axiom_runtime_events','axiom_runtime_approvals','axiom_runtime_sessions')

TERMINAL = frozenset(('succeeded', 'failed', 'cancelled', 'outcome_unknown'))


def _private(info, *, directory=False):
    if ((not stat.S_ISDIR(info.st_mode) if directory else not stat.S_ISREG(info.st_mode))
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077
            or not directory and info.st_nlink != 1):
        raise BackupError('snapshot_private_owned_storage_required')


class RuntimeLease:
    """Stable root/lock inode and optional database-wide cooperative lease."""
    def __init__(self, state_root, *, exclusive=False, database=None, create=True):
        self.root_fd = self.lock_fd = None
        self.connection = None
        self.exclusive = exclusive
        if type(create) is not bool:
            raise BackupError('snapshot_lease_mode_invalid')
        self.root = Path(state_root)
        if not self.root.is_absolute() or self.root.is_symlink():
            raise BackupError('snapshot_absolute_private_root_required')
        self.root = self.root.resolve()
        try:
            if create: self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.root_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
            _private(os.fstat(self.root_fd), directory=True)
            flags = os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
            if create:
                try:
                    self.lock_fd = os.open(LEASE_NAME, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=self.root_fd)
                except FileExistsError:
                    self.lock_fd = os.open(LEASE_NAME, flags, dir_fd=self.root_fd)
            else:
                self.lock_fd = os.open(LEASE_NAME, flags, dir_fd=self.root_fd)
            _private(os.fstat(self.lock_fd))
            fcntl.flock(self.lock_fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            if database is not None and database.get('driver') == 'postgresql':
                import psycopg
                self.connection = psycopg.connect(database['dsn'], autocommit=True, connect_timeout=10)
                self.connection.execute('SET statement_timeout = 5000')
                function = 'pg_try_advisory_lock' if exclusive else 'pg_try_advisory_lock_shared'
                if self.connection.execute('SELECT ' + function + '(%s,%s)', LEASE_LOCK_KEY).fetchone()[0] is not True:
                    raise BackupError('snapshot_runtime_active')
            self.assert_current()
            if not exclusive and RESTORE_MARKER in os.listdir(self.root_fd):
                raise BackupError('snapshot_restore_incomplete')
        except BaseException as error:
            self.close()
            if isinstance(error, (KeyboardInterrupt, SystemExit, BackupError)):
                raise
            if isinstance(error, BlockingIOError):
                raise BackupError('snapshot_runtime_active') from None
            raise BackupError('snapshot_lease_unavailable') from None

    def assert_current(self):
        if self.root_fd is None or self.lock_fd is None:
            raise BackupError('snapshot_lease_closed')
        try:
            root, lock = os.fstat(self.root_fd), os.fstat(self.lock_fd)
            path_root, path_lock = os.stat(self.root, follow_symlinks=False), os.stat(LEASE_NAME, dir_fd=self.root_fd, follow_symlinks=False)
            if (root.st_dev, root.st_ino) != (path_root.st_dev, path_root.st_ino) or (lock.st_dev, lock.st_ino) != (path_lock.st_dev, path_lock.st_ino):
                raise BackupError('snapshot_lease_replaced')
            _private(root, directory=True); _private(lock)
            if self.connection is not None:
                mode = 'ExclusiveLock' if self.exclusive else 'ShareLock'
                row = self.connection.execute("SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid() AND classid=%s AND objid=%s AND objsubid=2 AND mode=%s AND granted)", (*LEASE_LOCK_KEY, mode)).fetchone()
                if row[0] is not True:
                    raise BackupError('snapshot_database_lease_lost')
        except BackupError:
            raise
        except Exception:
            raise BackupError('snapshot_lease_lost') from None

    def close(self):
        if self.connection is not None:
            try: self.connection.close()
            finally: self.connection = None
        for name in ('lock_fd', 'root_fd'):
            value = getattr(self, name)
            if value is not None:
                try: os.close(value)
                finally: setattr(self, name, None)

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


def declared_closure_profiles(context):
    """Finite signed read requirements; absence denotes an old snapshot."""
    if context is None:
        return ()
    if type(context) is not dict:
        raise BackupError('snapshot_closure_profiles_invalid')
    if 'required_closure_profiles' not in context:
        return ()
    value = context['required_closure_profiles']
    if type(value) is not list or not value or tuple(value) not in KNOWN_CLOSURE_PROFILE_SETS:
        raise BackupError('snapshot_closure_profiles_unsupported')
    return tuple(value)


def require_closure_features(context, *, job=None, metadata=None):
    """Do not admit new lineage through an old, weaker closure contract."""
    supported = declared_closure_profiles(context)
    needed = False
    if type(job) is dict and job.get('kind') == 'assess_evidence':
        request = job.get('payload')
        binding = request.get('binding') if type(request) is dict else None
        needed = type(binding) is dict and binding.get('version') == 2
    if type(metadata) is dict:
        reserved = metadata.get('_deterministic_receipt')
        needed = needed or metadata.get('profile') == LINEAGE_CLOSURE_PROFILE or (
            type(reserved) is dict and reserved.get('purpose') in (
                'native-source-lineage-body-v1', 'native-source-lineage-manifest-v1'))
    if needed and LINEAGE_CLOSURE_PROFILE not in supported:
        raise BackupError('snapshot_lineage_closure_feature_required')
    if type(job) is dict and job.get('kind') == 'intake_source':
        request, result = job.get('payload'), job.get('result')
        source = result.get('source') if type(result) is dict else None
        blocks_needed = (type(request) is dict and request.get('source_adapter_id') == 'documents-v2'
            or type(source) is dict and source.get('adapter_id') == 'documents-v2')
        if blocks_needed and SOURCE_BLOCK_CLOSURE_PROFILE not in supported:
            raise BackupError('snapshot_source_blocks_closure_feature_required')
    joined_profiles = {'native-typed-assurance-joined-v2', 'ha-cpswms-l1-measured-joined-v3',
        'ha-cpswms-l1-staging-consolidated-joined-v2', 'native-manual-joined-assurance-intake-v1'}
    request = job.get('payload') if type(job) is dict else None
    result = job.get('result') if type(job) is dict else None
    producer_needed = type(job) is dict and job.get('kind') == 'verify_assurance_proof' and (
        type(request) is dict and 'claim_profile' in request or type(result) is dict and 'claim_profile' in result)
    if producer_needed and PRODUCER_CLAIM_CLOSURE_PROFILE not in supported:
        raise BackupError('snapshot_producer_claim_closure_feature_required')
    if (producer_needed and DEPENDENCY_CLAIM_CLOSURE_PROFILE not in supported
            and any(type(part) is dict and part.get('claim_profile') == DEPENDENCY_CLAIM_CLOSURE_PROFILE
                    for part in (request, result))):
        raise BackupError('snapshot_dependency_claim_closure_feature_required')
    history_needed = type(job) is dict and (job.get('kind') == 'capture_assurance_history'
        or type(request) is dict and (request.get('profile') in joined_profiles
            or request.get('export_profile') == 'axiom-native-joined-assurance-report-v1'))
    if type(metadata) is dict:
        history_needed = history_needed or metadata.get('origin') in ('axiom-native-history-capture-v1', 'axiom-native-linked-assurance-v1','axiom-native-linked-assurance-v2')
        reserved = metadata.get('_deterministic_receipt')
        history_needed = history_needed or metadata.get('profile') in ('native-manual-joined-assurance-intake-v1','axiom-native-joined-assurance-report-v1') or (type(reserved) is dict and reserved.get('purpose') in ('native-manual-joined-record-v1','native-manual-joined-attempt-v1','native-manual-joined-conflict-v1'))
    if history_needed and context.get('schema_version') != 4:
        raise BackupError('snapshot_assurance_history_schema_version')
    if history_needed and HISTORY_CLOSURE_PROFILE not in supported:
        raise BackupError('snapshot_assurance_history_closure_feature_required')


def snapshot_context(config, *, deployment_id, runtime_revision, snapshot_id, signing_key_id,
                     schema_version=SCHEMA_VERSION, closure_profiles=DEFAULT_CLOSURE_PROFILES):
    for value in (deployment_id, snapshot_id, signing_key_id):
        if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value):
            raise BackupError('snapshot_context_identifier_invalid')
    if type(runtime_revision) is not str or not re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', runtime_revision):
        raise BackupError('snapshot_runtime_revision_invalid')
    try:
        driver = config['database']['driver']
        key = base64.b64decode(config['evidence_key_base64'], validate=True)
        if driver not in ('sqlite', 'postgresql') or len(key) != 32: raise ValueError()
        identities = sorted(repository_identity(row)[0] for row in config['repositories'])
        if len(identities) != len(set(identities)): raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise BackupError('snapshot_configuration_invalid') from None
    schema_for(schema_version)
    if type(closure_profiles) not in (tuple, list) or tuple(closure_profiles) not in KNOWN_CLOSURE_PROFILE_SETS:
        raise BackupError('snapshot_closure_profiles_unsupported')
    context = {'profile': SNAPSHOT_PROFILE, 'deployment_id': deployment_id, 'snapshot_id': snapshot_id,
            'runtime_revision': runtime_revision, 'database_driver': driver, 'schema_version': schema_version,
            'runtime_key_sha512': hashlib.sha512(key).hexdigest(), 'repository_ids': identities,
            'signing_key_id': signing_key_id, 'session_policy': 'excluded_reauthentication_required',
            'job_policy': 'terminal_only', 'keys_included': False, 'configuration_included': False}
    if closure_profiles:
        context['required_closure_profiles'] = list(closure_profiles)
    return context


def _columns(schema, names):
    connection=sqlite3.connect(':memory:')
    try:
        for statement in schema: connection.execute(statement)
        return {name: tuple(row[1] for row in connection.execute('PRAGMA table_info(' + name + ')')) for name in names}
    finally: connection.close()


TABLES_V2 = _columns(SCHEMA_V2, _TABLE_NAMES_V2)
_TABLE_NAMES_V3 = (*_TABLE_NAMES_V2, 'axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay')
TABLES_V3 = _columns(SCHEMA_V3, _TABLE_NAMES_V3)
TABLES = _columns(SCHEMA, (*_TABLE_NAMES_V3, 'axiom_runtime_assurance_history_heads', 'axiom_runtime_assurance_history_entries'))
SCHEMA_DIGEST = hashlib.sha512('\n'.join(SCHEMA).encode()).hexdigest()
SCHEMA_DIGEST_V2 = hashlib.sha512('\n'.join(SCHEMA_V2).encode()).hexdigest()
SCHEMA_DIGEST_V3 = hashlib.sha512('\n'.join(SCHEMA_V3).encode()).hexdigest()


def schema_for(version):
    if type(version) is not int or version not in (2, 3, 4):
        raise BackupError('snapshot_schema_mismatch')
    return {2: (SCHEMA_V2, TABLES_V2, SCHEMA_DIGEST_V2),
            3: (SCHEMA_V3, TABLES_V3, SCHEMA_DIGEST_V3),
            4: (SCHEMA, TABLES, SCHEMA_DIGEST)}[version]
_FILE = re.compile(r'(?:blobs/[a-f0-9]{128}\.blob|receipts/[a-f0-9]{128}/[a-f0-9]{32}\.receipt)')


def _read_files(lease):
    files, total = [], 0
    def walk(directory, prefix=''):
        nonlocal total
        for name in sorted(os.listdir(directory)):
            info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                _private(info, directory=True)
                allowed = (not prefix and name in ('blobs', 'receipts')) or prefix == 'receipts' and re.fullmatch('[a-f0-9]{128}', name)
                if not allowed: raise BackupError('snapshot_evidence_path_invalid')
                descriptor = os.open(name, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory)
                try: walk(descriptor, prefix + '/' + name if prefix else name)
                finally: os.close(descriptor)
            else:
                _private(info)
                if name == '.write.lock':
                    if info.st_size != 0: raise BackupError('snapshot_evidence_lock_invalid')
                    continue
                path = prefix + '/' + name if prefix else name
                if not _FILE.fullmatch(path): raise BackupError('snapshot_evidence_path_invalid')
                if info.st_size > MAX_CONTENT_BYTES: raise BackupError('snapshot_state_byte_limit')
                descriptor = os.open(name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0), dir_fd=directory)
                with os.fdopen(descriptor, 'rb') as stream:
                    opened = os.fstat(stream.fileno()); _private(opened)
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino): raise BackupError('snapshot_state_changed')
                    raw = stream.read(MAX_CONTENT_BYTES + 1)
                    after = os.fstat(stream.fileno())
                total += len(raw)
                if total > MAX_CONTENT_BYTES or len(files) >= 4096: raise BackupError('snapshot_state_byte_limit')
                if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns): raise BackupError('snapshot_state_changed')
                files.append({'path': path, 'content_base64': base64.b64encode(raw).decode(), 'sha512': hashlib.sha512(raw).hexdigest()})
    if 'evidence' not in os.listdir(lease.root_fd): raise BackupError('snapshot_evidence_missing')
    descriptor = os.open('evidence', os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=lease.root_fd)
    try:
        _private(os.fstat(descriptor), directory=True); walk(descriptor)
    finally: os.close(descriptor)
    return files



def _check_database_layout(connection, driver, version=SCHEMA_VERSION):
    _, tables, _ = schema_for(version)
    def first(row): return next(iter(row.values())) if hasattr(row, 'values') else row[0]
    if driver=='sqlite':
        names={first(row) for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'") if first(row).startswith('axiom_runtime_')}
    else:
        names={first(row) for row in connection.execute('SELECT tablename FROM pg_tables WHERE schemaname=current_schema()') if first(row).startswith('axiom_runtime_')}
    if names!=set(tables): raise BackupError('snapshot_database_layout_mismatch')
    for name,expected in tables.items():
        if driver=='sqlite': columns=tuple(row[1] for row in connection.execute('PRAGMA table_info('+name+')'))
        else: columns=tuple(first(row) for row in connection.execute('SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=%s ORDER BY ordinal_position',(name,)))
        if columns!=expected: raise BackupError('snapshot_database_layout_mismatch')
    if version not in (3, 4): return
    required = {
        'axiom_runtime_assurance_proofs': {('p', ('id',)), ('u', ('repository_id','id')),
            ('f', ('repository_id',), 'axiom_runtime_repositories', ('id',))},
        'axiom_runtime_assurance_replay': {('p', ('repository_id','execution_key')),
            ('f', ('repository_id','first_proof_id'), 'axiom_runtime_assurance_proofs', ('repository_id','id'))}}
    if version == 4:
        required.update({
            'axiom_runtime_assurance_history_heads': {('p', ('scope_id',))},
            'axiom_runtime_assurance_history_entries': {('p', ('id',)), ('u', ('scope_id', 'sequence')),
                ('f', ('scope_id',), 'axiom_runtime_assurance_history_heads', ('scope_id',))}})
    for name,expected in required.items():
        actual=set()
        if driver=='sqlite':
            info=list(connection.execute('PRAGMA table_info('+name+')'))
            actual.add(('p',tuple(row[1] for row in sorted(info,key=lambda row:row[5]) if row[5])))
            for index in connection.execute('PRAGMA index_list('+name+')'):
                if index[2] and index[3]!='pk': actual.add(('u',tuple(row[2] for row in connection.execute('PRAGMA index_info('+index[1]+')'))))
            foreign={}
            for row in connection.execute('PRAGMA foreign_key_list('+name+')'): foreign.setdefault(row[0],[]).append(row)
            for rows in foreign.values():
                rows.sort(key=lambda row:row[1]);actual.add(('f',tuple(row[3] for row in rows),rows[0][2],tuple(row[4] for row in rows)))
        else:
            query="""SELECT c.contype,
              ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY AS k(num,ord) JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.num ORDER BY k.ord) AS local_columns,
              CASE WHEN c.contype='f' THEN (SELECT relname FROM pg_class WHERE oid=c.confrelid) END AS foreign_table,
              ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY AS k(num,ord) JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.num ORDER BY k.ord) AS foreign_columns
              FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace
              WHERE n.nspname=current_schema() AND t.relname=%s AND c.contype IN ('p','u','f')"""
            for row in connection.execute(query,(name,)):
                values=list(row.values()) if hasattr(row,'values') else row
                actual.add((values[0],tuple(values[1]),values[2],tuple(values[3])) if values[0]=='f' else (values[0],tuple(values[1])))
        if actual!=expected: raise BackupError('snapshot_assurance_constraint_mismatch')


@contextmanager
def _readonly_sqlite(config,lease):
    """Never let SQLite initialize/recover WAL files in observed source state.

    Under the existing exclusive operator lease, copy the stable DB/WAL/SHM
    bytes with no-follow OS reads. SQLite may recover only that private copy.
    """
    maximum=config.get('streaming_snapshot',{}).get('max_bytes',MAX_CONTENT_BYTES)
    if type(maximum) is not int or maximum<1:raise BackupError('snapshot_state_byte_limit')
    lease.assert_current();rootfd=getattr(lease,'root_fd',None);owned=rootfd is None
    if owned:rootfd=os.open(lease.root,os.O_RDONLY|os.O_DIRECTORY|getattr(os,'O_NOFOLLOW',0))
    captured={};total=0
    try:
        with tempfile.TemporaryDirectory(prefix='axiom-observed-sqlite-') as scratch:
            folder=Path(scratch)
            for name in ('runtime.sqlite3','runtime.sqlite3-wal','runtime.sqlite3-shm'):
                try:info=os.stat(name,dir_fd=rootfd,follow_symlinks=False)
                except FileNotFoundError:
                    if name=='runtime.sqlite3':raise BackupError('snapshot_database_missing')
                    captured[name]=None;continue
                _private(info);total+=info.st_size
                if total>maximum:raise BackupError('snapshot_state_byte_limit')
                fd=os.open(name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),dir_fd=rootfd)
                with os.fdopen(fd,'rb') as source,open(folder/name,'xb') as target:
                    opened=os.fstat(source.fileno());_private(opened)
                    if (opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino):raise BackupError('snapshot_state_changed')
                    remaining=opened.st_size
                    while remaining:
                        lease.assert_current();chunk=source.read(min(1024**2,remaining))
                        if not chunk:raise BackupError('snapshot_state_changed')
                        target.write(chunk);remaining-=len(chunk)
                    if source.read(1):raise BackupError('snapshot_state_changed')
                    after=os.fstat(source.fileno())
                (folder/name).chmod(0o600)
                identity=lambda row:(row.st_dev,row.st_ino,row.st_size,row.st_mtime_ns,row.st_ctime_ns)
                if identity(after)!=identity(opened):raise BackupError('snapshot_state_changed')
                captured[name]=identity(opened)
            connection=sqlite3.connect(folder/'runtime.sqlite3',isolation_level=None,timeout=1)
            try:
                connection.execute('PRAGMA query_only=ON')
                yield connection
            finally:connection.close()
            for name,expected in captured.items():
                try:info=os.stat(name,dir_fd=rootfd,follow_symlinks=False)
                except FileNotFoundError:
                    if expected is not None:raise BackupError('snapshot_state_changed')
                    continue
                if expected is None or (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)!=expected:
                    raise BackupError('snapshot_state_changed')
            lease.assert_current()
    finally:
        if owned:os.close(rootfd)


@contextmanager
def _source_database(config, lease, version=SCHEMA_VERSION):
    connection = None
    driver = config['database']['driver']
    try:
        if driver == 'sqlite':
            with _readonly_sqlite(config,lease) as selected:
                selected.execute('BEGIN')
                if selected.execute('PRAGMA quick_check').fetchall() != [('ok',)]: raise BackupError('snapshot_database_integrity_failed')
                _check_database_layout(selected,driver,version)
                yield selected, '?'
        else:
            import psycopg
            connection = psycopg.connect(config['database']['dsn'], autocommit=False, connect_timeout=10)
            connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            connection.execute('SET LOCAL lock_timeout = 1000'); connection.execute('SET LOCAL statement_timeout = 5000')
            connection.execute('LOCK TABLE ' + ','.join(schema_for(version)[1]) + ' IN SHARE MODE')
            _check_database_layout(connection,driver,version)
            yield connection, '%s'
        lease.assert_current()
    except BackupError:
        raise
    except Exception:
        raise BackupError('snapshot_database_capture_failed') from None
    finally:
        if connection is not None:
            try: connection.rollback()
            finally: connection.close()


def _read_tables(connection, version=SCHEMA_VERSION):
    _, columns_by_table, _ = schema_for(version)
    tables = {}
    for name, columns in columns_by_table.items():
        if name == 'axiom_runtime_sessions':
            tables[name] = []
            continue
        rows = connection.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns[:2] if name == 'axiom_runtime_events' else columns[:1])).fetchmany(10001)
        if len(rows) > 10000: raise BackupError('snapshot_database_row_limit')
        tables[name] = [list(row) for row in rows]
    if tables['axiom_runtime_schema'] != [[1, version]]: raise BackupError('snapshot_schema_mismatch')
    kind = columns_by_table['axiom_runtime_jobs'].index('kind')
    if any(row[kind] == 'intake_native_result' for row in tables['axiom_runtime_jobs']):
        raise BackupError('snapshot_native_result_stream_profile_required')
    if any(row[kind] == 'verify_assurance_proof' for row in tables['axiom_runtime_jobs']):
        raise BackupError('snapshot_assurance_proof_stream_profile_required')
    if version in (3, 4) and any(tables[name] for name in ('axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay')):
        raise BackupError('snapshot_assurance_proof_stream_profile_required')
    if (any(row[kind] == 'capture_assurance_history' for row in tables['axiom_runtime_jobs'])
            or version == 4 and any(tables[name] for name in ('axiom_runtime_assurance_history_heads', 'axiom_runtime_assurance_history_entries'))):
        raise BackupError('snapshot_assurance_history_stream_profile_required')
    state = columns_by_table['axiom_runtime_jobs'].index('state')
    if any(row[state] not in TERMINAL for row in tables['axiom_runtime_jobs']): raise BackupError('snapshot_active_jobs_present')
    return tables



def _state_bytes(value):
    def check(item,depth=0):
        if depth>64: raise BackupError('snapshot_state_depth_limit')
        if type(item) is dict:
            if any(type(key) is not str for key in item): raise BackupError('snapshot_state_invalid')
            for child in item.values(): check(child,depth+1)
        elif type(item) is list:
            for child in item: check(child,depth+1)
        elif type(item) not in (str,int,float,bool,type(None)): raise BackupError('snapshot_state_invalid')
    try:
        check(value)
        raw=json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    except (ValueError,TypeError,RecursionError,UnicodeError): raise BackupError('snapshot_state_invalid') from None
    if len(raw)>MAX_CONTENT_BYTES: raise BackupError('snapshot_state_byte_limit')
    return raw

def _parsed_state(raw):
    def unique(pairs):
        value = {}
        for key, child in pairs:
            if key in value: raise BackupError('snapshot_duplicate_key')
            value[key] = child
        return value
    try:
        value = json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(BackupError('snapshot_nonfinite_json')))
        if (type(value) is not dict or set(value) != {'profile', 'schema_digest', 'tables', 'evidence'}
                or value['profile'] != SNAPSHOT_PROFILE
                or type(value['tables']) is not dict
                or type(value['evidence']) is not list or len(value['evidence']) > 4096): raise BackupError('snapshot_state_contract_invalid')
        version = value['tables'].get('axiom_runtime_schema')
        if version not in ([[1,2]], [[1,3]], [[1,4]]): raise BackupError('snapshot_schema_mismatch')
        _, tables, schema_digest = schema_for(version[0][1])
        if value['schema_digest'] != schema_digest or set(value['tables']) != set(tables):
            raise BackupError('snapshot_state_contract_invalid')
        if _state_bytes(value) != raw: raise BackupError('snapshot_state_noncanonical')
        return value
    except BackupError:
        raise
    except Exception:
        raise BackupError('snapshot_state_invalid') from None



@contextmanager
def _child_directory(root_fd, parts):
    descriptor=os.dup(root_fd)
    try:
        for name in parts:
            try: os.mkdir(name,0o700,dir_fd=descriptor)
            except FileExistsError: pass
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|getattr(os,'O_NOFOLLOW',0),dir_fd=descriptor)
            try: _private(os.fstat(child),directory=True)
            except BaseException: os.close(child);raise
            os.close(descriptor);descriptor=child
        yield descriptor
        os.fsync(descriptor)
    finally: os.close(descriptor)


def _publish_file(root_fd, relative, raw):
    parts=relative.split('/')
    with _child_directory(root_fd,parts[:-1]) as directory:
        descriptor=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
        with os.fdopen(descriptor,'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())

def _stage_state(payload, config, folder, *, context=None):
    """Validate complete captured state, AEAD records and digests before publication."""
    from .evidence import EvidenceStore
    from .jobs import RuntimeJobs
    from .store import ReadOnlySQLiteStore
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = base64.b64decode(config['evidence_key_base64'], validate=True)
    database_key = HKDF(algorithm=hashes.SHA512(), length=32, salt=None, info=b'axiom-runtime/database/v1').derive(key)
    version = payload['tables']['axiom_runtime_schema'][0][1]
    schema, tables, _ = schema_for(version)
    db_path = folder / 'runtime.sqlite3'
    connection = sqlite3.connect(db_path)
    try:
        connection.execute('PRAGMA foreign_keys=ON')
        for statement in schema: connection.execute(statement)
        for name, columns in tables.items():
            rows = payload['tables'][name]
            if type(rows) is not list or len(rows) > 10000: raise BackupError('snapshot_database_row_limit')
            for row in rows:
                if type(row) is not list or len(row) != len(columns) or any(type(v) not in (str,int,float,type(None)) for v in row): raise BackupError('snapshot_database_row_invalid')
                connection.execute('INSERT INTO ' + name + '(' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')', row)
        connection.commit()
        if _read_tables(connection,version) != payload['tables'] or payload['tables']['axiom_runtime_sessions']:
            raise BackupError('snapshot_database_contract_invalid')
    finally: connection.close()
    db_path.chmod(0o600)
    evidence = folder / 'evidence'; evidence.mkdir(mode=0o700)
    names = set(); total = 0
    for item in payload['evidence']:
        if type(item) is not dict or set(item) != {'path','content_base64','sha512'} or type(item['path']) is not str or not _FILE.fullmatch(item['path']) or item['path'] in names:
            raise BackupError('snapshot_evidence_manifest_invalid')
        names.add(item['path'])
        raw = base64.b64decode(item['content_base64'], validate=True); total += len(raw)
        if total > MAX_CONTENT_BYTES or hashlib.sha512(raw).hexdigest() != item['sha512']: raise BackupError('snapshot_evidence_digest_mismatch')
        descriptor=os.open(evidence,os.O_RDONLY|os.O_DIRECTORY)
        try: _publish_file(descriptor,item['path'],raw)
        finally: os.close(descriptor)
        if item['path'].startswith('blobs/'):
            digest = Path(item['path']).stem
            if len(raw)<32 or raw[:4]!=b'AXE1': raise BackupError('snapshot_evidence_envelope_invalid')
            content = AESGCM(key).decrypt(raw[4:16],raw[16:],('AXIOM-BLOB-v1:sha512:'+digest).encode())
            if hashlib.sha512(content).hexdigest()!=digest: raise BackupError('snapshot_evidence_digest_mismatch')
    store = ReadOnlySQLiteStore(db_path,database_key,schema_version=version)
    try:
        jobs = RuntimeJobs(store)
        repositories = jobs.repositories()
        expected = sorted(repository_identity(row)[0] for row in config['repositories'])
        if sorted(row['id'] for row in repositories) != expected: raise BackupError('snapshot_repository_mismatch')
        for row in payload['tables']['axiom_runtime_jobs']:
            jobs.get(row[0]); jobs.events(row[0])
        with EvidenceStore(evidence,key) as records:
            receipt_roots={records._repo(repo) for repo in expected}
            if any(name.split('/')[1] not in receipt_roots for name in names if name.startswith('receipts/')):
                raise BackupError('snapshot_repository_mismatch')
            for repo in expected:
                for receipt in records.list(repo):
                    require_closure_features(context, metadata=receipt['metadata'])
                    records.get(repo,receipt['id'])
            for source in payload['tables']['axiom_runtime_repositories']:
                document=store.decode_document(source[tables['axiom_runtime_repositories'].index('document')],table='repositories',column='document',record_id=source[0])
                identity=store.decode_document(source[tables['axiom_runtime_repositories'].index('identity')],table='repositories',column='identity',record_id=source[0])
                if repository_identity(document)[1]!=identity: raise BackupError('snapshot_repository_mismatch')
            for source in payload['tables']['axiom_runtime_jobs']:
                job=jobs.get(source[0]);repo=job['repository_id'];kind=job['kind'];request=job['payload'];result=job['result']
                if kind in ('intake_source', 'compare_sources', 'record_source_review'):
                    require_closure_features(context, job=job)
                    from types import SimpleNamespace
                    from .source_jobs import validate_snapshot
                    validate_snapshot(SimpleNamespace(jobs=jobs, evidence=records), job)
                if kind == 'verify_evidence':
                    from types import SimpleNamespace
                    from .evidence_assurance_jobs import validate_snapshot
                    validate_snapshot(SimpleNamespace(jobs=jobs, evidence=records), job)
                if kind in ('evaluate','assess_evidence') and 'evidence_id' in request:
                    records.get(repo,request['evidence_id'])
                if kind == 'assess_evidence':
                    from types import SimpleNamespace
                    from .source_lineage import validate_job
                    require_closure_features(context, job=job)
                    validate_job(SimpleNamespace(jobs=jobs,evidence=records),job)
                if kind in ('prepare_proposal','apply_proposal'):
                    field='evaluation_job_id' if kind=='prepare_proposal' else 'proposal_job_id'
                    parent=jobs.get(request[field])
                    if parent['repository_id']!=repo:
                        raise BackupError('snapshot_parent_job_mismatch')
                    from types import SimpleNamespace
                    from .snapshot_closure import validate_native_report
                    validate_native_report(SimpleNamespace(jobs=jobs,evidence=records),job,originals_allowed=False)
                if job['state']=='succeeded' and kind=='intake_evidence':
                    records.get(repo,result['id'])
                if job['state']=='succeeded' and kind=='collect_ci':
                    archive_id=result['archive_evidence_id'];records.get(repo,archive_id)
                    for member in result['members']:
                        _,receipt=records.get(repo,member['evidence_id'])
                        if receipt['metadata'].get('archive_evidence_id')!=archive_id or receipt['metadata'].get('member')!=member['name']:
                            raise BackupError('snapshot_evidence_reference_mismatch')
    finally: store.close()
    connection=sqlite3.connect(db_path)
    try: connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    finally: connection.close()
    return db_path,evidence


def _backup_runtime(config, *, deployment_id, runtime_revision, snapshot_id, encryption_key, signer, key_id, private_key_path):
    """Capture real quiescent runtime tables/files; credentials and sessions excluded."""
    context = snapshot_context(config,deployment_id=deployment_id,runtime_revision=runtime_revision,snapshot_id=snapshot_id,signing_key_id=key_id)
    key=base64.b64decode(config['evidence_key_base64'],validate=True)
    if encryption_key == key: raise BackupError('snapshot_separate_backup_key_required')
    with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
        with _source_database(config,lease) as (connection,_):
            # Explicit profile refusal precedes active-job/Originals/parent
            # handling for every native-intake state, capture and restore.
            tables=_read_tables(connection)
            allowed={LEASE_NAME,'evidence','runtime.sqlite3','runtime.sqlite3-wal','runtime.sqlite3-shm'} if config['database']['driver']=='sqlite' else {LEASE_NAME,'evidence'}
            if set(os.listdir(lease.root_fd))-allowed: raise BackupError('snapshot_unexpected_state_entry')
            for name in os.listdir(lease.root_fd):
                if name!='evidence': _private(os.stat(name,dir_fd=lease.root_fd,follow_symlinks=False))
            files=_read_files(lease)
            payload={'profile':SNAPSHOT_PROFILE,'schema_digest':SCHEMA_DIGEST,'tables':tables,'evidence':files}
            raw=_state_bytes(payload)
            if len(raw)>MAX_CONTENT_BYTES: raise BackupError('snapshot_state_byte_limit')
            with tempfile.TemporaryDirectory(prefix='axiom-snapshot-validation-') as temporary:
                _stage_state(payload,config,Path(temporary),context=context)
            lease.assert_current()
        return seal_snapshot(raw,context,encryption_key=encryption_key,signer=signer,key_id=key_id,private_key_path=private_key_path)



def backup_runtime(config, *, deployment_id, runtime_revision, snapshot_id, encryption_key, signer, key_id, private_key_path):
    try:
        return _backup_runtime(config,deployment_id=deployment_id,runtime_revision=runtime_revision,snapshot_id=snapshot_id,
            encryption_key=encryption_key,signer=signer,key_id=key_id,private_key_path=private_key_path)
    except (BackupError,KeyboardInterrupt,SystemExit): raise
    except Exception: raise BackupError('snapshot_capture_failed') from None

def restore_runtime(config, bundle, *, expected_context, encryption_key, verifier):
    """Restore only into a fresh root/database; never replace an existing deployment."""
    try:
        version=expected_context['schema_version'];schema,tables,_=schema_for(version)
        actual=snapshot_context(config,deployment_id=expected_context['deployment_id'],runtime_revision=expected_context['runtime_revision'],snapshot_id=expected_context['snapshot_id'],signing_key_id=expected_context['signing_key_id'],schema_version=version,closure_profiles=declared_closure_profiles(expected_context))
        if actual != expected_context: raise BackupError('snapshot_restore_context_mismatch')
        if encryption_key == base64.b64decode(config['evidence_key_base64'],validate=True): raise BackupError('snapshot_separate_backup_key_required')
        raw=open_snapshot(bundle,expected_context,encryption_key=encryption_key,verifier=verifier)
        payload=_parsed_state(raw)
        if payload['tables']['axiom_runtime_schema'] != [[1,version]]: raise BackupError('snapshot_schema_mismatch')
        with tempfile.TemporaryDirectory(prefix='axiom-restore-validation-') as temporary:
            db_path,evidence=_stage_state(payload,config,Path(temporary),context=expected_context)
            with RuntimeLease(config['state_root'],exclusive=True,database=config['database']) as lease:
                if set(os.listdir(lease.root_fd))!={LEASE_NAME}: raise BackupError('snapshot_fresh_destination_required')
                driver=config['database']['driver']; connection=None; published=[]
                # Keep marker on interruption/crash until deliberate operator reconciliation.
                descriptor=os.open(RESTORE_MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=lease.root_fd)
                with os.fdopen(descriptor,'wb') as stream: stream.write(b'AXIOM restore incomplete; do not activate\n'); stream.flush(); os.fsync(stream.fileno())
                os.fsync(lease.root_fd)
                try:
                    if driver=='postgresql':
                        import psycopg
                        connection=psycopg.connect(config['database']['dsn'],autocommit=False,connect_timeout=10)
                        connection.execute('SET LOCAL lock_timeout=1000');connection.execute('SET LOCAL statement_timeout=5000')
                        connection.execute('SELECT pg_advisory_xact_lock(19800817,1)')
                        present=connection.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_schema() AND tablename LIKE 'axiom_runtime_%'").fetchall()
                        if present: raise BackupError('snapshot_fresh_database_required')
                        for statement in schema: connection.execute(statement)
                        for name,columns in tables.items():
                            for row in payload['tables'][name]: connection.execute('INSERT INTO '+name+'('+','.join(columns)+') VALUES ('+','.join('%s' for _ in columns)+')',row)
                    lease.assert_current()
                    # No replacing rename: every destination was absent and lease-protected.
                    if driver=='sqlite':
                        with open(db_path,'rb') as stream:
                            descriptor=os.open('runtime.sqlite3',os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=lease.root_fd)
                            published.append('runtime.sqlite3')
                            with os.fdopen(descriptor,'wb') as output:
                                output.write(stream.read()); output.flush(); os.fsync(output.fileno())
                    os.mkdir('evidence',0o700,dir_fd=lease.root_fd);published.append('evidence')
                    for entry in payload['evidence']:
                        lease.assert_current()
                        _publish_file(lease.root_fd,'evidence/'+entry['path'],(evidence/entry['path']).read_bytes())
                    for name in ('blobs','receipts'):
                        with _child_directory(lease.root_fd,['evidence',name]): pass
                    lease.assert_current();os.fsync(lease.root_fd)
                    if connection is not None: connection.commit()
                    os.unlink(RESTORE_MARKER,dir_fd=lease.root_fd);os.fsync(lease.root_fd)
                except BaseException:
                    if connection is not None: connection.rollback()
                    # Preserve the marker even after cleanup; activation needs deliberate reconciliation.
                    import shutil
                    for name in reversed(published):
                        if name=='evidence': shutil.rmtree(name,dir_fd=lease.root_fd)
                        else: os.unlink(name,dir_fd=lease.root_fd)
                    raise
                finally:
                    if connection is not None: connection.close()
        return {'restored':True,'destination':'fresh','schema_version':version,'repositories':len(expected_context['repository_ids']),
                'jobs':len(payload['tables']['axiom_runtime_jobs']),'evidence_files':len(payload['evidence']),
                'sessions_restored':False,'reauthentication_required':True,'runtime_revision':expected_context['runtime_revision']}
    except BackupError: raise
    except (KeyboardInterrupt,SystemExit): raise
    except Exception: raise BackupError('snapshot_restore_failed') from None
