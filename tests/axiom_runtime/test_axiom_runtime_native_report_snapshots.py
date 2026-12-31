"""Actual native report custody survives snapshots; historical bytes stay exact."""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

from test_axiom_runtime_native_report_jobs import NativeReportFixture
import test_axiom_runtime_snapshots as legacy_fixture
from lib.axiom_runtime import native_report_jobs, native_reports, snapshots, streaming_snapshots as streams
from lib.axiom_runtime.backups import BackupError, seal_snapshot
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.providers import PLAN_FIELDS, _derived
from lib.axiom_runtime.snapshot_closure import validate_closure


class NativeReportSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.fixture = NativeReportFixture(); self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        for name in ('app', 'repo', 'actor', 'folder', 'config'):
            setattr(self, name, getattr(self.fixture, name))
        private = MLDSA65PrivateKey.generate()
        self.private = self.folder / 'snapshot-private.pem'; self.public = self.folder / 'snapshot-public.pem'
        self.private.write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); self.private.chmod(0o600)
        self.public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        self.signer = CryptographySigner(KeyRegistry({'native-snapshot-test': TrustKey('native-snapshot-test', self.public,
            '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        self.backup_key = os.urandom(32)
        self.config['streaming_snapshot'] = {'max_bytes': 256 * 1024**2}
        self.options = {'deployment_id': self.config['originals']['deployment_id'], 'runtime_revision': 'a' * 40,
            'snapshot_id': 'native-report', 'encryption_key': self.backup_key, 'signer': self.signer,
            'key_id': 'native-snapshot-test', 'private_key_path': self.private}

    def native_chain(self, *, kind='assess_measured', full=False):
        parent = self.fixture.create_parent(kind, full=full)
        proposal = self.fixture.prepare_report(parent)
        self.assertEqual(proposal['result']['native_export']['profile'], native_reports.PROFILE)
        return parent, proposal

    def complete_apply(self, proposal):
        self.config['oidc']['grants']['snapshot-reviewer'] = {self.repo: ['reviewer']}
        reviewer = principal_key(self.config['oidc']['issuer'], 'snapshot-reviewer')
        prepared = self.app.prepare_submission('apply_proposal', self.repo,
            {'proposal_job_id': proposal['id']}, actor=self.actor)
        job = self.app.jobs.submit('apply_proposal', self.repo, prepared, actor=self.actor, idempotency_key='snapshot-apply')
        self.app.jobs.approve(job['id'], actor=reviewer, plan_digest=job['plan_digest'])
        result = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(result['id'], job['id']); self.assertEqual(result['state'], 'succeeded', result.get('error'))
        return result

    def seal_stream(self, *, callback=validate_closure):
        self.app.close()
        context = streams.snapshot_context(self.config, **{key: self.options[key] for key in ('deployment_id', 'runtime_revision', 'snapshot_id')},
            signing_key_id=self.options['key_id'])
        path = self.folder / 'native-report.axs'
        streams.backup_runtime(self.config, path, **self.options, validate_closure=callback)
        return path, context

    def restore_stream(self, path, context, *, name='restored', callback=validate_closure):
        target = {**deepcopy(self.config), 'state_root': str(self.folder / name)}
        restored = streams.restore_runtime(target, path, expected_context=context, encryption_key=self.backup_key,
            verifier=self.signer, validate_closure=callback)
        return target, restored

    def change_public_plan(self, proposal):
        changed = deepcopy(proposal['result']); plan = changed['plan']
        item = plan['files'][0]; raw = base64.b64decode(item['content_base64']) + b'\nchanged public bytes\n'
        item.update(content_base64=base64.b64encode(raw).decode(), size=len(raw), sha512=hashlib.sha512(raw).hexdigest())
        changed['plan'] = _derived({key: plan[key] for key in PLAN_FIELDS})
        # A semantic negative with authentic DB envelopes/state, not an AEAD or
        # SQL-header failure. The private report and its commitments stay fixed.
        with self.app.jobs.store.transaction() as session:
            encoded = self.app.jobs.store.encode_document(changed, table='jobs', column='result', record_id=proposal['id'])
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (encoded, proposal['id']))
            self.app.jobs._seal_state(session, proposal['id'])

    def test_native_report_proposal_actual_review_apply_and_full_fresh_restore(self):
        parent, proposal = self.native_chain(kind='assess_consolidated', full=True); applied = self.complete_apply(proposal)
        events = {job['id']: self.app.jobs.events(job['id']) for job in (parent, proposal, applied)}
        path, context = self.seal_stream(); target, restored = self.restore_stream(path, context)
        self.assertTrue(restored['restored'])
        with create_runtime(target) as app:
            for job in (parent, proposal, applied):
                self.assertEqual(app.jobs.get(job['id']), job); self.assertEqual(app.jobs.events(job['id']), events[job['id']])
                validate_closure(app, job)
            for name in native_reports.ARTIFACT_NAMES:
                raw, _ = native_report_jobs.artifact(app, proposal, name)
                self.assertTrue(raw)
            self.assertFalse(app.jobs.get(proposal['id'])['result']['native_export']['governance_acceptance'])

    def test_public_plan_tamper_cannot_hide_behind_custom_callback_or_signed_restore(self):
        _, proposal = self.native_chain(); self.change_public_plan(proposal)
        def other_kinds_only(app, job):
            if job['kind'] not in ('prepare_proposal', 'apply_proposal'): validate_closure(app, job)
        with self.assertRaises(BackupError): self.seal_stream(callback=other_kinds_only)
        # Construct an intentionally malformed but correctly signed/encrypted
        # negative fixture. No successful capture claim is made for this patch.
        with patch.object(native_report_jobs, 'validate_snapshot', return_value=True):
            path, context = self.seal_stream(callback=other_kinds_only)
        target = self.folder / 'bad-restored'
        with self.assertRaises(BackupError): self.restore_stream(path, context, name=target.name, callback=other_kinds_only)
        self.assertFalse(target.exists())

    def test_authenticated_apply_result_must_match_the_recorded_native_plan(self):
        _, proposal = self.native_chain(); applied = self.complete_apply(proposal)
        changed = deepcopy(applied['result']); changed['plan_digest'] = '0' * 128
        with self.app.jobs.store.transaction() as session:
            encoded = self.app.jobs.store.encode_document(changed, table='jobs', column='result', record_id=applied['id'])
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (encoded, applied['id']))
            self.app.jobs._seal_state(session, applied['id'])
        with self.assertRaises(BackupError): self.seal_stream()

    def test_missing_private_report_blob_blocks_capture(self):
        _, proposal = self.native_chain()
        reference = proposal['result']['native_export']['artifacts']['report.md']['reference']
        receipt = self.app.originals.get_receipt(self.repo, reference['id'])
        path = self.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')
        path.unlink()
        with self.assertRaises(BackupError): self.seal_stream()

    def test_historical_snapshot_never_rechecks_live_grants_renderer_or_source_policy(self):
        _, proposal = self.native_chain()
        self.config['oidc']['grants'] = {}
        with patch.object(native_reports, 'render', side_effect=AssertionError('historical render forbidden')), \
             patch.object(native_reports, 'source_binding', side_effect=AssertionError('historical current policy forbidden')), \
             patch.object(native_reports, 'DESCRIPTION', 'A later renderer description'), \
             patch.object(native_reports, 'PUBLIC_FILE_BYTES', 1):
            path, context = self.seal_stream(); target, _ = self.restore_stream(path, context)
            with create_runtime(target) as app:
                validate_closure(app, app.jobs.get(proposal['id']))
                self.assertEqual(app.jobs.get(proposal['id']), proposal)

    def test_queue_profile_preserves_native_report_and_pending_apply_without_execution(self):
        _, proposal = self.native_chain()
        prepared = self.app.prepare_submission('apply_proposal', self.repo, {'proposal_job_id': proposal['id']}, actor=self.actor)
        pending = self.app.jobs.submit('apply_proposal', self.repo, prepared, actor=self.actor, idempotency_key='pending-native-apply')
        self.app.close()
        common = {key: self.options[key] for key in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        context = streams.checkpoint_context(self.config, **common, signing_key_id=self.options['key_id'])
        path = self.folder / 'native-queue.axq'
        streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'queue-target')}
        streams.restore_checkpoint(target, path, expected_context=context, encryption_key=self.backup_key,
            verifier=self.signer, validate_closure=validate_closure)
        with create_runtime(target) as app:
            self.assertEqual(app.jobs.get(proposal['id'])['result'], proposal['result'])
            self.assertEqual(app.jobs.get(pending['id'])['recovery']['state'], 'blocked')
            with self.assertRaises(RuntimeFault): app.jobs.run_one(app.handlers)

    def test_signed_legacy_v2_cannot_omit_originals_of_native_report_graph(self):
        self.native_chain(); self.app.close()
        context = snapshots.snapshot_context(self.config, **{key: self.options[key] for key in ('deployment_id', 'runtime_revision', 'snapshot_id')},
            signing_key_id=self.options['key_id'])
        with snapshots.RuntimeLease(self.config['state_root'], exclusive=True, database=self.config['database']) as lease:
            with snapshots._source_database(self.config, lease) as (connection, _):
                payload = {'profile': snapshots.SNAPSHOT_PROFILE, 'schema_digest': snapshots.SCHEMA_DIGEST,
                    'tables': snapshots._read_tables(connection), 'evidence': snapshots._read_files(lease)}
        bundle = seal_snapshot(snapshots._state_bytes(payload), context, encryption_key=self.backup_key, signer=self.signer,
            key_id=self.options['key_id'], private_key_path=self.private)
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'legacy-target')}
        with self.assertRaisesRegex(BackupError, 'native_report_stream_profile_required'):
            snapshots.restore_runtime(target, bundle, expected_context=context, encryption_key=self.backup_key, verifier=self.signer)
        self.assertFalse(Path(target['state_root']).exists())


class LegacyProposalSnapshotRegressionTests(unittest.TestCase):
    def test_existing_small_evidence_legacy_proposal_still_restores(self):
        fixture = legacy_fixture.NativeSnapshotTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        from lib.axiom_runtime.jobs import RuntimeJobs
        from lib.axiom_runtime.store import SQLiteStore
        store = SQLiteStore(fixture.source / 'runtime.sqlite3', encryption_key=fixture.dbkey)
        try:
            jobs = RuntimeJobs(store)
            parent = jobs.submit('evaluate', fixture.repo_id, {'evidence_id': fixture.evidence_id}, actor='operator', idempotency_key='legacy-evaluate')
            jobs.run_one({'evaluate': lambda *_: {'legacy_result': True}})
            proposal = jobs.submit('prepare_proposal', fixture.repo_id, {'evaluation_job_id': parent['id']}, actor='operator', idempotency_key='legacy-plan')
            jobs.run_one({'prepare_proposal': lambda *_: {'legacy_plan_preserved': True}})
            saved = jobs.get(proposal['id'])
        finally: store.close()
        bundle = fixture.seal(); fixture.restore(bundle)
        store = SQLiteStore(fixture.folder / 'target/runtime.sqlite3', encryption_key=fixture.dbkey)
        try: self.assertEqual(RuntimeJobs(store).get(proposal['id']), saved)
        finally: store.close()


if __name__ == '__main__': unittest.main()
