"""Connected CI catalogs, acquisition, encrypted receipts and hostile input tests."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

import test_axiom_runtime_ci as base_ci
from test_axiom_runtime_ci import WireCI, REPOSITORY, REVISION, SELECTOR, ROOT
from lib.axiom_runtime.archive_streaming import ArchiveLimits
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_artifacts import (CIArtifact, CICatalog, CIJob, HTTPSArtifactTransport,
    MAX_ARCHIVE_BYTES, verified_members)
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter, GitLabCIAdapter
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, principal_key


def archive_bytes(rows=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in rows or [('evidence.json', b'{"measurement":true}'), ('details/notes.txt', b'raw evidence')]:
            info = name if isinstance(name, zipfile.ZipInfo) else zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            if isinstance(name, str): info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return stream.getvalue()


class CatalogWire(WireCI):
    def __init__(self, provider, raw):
        super().__init__(provider)
        self.jobs = ([{'id': 7, 'run_id': 123, 'head_sha': REVISION, 'name': 'measure', 'status': 'completed'}]
            if provider == 'github-actions' else [{'id': 7, 'name': 'measure', 'status': 'success',
                'pipeline': {'id': 123, 'project_id': 42, 'sha': REVISION}, 'commit': {'id': REVISION},
                'artifacts_file': {'filename': 'artifacts.zip', 'size': len(raw)}}])
        self.artifacts = [{'id': 9, 'name': 'evidence', 'expired': False,
            'workflow_run': {'id': 123, 'repository_id': 42, 'head_sha': REVISION},
            'digest': 'sha256:' + hashlib.sha256(raw).hexdigest()}]
        self.force_full_page = False

    def request(self, method, url, *, headers, payload=None):
        if 'per_page=' in url:
            self.assert_credential(headers)
            self.requests.append((method, url))
            if '/jobs?' in url:
                rows = deepcopy(self.jobs * (100 if self.force_full_page else 1))
                return {'jobs': rows} if self.provider == 'github-actions' else rows
            if '/artifacts?' in url:
                return {'artifacts': deepcopy(self.artifacts)}
            raise AssertionError('Unexpected URL')
        return super().request(method, url, headers=headers, payload=payload)


class Download:
    def __init__(self, raw):
        self.raw, self.calls, self.after = raw, [], lambda: None

    def download(self, url, *, headers, redirect_origins, cancelled):
        self.calls.append(url)
        self.after()
        return self.raw


class RuntimeCIArtifactTests(unittest.TestCase):
    setUp = base_ci.RuntimeCITests.setUp
    runtime_config = base_ci.RuntimeCITests.runtime_config

    def system(self, provider='github-actions', raw=None):
        raw = archive_bytes() if raw is None else raw
        _, _, profile = base_ci.RuntimeCITests.system(self, provider)
        wire, binary = CatalogWire(provider, raw), Download(raw)
        adapter = (GitHubActionsAdapter if provider == 'github-actions' else GitLabCIAdapter)(wire, binary)
        registry = CIRegistry({self.repository_id: profile}, adapters={provider: adapter})
        return registry, wire, binary, profile

    def collect(self, registry, artifact_id='9', **kwargs):
        return registry.collect(REPOSITORY, SELECTOR, job_id='7', artifact_id=artifact_id, **kwargs)

    def test_both_providers_acquire_bytes_and_keep_distinct_binding_limits(self):
        for provider, artifact_id in [('github-actions', '9'), ('gitlab-ci', '7')]:
            with self.subTest(provider=provider):
                registry, wire, binary, _ = self.system(provider)
                catalog = registry.catalog(REPOSITORY, SELECTOR)
                self.assertEqual(catalog['jobs'][0]['id'], '7')
                raw, members, metadata = self.collect(registry, artifact_id)
                self.assertEqual(raw, archive_bytes())
                self.assertEqual(dict(members)['details/notes.txt'], b'raw evidence')
                self.assertEqual(metadata['binding']['artifact_job'], 'unavailable' if provider == 'github-actions' else 'provider_observed')
                self.assertEqual(metadata['binding']['artifact_attempt'], 'unavailable' if provider == 'github-actions' else 'current_pipeline_snapshot')
                self.assertEqual(metadata['producer_provenance'], 'unverified')
                self.assertFalse(metadata['blocking_authorized'])
                self.assertEqual(len(binary.calls), 1)
                self.assertTrue(all(method == 'GET' for method, _ in wire.requests))
                self.assertNotIn('SYNTHETIC-CI-TOKEN', json.dumps(metadata))

    def test_stream_deadline_is_per_profile_and_never_renews_on_redirect(self):
        raw = archive_bytes()
        limits = ArchiveLimits(65536, 65536, 65536)
        for provider, artifact_id, adapter_type in (
                ('github-actions', '9', GitHubActionsAdapter), ('gitlab-ci', '7', GitLabCIAdapter)):
            _, wire, _, profile = self.system(provider)
            adapter = adapter_type(wire)
            for seconds, elapsed, succeeds in ((1800, 1078, True), (None, 300, False),
                                                (1, 1, False), (1800, 1800, False), (None, 299, True)):
                with self.subTest(provider=provider, seconds=seconds, elapsed=elapsed):
                    mapped = dict(profile, artifact_origins=['https://storage.example'])
                    if seconds is not None:
                        mapped['stream_timeout_seconds'] = seconds
                    registry = CIRegistry({self.repository_id: mapped}, adapters={provider: adapter})
                    sink = io.BytesIO()
                    with patch('lib.axiom_runtime.ci_artifacts.time') as clock, \
                            patch('lib.axiom_runtime.ci_artifacts.build_opener') as build:
                        clock.monotonic.return_value = 10
                        body = io.BytesIO(raw)
                        body.status = 200

                        def redirect(request, timeout):
                            if request.host != 'storage.example':
                                clock.monotonic.return_value = 10 + elapsed
                                raise HTTPError(request.full_url, 302, 'redirect',
                                                {'Location': 'https://storage.example/file'}, io.BytesIO())
                            self.assertIsNone(request.get_header('Authorization'))
                            return body

                        build.return_value.open.side_effect = redirect
                        def capture():
                            registry.collect_streaming(REPOSITORY, SELECTOR, sink, job_id='7',
                                artifact_id=artifact_id, limits=limits)
                        if succeeds:
                            capture()
                            self.assertEqual(sink.getvalue(), raw)
                        else:
                            with self.assertRaisesRegex(RuntimeFault, 'ci_download_deadline_exceeded'):
                                capture()
                            self.assertEqual(sink.getvalue(), b'')
                            self.assertEqual(build.return_value.open.call_count, 1)
                    self.assertEqual(adapter.artifact_transport.total_timeout, 60)

    def test_stream_timeout_rejects_bad_operator_values_before_provider_io(self):
        _, wire, _, profile = self.system()
        for value in (True, False, None, 1.0, '300', 0, -1, 1801, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeFault, 'ci_download_deadline_invalid'):
                CIRegistry({self.repository_id: dict(profile, stream_timeout_seconds=value)},
                           adapters={'github-actions': GitHubActionsAdapter(wire)}).catalog(REPOSITORY, SELECTOR)
        with self.assertRaisesRegex(RuntimeFault, 'ci_selector_invalid'):
            CIRegistry({self.repository_id: profile}, adapters={'github-actions': GitHubActionsAdapter(wire)}).catalog(
                REPOSITORY, dict(SELECTOR, stream_timeout_seconds=1800))
        self.assertEqual(wire.requests, [])
        with self.assertRaisesRegex(RuntimeFault, 'ci_download_deadline_invalid'):
            HTTPSArtifactTransport(total_timeout=301)

    def test_github_job_attempt_must_match_when_reported(self):
        for attempt in (2, True, 1.0, '1', None):
            with self.subTest(attempt=attempt):
                registry, wire, binary, _ = self.system()
                wire.jobs[0]['run_attempt'] = attempt
                with self.assertRaises(RuntimeFault) as raised:
                    self.collect(registry)
                self.assertEqual(raised.exception.code, 'ci_job_binding_mismatch')
                self.assertEqual(binary.calls, [])

        registry, wire, binary, _ = self.system()
        wire.expected_attempt = 2
        wire.run['run_attempt'] = wire.jobs[0]['run_attempt'] = 2
        selector = {**SELECTOR, 'attempt': 2}
        _, _, metadata = registry.collect(REPOSITORY, selector, job_id='7', artifact_id='9')
        self.assertEqual(metadata['ci']['attempt'], 2)
        self.assertEqual(metadata['binding']['artifact_attempt'], 'unavailable')
        self.assertEqual(metadata['binding']['artifact_job'], 'unavailable')
        self.assertEqual(metadata['producer_provenance'], 'unverified')
        self.assertEqual(len(binary.calls), 1)

    def test_github_job_attempt_change_after_download_publishes_no_evidence(self):
        registry, wire, binary, profile = self.system()
        wire.jobs[0]['run_attempt'] = 1
        binary.after = lambda: wire.jobs[0].update(run_attempt=2)
        config = self.runtime_config(profile)
        app = create_runtime(config)
        self.addCleanup(app.close)
        app.ci = registry
        payload = app.prepare_submission('collect_ci', self.repository_id,
            {**SELECTOR, 'job_id': '7', 'artifact_id': '9'})
        job = app.jobs.submit('collect_ci', self.repository_id, payload,
            idempotency_key='attempt-change', actor=principal_key(config['oidc']['issuer'], 'operator'))
        result = app.jobs.run_one(app.handlers)
        self.assertEqual(len(binary.calls), 1)
        self.assertEqual((result['id'], result['state'], result['error']),
                         (job['id'], 'failed', 'ci_job_binding_mismatch'))
        self.assertIsNone(result['result'])
        self.assertEqual(app.evidence.list(self.repository_id), [])

    def test_changed_terminal_run_observation_refuses_durable_capture(self):
        for provider, artifact_id, changed in (
            ('github-actions', '9', {'conclusion': 'failure'}),
            ('github-actions', '9', {'event': 'push'}),
            ('gitlab-ci', '7', {'status': 'failed'}),
        ):
            with self.subTest(provider=provider, changed=changed):
                registry, wire, binary, profile = self.system(provider)
                # The selected job and archive stay identical. Only the run
                # observation changes between the two provider reads.
                binary.after = lambda: wire.run.update(changed)
                config = self.runtime_config(profile)
                app = create_runtime(config)
                try:
                    app.ci = registry
                    payload = app.prepare_submission('collect_ci', self.repository_id,
                        {**SELECTOR, 'job_id': '7', 'artifact_id': artifact_id})
                    job = app.jobs.submit('collect_ci', self.repository_id, payload,
                        idempotency_key='drift-' + provider + '-' + next(iter(changed)),
                        actor=principal_key(config['oidc']['issuer'], 'operator'))
                    result = app.jobs.run_one(app.handlers)
                    self.assertEqual(len(binary.calls), 1)
                    self.assertEqual((result['id'], result['state'], result['error']),
                                     (job['id'], 'failed', 'ci_capture_changed'))
                    self.assertIsNone(result['result'])
                    self.assertEqual(app.evidence.list(self.repository_id), [])
                finally:
                    app.close()

    def test_stable_failure_remains_collectible_despite_unrelated_catalog_addition(self):
        registry, wire, binary, _ = self.system()
        wire.run['conclusion'] = 'failure'
        other = dict(wire.artifacts[0], id=10, name='unrelated')
        binary.after = lambda: wire.artifacts.append(other)
        raw, _, metadata = self.collect(registry)
        self.assertEqual(raw, binary.raw)
        self.assertEqual(metadata['ci']['conclusion'], 'failure')
        self.assertEqual(metadata['binding']['artifact_job'], 'unavailable')
        self.assertEqual(metadata['producer_provenance'], 'unverified')
        self.assertFalse(metadata['blocking_authorized'])

    def test_wrong_job_revision_or_artifact_and_expiry_prevent_download(self):
        cases = [('job', 'ci_job_binding_mismatch'), ('artifact', 'ci_artifact_binding_mismatch'),
                 ('expired', 'ci_artifact_expired'), ('missing', 'ci_selection_not_found')]
        for case, reason in cases:
            with self.subTest(case=case):
                registry, wire, binary, _ = self.system()
                if case == 'job': wire.jobs[0]['head_sha'] = 'b' * 40
                if case == 'artifact': wire.artifacts[0]['workflow_run']['id'] = 999
                if case == 'expired': wire.artifacts[0]['expired'] = True
                if case == 'missing': wire.artifacts = []
                with self.assertRaisesRegex(RuntimeFault, reason): self.collect(registry)
                self.assertEqual(binary.calls, [])

    def test_digest_mismatch_and_changed_capture_fail_before_any_receipt(self):
        registry, wire, binary, _ = self.system()
        binary.raw = archive_bytes([('different.json', b'{}')])
        with self.assertRaisesRegex(RuntimeFault, 'ci_archive_provider_digest_mismatch'): self.collect(registry)
        binary.raw = archive_bytes()
        binary.after = lambda: wire.artifacts.clear()
        with self.assertRaisesRegex(RuntimeFault, 'ci_capture_changed'): self.collect(registry)

    def test_pagination_is_bounded_and_duplicate_ids_rejected(self):
        registry, wire, binary, _ = self.system()
        wire.force_full_page = True
        with self.assertRaisesRegex(RuntimeFault, 'ci_provider_pagination_limit'): registry.catalog(REPOSITORY, SELECTOR)
        self.assertEqual(len(wire.requests), 12)
        self.assertEqual(binary.calls, [])
        wire.force_full_page = False
        wire.jobs *= 2
        with self.assertRaisesRegex(RuntimeFault, 'ci_catalog_duplicate'): registry.catalog(REPOSITORY, SELECTOR)

    def test_gitlab_wrong_selected_job_is_not_misattributed(self):
        registry, wire, binary, _ = self.system('gitlab-ci')
        other = deepcopy(wire.jobs[0]); other['id'] = 8; wire.jobs.append(other)
        with self.assertRaisesRegex(RuntimeFault, 'ci_artifact_job_mismatch'):
            registry.collect(REPOSITORY, SELECTOR, job_id='8', artifact_id='7')
        self.assertEqual(binary.calls, [])

    def test_cancelled_acquisition_leaves_no_evidence(self):
        registry, wire, binary, profile = self.system()
        app = create_runtime(self.runtime_config(profile)); app.ci = registry
        with self.assertRaises(JobCancelled): self.collect(registry, cancelled=lambda: True)
        self.assertEqual(wire.requests, [])
        self.assertEqual(app.evidence.list(self.repository_id), [])

    def test_durable_worker_preserves_archive_and_member_bytes_across_reopen(self):
        registry, wire, binary, profile = self.system('gitlab-ci')
        config = self.runtime_config(profile)
        app = create_runtime(config); app.ci = registry
        payload = app.prepare_submission('collect_ci', self.repository_id, {**SELECTOR, 'job_id': '7', 'artifact_id': '7'})
        actor = principal_key(config['oidc']['issuer'], 'operator')
        job = app.jobs.submit('collect_ci', self.repository_id, payload, idempotency_key='collect-7', actor=actor)
        result = app.jobs.run_one(app.handlers)
        self.assertEqual((result['id'], result['state']), (job['id'], 'succeeded'), result.get('error'))
        reopened = create_runtime(config)
        saved = reopened.jobs.get(job['id'])['result']
        archive, receipt = reopened.evidence.get(self.repository_id, saved['archive_evidence_id'])
        self.assertEqual(archive, binary.raw)
        for member in saved['members']:
            raw, receipt = reopened.evidence.get(self.repository_id, member['evidence_id'])
            self.assertEqual(raw, dict(verified_members(binary.raw))[member['name']])
            self.assertEqual(receipt['verification']['provenance'], 'unverified')
            self.assertEqual(receipt['metadata']['archive_evidence_id'], saved['archive_evidence_id'])
        self.assertEqual(len(reopened.evidence.list(self.repository_id)), 3)

    def test_malformed_archive_fails_durable_job_without_receipts(self):
        registry, _, _, profile = self.system(raw=b'not a zip')
        app = create_runtime(self.runtime_config(profile)); app.ci = registry
        payload = app.prepare_submission('collect_ci', self.repository_id, {**SELECTOR, 'job_id': '7', 'artifact_id': '9'})
        app.jobs.submit('collect_ci', self.repository_id, payload, idempotency_key='bad-zip',
            actor=principal_key('https://identity.example', 'operator'))
        result = app.jobs.run_one(app.handlers)
        self.assertEqual((result['state'], result['error']), ('failed', 'ci_archive_invalid'))
        self.assertEqual(app.evidence.list(self.repository_id), [])

    def test_cli_catalog_and_collection_use_durable_authorized_submission(self):
        _, _, _, profile = self.system()
        config = self.root / 'config.json'; config.write_text(json.dumps(self.runtime_config(profile))); config.chmod(0o600)
        for action in ('catalog-ci', 'collect-ci'):
            command = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), action, '--config', str(config),
                '--repository-id', self.repository_id, '--run-id', '123', '--attempt', '1', '--revision', REVISION,
                '--subject', 'operator', '--idempotency-key', action]
            if action == 'collect-ci': command += ['--job-id', '7', '--artifact-id', '9']
            result = subprocess.run(command, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['state'], 'queued')

    @unittest.skipUnless(Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', '/nonexistent/opa')).is_file(), 'Pinned OPA required')
    def test_collected_evidence_flows_to_real_shared_report_only_evaluation(self):
        import test_axiom_runtime_workflow as workflow
        bundle = workflow.RuntimeWorkflowTests.bundle(self, self.root, REPOSITORY)
        bundle['context']['ci'].update(provider='gitlab-ci', instance='https://gitlab.example', run_id='123', job_id='7')
        bundle['payload']['pipeline'].update(pipeline_id='gitlab-ci', pipeline_run_id='123')
        raw = archive_bytes([('bundle.json', json.dumps(bundle).encode())])
        registry, _, _, profile = self.system('gitlab-ci', raw=raw)
        config = self.runtime_config(profile); config['opa'] = os.environ['AXIOM_RUNTIME_TEST_OPA']
        app = create_runtime(config); app.ci = registry
        actor = principal_key(config['oidc']['issuer'], 'operator')
        payload = app.prepare_submission('collect_ci', self.repository_id, {**SELECTOR, 'job_id': '7', 'artifact_id': '7'})
        app.jobs.submit('collect_ci', self.repository_id, payload, idempotency_key='collect-evaluate', actor=actor)
        collected = app.jobs.run_one(app.handlers)
        self.assertEqual(collected['state'], 'succeeded', collected.get('error'))
        evidence_id = collected['result']['members'][0]['evidence_id']
        prepared = app.prepare_submission('evaluate', self.repository_id, {'evidence_id': evidence_id})
        app.jobs.submit('evaluate', self.repository_id, prepared, idempotency_key='evaluate-collected', actor=actor)
        evaluated = app.jobs.run_one(app.handlers)
        self.assertEqual(evaluated['state'], 'succeeded', evaluated.get('error'))
        self.assertEqual(evaluated['result']['provenance'], 'declared_input')
        self.assertFalse(evaluated['result']['blocking_authorized'])
        self.assertEqual(app.evidence.get(self.repository_id, evidence_id)[1]['verification']['provenance'], 'unverified')

    def test_third_backend_connects_without_modifying_common_services(self):
        registry, _, _, profile = self.system()
        catalog = registry.adapters['github-actions'].catalog(profile, SELECTOR, cancelled=lambda: False)
        profile['provider'] = 'test-build-system'
        catalog = replace(catalog, observation=replace(catalog.observation, provider=profile['provider']))
        class Third:
            def catalog(self, profile, selector, *, cancelled): return catalog
            def download(self, profile, artifact, *, cancelled): return archive_bytes()
        third = CIRegistry({self.repository_id: profile}, adapters={profile['provider']: Third()})
        app = create_runtime(self.runtime_config(profile)); app.ci = third
        payload = app.prepare_submission('collect_ci', self.repository_id, {**SELECTOR, 'job_id': '7', 'artifact_id': '9'})
        app.jobs.submit('collect_ci', self.repository_id, payload, idempotency_key='third',
            actor=principal_key('https://identity.example', 'operator'))
        result = app.jobs.run_one(app.handlers)
        self.assertEqual(result['state'], 'succeeded', result.get('error'))
        self.assertEqual(result['result']['acquisition']['ci']['provider'], 'test-build-system')
        self.assertEqual(len(app.evidence.list(self.repository_id)), 3)


class ArchiveSafetyTests(unittest.TestCase):
    def test_traversal_absolute_alias_duplicate_links_and_conflicts_are_rejected(self):
        cases = [([('../evil', b'x')], 'unsafe'), ([('/absolute', b'x')], 'unsafe'),
                 ([('a/./b', b'x')], 'unsafe'), ([('C:evil', b'x')], 'unsafe'),
                 ([('a%2fb', b'x')], 'unsafe'), ([('a\\b', b'x')], 'unsafe'),
                 ([('same', b'a'), ('SAME', b'b')], 'duplicate'),
                 ([('parent', b'a'), ('parent/child', b'b')], 'path_conflict')]
        for rows, reason in cases:
            with self.subTest(rows=rows), self.assertRaisesRegex(RuntimeFault, 'ci_archive_' + reason):
                verified_members(archive_bytes(rows))
        with self.assertRaisesRegex(RuntimeFault, 'unsafe_member'):
            verified_members(archive_bytes([('directory/', b'concealed data')]))
        info = zipfile.ZipInfo('link'); info.create_system = 3; info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaisesRegex(RuntimeFault, 'unsafe_member'): verified_members(archive_bytes([(info, b'target')]))

    def test_expansion_member_and_compressed_byte_limits(self):
        with self.assertRaisesRegex(RuntimeFault, 'expansion_limit'):
            verified_members(archive_bytes([('bomb', b'0' * 2 * 1024 * 1024)]))
        with self.assertRaisesRegex(RuntimeFault, 'member_limit'):
            verified_members(archive_bytes([(str(n), b'x') for n in range(257)]))
        with self.assertRaisesRegex(RuntimeFault, 'byte_limit'): verified_members(b'x' * (MAX_ARCHIVE_BYTES + 1))

    def test_bad_crc_and_ambiguous_names_fail(self):
        raw = bytearray(archive_bytes([('evidence', b'data')]))
        # Alter the central directory CRC, retaining a structurally valid archive.
        offset = raw.index(b'PK\x01\x02'); raw[offset + 16] ^= 1
        with self.assertRaisesRegex(RuntimeFault, 'ci_archive_invalid'): verified_members(bytes(raw))
        raw = archive_bytes([('hidden_suffix', b'x')]).replace(b'hidden_suffix', b'hidden' + bytes([0]) + b'suffix')
        with self.assertRaisesRegex(RuntimeFault, 'unsafe_member'): verified_members(raw)


class DownloadBoundaryTests(unittest.TestCase):
    def test_redirect_credentials_are_dropped_and_only_explicit_origins_followed(self):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, count): return b''
        class Opener:
            def __init__(self): self.requests = []
            def open(self, request, timeout):
                self.requests.append(request)
                if len(self.requests) == 1:
                    raise HTTPError(request.full_url, 302, 'redirect', {'Location': 'https://storage.example/file?sig=test'}, io.BytesIO())
                return Response()
        opener = Opener()
        with patch('lib.axiom_runtime.ci_artifacts.build_opener', return_value=opener):
            HTTPSArtifactTransport().download('https://api.example/artifact', headers={'Authorization': 'Bearer TEST'},
                redirect_origins=['https://storage.example'])
        self.assertEqual(opener.requests[0].get_header('Authorization'), 'Bearer TEST')
        self.assertIsNone(opener.requests[1].get_header('Authorization'))
        for target in ['https://unapproved.example/file', 'http://storage.example/file', 'https://user@storage.example/file',
                       '//storage.example/file', 'https://storage.example/file#fragment']:
            class Bad:
                def open(self, request, timeout):
                    raise HTTPError(request.full_url, 302, 'redirect', {'Location': target}, io.BytesIO())
            with self.subTest(target=target), patch('lib.axiom_runtime.ci_artifacts.build_opener', return_value=Bad()), self.assertRaises(RuntimeFault):
                HTTPSArtifactTransport().download('https://api.example/file', headers={'Authorization': 'Bearer TEST'}, redirect_origins=['https://storage.example'])

    def test_stream_limit_and_cancellation(self):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, count): return b'x' * count
        class Opener:
            def open(self, request, timeout): return Response()
        with patch('lib.axiom_runtime.ci_artifacts.build_opener', return_value=Opener()):
            with self.assertRaisesRegex(RuntimeFault, 'ci_archive_byte_limit'):
                HTTPSArtifactTransport().download('https://api.example/file', headers={})
            with self.assertRaises(JobCancelled):
                HTTPSArtifactTransport().download('https://api.example/file', headers={}, cancelled=lambda: True)


if __name__ == '__main__': unittest.main()
