"""Actual durable CI/SCM adapters -> encrypted originals, scoped wire fixtures."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import test_axiom_runtime_ci_artifacts as fixture
import test_axiom_runtime_scm_sources as scm_fixture
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry, CIObservation
from lib.axiom_runtime.ci_artifacts import CIArtifact, CICatalog, CIJob
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter, GitLabCIAdapter
from lib.axiom_runtime.contracts import RuntimeFault, principal_key
from lib.axiom_runtime.providers import ProviderRegistry
from lib.axiom_runtime import ci_original_jobs, provider_fact_jobs


class StreamingDownload:
    def __init__(self, raw): self.raw = raw; self.calls = 0; self.after = lambda: None
    def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins, cancelled):
        self.calls += 1
        for offset in range(0, len(self.raw), 65536):
            if cancelled(): raise AssertionError('cancelled before fixture write')
            sink.write(self.raw[offset:offset+65536])
        self.after(); return len(self.raw)


class CIOriginalJobsTests(unittest.TestCase):
    setUp = fixture.RuntimeCIArtifactTests.setUp
    runtime_config = fixture.RuntimeCIArtifactTests.runtime_config
    system = fixture.RuntimeCIArtifactTests.system

    def build(self, provider='github-actions', raw=None):
        registry, wire, binary, profile = self.system(provider, raw=raw)
        binary = StreamingDownload(binary.raw)
        adapter = (GitHubActionsAdapter if provider == 'github-actions' else GitLabCIAdapter)(wire, binary)
        registry = CIRegistry({self.repository_id: profile}, adapters={provider: adapter})
        config = self.runtime_config(profile)
        config['state_root'] = str(self.root / ('state-' + provider + '-' + str(len(list(self.root.iterdir())))))
        config['originals'] = {'quota_bytes': 256*1024**2, 'max_original_bytes': 64*1024**2,
            'deployment_id': 'ci-original-test', 'key_id': 'runtime-key'}
        config['ci_streaming'] = {'max_archive_bytes': 64*1024**2, 'max_expanded_bytes': 64*1024**2,
            'max_member_bytes': 64*1024**2, 'max_members': 256}
        app = create_runtime(config); self.addCleanup(app.close); app.ci = registry
        return app, wire, binary, config

    def submit(self, app, kind, payload, key='capture-original'):
        actor = principal_key('https://identity.example', 'operator')
        prepared = app.prepare_submission(kind, self.repository_id, payload, actor=actor, idempotency_key=key)
        return app.jobs.submit(kind, self.repository_id, prepared, actor=actor, idempotency_key=key)

    def capture(self, app, artifact='9'):
        self.submit(app, 'collect_ci_originals', {**fixture.SELECTOR, 'job_id': '7', 'artifact_id': artifact})
        return app.jobs.run_one(app.handlers)

    def test_both_builtin_ports_keep_exact_archive_and_member_custody(self):
        for provider, artifact in (('github-actions', '9'), ('gitlab-ci', '7')):
            app, wire, binary, _ = self.build(provider)
            job = self.capture(app, artifact)
            self.assertEqual(job['state'], 'succeeded', job.get('error'))
            result = job['result']; acquisition = result['acquisition']
            self.assertEqual(acquisition['binding']['artifact_job'], 'unavailable' if provider == 'github-actions' else 'provider_observed')
            self.assertFalse(result['governance_assessment'])
            with app.originals.open_verified(self.repository_id, result['archive_reference']['id']) as archive:
                self.assertEqual(archive.stream.read(), binary.raw)
            for member in result['members']:
                with app.originals.open_verified(self.repository_id, member['reference']['id']) as original:
                    self.assertEqual(original.receipt['metadata'], ci_original_jobs.member_metadata(acquisition, member['name'], result['archive_reference']))
                    self.assertEqual(original.sha256, hashlib.sha256(original.stream.read()).hexdigest())
            ci_original_jobs.validate_snapshot(app, job)
            self.assertTrue(all(method == 'GET' for method, _ in wire.requests))
            app.originals.assert_quiescent()

    def test_actual_large_expansion_uses_new_profile_not_old_16mib_buffers(self):
        original = b'large legitimate archive member' * (32*1024**2 // 31 + 1)
        raw = fixture.archive_bytes([('image.tar', original)])
        app, _, _, _ = self.build(raw=raw)
        job = self.capture(app)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        member = job['result']['members'][0]
        self.assertGreater(member['size_bytes'], 16*1024**2)
        with app.originals.open_verified(self.repository_id, member['reference']['id']) as retained:
            actual = hashlib.sha512()
            while chunk := retained.stream.read(1024**2): actual.update(chunk)
            self.assertEqual(actual.hexdigest(), hashlib.sha512(original).hexdigest())

    def test_bad_crc_and_changed_catalog_publish_no_originals(self):
        app, wire, binary, _ = self.build(raw=b'not-a-zip')
        failed = self.capture(app)
        self.assertEqual(failed['state'], 'failed')
        self.assertEqual(list(app.originals.receipt_ids(self.repository_id)), [])
        app, wire, binary, _ = self.build()
        binary.after = lambda: wire.artifacts[0].update(name='changed')
        failed = self.capture(app)
        self.assertEqual(failed['state'], 'failed')
        self.assertEqual(list(app.originals.receipt_ids(self.repository_id)), [])

    def test_github_conflicting_job_attempt_cannot_publish_originals_or_facts(self):
        for kind in ('collect_ci_originals', 'capture_ci_facts'):
            with self.subTest(kind=kind):
                app, wire, binary, _ = self.build()
                if kind == 'collect_ci_originals':
                    wire.jobs[0]['run_attempt'] = 1
                    binary.after = lambda: wire.jobs[0].update(run_attempt=2)
                    job = self.capture(app)
                    self.assertEqual(binary.calls, 1)
                else:
                    wire.jobs.append(dict(wire.jobs[0], id=8, run_attempt=2))
                    self.submit(app, kind, fixture.SELECTOR)
                    job = app.jobs.run_one(app.handlers)
                    self.assertEqual(binary.calls, 0)
                self.assertEqual((job['state'], job['error']), ('failed', 'ci_job_binding_mismatch'))
                self.assertIsNone(job['result'])
                self.assertEqual(list(app.originals.receipt_ids(self.repository_id)), [])
                self.assertEqual(app.evidence.list(self.repository_id), [])
                app.originals.assert_quiescent()

    def test_postpublication_crash_reuses_job_slot_receipts(self):
        app, _, _, _ = self.build(); app.jobs.clock = lambda: 100.0
        self.submit(app, 'collect_ci_originals', {**fixture.SELECTOR, 'job_id': '7', 'artifact_id': '9'})
        def crash(job, cancelled):
            ci_original_jobs.execute(app, job, cancelled); raise SystemExit('test crash')
        with self.assertRaises(SystemExit): app.jobs.run_one({'collect_ci_originals': crash})
        before = set(app.originals.receipt_ids(self.repository_id))
        app.jobs.clock = lambda: 401.0; app.jobs.recover()
        done = app.jobs.run_one(app.handlers)
        self.assertEqual(done['state'], 'succeeded', done.get('error'))
        self.assertEqual(set(app.originals.receipt_ids(self.repository_id)), before)

    def test_actual_ci_profile_facts_job_retains_native_fields_and_retries_original_observation(self):
        app, wire, _, _ = self.build()
        wire.run.update(event='push', head_branch='main', path='.github/workflows/measured.yml',
                        created_at='2026-12-01T10:00:00Z', updated_at='2026-12-01T10:05:00Z')
        app.jobs.clock = lambda: 100.0
        self.submit(app, 'capture_ci_facts', fixture.SELECTOR)
        def crash(job, cancelled):
            provider_fact_jobs.execute(app, job, cancelled); raise SystemExit('test crash')
        with self.assertRaises(SystemExit): app.jobs.run_one({'capture_ci_facts': crash})
        before = list(app.originals.receipt_ids(self.repository_id)); calls = len(wire.requests)
        app.jobs.clock = lambda: 401.0; app.jobs.recover()
        job = app.jobs.run_one(app.handlers)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        self.assertEqual(len(wire.requests), calls)
        self.assertEqual(list(app.originals.receipt_ids(self.repository_id)), before)
        with app.originals.open_verified(self.repository_id, job['result']['original_reference']['id']) as original:
            facts = json.loads(original.stream.read())
            self.assertEqual(facts['run']['head_branch'], 'main')
            self.assertEqual(facts['artifact_attempt'], 'unavailable')
            self.assertEqual(facts['repository']['id'], self.repository_id)
        provider_fact_jobs.validate_snapshot(app, job)

    def test_actual_scm_job_binds_original_at_exact_commit_blob(self):
        app, _, _, _ = self.build()
        token = self.root / 'scm-token'; token.write_text('fixture-token'); token.chmod(0o600)
        wire = scm_fixture.SourceWire(fixture.REPOSITORY, 'fixture-token')
        app.providers = ProviderRegistry({self.repository_id: {'token_file': str(token)}}, wire)
        self.submit(app, 'capture_scm_source', {'commit': wire.base, 'path': 'quality/traceability.json'})
        job = app.jobs.run_one(app.handlers)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        self.assertEqual(job['result']['source_facts']['git_blob_sha1'], wire.blob_id)
        with app.originals.open_verified(self.repository_id, job['result']['original_reference']['id']) as original:
            self.assertEqual(original.stream.read(), wire.original)
        provider_fact_jobs.validate_snapshot(app, job)

    def test_third_ci_backend_uses_same_large_original_service_without_core_branch(self):
        app, _, binary, _ = self.build()
        profile = {'provider': 'third-ci', 'instance': 'https://third-ci.example', 'native_id': 'project',
                   'path': 'project/build', 'token_file': 'unused-by-trusted-test-adapter'}
        class Third:
            def catalog(self, selected, selector, *, cancelled):
                observation = CIObservation(**{key: selected[key] for key in ('provider', 'instance', 'native_id', 'path')},
                    **selector, state='completed', conclusion='success', provider_status='done',
                    reference='https://third-ci.example/build/123', attempt_semantics='test-run-attempt')
                return CICatalog(observation, (CIJob('7', 'test-job', 'completed'),),
                    (CIArtifact('9', 'test-artifact', '7', selector['run_id'], selector['revision'], False),))
            def download_to(self, selected, artifact, sink, *, maximum_bytes, cancelled):
                sink.write(binary.raw); return len(binary.raw)
        app.ci = CIRegistry({self.repository_id: profile}, adapters={'third-ci': Third()})
        job = self.capture(app)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        self.assertEqual(job['result']['acquisition']['ci']['provider'], 'third-ci')
        self.assertEqual(job['result']['acquisition']['binding']['artifact_job'], 'provider_observed')
        ci_original_jobs.validate_snapshot(app, job)

    def test_missing_operator_limits_and_forged_authority_fields_are_rejected(self):
        app, _, _, _ = self.build(); app.ci_streaming = None
        with self.assertRaises(RuntimeFault):
            self.submit(app, 'collect_ci_originals', {**fixture.SELECTOR, 'job_id': '7', 'artifact_id': '9'})
        with self.assertRaises(RuntimeFault):
            self.submit(app, 'capture_ci_facts', {**fixture.SELECTOR, 'confidence': {'producer': 'pass'}})


if __name__ == '__main__': unittest.main()
