"""SYN formal Source2 graph, public readers and signed fresh PostgreSQL restore.

Only the existing explicitly provisioned disposable snapshot_source/target
databases are selected, under the established exclusive fixture lock. Product
code, handlers, backend context and source/owner authority are never patched.
This is a PostgreSQL-to-PostgreSQL restore, not cross-backend migration.
"""
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import stat
import unittest

import test_axiom_runtime_consolidated_postgresql as pg_fixture
import test_axiom_runtime_source_bridge_operating as operating_fixture


class SourceBridgePostgreSQLTests(unittest.TestCase):
    # Composition shares only the established, bounded DB cleanup contract.
    reset_databases = pg_fixture.ConsolidatedPostgreSQLTests.reset_databases

    def setUp(self):
        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected:
            self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        try:
            from psycopg.conninfo import conninfo_to_dict
            path = Path(selected)
            info = path.lstat()
            if (not path.is_absolute() or not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError()
            settings = json.loads(path.read_bytes())
            self.source_dsn, self.target_dsn = settings['source_dsn'], settings['target_dsn']
            parts = [conninfo_to_dict(value) for value in (self.source_dsn, self.target_dsn)]
            if ([row.get('dbname') for row in parts] != ['snapshot_source', 'snapshot_target']
                    or any(row.get('host') != '127.0.0.1' for row in parts)
                    or parts[0].get('port', '5432') != parts[1].get('port', '5432')
                    or parts[0].get('user') != parts[1].get('user')):
                raise ValueError()
        except Exception:
            raise RuntimeError('explicit_source_bridge_postgres_config_refused') from None
        descriptor = os.open(path.parent / 'snapshot-tests.lock', os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        self.addCleanup(os.close, descriptor)  # Released after DB cleanup.
        self.addCleanup(self.reset_databases)
        self.reset_databases()
        self.case = operating_fixture.SourceBridgeOperatingTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        # The authoring helper's initial SQLite input is independent of this
        # journey. Preserve it; select a fresh path and the dedicated PG source
        # before the first API submission of this graph.
        config = deepcopy(self.case.config)
        config['state_root'] = str(self.case.f.proofs / 'SYNTHETIC-source-bridge-postgresql')
        config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        self.assertFalse(Path(config['state_root']).exists())
        self.case.configure_runtime(config)

    def test_source_owner_policy_api_graph_survives_signed_fresh_postgresql_restore(self):
        graph = self.case.source_bridge_journey()
        target = deepcopy(self.case.config)
        target['state_root'] = str(self.case.f.proofs / 'fresh-SYNTHETIC-source-bridge-postgresql')
        target['database'] = {'driver': 'postgresql', 'dsn': self.target_dsn}
        restored = self.case.restore_graph(graph, target)
        self.assertEqual(restored['context']['database_driver'], 'postgresql')
        self.assertTrue(restored['restore']['restored'])
        self.assertEqual(restored['restore']['destination'], 'fresh')


if __name__ == '__main__':
    unittest.main()
