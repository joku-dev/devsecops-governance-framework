"""Private strict-file reader counterprobes; no DB or service qualification."""
from contextlib import redirect_stderr
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import io
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import schema4_postgres_fixture as subject

class StrictPrivateMappingReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-private-pg-reader-');self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name);self.root.chmod(0o700);self.path = self.root/'portal.json'
        self.value = {'schema_version':1,'owner':'axiom_schema4_test_owner','nonce':'83d69b23',
            'claim':'AXIOM exclusive schema4 SYN test 83d69b23fc9683c7fe108635f86480f3'}
        for kind in subject.KINDS:
            self.value[kind+'_dsn'] = 'host=127.0.0.1 port=54321 user=axiom_schema4_test_owner password=SYNTHETIC-only dbname=axiom_schema4_test_'+kind+'_83d69b23'
        self.write(self.value)
    def write(self, value):
        self.path.write_text(json.dumps(value));self.path.chmod(0o600)
    def refused(self):
        before=self.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError,'^explicit_schema4_disposable_postgres_refused$'):
            subject._read(self.path)
        self.assertEqual(self.path.read_bytes(),before)
    def test_exact_finite_portal_reads_without_database_work(self):
        path,value=subject._read(self.path);self.assertEqual(path,self.path);self.assertEqual(value,self.value)
    def test_wrong_owner_nonce_claim_missing_unknown_and_bool_refuse(self):
        for key,value in [('owner','postgres'),('nonce','83d69b2X'),('claim','AXIOM other'),('schema_version',True),('extra','not allowed')]:
            with self.subTest(key=key):
                changed=deepcopy(self.value);changed[key]=value;self.write(changed);self.refused()
        for key in self.value:
            with self.subTest(missing=key):
                changed=deepcopy(self.value);del changed[key];self.write(changed);self.refused()
    def test_arbitrary_remote_foreign_database_role_options_and_mixed_server_refuse(self):
        for original,replacement in [('127.0.0.1','remote.example'),('user=axiom_schema4_test_owner','user=postgres'),
                ('dbname=axiom_schema4_test_main_83d69b23','dbname=existing_runtime'),('port=54321','port=54322')]:
            with self.subTest(replacement=replacement):
                changed=deepcopy(self.value);changed['main_dsn']=changed['main_dsn'].replace(original,replacement);self.write(changed);self.refused()
        changed=deepcopy(self.value);changed['proof_dsn']+=' options=-csynchronous_commit=off';self.write(changed);self.refused()
    def test_duplicate_nonfinite_permission_hardlink_symlink_and_missing_refuse(self):
        self.path.write_text('{"schema_version":1,"schema_version":1}');self.refused()
        self.path.write_text('{"schema_version":NaN}');self.refused()
        self.write(self.value);self.path.chmod(0o640);self.refused()
        self.path.chmod(0o600);link=self.root/'hardlink';link.hardlink_to(self.path);self.refused();link.unlink()
        self.path.rename(self.root/'actual');self.path.symlink_to(self.root/'actual');self.refused()
        self.path.unlink()
        with self.assertRaisesRegex(RuntimeError,'^explicit_schema4_disposable_postgres_refused$'):subject._read(self.path)
    def test_unprotected_parent_refuses_without_file_changes(self):
        self.root.chmod(0o755)
        try:self.refused()
        finally:self.root.chmod(0o700)


class BackendDiagnosticReaderTests(unittest.TestCase):
    """Deterministic driver doubles only; never connect to PostgreSQL."""
    def setUp(self):
        subject._HELPER_CONNECTIONS.clear()
        self.addCleanup(subject._HELPER_CONNECTIONS.clear)
        self.started = datetime(2026, 12, 14, tzinfo=timezone.utc)
        self.mapping = subject.Mapping(Path('/SYNTHETIC-private-unused'), '83d69b23',
            'AXIOM exclusive schema4 SYN test 83d69b23fc9683c7fe108635f86480f3',
            {kind: 'SYNTHETIC-secret-DSN' for kind in subject.KINDS})

    def connection(self, pid, rows, *, started=None, owner=None, privileges=None, version=170007):
        case = self
        class Fake:
            info = SimpleNamespace(backend_pid=pid, server_version=version)
            closed = False
            statements = []
            def execute(self, query):
                self.statements.append(query)
                if query.startswith('SELECT current_database'):
                    value = ('axiom_schema4_test_main_83d69b23', owner or subject.OWNER,
                             subject.OWNER, case.mapping.claim)
                    return SimpleNamespace(fetchone=lambda: value)
                if query.startswith('SELECT rolsuper'):
                    return SimpleNamespace(fetchone=lambda: privileges or (False,)*5)
                if query.startswith('SELECT backend_start'):
                    return SimpleNamespace(fetchone=lambda: (started or case.started,))
                if query.startswith('SELECT pid,backend_type,state,backend_start'):
                    case.assertIn('WHERE datname=current_database() AND pid<>pg_backend_pid()', query)
                    case.assertTrue(query.endswith('LIMIT 9'))
                    return SimpleNamespace(fetchall=lambda: rows)
                raise AssertionError('unexpected fake-driver operation')
            def close(self): self.closed = True
        result = Fake(); result.statements = []
        return result

    def use(self, db, *, refused, phase='connection'):
        output = io.StringIO(); yielded = False
        with patch.dict(sys.modules, {'psycopg': SimpleNamespace(connect=lambda *a, **k: db)}), redirect_stderr(output):
            if refused:
                with self.assertRaisesRegex(RuntimeError, '^explicit_schema4_disposable_postgres_refused$'):
                    with self.mapping.connection('main', phase=phase): yielded = True
                self.assertFalse(yielded)
            else:
                with self.mapping.connection('main', phase=phase) as actual: self.assertIs(actual, db)
        self.assertTrue(db.closed)
        self.assertLessEqual(sum(q.startswith('SELECT pid,backend_type,state,backend_start') for q in db.statements), 1)
        self.assertNotIn('SYNTHETIC-secret', output.getvalue())
        return json.loads(output.getvalue()) if output.getvalue() else None

    def test_closed_helper_witness_still_refuses_same_atomic_row(self):
        self.assertIsNone(self.use(self.connection(71, []), refused=False))
        db = self.connection(72, [(71, 'client backend', 'idle', self.started)])
        result = self.use(db, refused=True, phase='clean_postflight')
        self.assertEqual(result['phase'], 'clean_postflight')
        self.assertEqual(result['observer_pid'], 72)
        self.assertEqual(result['rows'][0]['helper_correlation'], 'observed_helper_closed')
        self.assertFalse(result['correlation_is_authority'])
        # A corrupt record must never become raw diagnostic text or authorize work.
        with subject._HELPER_LOCK:
            witness = next(entry for entry in subject._HELPER_CONNECTIONS if entry['pid'] == 71)
            witness['lifecycle'] = 'SYNTHETIC-secret-invalid'
        invalid = self.use(self.connection(73, [(71, 'client backend', 'idle', self.started)]), refused=True)
        self.assertEqual(invalid['rows'][0]['helper_correlation'], 'unmatched')
        self.assertFalse(invalid['correlation_is_authority'])
        self.assertEqual(result['rows'][0]['pid'], 71)
        self.assertEqual(result['rows'][0]['backend_start'], self.started.isoformat(timespec='microseconds'))

    def test_foreign_client_and_background_witnesses_are_both_refused(self):
        for backend_type, state in [('client backend', 'active'), ('autovacuum worker', None)]:
            with self.subTest(backend_type=backend_type):
                result = self.use(self.connection(72, [(91, backend_type, state, self.started)]), refused=True)
                row = result['rows'][0]
                self.assertEqual(row['backend_type'], backend_type)
                self.assertEqual(row['helper_correlation'], 'unmatched')
                self.assertEqual(row['state'], state or 'unknown')

    def test_pid_reuse_never_correlates_without_exact_backend_start(self):
        self.use(self.connection(71, []), refused=False)
        result = self.use(self.connection(72, [(71, 'client backend', 'idle', self.started+timedelta(seconds=1))]), refused=True)
        self.assertEqual(result['rows'][0]['helper_correlation'], 'unmatched')

    def test_open_helper_remains_refused_and_correlation_is_not_admission(self):
        first = self.connection(71, [])
        with patch.dict(sys.modules, {'psycopg': SimpleNamespace(connect=lambda *a, **k: first)}):
            with self.mapping.connection('main'):
                result = self.use(self.connection(72, [(71, 'client backend', 'idle', self.started)]), refused=True)
                self.assertEqual(result['rows'][0]['helper_correlation'], 'observed_helper_open')
        self.assertTrue(first.closed)

    def test_unknown_values_are_redacted_rows_and_history_are_bounded(self):
        for number in range(70): self.use(self.connection(100+number, []), refused=False)
        self.assertEqual(len(subject._HELPER_CONNECTIONS), 64)
        secret = 'SYNTHETIC-secret-password-\n' * 10000
        rows = [(True, secret, secret, secret)] * 9
        result = self.use(self.connection(999, rows), refused=True, phase=secret)
        encoded = json.dumps(result)
        self.assertLess(len(encoded), 4096)
        self.assertNotIn('secret', encoded)
        self.assertTrue(result['truncated']); self.assertEqual(len(result['rows']), 8)
        self.assertEqual(result['phase'], 'unknown')
        self.assertEqual(result['rows'][0], {'pid': None, 'backend_type': 'unknown', 'state': 'unknown',
            'backend_start': None, 'helper_correlation': 'unmatched'})

    def test_malformed_or_broken_diagnostics_cannot_replace_refusal(self):
        for rows in [[('SYNTHETIC-secret',)], [(1, 'client backend', 'idle', self.started)]*10]:
            with self.subTest(rows=len(rows)):
                result = self.use(self.connection(72, rows), refused=True)
                self.assertEqual(result['status'], 'unavailable'); self.assertEqual(result['rows'], [])
        with patch.object(subject, '_backend_diagnostic', side_effect=RuntimeError('SYNTHETIC-secret')):
            self.assertIsNone(self.use(self.connection(72, [(91,'client backend','idle',self.started)]), refused=True))

    def test_diagnostic_close_bookkeeping_failure_never_changes_guard_result(self):
        with patch.object(subject, '_closed_connection', side_effect=RuntimeError('SYNTHETIC-secret')):
            self.assertIsNone(self.use(self.connection(71, []), refused=False))
            result=self.use(self.connection(72, [(91,'client backend','idle',self.started)]), refused=True)
            self.assertEqual(result['status'], 'observed')

    def test_identity_privilege_and_version_refusals_precede_diagnostics(self):
        for options in [dict(owner='foreign'), dict(privileges=(True,False,False,False,False)), dict(version=160007)]:
            with self.subTest(options=options):
                db=self.connection(72, [], **options)
                self.assertIsNone(self.use(db, refused=True))
                self.assertFalse(any(q.startswith('SELECT backend_start') for q in db.statements))

@unittest.skipUnless(subject.os.environ.get(subject.ENV), 'Explicit task-owned schema4 PostgreSQL mapping required')
class ActualNativePostgresMappingGuards(unittest.TestCase):
    def setUp(self):
        self.mapping = subject.load(empty=True)

    def test_actual_owner_comment_role_version_catalog_and_no_other_clients(self):
        self.mapping.preflight(empty=True)
        with self.mapping.connection('main') as held:
            self.assertEqual(held.execute('SELECT current_user').fetchone()[0], subject.OWNER)
            with self.assertRaisesRegex(RuntimeError,'explicit_schema4_disposable_postgres_refused'):
                self.mapping.preflight(('main',),empty=True)
        self.mapping.preflight(empty=True)

    def test_foreign_table_refuses_before_any_cleanup_and_preserves_owned_counterprobe(self):
        import secrets
        from psycopg import sql
        name = 'schema4_owned_guard_' + secrets.token_hex(8)
        with self.mapping.connection('main') as db:
            db.execute(sql.SQL('CREATE TABLE {}(value INTEGER)').format(sql.Identifier(name)))
            db.execute(sql.SQL('INSERT INTO {} VALUES(17)').format(sql.Identifier(name)))
        try:
            with self.assertRaisesRegex(RuntimeError,'explicit_schema4_disposable_postgres_refused'):
                self.mapping.clean(('main',))
            with self.mapping.connection('main') as db:
                self.assertEqual(db.execute(sql.SQL('SELECT value FROM {}').format(sql.Identifier(name))).fetchall(),[(17,)])
                self.assertIsNone(db.execute("SELECT 1 FROM pg_tables WHERE schemaname='public' AND tablename='axiom_runtime_schema'").fetchone())
        finally:
            # This exact fresh probe was created above; never a wildcard cleanup.
            with self.mapping.connection('main') as db: db.execute(sql.SQL('DROP TABLE {}').format(sql.Identifier(name)))
        self.mapping.preflight(empty=True)

    def test_wrong_comment_and_schema_version_refuse_without_table_loss(self):
        import psycopg
        from psycopg import sql
        name = 'axiom_schema4_test_main_' + self.mapping.nonce
        with self.mapping.connection('main') as db:
            db.execute(sql.SQL('COMMENT ON DATABASE {} IS {}').format(sql.Identifier(name),sql.Literal('SYNTHETIC wrong task comment')))
        try:
            with self.assertRaisesRegex(RuntimeError,'explicit_schema4_disposable_postgres_refused'):
                subject.load()
        finally:
            with psycopg.connect(self.mapping.dsn('main'),autocommit=True,connect_timeout=5) as db:
                self.assertEqual(db.execute('SELECT current_database(),current_user').fetchone(),(name,subject.OWNER))
                self.assertFalse(db.execute('SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() LIMIT 1').fetchone())
                self.assertFalse(db.execute("SELECT 1 FROM pg_tables WHERE schemaname='public'").fetchone())
                db.execute(sql.SQL('COMMENT ON DATABASE {} IS {}').format(sql.Identifier(name),sql.Literal(self.mapping.claim)))
        from lib.axiom_runtime.store import PostgresStore
        store = PostgresStore(self.mapping.dsn('main'),encryption_key=subject.os.urandom(32));store.close()
        try:
            with self.mapping.connection('main') as db:
                before = db.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").fetchall()
                db.execute('UPDATE axiom_runtime_schema SET version=999')
            with self.assertRaisesRegex(RuntimeError,'explicit_schema4_disposable_postgres_refused'):
                self.mapping.clean(('main',))
            with self.mapping.connection('main') as db:
                self.assertEqual(db.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall(),[(1,999)])
                self.assertEqual(db.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").fetchall(),before)
        finally:
            with self.mapping.connection('main') as db:db.execute('UPDATE axiom_runtime_schema SET version=4')
            self.mapping.clean(('main',))
        self.mapping.preflight(empty=True)


if __name__ == '__main__':unittest.main(verbosity=2)
