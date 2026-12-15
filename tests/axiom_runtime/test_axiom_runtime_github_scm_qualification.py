"""SYN GitHub transport; real checkout reads, runtime queue and encrypted stores.

No network, provider writes, user credentials or hosted qualification claim.
"""
import base64
from copy import deepcopy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('scm_qualification', ROOT / 'tests/ci_artifacts/qualify_github.py')
qualifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(qualifier)
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.providers import HTTPSJSONTransport, ProviderHTTPError, ProviderRegistry

SYNTHETIC_MARKER = 'SYNTHETIC-token-and-body-canary-never-live'
REPOSITORY = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '71', 'path': 'SYNTHETIC/source'}
ISSUER = 'https://SYNTHETIC-identity.invalid'


class SyntheticGitHub(HTTPSJSONTransport):
    def __init__(self, checkout):
        super().__init__()
        self.checkout = checkout
        self.calls, self.commit_calls = [], 0
        self.wrong_tree = self.wrong_bytes = self.wrong_identity = False
        self.negative_error, self.on_negative = None, lambda: None
        def git_tree(path):
            return subprocess.check_output(['git', 'rev-parse', checkout['commit'] + ':' + path], cwd=ROOT, text=True).strip()
        github, workflows = git_tree('.github'), git_tree('.github/workflows')
        self.trees = {checkout['tree']: [{'path': '.github', 'type': 'tree', 'mode': '040000', 'sha': github}],
            github: [{'path': 'workflows', 'type': 'tree', 'mode': '040000', 'sha': workflows}],
            workflows: [{'path': 'axiom-runtime.yml', 'type': 'blob', 'mode': '100644', 'sha': checkout['blob']}]}

    def request(self, method, url, *, headers, payload=None, cancelled=lambda: False):
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        if headers.get('Authorization') != 'Bearer ' + SYNTHETIC_MARKER:
            raise ProviderHTTPError(401)
        self.calls.append((method, urlsplit(url).path, callable(cancelled)))
        if method != 'GET' or payload is not None:
            raise AssertionError('SYNTHETIC source adapter attempted a write')
        suffix = urlsplit(url).path.removeprefix('/repos/' + REPOSITORY['path'])
        if suffix == '':
            return {'id': 'wrong' if self.wrong_identity else REPOSITORY['native_id'], 'full_name': REPOSITORY['path']}
        if suffix == '/git/commits/' + self.checkout['commit']:
            self.commit_calls += 1
            return {'sha': self.checkout['commit'],
                    'tree': {'sha': '0' * 40 if self.wrong_tree else self.checkout['tree']}, 'access_token': SYNTHETIC_MARKER}
        if suffix.startswith('/git/trees/'):
            if self.commit_calls == 2:
                self.on_negative()
                if self.negative_error:
                    raise ProviderHTTPError(self.negative_error)
            oid = suffix.rsplit('/', 1)[-1]
            return {'sha': oid, 'truncated': False, 'tree': deepcopy(self.trees[oid]), 'secret': SYNTHETIC_MARKER}
        if suffix == '/git/blobs/' + self.checkout['blob']:
            raw = self.checkout['raw'] + (b'SYNTHETIC-tamper' if self.wrong_bytes else b'')
            return {'sha': self.checkout['blob'], 'size': len(raw), 'encoding': 'base64',
                    'content': base64.b64encode(raw).decode(), 'secret': SYNTHETIC_MARKER}
        raise AssertionError('Unexpected SYNTHETIC request')


class GitHubSCMQualificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-SYN-github-scm-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.checkout = qualifier.checkout_source(ROOT)
        self.transport = SyntheticGitHub(self.checkout)
        # Only a synthetic transport marker enters this file, private from creation.
        with tempfile.NamedTemporaryFile(mode='w', dir=self.root, delete=False) as fixture:
            token = Path(fixture.name)
            self.assertEqual(token.stat().st_mode & 0o777, 0o600)
            fixture.write(SYNTHETIC_MARKER)
        self.identity = repository_identity(REPOSITORY)[0]
        self.actor = principal_key(ISSUER, 'SYN-operator')
        self.config = {'state_root': str(self.root / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [REPOSITORY],
            'integrations': {self.identity: {'token_file': str(token)}},
            'originals': {'quota_bytes': 8 * 1024**2, 'max_original_bytes': qualifier.SCM_BYTES,
                          'deployment_id': 'SYN-github-scm', 'key_id': 'SYN-key'},
            'oidc': {'issuer': ISSUER, 'audience': 'SYN', 'jwks_url': ISSUER + '/jwks',
                     'grants': {'SYN-operator': {self.identity: ['operator']}}}}
        self.app = qualifier.create_runtime(self.config)
        self.addCleanup(self.app.close)
        self.registry = ProviderRegistry(self.config['integrations'], self.transport)
        self.app.providers = self.registry

    def qualify(self):
        return qualifier.qualify_scm_source(self.app, REPOSITORY, self.actor, ROOT)

    def test_exact_checkout_tree_blob_queue_and_retained_original(self):
        with patch('sys.stdout', new=io.StringIO()) as stdout:
            result = self.qualify()
        self.assertEqual(stdout.getvalue(), '')
        self.assertEqual(result['checkout_commit'], self.checkout['commit'])
        self.assertEqual(result['checkout_tree'], self.checkout['tree'])
        self.assertEqual(result['workflow_git_blob_sha1'], self.checkout['blob'])
        self.assertTrue(result['provider_tree_verified'])
        self.assertTrue(result['negative_originals_and_evidence_unchanged'])
        self.assertEqual(result['absent_path_reason'], 'scm_source_tree_path_missing')
        ids = list(self.app.originals.receipt_ids(self.identity))
        self.assertEqual(len(ids), 1)
        raw, receipt = self.app.originals.read_verified(self.identity, ids[0], maximum_bytes=qualifier.SCM_BYTES)
        self.assertEqual(raw, self.checkout['raw'])
        self.assertEqual(receipt['verification']['provenance'], 'not_established')
        self.assertEqual(receipt['metadata']['actor'], self.actor)
        self.assertEqual(receipt['metadata']['source_facts']['producer_attestation'], 'not_verified')
        self.assertIs(receipt['metadata']['source_facts']['blocking_authorized'], False)
        self.assertIs(self.app.providers, self.registry)
        encoded = json.dumps(result)
        for forbidden in (SYNTHETIC_MARKER, 'https://', '.github/', self.checkout['raw'].decode()):
            self.assertNotIn(forbidden, encoded)
        self.assertEqual(self.transport.commit_calls, 2)
        self.assertTrue(all(method == 'GET' and cancellable for method, _, cancellable in self.transport.calls))
        self.assertFalse(any('/heads/' in path or '/actions/' in path for _, path, _ in self.transport.calls))

    def test_wrong_bytes_never_publish_original(self):
        # Fresh runtime per test; failures occur before retain_stream, never as success.
        self.transport.wrong_bytes = True
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_capture_failed')
        self.assertEqual(list(self.app.originals.receipt_ids(self.identity)), [])
        self.assertIs(self.app.providers, self.registry)

    def test_wrong_provider_repository_identity_never_publish_original(self):
        self.transport.wrong_identity = True
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_capture_failed')
        self.assertEqual(list(self.app.originals.receipt_ids(self.identity)), [])

    def test_witness_rejects_wrong_root_tree_before_any_blob_capture(self):
        self.transport.wrong_tree = True
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_capture_failed')
        self.assertEqual(list(self.app.originals.receipt_ids(self.identity)), [])
        self.assertFalse(any('/git/blobs/' in path for _, path, _ in self.transport.calls))

    def test_wrong_negative_reason_is_not_accepted_as_missing_path(self):
        self.transport.negative_error = 403
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_negative_reason_mismatch')
        self.assertEqual(len(list(self.app.originals.receipt_ids(self.identity))), 1)

    def test_unexpected_negative_original_write_is_detected(self):
        self.transport.on_negative = lambda: (self.app.originals.root / 'SYN-unexpected').write_bytes(b'SYN-data')
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_negative_retention_changed')

    def test_unexpected_negative_evidence_write_is_detected(self):
        self.transport.on_negative = lambda: self.app.evidence.put(self.identity, b'SYNTHETIC unexpected', {})
        with self.assertRaises(RuntimeFault) as raised:
            self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_negative_retention_changed')

    def test_wrong_verified_receipt_metadata_is_rejected(self):
        actual = self.app.originals.read_verified
        def altered(*args, **kwargs):
            raw, receipt = actual(*args, **kwargs)
            receipt['metadata']['actor'] = 'SYNTHETIC-other-actor'
            return raw, receipt
        with patch.object(self.app.originals, 'read_verified', side_effect=altered):
            with self.assertRaises(RuntimeFault) as raised:
                self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_original_mismatch')

    def test_authority_promotion_is_rejected_after_real_worker_capture(self):
        actual = qualifier.read_job
        def promoted(*args):
            job = actual(*args)
            job['result']['blocking_authorized'] = True
            return job
        with patch.object(qualifier, 'read_job', side_effect=promoted):
            with self.assertRaises(RuntimeFault) as raised:
                self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_authority_invalid')

    def test_wrong_actor_has_no_provider_reads_or_retained_source(self):
        with self.assertRaises(RuntimeFault) as raised:
            qualifier.qualify_scm_source(self.app, REPOSITORY, principal_key(ISSUER, 'SYN-unauthorized'), ROOT)
        self.assertEqual(raised.exception.code, 'github_scm_capture_failed')
        self.assertEqual(self.transport.calls, [])
        self.assertEqual(list(self.app.originals.receipt_ids(self.identity)), [])

    def test_witness_preserves_inflight_cancellation_and_blocks_writes(self):
        witness = qualifier.CheckoutSCMWitness(self.transport, REPOSITORY, self.checkout)
        with self.assertRaises(JobCancelled):
            witness.request('GET', 'https://api.github.com/repos/' + REPOSITORY['path'],
                            headers={'Authorization': 'Bearer ' + SYNTHETIC_MARKER}, cancelled=lambda: True)
        with self.assertRaises(RuntimeFault) as raised:
            witness.request('POST', 'https://api.github.com/repos/' + REPOSITORY['path'], headers={})
        self.assertEqual(raised.exception.code, 'github_scm_read_only_required')
        self.assertEqual(self.transport.calls, [])
        self.assertEqual(witness.max_response_bytes, 4 * 1024**2)

    def test_missing_tree_witness_is_failure_even_if_real_capture_succeeds(self):
        actual = qualifier.CheckoutSCMWitness.request
        def unwitnessed(witness, *args, **kwargs):
            value = actual(witness, *args, **kwargs)
            witness.commit_reads = 0
            return value
        with patch.object(qualifier.CheckoutSCMWitness, 'request', new=unwitnessed):
            with self.assertRaises(RuntimeFault) as raised:
                self.qualify()
        self.assertEqual(raised.exception.code, 'github_scm_tree_mismatch')

    def test_local_checkout_mismatch_refuses_before_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / qualifier.SCM_PATH; target.parent.mkdir(parents=True)
            target.write_bytes(b'SYNTHETIC wrong local bytes')
            actual = subprocess.run
            def git_read(args, **kwargs):
                return actual(args, **{**kwargs, 'cwd': ROOT})
            with patch.object(qualifier.subprocess, 'run', side_effect=git_read):
                with self.assertRaises(RuntimeFault) as raised:
                    qualifier.qualify_scm_source(self.app, REPOSITORY, self.actor, root)
            self.assertEqual(raised.exception.code, 'github_scm_checkout_invalid')
            self.assertEqual(self.transport.calls, [])

    def test_failure_summary_is_finite_and_fork_entrypoint_still_refuses(self):
        for error in (RuntimeError(SYNTHETIC_MARKER), RuntimeFault(SYNTHETIC_MARKER)):
            summary = qualifier.failure_summary(error)
            self.assertNotIn(SYNTHETIC_MARKER, json.dumps(summary))
            self.assertEqual(summary['reason'], 'github_qualification_unexpected_failure')
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': 'SYNTHETIC/fork'}):
            with self.assertRaises(RuntimeFault) as raised:
                qualifier.qualify()
        self.assertEqual(raised.exception.code, 'github_qualification_requires_repository_runner')
