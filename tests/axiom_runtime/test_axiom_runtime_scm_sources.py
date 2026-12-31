"""Exact SCM commit/tree/blob wire tests; no hosted qualification claim."""
import base64
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, repository_identity
from lib.axiom_runtime.providers import HTTPSJSONTransport, ProviderRegistry
from lib.axiom_runtime.scm_sources import MAX_SOURCE_BYTES
from test_axiom_runtime_providers import WireProvider


class SourceWire(WireProvider):
    def __init__(self, repository, token):
        super().__init__(repository, token)
        self.original = b'{"requirements": [{"id": "L1-001"}]}\n'
        self.commits[self.base]['files'] = {'quality/traceability.json': self.original}
        self.tree_id = self._tree(self.commits[self.base]['files'])
        self.blob_id = hashlib.sha1(b'blob ' + str(len(self.original)).encode() + b'\0' + self.original).hexdigest()
        self.bad_blob = self.bad_commit = self.bad_mode = self.truncated = False
        self.extra_secret = 'secret-not-for-persisting'

    def _request(self, method, path, query, payload):
        suffix = path[len(self.route):]
        if method == 'GET' and suffix.startswith('/git/blobs/'):
            raw = self.original + (b'changed' if self.bad_blob else b'')
            return {'sha': self.blob_id, 'size': len(raw), 'encoding': 'base64',
                    'content': base64.b64encode(raw).decode(), 'access_token': self.extra_secret}
        if method == 'GET' and suffix.startswith(('/git/commits/', '/repository/commits/')):
            result = super()._request(method, path, query, payload)
            if self.bad_commit:
                result['sha' if self.provider == 'github' else 'id'] = 'b' * 40
            return result
        if method == 'GET' and suffix.startswith('/git/trees/'):
            result = super()._request(method, path, query, payload)
            result['truncated'] = self.truncated
            if self.bad_mode:
                for item in result['tree']:
                    if item['type'] == 'blob': item['mode'] = '120000'
            return result
        if method == 'GET' and suffix == '/repository/tree':
            assert query['ref'] == [self.base]
            return [{'id': self.blob_id, 'name': 'traceability.json', 'path': 'quality/traceability.json',
                     'type': 'blob', 'mode': '120000' if self.bad_mode else '100644'}]
        if method == 'GET' and suffix.startswith('/repository/files/'):
            raw = self.original + (b'changed' if self.bad_blob else b'')
            return {'file_path': 'quality/traceability.json', 'commit_id': self.base, 'blob_id': self.blob_id,
                    'size': len(raw), 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
        return super()._request(method, path, query, payload)


class SCMSourcesTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.token_file = Path(self.folder.name) / 'token'
        self.token_file.write_text('fixture-token')
        self.token_file.chmod(0o600)
        self.addCleanup(self.folder.cleanup)

    def system(self, provider):
        repository = {'provider': provider, 'instance': 'https://github.com' if provider == 'github' else 'https://gitlab.example',
                      'native_id': '71', 'path': 'team/project'}
        wire = SourceWire(repository, 'fixture-token')
        registry = ProviderRegistry({repository_identity(repository)[0]: {'token_file': str(self.token_file)}}, wire)
        return repository, wire, registry

    def test_exact_commit_tree_blob_original_on_both_ports(self):
        for provider in ('github', 'gitlab'):
            with self.subTest(provider=provider):
                repo, wire, registry = self.system(provider)
                raw, facts = registry.source_content(repo, {'commit': wire.base, 'path': 'quality/traceability.json'})
                self.assertEqual(raw, wire.original)
                self.assertEqual(facts['git_blob_sha1'], wire.blob_id)
                self.assertEqual(facts['commit'], wire.base)
                self.assertEqual(facts['content_sha512'], 'sha512:' + hashlib.sha512(raw).hexdigest())
                self.assertFalse(facts['governance_assessment'])
                self.assertNotIn(wire.extra_secret, str(facts))
                self.assertTrue(all(row['method'] == 'GET' for row in wire.requests))
                self.assertFalse(any('/branches/' in row['url'] or '/ref/heads/' in row['url'] for row in wire.requests))

    def test_wrong_bytes_commit_mode_and_repository_are_rejected(self):
        for provider in ('github', 'gitlab'):
            for field in ('bad_blob', 'bad_commit', 'bad_mode', 'wrong_identity'):
                with self.subTest(provider=provider, field=field):
                    repo, wire, registry = self.system(provider)
                    setattr(wire, field, True)
                    with self.assertRaises(RuntimeFault):
                        registry.source_content(repo, {'commit': wire.base, 'path': 'quality/traceability.json'})

    def test_truncated_github_tree_never_resolves_content(self):
        repo, wire, registry = self.system('github')
        wire.truncated = True
        with self.assertRaisesRegex(RuntimeFault, 'scm_source_tree_incomplete'):
            registry.source_content(repo, {'commit': wire.base, 'path': 'quality/traceability.json'})
        self.assertFalse(any('/git/blobs/' in row['url'] for row in wire.requests))

    def test_branch_alias_paths_extra_payload_and_cancellation_rejected(self):
        repo, wire, registry = self.system('github')
        for selector in ({'commit': 'main', 'path': 'quality/traceability.json'},
                         {'commit': wire.base, 'path': '../secret'},
                         {'commit': wire.base, 'path': 'quality//traceability.json'},
                         {'commit': wire.base, 'path': 'quality/%2e%2e/secret'},
                         {'commit': wire.base, 'path': '/secret'},
                         {'commit': wire.base, 'path': 'x', 'url': 'https://other.invalid'}):
            with self.assertRaises(RuntimeFault): registry.source_content(repo, selector)
        with self.assertRaises(JobCancelled):
            registry.source_content(repo, {'commit': wire.base, 'path': 'quality/traceability.json'}, cancelled=lambda: True)
        self.assertEqual(wire.requests, [])

    def test_selected_source_budget_does_not_change_default_transport(self):
        self.assertEqual(HTTPSJSONTransport().max_response_bytes, 4 * 1024 * 1024)
        self.assertEqual(MAX_SOURCE_BYTES, 32 * 1024 * 1024)
        with self.assertRaises(RuntimeFault): HTTPSJSONTransport(max_response_bytes=49 * 1024 * 1024)


if __name__ == '__main__': unittest.main()
