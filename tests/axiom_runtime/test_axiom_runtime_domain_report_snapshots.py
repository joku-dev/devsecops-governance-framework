"""Actual general report/input custody across signed fresh recovery.

Provider responses and input observations are synthetic. OPA, durable handlers,
independent review, private OriginalStore bytes and recovery are real; no hosted
publication, compliance, blocking or production acceptance is established.
"""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

import test_axiom_runtime_domain_report_jobs as domain_fixture
from lib.axiom_runtime import assessments, domain_reports, native_report_jobs, native_reports
from lib.axiom_runtime import snapshots, streaming_snapshots as streams
from lib.axiom_runtime.backups import BackupError, seal_snapshot
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, principal_key
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.providers import PLAN_FIELDS, _derived
from lib.axiom_runtime.snapshot_closure import validate_closure


def snapshot_options(folder, config, *, name='domain-report-snapshot'):
    """Fresh external test-only signing/encryption material; no operator keys."""
    private = MLDSA65PrivateKey.generate()
    private_path, public_path = folder / (name + '.private'), folder / (name + '.public')
    private_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private_path.chmod(0o600)
    public_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    signer = CryptographySigner(KeyRegistry({name: TrustKey(name, public_path,
        '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
    return {'deployment_id': config['originals']['deployment_id'], 'runtime_revision': 'a' * 40,
        'snapshot_id': name, 'encryption_key': os.urandom(32), 'signer': signer,
        'key_id': name, 'private_key_path': private_path}


def reviewed_apply(fixture, proposal, *, key):
    """Use the ordinary current independent reviewer/plan-approval route."""
    subject = 'domain-snapshot-reviewer'
    fixture.config['oidc']['grants'][subject] = {fixture.repo: ['reviewer']}
    reviewer = principal_key(fixture.config['oidc']['issuer'], subject)
    fixture.assertNotEqual(reviewer, proposal['actor'])
    prepared = fixture.app.prepare_submission('apply_proposal', fixture.repo,
        {'proposal_job_id': proposal['id']}, actor=fixture.actor)
    submitted = fixture.app.jobs.submit('apply_proposal', fixture.repo, prepared,
        actor=fixture.actor, idempotency_key=key)
    fixture.app.jobs.approve(submitted['id'], actor=reviewer, plan_digest=submitted['plan_digest'])
    applied = fixture.app.jobs.run_one(fixture.app.handlers)
    fixture.assertEqual(applied['id'], submitted['id'])
    fixture.assertEqual(applied['state'], 'succeeded', applied.get('error'))
    fixture.assertEqual(applied['result']['plan_digest'], proposal['result']['plan']['plan_digest'])
    fixture.assertFalse(applied['result']['merged'])
    fixture.assertFalse(applied['result']['blocking_authorized'])
    fixture.assertFalse(applied['result']['baseline_activated'])
    return applied


class DomainReportSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.fixture = domain_fixture.GeneralReportFixture(); self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        for name in ('app', 'repo', 'actor', 'folder', 'config'):
            setattr(self, name, getattr(self.fixture, name))
        self.config['streaming_snapshot'] = {'max_bytes': 128 * 1024**2}
        self.options = snapshot_options(self.folder, self.config)

    def report(self, domain='devsecops', profile='released-l1', *, findings=False):
        parent = self.fixture.create_parent(domain, profile, findings=findings)
        proposal = self.fixture.prepare_report(parent)
        self.assertEqual(proposal['result']['native_export']['profile'], domain_reports.PROFILE)
        return parent, proposal

    def seal(self, *, callback=validate_closure, name='domain.axs'):
        self.app.close()
        context = streams.snapshot_context(self.config,
            **{k: self.options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')},
            signing_key_id=self.options['key_id'])
        path = self.folder / name
        streams.backup_runtime(self.config, path, **self.options, validate_closure=callback)
        return path, context

    def restore(self, path, context, *, name='fresh-domain', callback=validate_closure):
        target = {**deepcopy(self.config), 'state_root': str(self.folder / name)}
        result = streams.restore_runtime(target, path, expected_context=context,
            encryption_key=self.options['encryption_key'], verifier=self.options['signer'],
            validate_closure=callback)
        return target, result

    def remove_evidence_blob(self, identifier):
        receipt = self.app.evidence._record(self.repo, identifier)
        path = self.app.evidence.root / 'blobs' / (receipt['content_digest']['value'] + '.blob')
        self.assertTrue(path.is_file()); path.unlink()

    def test_all_four_general_domain_profiles_reviewed_apply_and_signed_fresh_sqlite_restore(self):
        chains = []
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    parent, proposal = self.report(domain, profile, findings=domain == 'architecture')
                    applied = reviewed_apply(self.fixture, proposal, key='apply-' + domain + '-' + profile)
                    raw = {name: native_report_jobs.artifact(self.app, proposal, name)[0]
                           for name in native_reports.ARTIFACT_NAMES}
                    self.assertEqual(raw['assessment.json'], canonical_json(parent['result']).encode())
                    chains.append((parent, proposal, applied, raw))
        jobs = {j['id']: self.app.jobs.get(j['id']) for j in self.app.jobs.list_jobs(self.repo)}
        events = {identifier: self.app.jobs.events(identifier) for identifier in jobs}
        self.app.jobs.store.session_put('domain-session', {'synthetic': 'must-reauthenticate'}, expires_at=4000000000)
        path, context = self.seal(); target, result = self.restore(path, context)
        self.assertTrue(result['restored']); self.assertFalse(result['sessions_restored'])
        with create_runtime(target) as app:
            self.assertIsNone(app.jobs.store.session_get('domain-session'))
            self.assertEqual({j['id']: app.jobs.get(j['id']) for j in app.jobs.list_jobs(self.repo)}, jobs)
            self.assertEqual({identifier: app.jobs.events(identifier) for identifier in jobs}, events)
            for parent, proposal, applied, raw in chains:
                for job in (parent, proposal, applied): validate_closure(app, app.jobs.get(job['id']))
                for name, content in raw.items():
                    self.assertEqual(native_report_jobs.artifact(app, app.jobs.get(proposal['id']), name)[0], content)
                self.assertFalse(app.jobs.get(proposal['id'])['result']['native_export']['governance_acceptance'])

    def test_historical_general_restore_never_reassesses_or_rerenders_with_current_policy(self):
        _, proposal = self.report('architecture', 'repository-model', findings=True)
        expected = {name: native_report_jobs.artifact(self.app, proposal, name)[0]
                    for name in native_reports.ARTIFACT_NAMES}
        self.config['oidc']['grants'] = {}
        with patch.object(domain_reports, 'render', side_effect=AssertionError('historical renderer forbidden')), \
             patch.object(native_reports, 'source_binding', side_effect=AssertionError('current source binding forbidden')), \
             patch.object(assessments, 'assess', side_effect=AssertionError('historical OPA evaluation forbidden')), \
             patch.object(domain_reports, 'DESCRIPTION', 'A later renderer description'), \
             patch.object(native_reports, 'PRIVATE_JSON_BYTES', 1), patch.object(native_reports, 'PUBLIC_TOTAL_BYTES', 1):
            path, context = self.seal(); target, _ = self.restore(path, context)
            with create_runtime(target) as app:
                saved = app.jobs.get(proposal['id']); self.assertEqual(saved, proposal)
                validate_closure(app, saved)
                for name, content in expected.items(): self.assertEqual(native_report_jobs.artifact(app, saved, name)[0], content)

    def test_missing_retained_assessment_input_blocks_general_report_capture(self):
        parent, _ = self.report(); self.remove_evidence_blob(parent['payload']['evidence_id'])
        with self.assertRaises(BackupError): self.seal()
        self.assertFalse((self.folder / 'domain.axs').exists())

    def test_missing_private_general_artifact_blocks_capture(self):
        _, proposal = self.report()
        reference = proposal['result']['native_export']['artifacts']['report.md']['reference']
        receipt = self.app.originals.get_receipt(self.repo, reference['id'])
        (self.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')).unlink()
        with self.assertRaises(BackupError): self.seal()

    def test_ci_archive_missing_with_original_member_present_blocks_general_capture(self):
        parent, capture = self.fixture.create_ci_parent('devsecops', 'released-l1')
        proposal = self.fixture.prepare_report(parent)
        self.app.evidence.get(self.repo, parent['payload']['evidence_id'])
        self.remove_evidence_blob(capture['result']['archive_evidence_id'])
        self.app.evidence.get(self.repo, parent['payload']['evidence_id'])
        with self.assertRaises(BackupError): self.seal()
        self.assertFalse((self.folder / 'domain.axs').exists())

    def test_authentic_public_plan_tamper_fails_capture_and_correctly_signed_restore(self):
        _, proposal = self.report()
        changed = deepcopy(proposal['result']); plan = changed['plan']; item = plan['files'][0]
        raw = base64.b64decode(item['content_base64']) + b'\nunauthorized public bytes\n'
        import hashlib
        item.update(content_base64=base64.b64encode(raw).decode(), size=len(raw), sha512=hashlib.sha512(raw).hexdigest())
        changed['plan'] = _derived({k: plan[k] for k in PLAN_FIELDS})
        with self.app.jobs.store.transaction() as session:
            sealed = self.app.jobs.store.encode_document(changed, table='jobs', column='result', record_id=proposal['id'])
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (sealed, proposal['id']))
            self.app.jobs._seal_state(session, proposal['id'])
        def other_kinds_only(app, job):
            if job['kind'] not in ('prepare_proposal', 'apply_proposal'): validate_closure(app, job)
        with self.assertRaises(BackupError): self.seal(callback=other_kinds_only)
        # Intentionally malformed signed negative: only constructing a hostile
        # fixture bypasses validation; actual capture is explicitly shown red.
        with patch.object(native_report_jobs, 'validate_snapshot', return_value=True):
            path, context = self.seal(callback=other_kinds_only)
        with self.assertRaises(BackupError): self.restore(path, context, name='invalid-signed-general', callback=other_kinds_only)
        self.assertFalse((self.folder / 'invalid-signed-general').exists())

    def test_queue_profile_preserves_general_report_pending_apply_without_replay(self):
        _, proposal = self.report('devsecops', 'repository-model')
        prepared = self.app.prepare_submission('apply_proposal', self.repo,
            {'proposal_job_id': proposal['id']}, actor=self.actor)
        pending = self.app.jobs.submit('apply_proposal', self.repo, prepared, actor=self.actor, idempotency_key='pending-domain')
        self.app.close()
        identity = {k: self.options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        context = streams.checkpoint_context(self.config, **identity, signing_key_id=self.options['key_id'])
        path = self.folder / 'domain.axq'
        streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'queue-general')}
        streams.restore_checkpoint(target, path, expected_context=context, encryption_key=self.options['encryption_key'],
            verifier=self.options['signer'], validate_closure=validate_closure)
        with create_runtime(target) as app:
            self.assertEqual(app.jobs.get(proposal['id'])['result'], proposal['result'])
            self.assertEqual(app.jobs.get(pending['id'])['recovery']['state'], 'blocked')
            with self.assertRaises(RuntimeFault): app.jobs.run_one(app.handlers)

    def test_legacy_v2_cannot_drop_general_report_originals(self):
        self.report(); self.app.close()
        identity = {k: self.options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        context = snapshots.snapshot_context(self.config, **identity, signing_key_id=self.options['key_id'])
        with snapshots.RuntimeLease(self.config['state_root'], exclusive=True, database=self.config['database']) as lease:
            with snapshots._source_database(self.config, lease) as (connection, _):
                payload = {'profile': snapshots.SNAPSHOT_PROFILE, 'schema_digest': snapshots.SCHEMA_DIGEST,
                    'tables': snapshots._read_tables(connection), 'evidence': snapshots._read_files(lease)}
        bundle = seal_snapshot(snapshots._state_bytes(payload), context, encryption_key=self.options['encryption_key'],
            signer=self.options['signer'], key_id=self.options['key_id'], private_key_path=self.options['private_key_path'])
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'legacy-invalid-general')}
        with self.assertRaisesRegex(BackupError, 'native_report_stream_profile_required'):
            snapshots.restore_runtime(target, bundle, expected_context=context, encryption_key=self.options['encryption_key'], verifier=self.options['signer'])
        self.assertFalse(Path(target['state_root']).exists())

    def test_actual_general_parent_legacy_proposal_still_restores_without_native_profile(self):
        parent = self.fixture.create_parent('devsecops', 'released-l1')
        proposal = self.fixture.run_job('prepare_proposal', {'evaluation_job_id': parent['id'],
            'description': 'Existing legacy general candidate'})
        self.assertNotIn('native_export', proposal['result'])
        self.assertFalse(native_report_jobs.is_native_job(self.app, proposal))
        # The fixture has an OriginalStore, even though this legacy proposal
        # does not create report originals. Keep v2's root boundary intact and
        # prove this ordinary legacy proposal with the existing stream codec.
        path, context = self.seal()
        target, result = self.restore(path, context, name='legacy-valid-general')
        self.assertTrue(result['restored'])
        with create_runtime(target) as app:
            self.assertEqual(app.jobs.get(proposal['id']), proposal)
            self.assertFalse(native_report_jobs.is_native_job(app, app.jobs.get(proposal['id'])))


if __name__ == '__main__': unittest.main()
