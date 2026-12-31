"""Synthetic provider inputs, real full Consolidated graph and signed fresh PG restore.

Only explicitly provisioned disposable snapshot_source/snapshot_target databases
are reset. No live ha deployment, human approval or production claim is made.
"""
from __future__ import annotations

from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_consolidated_jobs as chain
from lib.axiom_runtime import streaming_snapshots
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.measured_jobs import _receipt_digest
from lib.axiom_runtime.snapshot_closure import validate_closure


class ConsolidatedPostgreSQLTests(unittest.TestCase):
    """Composition only: do not discover/inherit the ten existing job tests."""

    def setUp(self):
        import psycopg
        from psycopg.conninfo import conninfo_to_dict

        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected:
            self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path = Path(selected)
        if not path.is_file():
            raise RuntimeError('explicit_postgres_config_unavailable')
        settings = json.loads(path.read_text())
        self.source_dsn, self.target_dsn = settings['source_dsn'], settings['target_dsn']
        if (conninfo_to_dict(self.source_dsn).get('dbname') != 'snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname') != 'snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        descriptor = os.open(path.parent / 'snapshot-tests.lock', os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        self.addCleanup(os.close, descriptor)  # Last cleanup releases exclusive DB ownership.
        self.addCleanup(self.reset_databases)
        self.reset_databases()

        self.fixture = chain.ConsolidatedJobsTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.fixture.app.close()
        # The existing data/wire fixture initially provisions disposable SQLite.
        # Close that whole application before changing the backend; remove only
        # its known temporary SQLite files, never an operator-selected path.
        source = Path(self.fixture.config['state_root'])
        self.assertEqual(source, self.fixture.folder / 'runtime')
        for suffix in ('', '-wal', '-shm'):
            try:
                (source / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError:
                pass
        self.fixture.config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        application = create_runtime(self.fixture.config)
        self.fixture.addCleanup(application.close)
        self.fixture.app = self.fixture.base.app = application

    def reset_databases(self):
        import psycopg

        try:
            for dsn, expected in ((self.source_dsn, 'snapshot_source'), (self.target_dsn, 'snapshot_target')):
                with psycopg.connect(dsn, autocommit=True) as database:
                    if database.execute('SELECT current_database()').fetchone()[0] != expected:
                        raise RuntimeError('isolated_database_required')
                    # Match the existing isolated streaming/recovery fixture:
                    # fixed framework table names only, never arbitrary SQL names.
                    database.execute('DROP TABLE IF EXISTS ' + ','.join(reversed(streaming_snapshots.legacy.TABLES)))
        except Exception:
            raise RuntimeError('isolated_postgres_test_reset_unavailable') from None

    def test_full105_staging16_assurance_signed_fresh_postgresql_restore(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

        fixture = self.fixture
        real_capture = fixture.base.captured
        # Change only generated fixture data: exercise a true streaming image
        # above the legacy16MiB port while retaining genuine capture/worker joins.
        def large_capture(**kwargs):
            return real_capture(large_image=True, **kwargs)
        with patch.object(fixture.base, 'captured', side_effect=large_capture):
            payload, parent = fixture.captured(full=True)
        assessment = fixture.run_job('assess_consolidated', payload)
        result = assessment['result']['assessment']['consolidated_result']
        self.assertEqual(result['measured_result'], parent['result']['assessment']['measured_result'])
        self.assertEqual(result['measured_result']['coverage']['original_count'], 105)
        self.assertEqual(len(result['originals']), 14)
        self.assertEqual(len(result['technical_consolidation']['controls']), 16)
        self.assertEqual(len(result['control_assurance']['controls']), 16)
        large = result['measured_result']['originals']['image-query-api/image.tar']
        self.assertGreater(large['size_bytes'], 16 * 1024**2)
        self.assertEqual(large['reference']['profile'], 'axiom-original-stream-v1')
        for field in ('official_compliance_result', 'production_approval', 'risk_acceptance',
                      'governance_acceptance', 'blocking_authorized'):
            self.assertFalse(result[field])

        jobs = {row['id']: deepcopy(fixture.app.jobs.get(row['id']))
                for row in fixture.app.jobs.list_jobs(fixture.repo)}
        self.assertEqual(len(jobs), 27)
        events = {identifier: fixture.app.jobs.events(identifier) for identifier in jobs}
        receipts = {identifier: _receipt_digest(fixture.app.originals.get_receipt(fixture.repo, identifier))
                    for identifier in fixture.app.originals.receipt_ids(fixture.repo)}
        fixture.app.jobs.store.session_put('consolidated-pg-session', {'synthetic': 'reauthenticate'},
                                           expires_at=4000000000)
        fixture.app.close()  # Real whole-application quiescence, including runtime/PG leases.

        private_key = MLDSA65PrivateKey.generate()
        private, public = fixture.folder / 'pg-backup.private', fixture.folder / 'pg-backup.public'
        private.write_bytes(private_key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        private.chmod(0o600)
        public.write_bytes(private_key.public_key().public_bytes(serialization.Encoding.PEM,
                                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'consolidated-pg-test': TrustKey(
            'consolidated-pg-test', public, '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        source = deepcopy(fixture.config)
        source['streaming_snapshot'] = {'max_bytes': 256 * 1024**2}
        backup_key = os.urandom(32)
        identity = {'deployment_id': 'measured-jobs-test', 'runtime_revision': 'a' * 40,
                    'snapshot_id': 'consolidated-postgresql-chain'}
        context = streaming_snapshots.snapshot_context(source, **identity, signing_key_id='consolidated-pg-test')
        bundle = fixture.folder / 'consolidated-postgresql.axs'
        sealed = streaming_snapshots.backup_runtime(source, bundle, **identity, encryption_key=backup_key,
            signer=signer, key_id='consolidated-pg-test', private_key_path=private, validate_closure=validate_closure)
        self.assertTrue(sealed['created'])
        target = {**source, 'state_root': str(fixture.folder / 'fresh-postgresql'),
                  'database': {'driver': 'postgresql', 'dsn': self.target_dsn}}
        restored = streaming_snapshots.restore_runtime(target, bundle, expected_context=context,
            encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        self.assertEqual(restored['jobs'], 27)
        self.assertEqual(restored['destination'], 'fresh')
        self.assertFalse(restored['sessions_restored'])

        application = create_runtime(target)
        self.addCleanup(application.close)
        self.assertEqual(application.jobs.store.session_get('consolidated-pg-session'), None)
        actual_jobs = {row['id']: application.jobs.get(row['id']) for row in application.jobs.list_jobs(fixture.repo)}
        self.assertEqual(actual_jobs, jobs)
        self.assertEqual({identifier: application.jobs.events(identifier) for identifier in jobs}, events)
        actual_receipts = {identifier: _receipt_digest(application.originals.get_receipt(fixture.repo, identifier))
                           for identifier in application.originals.receipt_ids(fixture.repo)}
        self.assertEqual(actual_receipts, receipts)
        for identifier in receipts:
            application.originals.verify_closure(fixture.repo, identifier, check=application.assert_operating_lease)
        validate_closure(application, application.jobs.get(assessment['id']))
        self.assertEqual(application.jobs.get(assessment['id'])['result'], assessment['result'])
        application.originals.assert_quiescent()


if __name__ == '__main__':
    unittest.main()
