"""Actual disposable PostgreSQL retained-reference/snapshot proofs.

Only an explicitly supplied Goal/CI runtime_test DB is reset under the shared
exclusive snapshot-tests.lock. Source/target DBs, live providers and user services
are untouched. Metadata-only synthetic handlers never claim native report output.
The real native positive uses the existing OPA/report/Original custody fixture.
"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests/axiom_runtime')]
import test_axiom_runtime_proposal_references as reference_fixture
from lib.axiom_runtime import native_report_jobs, native_result_reads, proposal_references
from lib.axiom_runtime import recovery, store as state_store, streaming_snapshots
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, digest
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.snapshots import RuntimeLease


TABLES = (
    'axiom_runtime_schema', 'axiom_runtime_repositories', 'axiom_runtime_jobs',
    'axiom_runtime_events', 'axiom_runtime_approvals', 'axiom_runtime_sessions',
    'axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay',
    'axiom_runtime_assurance_history_heads', 'axiom_runtime_assurance_history_entries',
)
PAGE_WHERE = 'FROM axiom_runtime_jobs j WHERE j.repository_id=? AND j.kind=? AND j.state=?'


class ProposalReferencesPostgreSQLTests(unittest.TestCase):
    """Composition only: never inherit/discover the eight SQLite methods."""
    def setUp(self):
        import psycopg
        from psycopg.conninfo import conninfo_to_dict

        self._mapping = None
        if os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'):
            from schema4_postgres_fixture import load
            self._mapping = load()
            path = self._mapping.path
            self._dsn = self._mapping.dsn('main')
            self._expected_database = 'axiom_schema4_test_main_' + self._mapping.nonce
        else:
            selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
            if not selected:
                self.skipTest('Explicit dedicated PostgreSQL config not supplied')
            path = Path(selected)
            try:
                info = path.lstat()
                if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
                        or info.st_uid != os.geteuid() or info.st_nlink != 1
                        or stat.S_IMODE(info.st_mode) != 0o600):
                    raise ValueError()
                settings = json.loads(path.read_bytes())
                self._dsn = settings['runtime_dsn']
                if conninfo_to_dict(self._dsn).get('dbname') != 'runtime_test':
                    raise ValueError()
            except (OSError, ValueError, KeyError, TypeError):
                raise RuntimeError('explicit_private_runtime_test_config_required') from None
            self._expected_database = 'runtime_test'
        self._psycopg = psycopg
        descriptor = os.open(path.parent / 'snapshot-tests.lock',
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        self.addCleanup(os.close, descriptor)
        lock = os.fstat(descriptor)
        if (not stat.S_ISREG(lock.st_mode) or lock.st_uid != os.geteuid()
                or lock.st_nlink != 1 or stat.S_IMODE(lock.st_mode) != 0o600):
            raise RuntimeError('private_postgres_test_lock_required')
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('isolated_postgres_test_already_owned') from None
        self.addCleanup(self.reset_database)
        self.reset_database()
        self.fixture = reference_fixture.ProposalReferenceFixture(methodName='runTest')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        prior = self.fixture.app
        self._providers = prior.providers
        prior.close()
        root = Path(self.fixture.config['state_root'])
        self.assertEqual(root, self.fixture.folder / 'state')
        for suffix in ('', '-wal', '-shm'):
            try:
                (root / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError:
                pass
        self.fixture.config['database'] = {'driver': 'postgresql', 'dsn': self._dsn}
        self.reopen_application()
        self.assertEqual(self.app.jobs.store.dialect, 'postgresql')

    @property
    def app(self):
        return self.fixture.app

    def connection(self):
        try:
            db = self._psycopg.connect(self._dsn, autocommit=True, connect_timeout=5,
                options='-c lock_timeout=1500 -c statement_timeout=5000')
            if db.execute('SELECT current_database()').fetchone()[0] != self._expected_database:
                db.close()
                raise ValueError()
            if self._mapping is not None:
                row=db.execute("SELECT current_user,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()").fetchone()
                if row != ('axiom_schema4_test_owner','axiom_schema4_test_owner',self._mapping.claim):
                    db.close();raise ValueError()
            return db
        except Exception:
            raise RuntimeError('dedicated_postgres_connection_unavailable') from None

    def reset_database(self):
        if self._mapping is not None:
            # Setup/cleanup are quiescent. Actual test readers/writers may use
            # separate own connections; no foreign client is admitted here.
            with self._mapping.connection('main') as db:
                names={row[0] for row in db.execute(
                    "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public'").fetchall()}
                if not names.issubset(set(TABLES)):
                    raise RuntimeError('unexpected_table_in_disposable_runtime_database')
            self._mapping.clean(('main',))
            return
        with self.connection() as db:
            names = {row[0] for row in db.execute(
                "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public'").fetchall()}
            if not names.issubset(set(TABLES)):
                raise RuntimeError('unexpected_table_in_disposable_runtime_database')
            db.execute('DROP TABLE IF EXISTS ' + ','.join(reversed(TABLES)))

    def reopen_application(self):
        app = create_runtime(self.fixture.config)
        app.providers = self._providers
        self.fixture.use_application(app)
        return app

    @contextmanager
    def observe_page(self, *, before_select=None, after_fetch=None):
        """Observe the actual fixed PG page statement; do not mock DB results."""
        original = state_store.Session.execute
        observations = []
        case = self
        class Cursor:
            def __init__(self, value, session, record):
                self.value, self.session, self.record = value, session, record
            def __getattr__(self, name):
                return getattr(self.value, name)
            def fetchall(self):
                rows = self.value.fetchall()
                self.record['rows'] = rows
                if after_fetch is not None:
                    after_fetch(self.session, rows)
                return rows
        def execute(session, query, parameters=()):
            compact = ' '.join(query.split())
            selected = session.dialect == 'postgresql' and PAGE_WHERE in compact
            if selected:
                case.assertNotIn('FOR UPDATE', compact.upper())
                case.assertIn('_snapshot_events', compact)
                case.assertNotRegex(compact, r'\bj\.(payload|result)\b')
                record = {'query': compact, 'parameters': tuple(parameters),
                    'reader_backend_pid': session.connection.info.backend_pid}
                observations.append(record)
                if before_select is not None:
                    before_select(session)
            result = original(session, query, parameters)
            return Cursor(result, session, record) if selected else result
        with patch.object(state_store.Session, 'execute', new=execute):
            yield observations

    @contextmanager
    def no_bodies(self):
        original = self.app.jobs.store.decode_document
        body_reads = []
        def decode(value, **context):
            if context['table'] == 'jobs' and context['column'] in ('payload', 'result'):
                body_reads.append(context)
                raise AssertionError('Reference browse decrypted a job body')
            return original(value, **context)
        with ExitStack() as stack:
            stack.enter_context(patch.object(self.app.jobs.store, 'decode_document', side_effect=decode))
            stack.enter_context(patch.object(self.app.evidence, 'get', side_effect=AssertionError('Evidence body walk')))
            for name in ('get_receipt', 'verify_closure', 'open_verified', 'read_verified'):
                stack.enter_context(patch.object(self.app.originals, name,
                    side_effect=AssertionError('Original body/receipt walk')))
            stack.enter_context(patch.object(native_report_jobs, 'is_native_job',
                side_effect=AssertionError('List-time native classification')))
            yield body_reads
        self.assertEqual(body_reads, [])

    def test_reset_refuses_unknown_table_preserving_rows_and_missing_table_semantics(self):
        if self._mapping is not None:
            return self.mapped_reset_counterprobe()
        from psycopg import sql

        # Genuine sealed job/event rows coexist with explicitly SYNTHETIC raw
        # proof/replay sentinels. The latter prove reset preservation only;
        # they are never read as authenticated runtime assurance proofs.
        self.fixture.synthetic_references(1)
        self.app.close()
        sentinel = 'axiom_runtime_unexpected_fixture_sentinel'
        created = False
        with self.connection() as db:
            def table_names():
                return {row[0] for row in db.execute(
                    "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public'").fetchall()}

            def rows(names):
                return {name: db.execute(sql.SQL(
                    'SELECT to_jsonb(t)::text FROM {} AS t ORDER BY 1'
                ).format(sql.Identifier(name))).fetchall() for name in sorted(names)}

            self.assertEqual(table_names(), set(TABLES))
            self.assertNotIn(sentinel, table_names())
            proof = 'SYNTHETIC-reset-preservation-proof'
            db.execute('INSERT INTO axiom_runtime_assurance_proofs '
                '(id,repository_id,request_digest,document) VALUES (%s,%s,%s,%s)',
                (proof, self.fixture.repo, '0' * 128, 'SYNTHETIC reset sentinel'))
            db.execute('INSERT INTO axiom_runtime_assurance_replay '
                '(repository_id,execution_key,first_proof_id,claim_digest,document) '
                'VALUES (%s,%s,%s,%s,%s)', (self.fixture.repo,
                    'SYNTHETIC-reset-execution', proof, '0' * 128, 'SYNTHETIC reset sentinel'))
            try:
                db.execute(sql.SQL('CREATE TABLE {} (value TEXT NOT NULL)').format(
                    sql.Identifier(sentinel)))
                created = True
                db.execute(sql.SQL('INSERT INTO {} (value) VALUES (%s)').format(
                    sql.Identifier(sentinel)), ('SYNTHETIC foreign-table sentinel',))
                for missing in (False, True):
                    with self.subTest(missing_known_table=missing):
                        if missing:
                            self.assertEqual(db.execute(
                                'SELECT COUNT(*) FROM axiom_runtime_sessions').fetchone()[0], 0)
                            db.execute('DROP TABLE axiom_runtime_sessions')
                        names = table_names()
                        before = rows(names)
                        self.assertTrue(before['axiom_runtime_jobs'])
                        self.assertTrue(before['axiom_runtime_events'])
                        self.assertTrue(before['axiom_runtime_assurance_proofs'])
                        self.assertTrue(before['axiom_runtime_assurance_replay'])
                        with self.assertRaisesRegex(RuntimeError,
                                '^unexpected_table_in_disposable_runtime_database$'):
                            self.reset_database()
                        self.assertEqual(table_names(), names)
                        self.assertEqual(rows(names), before)
            finally:
                # Remove only this test's known sentinel, never an arbitrary
                # unexpected table discovered by the fixture safety guard.
                if created:
                    db.execute(sql.SQL('DROP TABLE {}').format(sql.Identifier(sentinel)))
            self.assertEqual(table_names(), set(TABLES) - {'axiom_runtime_sessions'})
            self.reset_database()
            self.assertEqual(table_names(), set())
            self.reset_database()
            self.assertEqual(table_names(), set())

    def mapped_reset_counterprobe(self):
        """Same real preservation negative, no nested live cleanup clients."""
        from psycopg import sql
        self.fixture.synthetic_references(1);self.app.close()
        sentinel='axiom_runtime_unexpected_fixture_sentinel';created=False;removed_session=False
        def capture(db):
            names={row[0] for row in db.execute(
                "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='public'").fetchall()}
            rows={name:db.execute(sql.SQL('SELECT to_jsonb(t)::text FROM {} AS t ORDER BY 1').format(
                sql.Identifier(name))).fetchall() for name in sorted(names)}
            return names,rows
        try:
            with self.connection() as db:
                self.assertEqual(capture(db)[0],set(TABLES))
                proof='SYNTHETIC-reset-preservation-proof'
                db.execute('INSERT INTO axiom_runtime_assurance_proofs (id,repository_id,request_digest,document) VALUES (%s,%s,%s,%s)',
                    (proof,self.fixture.repo,'0'*128,'SYNTHETIC reset sentinel'))
                db.execute('INSERT INTO axiom_runtime_assurance_replay (repository_id,execution_key,first_proof_id,claim_digest,document) VALUES (%s,%s,%s,%s,%s)',
                    (self.fixture.repo,'SYNTHETIC-reset-execution',proof,'0'*128,'SYNTHETIC reset sentinel'))
                db.execute(sql.SQL('CREATE TABLE {} (value TEXT NOT NULL)').format(sql.Identifier(sentinel)));created=True
                db.execute(sql.SQL('INSERT INTO {} (value) VALUES (%s)').format(sql.Identifier(sentinel)),('SYNTHETIC foreign-table sentinel',))
            for missing in (False,True):
                with self.subTest(missing_known_table=missing):
                    with self.connection() as db:
                        if missing:
                            self.assertEqual(db.execute('SELECT COUNT(*) FROM axiom_runtime_sessions').fetchone()[0],0)
                            db.execute('DROP TABLE axiom_runtime_sessions');removed_session=True
                        names,before=capture(db)
                    for table in ('axiom_runtime_jobs','axiom_runtime_events','axiom_runtime_assurance_proofs','axiom_runtime_assurance_replay'):
                        self.assertTrue(before[table])
                    with self.assertRaisesRegex(RuntimeError,'^unexpected_table_in_disposable_runtime_database$'):
                        self.reset_database()
                    with self.connection() as db:self.assertEqual(capture(db),(names,before))
        finally:
            with self.connection() as db:
                if created:db.execute(sql.SQL('DROP TABLE {}').format(sql.Identifier(sentinel)))
                if removed_session:
                    # Repair only THIS test's declared empty-table fault, never
                    # an unknown layout. Strict mapping then checks all10tables.
                    statement=next(value for value in state_store.SCHEMA if value.lstrip().startswith(
                        'CREATE TABLE IF NOT EXISTS axiom_runtime_sessions '))
                    db.execute(statement)
        self.reset_database()
        with self.connection() as db:self.assertEqual(capture(db)[0],set())
        self.reset_database()

    def test_real_native_report_older_than101_jobs_metadata_only_browse_and_strong_selection(self):
        opa = os.environ.get('AXIOM_RUNTIME_TEST_OPA')
        if not opa or not Path(opa).is_file():
            raise RuntimeError('explicit_pinned_opa_required_for_retained_pg_proof')
        report = self.fixture.create_native_report()
        original = native_result_reads.read(self.app, self.app.jobs.get(report['id']))
        raw = {name: native_report_jobs.artifact(self.app, report, name)[0]
            for name in ('assessment.json', 'report.md')}
        self.fixture.add_later_jobs(101)
        self.assertNotIn(report['id'], [row['id'] for row in self.app.jobs.list_jobs(self.fixture.repo)])
        with self.no_bodies(), self.observe_page() as queries:
            page = self.app.jobs.proposal_references(self.fixture.repo)
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0]['parameters'][-1], 21)
        self.assertEqual([row['job_id'] for row in page['references']], [report['id']])
        self.assertEqual(page['references'][0]['native_classification'], 'not_classified')
        selected = self.app.jobs.get(page['references'][0]['job_id'])
        actual = native_result_reads.read(self.app, selected)
        self.assertEqual(actual['recorded_projection'], original['recorded_projection'])
        self.assertEqual(len(actual['recorded_projection']['controls']), 16)
        for name, value in raw.items():
            restored = native_report_jobs.artifact(self.app, selected, name)[0]
            self.assertEqual(restored, value)
            self.assertEqual(hashlib.sha512(restored).digest(), hashlib.sha512(value).digest())
        self.assertFalse(actual['official_latest'])
        self.assertEqual(actual['history_completeness'], 'not_established')

    def test_page20_ties_submicrosecond_positions_and21lookahead_never_lose_rows(self):
        earlier = 1700000000.0
        later = math.nextafter(earlier, math.inf)
        early_jobs = self.fixture.synthetic_references(25, created_at=earlier)
        late_jobs = self.fixture.synthetic_references(20, created_at=later)
        saved = early_jobs + late_jobs
        # Job DTO timestamps are displays too. Keep the known raw clock groups
        # here; deriving this expectation from their rounded ISO would hide loss.
        expected = (sorted((row['id'] for row in late_jobs), reverse=True)
            + sorted((row['id'] for row in early_jobs), reverse=True))
        found, cursor, displays, counts = [], None, set(), []
        while True:
            calls = []
            actual_events = self.app.jobs._event_headers
            def events(session, row):
                if queries and 'rows' in queries[-1]:
                    calls.append(row['id'])
                    self.assertIn('_snapshot_events', row)
                return actual_events(session, row)
            with self.no_bodies(), self.observe_page() as queries, patch.object(
                    self.app.jobs, '_event_headers', new=events):
                page = self.app.jobs.proposal_references(self.fixture.repo, cursor=cursor)
            self.assertEqual(len(queries), 1)
            rows = queries[0]['rows']
            self.assertEqual(calls, [row['id'] for row in rows])
            self.assertEqual(queries[0]['parameters'][-1], 21)
            found.extend(row['job_id'] for row in page['references'])
            displays.update(row['recorded_created_at'] for row in page['references'])
            counts.append(len(page['references']))
            self.assertLessEqual(len(rows), 21)
            cursor = page['next_cursor']
            if cursor is None:
                break
        self.assertEqual(counts, [20, 20, 5])
        self.assertEqual(found, expected)
        self.assertEqual(len(found), len(set(found)))
        self.assertEqual(len(displays), 1, 'Display ISO intentionally loses submicrosecond seek precision')
        own = page['references'][0]
        self.assertEqual(own['job_metadata_binding'], 'authenticated_header_state_events')
        self.assertNotEqual(own['recorded_result_ciphertext_digest'], digest({'synthetic_metadata_only': True}))
        other = self.app.jobs.register_repository({**self.fixture.repository,
            'native_id': 'pg-reference-foreign', 'path': 'other/service'})['id']
        self.fixture.synthetic_references(2, repository_id=other)
        token = self.app.jobs.proposal_references(self.fixture.repo, limit=1)['next_cursor']
        with patch.object(self.app.jobs.store, 'transaction', side_effect=AssertionError('Query before cursor/limit validation')):
            for limit in (True, 0, 21, 1.0):
                with self.subTest(limit=limit), self.assertRaises(RuntimeFault):
                    self.app.jobs.proposal_references(self.fixture.repo, limit=limit)
            for value in ('', token + 'x', 'x' * 4097):
                with self.subTest(cursor=value[:8]), self.assertRaises(RuntimeFault):
                    self.app.jobs.proposal_references(self.fixture.repo, cursor=value)
            with self.assertRaises(RuntimeFault):
                self.app.jobs.proposal_references(other, cursor=token)
            value = {'schema_version': 1, 'profile': proposal_references.CURSOR_PROFILE,
                'repository_id': self.fixture.repo, 'filter': {**proposal_references.FILTER, 'state': 'failed'},
                'created_at': earlier, 'job_id': saved[0]['id']}
            wrong = self.app.jobs.store.encode_document(value, table=proposal_references.CURSOR_TABLE,
                column=proposal_references.CURSOR_COLUMN, record_id=self.fixture.repo)
            with self.assertRaises(RuntimeFault):
                self.app.jobs.proposal_references(self.fixture.repo, cursor=wrong)

    def test_page_uses_same_actual_pg_snapshot_during_concurrent_identity_state_event_changes(self):
        job = self.fixture.synthetic_references(1)[0]
        for table, column, where, args, replacement, code in (
                ('axiom_runtime_events', 'kind', 'job_id=%s AND sequence=1', (job['id'],),
                    'concurrent-event-change', 'job_event_integrity_failed'),
                ('axiom_runtime_jobs', 'actor', 'id=%s', (job['id'],),
                    'concurrent-actor-change', 'job_metadata_integrity_failed'),
                ('axiom_runtime_jobs', 'updated_at', 'id=%s', (job['id'],),
                    0.0, 'job_execution_integrity_failed')):
            with self.connection() as writer:
                prior = writer.execute('SELECT ' + column + ' FROM ' + table + ' WHERE ' + where, args).fetchone()[0]
                changed = []
                def after(session, rows):
                    self.assertNotEqual(session.connection.info.backend_pid, writer.info.backend_pid)
                    writer.execute('UPDATE ' + table + ' SET ' + column + '=%s WHERE ' + where,
                        (replacement, *args))
                    changed.append(True)
                try:
                    with self.subTest(column=column), self.no_bodies(), self.observe_page(after_fetch=after) as queries:
                        page = self.app.jobs.proposal_references(self.fixture.repo)
                    self.assertEqual(changed, [True])
                    self.assertEqual([row['job_id'] for row in page['references']], [job['id']])
                    self.assertEqual(queries[0]['rows'][0]['id'], job['id'])
                    with self.assertRaisesRegex(RuntimeFault, code):
                        self.app.jobs.proposal_references(self.fixture.repo)
                finally:
                    writer.execute('UPDATE ' + table + ' SET ' + column + '=%s WHERE ' + where, (prior, *args))

    def test_actual21st_lookahead_event_corruption_after_global_scan_fails_closed(self):
        saved = self.fixture.synthetic_references(21, created_at=1700000000.0)
        lookahead = sorted((row['id'] for row in saved), reverse=True)[20]
        with self.connection() as writer:
            prior = writer.execute('SELECT kind FROM axiom_runtime_events WHERE job_id=%s AND sequence=1',
                (lookahead,)).fetchone()[0]
            calls = []
            def before(session):
                self.assertNotEqual(session.connection.info.backend_pid, writer.info.backend_pid)
                writer.execute('UPDATE axiom_runtime_events SET kind=%s WHERE job_id=%s AND sequence=1',
                    ('changed-lookahead-event', lookahead))
                calls.append(True)
            try:
                with self.no_bodies(), self.observe_page(before_select=before) as queries:
                    with self.assertRaisesRegex(RuntimeFault, 'job_event_integrity_failed'):
                        self.app.jobs.proposal_references(self.fixture.repo)
                self.assertEqual(calls, [True])
                self.assertEqual(len(queries[0]['rows']), 21)
                self.assertEqual(queries[0]['rows'][-1]['id'], lookahead)
            finally:
                writer.execute('UPDATE axiom_runtime_events SET kind=%s WHERE job_id=%s AND sequence=1', (prior, lookahead))

    def test_authentic_exclusive_operator_blocked_and_retired_guards_keep_read_scope(self):
        saved = self.fixture.synthetic_references(2)
        queued = self.fixture.domain.enqueue('intake_evidence',
            {'content_base64': 'Z3VhcmQgcmVhZCBmaXh0dXJl', 'metadata': {'origin': 'declared-guard-fixture'}})
        self.app.close()
        context = streaming_snapshots.checkpoint_context(self.fixture.config,
            deployment_id=self.fixture.config['originals']['deployment_id'], runtime_revision='c' * 40,
            snapshot_id='retained-pg-guard', signing_key_id='retained-pg-test')
        for state in ('blocked', 'retired'):
            with RuntimeLease(self.fixture.config['state_root'], exclusive=True,
                    database=self.fixture.config['database']) as lease:
                existing = recovery.ExistingStore(self.fixture.config, lease)
                recovery.install_gate(RuntimeJobs(existing), context, state=state,
                    cutover_target='f' * 128 if state == 'retired' else None)
            self.reopen_application()
            try:
                with self.no_bodies(), self.observe_page() as queries:
                    page = self.app.jobs.proposal_references(self.fixture.repo)
                self.assertEqual({row['job_id'] for row in page['references']}, {row['id'] for row in saved})
                self.assertEqual(len(queries), 1)
                self.assertEqual(self.app.jobs.get(queued['id'])['recovery']['state'], 'blocked')
                self.assertEqual(self.app.jobs.get(queued['id'])['state'], 'queued')
                with self.assertRaisesRegex(RuntimeFault,
                        'recovery_source_retired' if state == 'retired' else 'recovery_resume_required'):
                    self.app.jobs._claim('must-not-execute', 300)
                for name in ('official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed'):
                    self.assertIs(page[name], False)
            finally:
                self.app.close()


if __name__ == '__main__':
    unittest.main()
