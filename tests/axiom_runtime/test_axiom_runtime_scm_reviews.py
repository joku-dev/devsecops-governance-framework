"""Synthetic GitHub responses. No role, consent or live approval follows."""
import base64
from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'services/control-center-api')]
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, repository_identity
from lib.axiom_runtime.providers import HTTPSJSONTransport, ProviderHTTPError, ProviderRegistry


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        self.repository = dict(provider='github', instance='https://github.com', native_id='22', path='example/demo')
        self.repo = repository_identity(self.repository)[0]
        self.selector = dict(change_id=42, source_branch='work', revision='a'*40, base_revision='b'*40)
        self.integration = {'token_file': str(self.private('token', 'synthetic-only'))}
        self.registry = ProviderRegistry({self.repo: self.integration}, self)
        self.url = 'https://api.github.com/repos/example/demo'
        self.pull = self.url + '/pulls/42'
        self.identity = dict(id=22, full_name='example/demo')
        self.pr = dict(number=42, html_url='https://github.com/example/demo/pull/42',
                       state='open', draft=True, merged=False, merged_at=None,
                       head=dict(sha='a'*40, ref='work', repo=self.identity.copy()),
                       base=dict(sha='b'*40, ref='main', repo=self.identity.copy()))
        self.reviews = [self.review(1)]
        self.calls = []
        self.hook = lambda: None

    def private(self, name, data):
        path = self.directory / name
        path.touch(mode=0o600)
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return path

    def review(self, number, user=7, state='APPROVED', commit='a'*40):
        return dict(id=number, user=dict(id=user, type='User', login='private-name'), state=state,
                    commit_id=commit, pull_request_url=self.pull, body='private-review')

    def request(self, method, url, *, headers, payload, **kwargs):
        self.assertEqual(method, 'GET')
        self.assertIsNone(payload)
        self.assertEqual(headers['Authorization'], 'Bearer synthetic-only')
        self.calls.append(url)
        self.hook()
        if url == self.url:
            return deepcopy(self.identity)
        if url == self.pull:
            return deepcopy(self.pr)
        self.assertTrue(url.startswith(self.pull + '/reviews?per_page=100&page='))
        start = (int(url.split('=')[-1])-1)*100
        return deepcopy(self.reviews[start:start+100])

    def observe(self, **kw):
        return self.registry.review_observation(self.repository, self.selector, **kw)

    def test_exact_native_identity_states_and_no_authority(self):
        self.reviews.extend([self.review(2, 8, commit='e'*40), self.review(3, 9, commit=None),
                             self.review(4, 10), self.review(5, 10, 'DISMISSED'), self.review(6, 11, 'COMMENTED')])
        self.reviews[-1]['user']['type'] = 'Bot'
        result = self.observe()
        self.assertEqual(len(self.calls), 8)
        self.assertTrue(result['change']['draft'])
        self.assertEqual(result['change']['base_revision'], 'b'*40)
        rows = result['reviews']['observations']
        self.assertEqual(rows[-1]['subject']['kind'], 'bot')
        self.assertEqual(rows[1]['observed_revision'], 'e'*40)
        self.assertFalse(rows[1]['revision_bound'] or rows[2]['revision_bound'])
        self.assertEqual(result['reviews']['latest_bound_approval_participants'], 1)
        for key in ('personal_consent', 'live_authority', 'role_approval', 'operating_acceptance'):
            self.assertIs(result['reviews'][key], False)
        self.assertFalse(result['independent_review_verified'] or result['blocking_authorized'])
        self.assertNotRegex(json.dumps(result), 'private-|synthetic-only')

    def test_bounded_pages_and_duplicate_ids(self):
        self.reviews = [self.review(i) for i in range(1, 102)]
        self.assertEqual(len(self.observe()['reviews']['observations']), 101)
        self.assertEqual(len(self.calls), 10)
        self.reviews[-1] = self.reviews[0]
        with self.assertRaisesRegex(RuntimeFault, 'response_invalid'):
            self.observe()
        self.reviews = [self.review(i) for i in range(1, 1001)]
        with self.assertRaisesRegex(RuntimeFault, 'budget_exceeded'):
            self.observe()

    def test_actor_type_must_be_stable_across_pages_and_reads(self):
        # The same immutable ID must not split into multiple subjects.
        self.reviews = [self.review(i) for i in range(1, 102)]
        self.reviews[-1]['user']['type'] = 'Bot'
        with self.assertRaisesRegex(RuntimeFault, 'scm_review_response_invalid'):
            self.observe()
        self.calls.clear()
        self.reviews = [self.review(1)]
        self.reviews[0]['user']['type'] = 'Organization'

        def drift():
            if len(self.calls) == 5:
                # Both raw types normalize to application.
                self.reviews[0]['user']['type'] = 'Mannequin'

        self.hook = drift
        with self.assertRaisesRegex(RuntimeFault, 'scm_review_.*drift'):
            self.observe()

    def test_selectors_cannot_override_grants_endpoints_or_claim_reviews(self):
        for bad in (dict(change_id=True), dict(change_id=0), dict(source_branch='../bad'), dict(revision='main'),
                    dict(base_revision='0'*40), dict(api_base='https://example.invalid'), dict(approved=True)):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeFault, 'selector_invalid'):
                self.registry.review_observation(self.repository, {**self.selector, **bad})
        self.assertFalse(self.calls)

    def test_fork_base_head_branch_or_link_mismatch(self):
        original = deepcopy(self.pr)
        for side, field, value in [('head', 'sha', 'f'*40), ('base', 'sha', 'f'*40),
                                   ('head', 'ref', 'other'), ('base', 'ref', 'dev'),
                                   ('head', 'repo', dict(id=22, full_name='other/demo')),
                                   ('base', 'repo', dict(id=33, full_name='example/demo')),
                                   (None, 'html_url', 'https://github.com/example/demo/pull/43')]:
            self.pr = deepcopy(original)
            (self.pr[side] if side else self.pr)[field] = value
            with self.subTest(side=side, field=field), self.assertRaises(RuntimeFault):
                self.observe()

    def test_malformed_provider_data_and_unbound_reviews(self):
        for bad in (dict(id=True), dict(user=None), dict(commit_id='bad'), dict(state='APPROVED '),
                    dict(pull_request_url=self.pull+'0'), dict(user=dict(id=0, type='User'))):
            self.reviews = [{**self.review(1), **bad}]
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeFault, 'response_invalid'):
                self.observe()

    def test_drift_between_reads_including_two_different_old_commits(self):
        for change in ('draft', 'review', 'old', 'repo'):
            self.calls.clear()
            self.reviews = [self.review(1, commit='d'*40)]
            def drift():
                if len(self.calls) == 5:
                    if change == 'draft':
                        self.pr['draft'] = False
                    elif change == 'review':
                        self.reviews[0]['state'] = 'CHANGES_REQUESTED'
                    elif change == 'old':
                        self.reviews[0]['commit_id'] = 'c'*40
                    else:
                        self.identity['id'] = 999
            self.hook = drift
            with self.subTest(change=change), self.assertRaisesRegex(RuntimeFault, 'drift|repository_changed'):
                self.observe()

    def test_cancellation_and_denied_access(self):
        with self.assertRaises(JobCancelled):
            self.observe(cancelled=lambda: len(self.calls) >= 3)
        def denied():
            raise ProviderHTTPError(403)
        self.hook = denied
        with self.assertRaisesRegex(RuntimeFault, 'scm_review_http_403'):
            self.observe()

    def test_native_cli_rechecks_operator_before_returning_and_leaves_state_absent(self):
        spec = importlib.util.spec_from_file_location('runtime_cli_reviews', ROOT/'scripts/axiom_runtime.py')
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        state = self.directory/'absent'
        config = dict(state_root=str(state), database=dict(driver='sqlite'), repositories=[self.repository],
                      integrations={self.repo: self.integration}, evidence_key_base64=base64.b64encode(bytes(32)).decode(),
                      oidc=dict(issuer='https://test.invalid', audience='test', jwks_url='https://test.invalid/keys',
                                grants={'local': {self.repo: ['operator']}}))
        path = self.private('config', config)
        args = ['observe-scm-reviews', '--subject', 'local', '--repository-id', self.repo,
                '--config', str(path), '--request-file', str(self.private('request', self.selector))]
        self.reviews = []
        output = io.StringIO()
        with patch.object(HTTPSJSONTransport, 'request', self.request), redirect_stdout(output):
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(json.loads(output.getvalue())['reviews']['observations'], [])
            output.truncate(0)
            output.seek(0)
            config['oidc']['grants']['local'][self.repo] = ['viewer']
            self.hook = lambda: path.write_text(json.dumps(config))
            with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                cli.main(args)
            count = len(self.calls)
            with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                cli.main(args)
            self.assertEqual(len(self.calls), count)
        self.assertFalse(output.getvalue())
        self.assertFalse(state.exists())
