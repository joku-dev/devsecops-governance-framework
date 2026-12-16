"""Synthetic GitHub transport with real workers, SQLite and both encrypted stores."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_ci_artifacts as fixture
from test_axiom_runtime_ci_original_jobs import StreamingDownload
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
from lib.axiom_runtime.contracts import RuntimeFault, principal_key

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('ci_qualification', ROOT / 'tests/ci_artifacts/qualify_github.py')
qualifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(qualifier)


class Downloads(fixture.Download):
    def download_to(self, *args, **kwargs):
        self.calls.append(args[0])
        return StreamingDownload(self.raw).download_to(*args, **kwargs)


class GitHubCustodyTests(unittest.TestCase):
    setUp = fixture.RuntimeCIArtifactTests.setUp
    runtime_config = fixture.RuntimeCIArtifactTests.runtime_config
    system = fixture.RuntimeCIArtifactTests.system

    def capture(self):
        _, wire, binary, profile = self.system()
        self.downloads = Downloads(binary.raw)
        self.wire = wire
        wire.run['event'] = 'pull_request'
        wire.artifacts[0]['size_in_bytes'] = len(binary.raw)
        self.selected = deepcopy(wire.artifacts[0])
        self.actor = principal_key('https://identity.example', 'operator')
        self.config = self.runtime_config(profile)
        self.config.update(originals={'quota_bytes': 16*1024**2, 'max_original_bytes': 4*1024**2,
                                      'deployment_id': 'synthetic', 'key_id': 'test'},
                           ci_streaming={'max_archive_bytes': 65536, 'max_expanded_bytes': 4*1024**2,
                                         'max_member_bytes': 4*1024**2, 'max_members': 256})
        app = create_runtime(self.config)
        try:
            app.ci = CIRegistry({self.repository_id: profile}, adapters={
                'github-actions': GitHubActionsAdapter(wire, self.downloads)})
            self.ids = qualifier.capture_ci_custody(app, self.repository_id, self.actor, fixture.SELECTOR, '7', '9')
        finally:
            app.close()
        self.app = create_runtime(self.config)
        self.addCleanup(self.app.close)

    def verify(self, selector=fixture.SELECTOR, requested='7'):
        return qualifier.verify_ci_custody(self.app, self.repository_id, self.actor, selector,
                                           requested, self.selected, self.ids)

    def test_reopened_archive_and_members_match_without_elevating_authority(self):
        self.capture()
        self.assertEqual(len(self.downloads.calls), 2)
        self.assertTrue(all(method == 'GET' for method, _ in self.wire.requests))
        with patch.object(self.app, 'ci_registry', side_effect=AssertionError('unexpected provider read')):
            self.assertEqual(self.verify(), {'member_count': 2, 'provider_digest_checked': True,
                'ci_facts_reopened': True, 'streamed_originals_reopened': True,
                'requested_job_id': '7', 'tested_checkout': 'not_verified',
                'artifact_job_binding': 'unavailable', 'artifact_attempt_binding': 'unavailable',
                'producer_provenance': 'unverified', 'governance_assessment': False})

    def test_wrong_job_attempt_digest_and_size_do_not_qualify(self):
        self.capture()
        for change in ('job', 'attempt', 'digest', 'size_in_bytes'):
            with self.subTest(change=change), patch.dict(self.selected):
                if change == 'digest':
                    self.selected[change] = 'sha256:' + '0'*64
                if change == 'size_in_bytes':
                    self.selected[change] += 1
                with self.assertRaisesRegex(RuntimeFault, 'github_qualification_custody_mismatch'):
                    self.verify({**fixture.SELECTOR, 'attempt': 2 if change == 'attempt' else 1},
                                '8' if change == 'job' else '7')

    def test_mismatched_readback_fails_without_exposing_private_content(self):
        self.capture()
        read = self.app.originals.read_verified
        def altered(ref):
            def get(repository, identifier, **options):
                body, receipt = read(repository, identifier, **options)
                if identifier == ref:
                    body = b'SYNTHETIC-private-content'
                return body, receipt
            return get
        stream = self.app.jobs.get(self.ids[2])['result']
        for ref in (stream['archive_reference'], stream['members'][0]['reference']):
            with self.subTest(ref=ref), patch.object(self.app.originals, 'read_verified', altered(ref['id'])):
                with self.assertRaises(RuntimeFault) as raised:
                    self.verify()
                self.assertEqual(qualifier.failure_summary(raised.exception),
                    {'qualification_status': 'failed', 'reason': 'github_qualification_custody_mismatch'})

    def test_inconsistent_provider_facts_are_rejected(self):
        self.capture()
        ref = self.app.jobs.get(self.ids[1])['result']['original_reference']
        read = self.app.originals.read_verified
        def altered(repository, identifier, **options):
            body, receipt = read(repository, identifier, **options)
            if identifier == ref['id']:
                value = json.loads(body)
                change(value)
                body = json.dumps(value).encode()
            return body, receipt

        for change in (lambda f: f.update(artifact_job='provider_observed'),
                       lambda f: f.update(tested_checkout='verified'),
                       lambda f: f['run'].update(run_attempt=True),
                       lambda f: f['artifacts'][0]['workflow_run'].update(head_sha='f'*40),
                       lambda f: f['jobs'].append(f['jobs'][0])):
            with self.subTest(change=change), patch.object(self.app.originals, 'read_verified', altered):
                with self.assertRaisesRegex(RuntimeFault, 'github_qualification_custody_mismatch'):
                    self.verify()
