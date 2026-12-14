"""Private strict-file reader counterprobes; no DB or service qualification."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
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
