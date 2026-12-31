"""Real durable provider/original/measured adapters over deterministic wire I/O.

These are local provider-contract tests, not hosted or live ha-CPsWMS acceptance.
"""
from contextlib import contextmanager
from copy import deepcopy
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import zipfile

import test_axiom_runtime_measured_assurance as fixture
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
from lib.axiom_runtime.providers import ProviderRegistry
from lib.axiom_runtime.contracts import RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.originals import OriginalStore
from lib.axiom_runtime import measured_jobs, measured_assurance


class Wire:
    def __init__(self, legacy, inputs):
        self.legacy, self.token = legacy, 'MEASURED-TEST-TOKEN'
        self.requests = []; self.archives = {}; self.artifacts = []
        for artifact, files in [(legacy.report_artifact,
                {role.split('/', 1)[1]: value.content for role, value in inputs.items() if role.startswith('report/')}),
                *((artifact, raw) for raw, artifact in legacy.bundles.values())]:
            target = io.BytesIO()
            with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                for name, value in files.items(): archive.writestr(name, value)
            raw = target.getvalue(); self.archives[str(artifact['id'])] = raw
            self.artifacts.append({**deepcopy(artifact), 'digest': 'sha256:' + hashlib.sha256(raw).hexdigest(),
                                   'size_in_bytes': len(raw)})
        self.trace = json.dumps(legacy.trace).encode()
        self.blob = hashlib.sha1(b'blob ' + str(len(self.trace)).encode() + b'\0' + self.trace, usedforsecurity=False).hexdigest()

    def request(self, method, url, *, headers, payload=None):
        if headers.get('Authorization') != 'Bearer ' + self.token: raise AssertionError('missing configured credential')
        self.requests.append((method, url)); path = urlsplit(url).path
        if method != 'GET': raise AssertionError('provider writes forbidden')
        route = '/repos/' + fixture.REPO['path']; suffix = path.removeprefix(route)
        if suffix == '': return {'id': 9, 'full_name': fixture.REPO['path'], 'default_branch': 'main'}
        if suffix == '/actions/runs/42/attempts/1': return deepcopy(self.legacy.run)
        if suffix == '/actions/runs/42/attempts/1/jobs':
            return {'jobs': [{'id': 7, 'run_id': 42, 'head_sha': 'a' * 40, 'name': 'Measured', 'status': 'completed'}]}
        if suffix == '/actions/runs/42/artifacts': return {'artifacts': deepcopy(self.artifacts)}
        if suffix == '/git/commits/' + 'a' * 40: return {'sha': 'a' * 40, 'tree': {'sha': 'b' * 40}}
        if suffix == '/git/trees/' + 'b' * 40:
            return {'sha': 'b' * 40, 'truncated': False, 'tree': [{'path': 'quality', 'type': 'tree', 'mode': '040000', 'sha': 'c' * 40}]}
        if suffix == '/git/trees/' + 'c' * 40:
            return {'sha': 'c' * 40, 'truncated': False, 'tree': [{'path': 'traceability.json', 'type': 'blob', 'mode': '100644', 'sha': self.blob}]}
        if suffix == '/git/blobs/' + self.blob:
            return {'sha': self.blob, 'encoding': 'base64', 'content': base64.b64encode(self.trace).decode(), 'size': len(self.trace)}
        raise AssertionError('unexpected provider resource: ' + suffix)

    def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins=(), cancelled=lambda: False):
        if headers.get('Authorization') != 'Bearer ' + self.token: raise AssertionError('credential mismatch')
        identifier = urlsplit(url).path.split('/')[-2]; raw = self.archives[identifier]
        if len(raw) > maximum_bytes: raise AssertionError('fixture budget too small')
        if cancelled(): raise AssertionError('unexpected fixture cancellation')
        sink.write(raw)
        return len(raw)


class MeasuredJobsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup); self.folder = Path(temporary.name)
        self.repository = deepcopy(fixture.REPO); self.repo = repository_identity(self.repository)[0]
        self.actor = principal_key('https://identity.example', 'operator')
        self.config = {'state_root': str(self.folder / 'runtime'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [self.repository],
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo: ['operator']}}},
            'originals': {'deployment_id': 'measured-jobs-test', 'key_id': 'runtime-key-1', 'quota_bytes': 128 * 1024**2,
                          'max_original_bytes': 2 * 1024**3 + 128 * 1024**2},
            'ci_streaming': {'max_archive_bytes': 4 * 1024**2, 'max_expanded_bytes': 8 * 1024**2,
                             'max_member_bytes': 2 * 1024**2, 'max_members': 256}}
        self.app = create_runtime(self.config); self.addCleanup(self.app.close)
        self.counter = 0

    def run_job(self, kind, payload, *, expected='succeeded', idempotency_key=None):
        self.counter += 1
        key = idempotency_key or 'measured-' + str(self.counter)
        prepared = self.app.prepare_submission(kind, self.repo, payload, actor=self.actor, idempotency_key=key)
        submitted = self.app.jobs.submit(kind, self.repo, prepared, idempotency_key=key, actor=self.actor)
        job = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(submitted['id'], job['id'])
        self.assertEqual(expected, job['state'], job.get('error'))
        return job

    def captured(self, *, full=False, large_image=False):
        image_factory = fixture.image_original
        def image(name):
            layer = b'\0' * (24 * 1024**2) if large_image and name == 'query-api' else None
            return image_factory(name, layer=layer)
        with patch.object(fixture, 'image_original', side_effect=image):
            inputs, _, legacy = fixture.fixture(full=full)
        self.wire = Wire(legacy, inputs)
        if large_image:
            self.app.ci_streaming.update(max_expanded_bytes=64 * 1024**2, max_member_bytes=32 * 1024**2)
        token = self.folder / 'provider.token'; token.write_text(self.wire.token); token.chmod(0o600)
        profile = {'provider': 'github-actions', 'instance': 'https://github.com', 'native_id': '9',
                   'path': self.repository['path'], 'token_file': str(token)}
        self.app.ci = CIRegistry({self.repo: profile}, adapters={'github-actions': GitHubActionsAdapter(self.wire, self.wire)})
        self.app.providers = ProviderRegistry({self.repo: {'token_file': str(token)}}, self.wire)
        selector = {'run_id': '42', 'attempt': 1, 'revision': 'a' * 40}
        run = self.run_job('capture_ci_facts', selector)
        source = self.run_job('capture_scm_source', {'commit': 'a' * 40, 'path': 'quality/traceability.json'})
        originals = {'repository/quality/traceability.json': source['result']['original_reference']}
        for artifact in self.wire.artifacts:
            captured = self.run_job('collect_ci_originals', {**selector, 'job_id': '7', 'artifact_id': str(artifact['id'])})
            group = 'report' if artifact['name'] == 'l1-control-coverage' else artifact['name'].removeprefix('l1-')
            for member in captured['result']['members']:
                role = group + '/' + member['name']
                if role in (measured_assurance.CONTAINER_ROLES if full else measured_assurance.SELECTED_ROLES):
                    originals[role] = member['reference']
        return {'profile': measured_assurance.PROFILE, 'scope': 'container_verified' if full else 'selected_measured',
                'run_facts_job_id': run['id'], 'source_job_id': source['id'], 'originals': originals}

    def test_separate_run_facts_must_match_captured_archives(self):
        payload = self.captured()
        selector = {'run_id': '42', 'attempt': 1, 'revision': 'a' * 40}
        original = deepcopy(self.wire.artifacts)
        for field, value in (('digest', 'sha256:' + '0' * 64), ('size_in_bytes', 1),
                             ('size_in_bytes', True), ('size_in_bytes', '1')):
            with self.subTest(field=field, value=value):
                self.wire.artifacts = deepcopy(original)
                self.wire.artifacts[0][field] = value
                facts = self.run_job('capture_ci_facts', selector)
                changed = {**payload, 'run_facts_job_id': facts['id']}
                with self.assertRaisesRegex(RuntimeFault, 'observed_archive_mismatch'):
                    measured_jobs.prepare(self.app, self.repo, changed, actor=self.actor)
        # A missing optional value cannot supply independent confirmation.
        self.wire.artifacts = deepcopy(original)
        self.wire.artifacts[0].pop('digest')
        self.wire.artifacts[0].pop('size_in_bytes')
        facts = self.run_job('capture_ci_facts', selector)
        changed = {**payload, 'run_facts_job_id': facts['id']}
        _, context, _ = measured_jobs._load(self.app, self.repo, changed, lambda: False)
        observed = context['confidence']['run']['observed_facts']['artifacts'][0]
        self.assertIsNone(observed.get('digest'))
        self.assertIsNone(observed.get('size_in_bytes'))

    def test_actual_capture_jobs_originals_and_durable_worker_reach94_and105(self):
        for full in (False, True):
            with self.subTest(full=full):
                payload = self.captured(full=full, large_image=full)
                job = self.run_job('assess_measured', payload)
                result = job['result']['assessment']['measured_result']
                self.assertEqual(105 if full else 94, result['coverage']['original_count'])
                self.assertEqual(16, result['coverage']['technical_controls'])
                self.assertEqual(16, result['coverage']['assurance_rows'])
                self.assertEqual(full, result['coverage']['full_container_branch_executed'])
                if full:
                    self.assertGreater(result['originals']['image-query-api/image.tar']['size_bytes'], 16 * 1024**2)
                    self.assertEqual('axiom-original-stream-v1', result['originals']['image-query-api/image.tar']['reference']['profile'])
                self.assertFalse(job['result']['assessment']['governance_acceptance'])
                self.assertTrue(all(method == 'GET' for method, _ in self.wire.requests))
                self.app.originals.assert_quiescent()

    def test_declared_same_bytes_and_cross_repository_do_not_inherit_capture_authority(self):
        payload = self.captured(); role = 'source/installed-tools.log'; ref = payload['originals'][role]
        with self.app.originals.open_verified(self.repo, ref['id']) as original: raw = original.stream.read()
        with self.app.originals.begin(self.repo, maximum_bytes=len(raw), actor=self.actor, idempotency_key='declared',
                                     attempt_id='declared-stage', check=self.app.assert_operating_lease) as upload:
            upload.write(raw); facts = upload.finish()
        declared = self.run_job('import_original', {'staged_facts': facts}, idempotency_key='declared')
        changed = deepcopy(payload); changed['originals'][role] = declared['result']['original_reference']
        with self.assertRaisesRegex(RuntimeFault, 'provider_member_required'):
            self.app.prepare_submission('assess_measured', self.repo, changed, actor=self.actor)
        other = self.app.jobs.register_repository({**self.repository, 'native_id': '99', 'path': 'other/service'})['id']
        with self.assertRaises(RuntimeFault): measured_jobs.prepare(self.app, other, payload, actor=self.actor)

    def test_missing_source_role_wrong_parent_or_request_confidence_is_rejected(self):
        payload = self.captured()
        changed = deepcopy(payload); changed['originals']['repository/quality/traceability.json'] = changed['originals']['source/junit.xml']
        with self.assertRaisesRegex(RuntimeFault, 'source_role_binding_invalid'):
            measured_jobs.prepare(self.app, self.repo, changed, actor=self.actor)
        for key in ('confidence', 'context', 'budget', 'open_reader', 'production_approval'):
            with self.subTest(key=key), self.assertRaises(RuntimeFault):
                measured_jobs.prepare(self.app, self.repo, {**payload, key: True}, actor=self.actor)
        changed = deepcopy(payload); changed['run_facts_job_id'] = payload['source_job_id']
        with self.assertRaises(RuntimeFault): measured_jobs.prepare(self.app, self.repo, changed, actor=self.actor)
        # Same named artifacts in an independently observed run still require
        # the exact acquired native ArtifactID, not a matching display name.
        self.wire.artifacts[0]['id'] += 10000
        observed = self.run_job('capture_ci_facts', {'run_id': '42', 'attempt': 1, 'revision': 'a' * 40})
        changed = deepcopy(payload); changed['run_facts_job_id'] = observed['id']
        with self.assertRaisesRegex(RuntimeFault, 'ci_role_artifact_mismatch'):
            measured_jobs.prepare(self.app, self.repo, changed, actor=self.actor)

    def test_changed_operator_budget_after_prepare_fails_before_output_publication(self):
        payload = self.captured(); prepared = measured_jobs.prepare(self.app, self.repo, payload, actor=self.actor)
        self.app.jobs.submit('assess_measured', self.repo, prepared, idempotency_key='queued-budget', actor=self.actor)
        self.app.measured_small_byte_budget = 128 * 1024**2
        job = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual('failed', job['state']); self.assertEqual('measured_binding_changed', job['error'])
        self.assertEqual([], self.app.evidence.list(self.repo))

    def test_grant_revocation_after_actual_domain_work_prevents_output(self):
        payload = self.captured(); prepared = measured_jobs.prepare(self.app, self.repo, payload, actor=self.actor)
        self.app.jobs.submit('assess_measured', self.repo, prepared, idempotency_key='revoke', actor=self.actor)
        original = measured_assurance.assess_measured
        def revoke(*args, **kwargs):
            result = original(*args, **kwargs); self.config['oidc']['grants']['operator'].clear(); return result
        with patch.object(measured_assurance, 'assess_measured', side_effect=revoke): job = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual('failed', job['state']); self.assertEqual('operator_authority_revoked', job['error'])
        self.assertEqual([], self.app.evidence.list(self.repo))

    def test_body_authentication_stays_outside_short_db_publication_guard(self):
        payload = self.captured(full=True); prepared = measured_jobs.prepare(self.app, self.repo, payload, actor=self.actor)
        self.app.jobs.submit('assess_measured', self.repo, prepared, idempotency_key='guard', actor=self.actor)
        active = False; decrypt = self.app.originals._decrypt
        def checked(*args, **kwargs):
            self.assertFalse(active, 'Original body must not block worker heartbeat under DBguard')
            return decrypt(*args, **kwargs)
        def handler(job, cancelled):
            guard = cancelled.publication_guard
            @contextmanager
            def wrapped():
                nonlocal active
                with guard():
                    active = True
                    try: yield
                    finally: active = False
            cancelled.publication_guard = wrapped
            return measured_jobs.execute(self.app, job, cancelled)
        with patch.object(self.app.originals, '_decrypt', side_effect=checked):
            job = self.app.jobs.run_one({'assess_measured': handler})
        self.assertEqual('succeeded', job['state'], job.get('error'))

    def test_historical_closure_does_not_require_live_grants_plaintext_scratch_or_model_requalification(self):
        payload = self.captured(); job = self.run_job('assess_measured', payload)
        self.config['oidc']['grants']['operator'].clear()
        original = self.app.originals
        readonly = OriginalStore(original.root, original.key, deployment_id=original.deployment_id,
            key_id=original.key_id, max_original_bytes=original.max_original_bytes,
            quota_bytes=original.quota_bytes, create=False)
        self.addCleanup(readonly.close)
        view = SimpleNamespace(jobs=self.app.jobs, evidence=self.app.evidence, originals=readonly)
        with patch.object(readonly, 'open_verified', side_effect=AssertionError('readonly closure must not create scratch')), \
             patch.object(measured_assurance, 'prepare_measured', side_effect=AssertionError('no historical requalification')):
            from lib.axiom_runtime.snapshot_closure import validate_closure
            validate_closure(view, job)


    def test_signed_streaming_snapshot_restores_whole94_role_assessment_chain(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
        from lib.axiom_runtime import streaming_snapshots
        from lib.axiom_runtime.snapshot_closure import validate_closure
        payload = self.captured(); job = self.run_job('assess_measured', payload)
        events = self.app.jobs.events(job['id'])
        raw, receipt = self.app.evidence.get(self.repo, job['result']['assessment_evidence_id'])
        # Backup admission requires the actual complete runtime to release its
        # operating lease, not merely closing individual stores.
        self.app.close()
        key = MLDSA65PrivateKey.generate(); private = self.folder / 'backup-private'; public = self.folder / 'backup-public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'measured-backup': TrustKey('measured-backup', public,
            '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        self.config['streaming_snapshot'] = {'max_bytes': 128 * 1024**2}
        options = {'deployment_id': 'measured-jobs-test', 'runtime_revision': 'a' * 40, 'snapshot_id': 'measured-chain',
            'encryption_key': os.urandom(32), 'signer': signer, 'key_id': 'measured-backup',
            'private_key_path': private, 'validate_closure': validate_closure}
        context = streaming_snapshots.snapshot_context(self.config,
            **{name: options[name] for name in ('deployment_id', 'runtime_revision', 'snapshot_id')},
            signing_key_id=options['key_id'])
        bundle = self.folder / 'measured.axs'
        streaming_snapshots.backup_runtime(self.config, bundle, **options)
        target = {**self.config, 'state_root': str(self.folder / 'fresh-restored')}
        restored = streaming_snapshots.restore_runtime(target, bundle, expected_context=context,
            encryption_key=options['encryption_key'], verifier=signer, validate_closure=validate_closure)
        self.assertEqual(12, restored['jobs'])
        app = create_runtime(target); self.addCleanup(app.close)
        self.assertEqual(job, app.jobs.get(job['id']))
        self.assertEqual(events, app.jobs.events(job['id']))
        restored_raw, restored_receipt = app.evidence.get(self.repo, job['result']['assessment_evidence_id'])
        self.assertEqual(raw, restored_raw); self.assertEqual(receipt, restored_receipt)
        validate_closure(app, job)


if __name__ == '__main__': unittest.main()
