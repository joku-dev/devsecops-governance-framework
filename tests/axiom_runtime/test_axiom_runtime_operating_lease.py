"""Native lifecycle owns its lease; actual PostgreSQL operations are fenced."""
import asyncio
import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib.axiom_runtime.bootstrap import create_runtime, create_api
from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime.backups import BackupError
from lib.axiom_runtime.snapshots import RuntimeLease, LEASE_LOCK_KEY
from lib.axiom_runtime.store import PostgresStore


class OperatingLeaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'state'
        self.config = {'state_root': str(self.root), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(), 'repositories': [],
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom',
                     'jwks_url': 'https://identity.example/jwks', 'grants': {}}}

    def test_application_close_releases_only_after_evidence_and_store_close(self):
        app = create_runtime(self.config)
        self.addCleanup(app.close)
        with self.assertRaisesRegex(BackupError, 'snapshot_runtime_active'):
            RuntimeLease(self.root, exclusive=True)
        order = []
        evidence_close, store_close, lease_close = app.evidence.close, app.jobs.store.close, app.runtime_lease.close
        with patch.object(app.evidence, 'close', side_effect=lambda: (order.append('evidence'), evidence_close())), \
             patch.object(app.jobs.store, 'close', side_effect=lambda: (order.append('store'), store_close())), \
             patch.object(app.runtime_lease, 'close', side_effect=lambda: (order.append('lease'), lease_close())):
            app.close(); app.close()
        self.assertEqual(order, ['evidence', 'store', 'lease'])
        with RuntimeLease(self.root, exclusive=True): pass

    def test_api_lifespan_closes_runtime_in_a_surviving_host_process(self):
        app = create_runtime(self.config); self.addCleanup(app.close)
        api = create_api(self.config, app)
        async def shutdown():
            async with api.router.lifespan_context(api):
                with self.assertRaisesRegex(BackupError, 'snapshot_runtime_active'):
                    RuntimeLease(self.root, exclusive=True)
        asyncio.run(shutdown())
        with RuntimeLease(self.root, exclusive=True): pass

    def test_partial_bootstrap_failure_does_not_leave_a_live_lease(self):
        with patch('lib.axiom_runtime.evidence.EvidenceStore', side_effect=ValueError('forced test failure')):
            with self.assertRaises(ValueError): create_runtime(self.config)
        with RuntimeLease(self.root, exclusive=True): pass

    def test_replaced_lease_prevents_actual_store_transaction(self):
        app = create_runtime(self.config); self.addCleanup(app.close)
        lock = self.root / '.runtime-operations.lock'
        lock.rename(self.root / '.old-lock')
        lock.touch(mode=0o600)
        with self.assertRaisesRegex(BackupError, 'snapshot_lease_replaced'):
            app.jobs.repositories()

    @unittest.skipUnless(os.environ.get('AXIOM_SNAPSHOT_TEST_POSTGRES_SOURCE_DSN'), 'Dedicated disposable PostgreSQL required')
    def test_postgresql_actual_transaction_cannot_cross_exclusive_backup_fence(self):
        import psycopg
        dsn = os.environ['AXIOM_SNAPSHOT_TEST_POSTGRES_SOURCE_DSN']
        class AlreadyLostLifetimeLease:
            def assert_current(self): pass
        store = PostgresStore(dsn, encryption_key=bytes(range(32)))
        self.addCleanup(store.close)
        store.runtime_lease = AlreadyLostLifetimeLease()
        with psycopg.connect(dsn, autocommit=True) as exclusive:
            self.assertTrue(exclusive.execute('SELECT pg_try_advisory_lock(%s,%s)', LEASE_LOCK_KEY).fetchone()[0])
            with self.assertRaisesRegex(RuntimeFault, 'snapshot_runtime_operation_excluded'):
                with store.transaction() as session: session.execute('SELECT 1')
        with store.transaction() as session:
            self.assertEqual(session.execute('SELECT 1 AS result').fetchone()['result'], 1)


if __name__ == '__main__': unittest.main()
