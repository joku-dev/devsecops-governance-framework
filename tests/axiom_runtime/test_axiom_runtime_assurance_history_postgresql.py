"""Actual PostgreSQL4 history ports on explicit least-privilege owned DBs."""
import os
import tempfile
import unittest
from pathlib import Path
import test_axiom_runtime_assurance_history as fixture
from lib.axiom_runtime.application import RuntimeApplication
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import PostgresStore


@unittest.skipUnless(os.environ.get('AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'), 'Explicit task-owned schema4 PostgreSQL mapping required')
class NativePostgreSQLAssuranceHistoryTests(fixture.SQLiteAssuranceHistoryTests):
    def setUp(self):
        from schema4_postgres_fixture import load
        self.mapping = load(empty=True)
        self.addCleanup(self.mapping.clean, ('main',))
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-native-pg4-history-')
        self.addCleanup(self.temp.cleanup); self.path = Path(self.temp.name)/'unused.sqlite3'
        self.key = os.urandom(32)
        self.app = self.application(); self.addCleanup(self.app.close)
        self.repo = self.app.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'17','path':'team/app'})['id']
        self.assertIs(type(self.app.jobs.store), PostgresStore)
        self.assertEqual(self.app.jobs.store.schema_version,4)
        self.assertFalse(self.path.exists())

    def application(self):
        return RuntimeApplication(RuntimeJobs(PostgresStore(self.mapping.dsn('main'),encryption_key=self.key)),None)
