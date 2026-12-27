"""Synthetic public GitHub App responses. No credentials or live provider calls."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime import github_review_reader as reader
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity
from lib.axiom_runtime.providers import ProviderRegistry


class GitHubReviewReaderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.key = Path(directory.name) / 'test.key'
        self.key.touch(mode=0o600)
        self.key.write_bytes(b'SYNTHETIC-only')
        self.repo = dict(provider='github', instance='https://github.com', path='example/demo', native_id='22')
        self.settings = dict(target_branch='main', app_id=18, installation_id=91, private_key_file=str(self.key))
        self.permissions = dict(metadata='read', pull_requests='read')
        self.app = dict(id=18, owner={'login': 'example'}, permissions=self.permissions)
        self.install = dict(app_id=18, id=91, account={'login': 'example'}, permissions=self.permissions,
                            suspended_at=None, repository_selection='selected')
        self.identity = dict(id=22, full_name='example/demo', private=False)
        self.scope = dict(total_count=1, repositories=[self.identity])
        self.issued = dict(permissions=self.permissions, token='SYNTHETIC-token')
        self.pr = dict(number=42, html_url='https://github.com/example/demo/pull/42',
                       state='open', draft=True, merged=False, merged_at=None,
                       head=dict(sha='a'*40, ref='work', repo=self.identity),
                       base=dict(sha='b'*40, ref='main', repo=self.identity))
        self.pulls = [self.pr]
        self.review = dict(id=3, user=dict(id=7, type='User', login='SECRET-login'), state='APPROVED',
                           commit_id='a'*40, pull_request_url='https://api.github.com/repos/example/demo/pulls/42',
                           body='SECRET-comment')
        self.requests = []
        self.after = lambda: None
        self.jwt = Mock()
        self.jwt.encode.return_value = 'SYNTHETIC-jwt'
        self.enter_patch(patch.dict(sys.modules, jwt=self.jwt))
        for module in (reader.__name__, 'lib.axiom_runtime.providers'):
            self.enter_patch(patch(module + '.build_opener', return_value=self))

    def enter_patch(self, mock):
        mock.start()
        self.addCleanup(mock.stop)

    def open(self, request, timeout):
        path = request.selector
        method = request.get_method()
        self.requests.append((method, path))
        self.assertEqual(request.host, 'api.github.com')
        self.assertEqual(request.type, 'https')
        issue = '/app/installations/91/access_tokens'
        admin = path in ('/app', '/repos/example/demo/installation', issue)
        self.assertEqual(request.get_header('Authorization'),
                         'Bearer ' + ('SYNTHETIC-jwt' if admin else self.issued['token']))
        listing = '/repos/example/demo/pulls?state=open&base=main&sort=updated&direction=desc&per_page=6'
        if method == 'POST':
            self.assertEqual(path, issue)
            self.assertEqual(json.loads(request.data), {'repository_ids': [22], 'permissions': self.permissions})
            data = self.issued
        elif method == 'DELETE':
            self.assertEqual(path, '/installation/token')
            data = None
        else:
            self.assertEqual(method, 'GET')
            self.assertIsNone(request.data)
            data = {'/app': self.app, '/repos/example/demo/installation': self.install,
                    '/installation/repositories?per_page=2': self.scope, listing: self.pulls,
                    '/repos/example/demo': self.identity, '/repos/example/demo/pulls/42': self.pr,
                    '/repos/example/demo/pulls/42/reviews?per_page=100&page=1': [self.review]}[path]
        stream = io.BytesIO(json.dumps(data).encode())
        stream.status = {'GET': 200, 'POST': 201, 'DELETE': 204}[method]
        self.after()
        return stream

    def read(self):
        return reader.read_github_reviews(self.repo, self.settings)

    def test_sanitized_double_read_and_renewal(self):
        output = self.read()
        self.assertEqual(set(output), {'repository_id', 'checked_at', 'partial', 'rows'})
        self.assertEqual(output['repository_id'], repository_identity(self.repo)[0])
        self.assertFalse(output['partial'])
        self.assertEqual(output['rows'], [dict(number=42, draft=True, head='a'*40, base='b'*40,
                                               states={'APPROVED': 1}, participants=1)])
        self.assertNotRegex(json.dumps(output), 'SECRET|SYNTHETIC|private_key|token')
        self.assertEqual(sum('/reviews?' in path for _, path in self.requests), 2)
        self.assertEqual(sum('/pulls?' in path for _, path in self.requests), 2)
        claims = self.jwt.encode.call_args.args[0]
        self.assertEqual((claims['iss'], claims['exp']-claims['iat']), ('18', 300))
        self.assertEqual(self.jwt.encode.call_args.kwargs['algorithm'], 'RS256')
        self.issued['token'] = 'SYNTHETIC-renewed'
        self.review['commit_id'] = 'f'*40
        self.assertEqual(self.read()['rows'][0]['participants'], 0)
        self.assertEqual([m for m, _ in self.requests if m != 'GET'], ['POST', 'DELETE']*2)

    def test_reject_unsafe_configuration_before_auth(self):
        for changes in (dict(app_id=True), dict(installation_id=1.0), dict(private_key_file='relative'),
                        dict(target_branch='../bad'), dict(api_base='https://other.invalid'), dict(token_file='x')):
            with self.subTest(changes=changes), self.assertRaises(RuntimeFault):
                reader.read_github_reviews(self.repo, {**self.settings, **changes})
        for changes in (dict(path='../../x'), dict(path='u/x?secret'), dict(provider='gitlab'),
                        dict(instance='https://other.invalid'), dict(native_id='01')):
            with self.subTest(changes=changes), self.assertRaises(RuntimeFault):
                reader.read_github_reviews({**self.repo, **changes}, self.settings)
        self.assertFalse(self.requests)
        self.assertFalse(self.jwt.encode.called)

    def test_insecure_key_never_reaches_signing(self):
        self.key.chmod(0o644)
        with self.assertRaisesRegex(RuntimeFault, 'key_unavailable'):
            self.read()
        self.key.chmod(0o600)
        link = self.key.with_suffix('.link')
        link.symlink_to(self.key)
        self.settings['private_key_file'] = str(link)
        with self.assertRaisesRegex(RuntimeFault, 'key_unavailable'):
            self.read()
        self.assertFalse(self.jwt.encode.called)
        self.assertFalse(self.requests)

    def test_reject_ownership_installation_and_grants_before_issuance(self):
        for field, update in [('app', dict(id=19)), ('app', dict(owner={'login': 'foreign'})),
                              ('app', dict(permissions={'metadata': 'read', 'pull_requests': 'write'})),
                              ('install', dict(id=3)), ('install', dict(app_id=19)),
                              ('install', dict(account={'login': 'foreign'})),
                              ('install', dict(repository_selection='all')), ('install', dict(suspended_at='now')),
                              ('install', dict(permissions={**self.permissions, 'contents': 'read'}))]:
            with self.subTest(update=update), patch.dict(getattr(self, field), update), self.assertRaises(RuntimeFault):
                self.read()
        self.assertTrue(all(m == 'GET' for m, _ in self.requests))

    def test_revoke_after_wrong_scope_or_token_permissions(self):
        for field, update in [('scope', dict(total_count=2)), ('identity', dict(private=True)),
                              ('identity', dict(id=2)), ('identity', dict(full_name='another/demo')),
                              ('issued', dict(permissions={**self.permissions, 'contents': 'write'}))]:
            self.requests.clear()
            with self.subTest(update=update), patch.dict(getattr(self, field), update), self.assertRaises(RuntimeFault):
                self.read()
            self.assertEqual(self.requests[-1], ('DELETE', '/installation/token'))
            self.assertFalse(any('/pulls' in p for _, p in self.requests))

    def test_forks_and_overflow_never_enlarge_scope(self):
        fork = deepcopy(self.pr)
        fork['head']['repo'] = dict(self.identity, id=999, full_name='other/demo')
        self.pulls = [dict(fork, number=i) for i in range(1, 6)] + [self.pr]
        output = self.read()
        self.assertTrue(output['partial'])
        self.assertEqual(output['rows'], [])
        self.assertFalse(any('/pulls/' in p for _, p in self.requests))

    def test_list_drift_or_review_drift_invalidates_result(self):
        for what in ('list', 'review'):
            def change():
                if '/reviews?' in self.requests[-1][1]:
                    if what == 'list':
                        self.pulls = []
                    else:
                        self.review['state'] = 'DISMISSED'
            self.pulls = [self.pr]
            self.after = change
            with self.subTest(what=what), self.assertRaises(RuntimeFault):
                self.read()
            self.assertEqual(self.requests[-1][0], 'DELETE')

    def test_timeout_and_interrupt_remove_private_token_and_revoke(self):
        for error in (TimeoutError('SECRET-timeout'), KeyboardInterrupt()):
            paths = []
            def fail(registry, *args, **kwargs):
                path = Path(next(iter(registry.config.values()))['token_file'])
                paths.append(path)
                self.assertEqual(path.stat().st_mode & 0o077, 0)
                raise error
            with patch.object(ProviderRegistry, 'review_observation', fail), self.assertRaises(
                    KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else RuntimeFault) as raised:
                self.read()
            self.assertNotIn('SECRET', str(raised.exception))
            self.assertEqual(self.requests[-1][0], 'DELETE')
            self.assertEqual(len(paths), 1)
            self.assertFalse(paths[0].exists())

    def test_unconfirmed_revoke_suppresses_summary(self):
        def fail():
            if self.requests[-1][0] == 'DELETE':
                raise OSError('SECRET')
        self.after = fail
        with self.assertRaisesRegex(RuntimeFault, '^github_review_revocation_unconfirmed$'):
            self.read()
