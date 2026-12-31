"""Synthetic provider inputs; actual native report custody and fresh PG recovery.

Uses only explicitly supplied disposable source/target databases under the same
exclusive lock and cleanup contract as the existing Consolidated PG fixture.
No inherited test methods, live publication, Docker-load or acceptance claim.
"""
from copy import deepcopy
import hashlib
import os
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

import test_axiom_runtime_consolidated_postgresql as pg_fixture
from test_axiom_runtime_native_report_jobs import NativeReportFixture
from lib.axiom_runtime import native_report_jobs, native_reports, streaming_snapshots
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import principal_key
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.measured_jobs import _receipt_digest
from lib.axiom_runtime.snapshot_closure import validate_closure


class NativeReportPostgreSQLTests(unittest.TestCase):
    # Reuse setup/ownership only; none of the predecessor's tests is inherited.
    reset_databases = pg_fixture.ConsolidatedPostgreSQLTests.reset_databases

    def setUp(self):
        pg_fixture.ConsolidatedPostgreSQLTests.setUp(self)
        self.native = NativeReportFixture()
        self.native.chain = self.fixture
        for name in ('app', 'repo', 'actor', 'folder', 'config'):
            setattr(self.native, name, getattr(self.fixture, name))
        self.native.repository = self.fixture.base.repository
        self.assertEqual(self.native.app.jobs.store.dialect, 'postgresql')
        self.assertIs(self.native.app, self.fixture.base.app)

    def test_actual105_parent_private_reports_reviewed_apply_and_signed_fresh_pg_restore(self):
        native = self.native
        real_capture = self.fixture.base.captured
        def large_capture(**kwargs): return real_capture(large_image=True, **kwargs)
        with patch.object(self.fixture.base, 'captured', side_effect=large_capture):
            parent = native.create_parent('assess_consolidated', full=True)
        result = parent['result']['assessment']['consolidated_result']
        self.assertEqual(result['measured_result']['coverage']['original_count'], 105)
        self.assertEqual(len(result['originals']), 14)
        self.assertEqual(len(result['technical_consolidation']['controls']), 16)
        self.assertEqual(len(result['control_assurance']['controls']), 16)
        self.assertGreater(result['measured_result']['originals']['image-query-api/image.tar']['size_bytes'], 16 * 1024**2)
        proposal = native.prepare_report(parent)
        manifest = proposal['result']['native_export']
        self.assertEqual(manifest['profile'], native_reports.PROFILE)
        self.assertEqual(manifest['classification'], 'derived_report')
        private_bytes = {name: native_report_jobs.artifact(native.app, proposal, name)[0] for name in native_reports.ARTIFACT_NAMES}
        public_files = deepcopy(proposal['result']['plan']['files'])
        self.assertEqual(len(public_files), 2)
        native.config['oidc']['grants']['native-pg-reviewer'] = {native.repo: ['reviewer']}
        reviewer = principal_key(native.config['oidc']['issuer'], 'native-pg-reviewer')
        prepared = native.app.prepare_submission('apply_proposal', native.repo, {'proposal_job_id': proposal['id']}, actor=native.actor)
        submitted = native.app.jobs.submit('apply_proposal', native.repo, prepared, actor=native.actor, idempotency_key='native-pg-apply')
        native.app.jobs.approve(submitted['id'], actor=reviewer, plan_digest=submitted['plan_digest'])
        applied = native.app.jobs.run_one(native.app.handlers)
        self.assertEqual(applied['id'], submitted['id']); self.assertEqual(applied['state'], 'succeeded', applied.get('error'))
        self.assertEqual(applied['result']['plan_digest'], proposal['result']['plan']['plan_digest'])
        self.assertFalse(applied['result']['merged']); self.assertFalse(applied['result']['blocking_authorized'])
        self.assertFalse(applied['result']['baseline_activated'])
        native_report_jobs.validate_snapshot(native.app, applied)

        saved_jobs = {job['id']: deepcopy(native.app.jobs.get(job['id'])) for job in native.app.jobs.list_jobs(native.repo)}
        saved_events = {identifier: native.app.jobs.events(identifier) for identifier in saved_jobs}
        receipts = {identifier: _receipt_digest(native.app.originals.get_receipt(native.repo, identifier))
                    for identifier in native.app.originals.receipt_ids(native.repo)}
        self.assertEqual(len(saved_jobs), 29)
        native.app.jobs.store.session_put('native-report-pg-session', {'synthetic': 'must-reauthenticate'}, expires_at=4000000000)
        native.app.close()

        private_key = MLDSA65PrivateKey.generate()
        private, public = native.folder / 'native-pg.private', native.folder / 'native-pg.public'
        private.write_bytes(private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(private_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'native-pg-test': TrustKey('native-pg-test', public,
            '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        source = deepcopy(native.config); source['streaming_snapshot'] = {'max_bytes': 256 * 1024**2}
        identity = {'deployment_id': source['originals']['deployment_id'], 'runtime_revision': 'a' * 40,
                    'snapshot_id': 'native-report-postgresql'}
        key = os.urandom(32)
        context = streaming_snapshots.snapshot_context(source, **identity, signing_key_id='native-pg-test')
        bundle = native.folder / 'native-report-postgresql.axs'
        streaming_snapshots.backup_runtime(source, bundle, **identity, encryption_key=key, signer=signer,
            key_id='native-pg-test', private_key_path=private, validate_closure=validate_closure)
        target = {**source, 'state_root': str(native.folder / 'fresh-native-pg'),
                  'database': {'driver': 'postgresql', 'dsn': self.target_dsn}}
        restored = streaming_snapshots.restore_runtime(target, bundle, expected_context=context, encryption_key=key,
            verifier=signer, validate_closure=validate_closure)
        self.assertEqual(restored['jobs'], 29); self.assertFalse(restored['sessions_restored'])
        app = create_runtime(target); self.addCleanup(app.close)
        self.assertIsNone(app.jobs.store.session_get('native-report-pg-session'))
        self.assertEqual({job['id']: app.jobs.get(job['id']) for job in app.jobs.list_jobs(native.repo)}, saved_jobs)
        self.assertEqual({identifier: app.jobs.events(identifier) for identifier in saved_jobs}, saved_events)
        self.assertEqual({identifier: _receipt_digest(app.originals.get_receipt(native.repo, identifier))
                          for identifier in app.originals.receipt_ids(native.repo)}, receipts)
        for name, raw in private_bytes.items():
            actual, _ = native_report_jobs.artifact(app, app.jobs.get(proposal['id']), name)
            self.assertEqual(actual, raw); self.assertEqual(hashlib.sha512(actual).digest(), hashlib.sha512(raw).digest())
        self.assertEqual(app.jobs.get(proposal['id'])['result']['plan']['files'], public_files)
        for job in (parent, proposal, applied): validate_closure(app, app.jobs.get(job['id']))
        for identifier in receipts: app.originals.verify_closure(native.repo, identifier, check=app.assert_operating_lease)
        app.originals.assert_quiescent()


if __name__ == '__main__': unittest.main()
