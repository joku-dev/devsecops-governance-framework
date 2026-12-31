"""CI contracts and real durable-job/CLI composition, using synthetic wire data.

No hosted-provider acceptance or governance decision is inferred from these tests.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'services/control-center-api'))

from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIObservation, CIRegistry, validate_selector
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.providers import HTTPSJSONTransport, ProviderHTTPError

REVISION = 'a' * 40
SELECTOR = {'run_id': '123', 'attempt': 1, 'revision': REVISION}
REPOSITORY = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '17', 'path': 'team/source'}


class WireCI:
    def __init__(self, provider):
        self.provider, self.requests = provider, []
        self.expected_attempt = 1
        self.repository = ({'id': 42, 'full_name': 'team/builds'} if provider == 'github-actions'
                           else {'id': 42, 'path_with_namespace': 'group/nested/builds'})
        self.run = ({'id': 123, 'run_attempt': 1, 'head_sha': REVISION, 'repository': deepcopy(self.repository),
                     'status': 'completed', 'conclusion': 'success'} if provider == 'github-actions'
                    else {'id': 123, 'project_id': 42, 'sha': REVISION, 'status': 'success'})
        self.status_error = None

    def request(self, method, url, *, headers, payload=None):
        if method != 'GET' or payload is not None:
            raise AssertionError('CI inspection attempted a write')
        self.requests.append((method, url))
        if self.status_error:
            raise ProviderHTTPError(self.status_error)
        self.assert_credential(headers)
        route = ('https://api.github.com/repos/team/builds' if self.provider == 'github-actions'
                 else 'https://gitlab.example/api/v4/projects/42')
        if url == route:
            return deepcopy(self.repository)
        suffix = '/actions/runs/123/attempts/' + str(self.expected_attempt) if self.provider == 'github-actions' else '/pipelines/123'
        if url == route + suffix:
            return deepcopy(self.run)
        raise AssertionError('Unexpected URL: ' + url)

    def assert_credential(self, headers):
        if headers['Authorization'] != 'Bearer SYNTHETIC-CI-TOKEN':
            raise AssertionError('Explicit credential was not used')


class RuntimeCITests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.token = self.root / 'ci-token'
        self.token.write_text('SYNTHETIC-CI-TOKEN')
        self.token.chmod(0o600)
        self.repository_id = repository_identity(REPOSITORY)[0]

    def system(self, provider='github-actions', **changes):
        profile = {'provider': provider, 'instance': 'https://github.com' if provider == 'github-actions' else 'https://gitlab.example',
                   'native_id': '42', 'path': 'team/builds' if provider == 'github-actions' else 'group/nested/builds',
                   'token_file': str(self.token), **changes}
        wire = WireCI(provider)
        registry = CIRegistry({self.repository_id: profile}, wire)
        return registry, wire, profile

    def test_both_backends_return_the_same_neutral_contract(self):
        for provider in ('github-actions', 'gitlab-ci'):
            with self.subTest(provider=provider):
                registry, wire, _ = self.system(provider)
                result = registry.inspect(REPOSITORY, SELECTOR)
                self.assertEqual(result['repository_id'], self.repository_id)
                self.assertEqual(result['ci']['provider'], provider)
                self.assertEqual((result['ci']['state'], result['ci']['conclusion']), ('completed', 'success'))
                self.assertEqual({key: result['ci'][key] for key in SELECTOR}, SELECTOR)
                self.assertEqual(result['capabilities'], {'inspect_run': True, 'artifacts': True, 'profile_facts': True, 'dispatch': False})
                self.assertFalse(result['governance_assessment'])
                self.assertFalse(result['blocking_authorized'])
                self.assertEqual(result['provenance'], 'provider_observed')
                self.assertEqual(len(wire.requests), 2)
                self.assertNotIn('SYNTHETIC-CI-TOKEN', json.dumps(result))
                self.assertNotIn(str(self.token), json.dumps(result))

    def test_scm_and_ci_are_independent_and_no_implicit_backend_is_selected(self):
        registry, wire, _ = self.system('gitlab-ci')
        result = registry.inspect(REPOSITORY, SELECTOR)
        self.assertEqual(result['ci']['instance'], 'https://gitlab.example')
        self.assertTrue(all('/projects/42' in url for _, url in wire.requests))
        with self.assertRaisesRegex(RuntimeFault, 'ci_adapter_not_configured'):
            CIRegistry({}, wire).inspect(REPOSITORY, SELECTOR)
        for provider in ('bamboo', 'os.system'):
            registry, wire, _ = self.system(provider)
            with self.assertRaisesRegex(RuntimeFault, 'ci_provider_unsupported'):
                registry.inspect(REPOSITORY, SELECTOR)
            self.assertEqual(wire.requests, [])

    def test_new_backend_connects_through_the_same_port_without_core_changes(self):
        profile = {'provider': 'synthetic-new-ci', 'instance': 'https://build.example',
                   'native_id': 'new-project', 'path': 'project', 'token_file': 'unused-by-test-adapter'}
        class Adapter:
            def inspect(self, profile, selector, *, cancelled):
                return CIObservation(**{key: profile[key] for key in ('provider', 'instance', 'native_id', 'path')},
                    **selector, state='running', conclusion=None, provider_status='working',
                    reference='https://build.example/123', attempt_semantics='test-only')
        registry = CIRegistry({self.repository_id: profile}, adapters={'synthetic-new-ci': Adapter()})
        result = registry.inspect(REPOSITORY, dict(SELECTOR, run_id='BUILD-PROJ-123'))
        self.assertEqual(result['ci']['state'], 'running')
        self.assertEqual(result['ci']['run_id'], 'BUILD-PROJ-123')

    def test_selector_validation_rejects_urls_types_traversal_and_extra_authority(self):
        invalid = [dict(SELECTOR, run_id=value) for value in (True, 123, '../123', 'https://other.example', '1?token=x', '1' * 129)]
        invalid += [dict(SELECTOR, attempt=value) for value in (True, 0, '1', 1000001)]
        invalid += [dict(SELECTOR, revision=value) for value in ('a' * 39, 'A' * 40, ['a' * 40])]
        invalid += [dict(SELECTOR, provider='github-actions'), dict(SELECTOR, mode='blocking')]
        for value in invalid:
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeFault, 'ci_selector_invalid'):
                validate_selector(value)

    def test_wrong_project_is_rejected_before_fetching_a_run(self):
        for provider in ('github-actions', 'gitlab-ci'):
            registry, wire, _ = self.system(provider)
            wire.repository['id'] = 99
            with self.assertRaisesRegex(RuntimeFault, 'ci_repository_mismatch'):
                registry.inspect(REPOSITORY, SELECTOR)
            self.assertEqual(len(wire.requests), 1)

    def test_wrong_run_revision_project_and_attempt_are_rejected(self):
        for provider, changes in [('github-actions', {'id': 124}), ('github-actions', {'run_attempt': 2}),
                                  ('github-actions', {'run_attempt': True}), ('github-actions', {'head_sha': 'b' * 40}),
                                  ('github-actions', {'repository': {'id': 99, 'full_name': 'team/builds'}}),
                                  ('gitlab-ci', {'id': 124}), ('gitlab-ci', {'project_id': 99}),
                                  ('gitlab-ci', {'sha': 'b' * 40})]:
            with self.subTest(provider=provider, changes=changes):
                registry, wire, _ = self.system(provider)
                wire.run.update(changes)
                with self.assertRaisesRegex(RuntimeFault, 'ci_run_binding_mismatch'):
                    registry.inspect(REPOSITORY, SELECTOR)

    def test_gitlab_attempt_is_a_current_snapshot_and_never_fabricated_retry_history(self):
        registry, wire, _ = self.system('gitlab-ci')
        with self.assertRaisesRegex(RuntimeFault, 'ci_attempt_unsupported'):
            registry.inspect(REPOSITORY, dict(SELECTOR, attempt=2))
        self.assertEqual(wire.requests, [])
        self.assertEqual(registry.inspect(REPOSITORY, SELECTOR)['ci']['attempt_semantics'], 'current_pipeline_snapshot')

    def test_github_specific_attempt_and_backend_specific_id_validation(self):
        registry, wire, _ = self.system()
        wire.run['run_attempt'] = 2
        wire.expected_attempt = 2
        result = registry.inspect(REPOSITORY, dict(SELECTOR, attempt=2))
        self.assertEqual(result['ci']['attempt'], 2)
        self.assertTrue(wire.requests[-1][1].endswith('/attempts/2'))
        for provider in ('github-actions', 'gitlab-ci'):
            registry, wire, _ = self.system(provider)
            for value in ('0', 'BUILD-PROJ-123', '1' * 33):
                with self.assertRaises(RuntimeFault):
                    registry.inspect(REPOSITORY, dict(SELECTOR, run_id=value))
                self.assertEqual(wire.requests, [])

    def test_statuses_failures_and_unknowns_are_preserved_without_approval(self):
        for provider, status, conclusion, expected in [
            ('github-actions', 'in_progress', None, ('running', None)),
            ('github-actions', 'completed', 'failure', ('completed', 'failure')),
            ('github-actions', 'completed', 'timed_out', ('completed', 'failure')),
            ('github-actions', 'completed', 'neutral', ('completed', 'unknown')),
            ('github-actions', 'new_status', None, ('unknown', None)),
            ('gitlab-ci', 'running', None, ('running', None)),
            ('gitlab-ci', 'manual', None, ('queued', None)),
            ('gitlab-ci', 'failed', None, ('completed', 'failure')),
            ('gitlab-ci', 'canceled', None, ('completed', 'cancelled')),
            ('gitlab-ci', 'future_status', None, ('unknown', None))]:
            with self.subTest(provider=provider, status=status):
                registry, wire, _ = self.system(provider)
                wire.run['status'] = status
                if provider == 'github-actions':
                    wire.run['conclusion'] = conclusion
                result = registry.inspect(REPOSITORY, SELECTOR)
                self.assertEqual((result['ci']['state'], result['ci']['conclusion']), expected)
                self.assertEqual(result['ci']['provider_status'], status)
                if provider == 'github-actions':
                    self.assertEqual(result['ci']['provider_conclusion'], conclusion)
                self.assertFalse(result['governance_assessment'])

    def test_inconsistent_github_state_is_not_reported_as_success(self):
        registry, wire, _ = self.system()
        wire.run['status'] = 'in_progress'
        with self.assertRaisesRegex(RuntimeFault, 'ci_provider_state_inconsistent'):
            registry.inspect(REPOSITORY, SELECTOR)

    def test_untrusted_response_urls_are_neither_followed_nor_returned(self):
        registry, wire, _ = self.system('gitlab-ci')
        wire.run['web_url'] = 'https://attacker.example/?secret=CANARY'
        wire.run['artifacts_url'] = 'file:///private/secret'
        result = registry.inspect(REPOSITORY, SELECTOR)
        self.assertEqual(result['ci']['reference'], 'https://gitlab.example/group/nested/builds/-/pipelines/123')
        self.assertNotIn('CANARY', json.dumps(result))
        self.assertEqual(len(wire.requests), 2)

    def test_bad_origins_profiles_and_nonprivate_credentials_fail_before_requests(self):
        for changes in ({'instance': 'http://gitlab.example'}, {'instance': 'https://token@gitlab.example'},
                        {'instance': 'https://gitlab.example/'}, {'instance': 'https://gitlab.example:bad'},
                        {'instance': 'https://gitlab.example/api'}, {'path': 'group/../project'},
                        {'path': 'group/x%2Fy'}, {'api_base': 'https://attacker.example'}, {'native_id': '42/secret'}):
            registry, wire, _ = self.system('gitlab-ci', **changes)
            with self.subTest(changes=changes), self.assertRaises(RuntimeFault):
                registry.inspect(REPOSITORY, SELECTOR)
            self.assertEqual(wire.requests, [])
        registry, wire, _ = self.system()
        self.token.chmod(0o644)
        with self.assertRaisesRegex(RuntimeFault, 'provider_credential_unavailable'):
            registry.inspect(REPOSITORY, SELECTOR)
        self.assertEqual(wire.requests, [])

    def test_http_and_malformed_response_errors_are_bounded_public_codes(self):
        for status in (401, 403, 404, 429, 500):
            registry, wire, _ = self.system()
            wire.status_error = status
            with self.assertRaisesRegex(RuntimeFault, 'ci_provider_http_' + str(status)):
                registry.inspect(REPOSITORY, SELECTOR)
        registry, wire, _ = self.system()
        wire.run = {'status': 'completed', 'secret_error': 'PRIVATE-BODY'}
        with self.assertRaises(RuntimeFault) as raised:
            registry.inspect(REPOSITORY, SELECTOR)
        self.assertEqual(str(raised.exception), 'ci_provider_response_invalid')

    def test_cancellation_stops_before_a_request_and_between_requests(self):
        registry, wire, _ = self.system()
        for cancelled in (lambda: True, lambda: bool(wire.requests)):
            with self.assertRaises(JobCancelled) as raised:
                registry.inspect(REPOSITORY, SELECTOR, cancelled=cancelled)
            self.assertTrue(raised.exception.cleanup_confirmed)
        self.assertEqual(len(wire.requests), 1)

    def test_adapter_binding_is_validated_at_the_neutral_boundary(self):
        registry, _, profile = self.system()
        observation = CIObservation(**{key: profile[key] for key in ('provider', 'instance', 'native_id', 'path')},
            **SELECTOR, state='completed', conclusion='success', provider_status='completed',
            reference='https://github.com/team/builds', attempt_semantics='specific_run_attempt')
        for result in ({'status': 'success'}, replace(observation, revision='b' * 40),
                       replace(observation, state='running'), replace(observation, native_id='99')):
            class Adapter:
                def inspect(self, profile, selector, *, cancelled):
                    return result
            with self.subTest(result=result), self.assertRaises(RuntimeFault):
                CIRegistry({self.repository_id: profile}, adapters={profile['provider']: Adapter()}).inspect(REPOSITORY, SELECTOR)

    def test_https_transport_retains_no_redirect_and_response_size_guards(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, count): return b'x' * count
        class Opener:
            def open(self, request, timeout): return Response()
        with patch('lib.axiom_runtime.providers.build_opener', return_value=Opener()) as factory:
            with self.assertRaisesRegex(RuntimeFault, 'provider_response_too_large'):
                HTTPSJSONTransport().request('GET', 'https://gitlab.example/api/v4/projects/42', headers={})
        self.assertEqual(factory.call_args.args[0].__name__, 'NoRedirect')

    def runtime_config(self, profile):
        return {'state_root': str(self.root / 'state'), 'database': {'driver': 'sqlite'},
                'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(), 'repositories': [REPOSITORY],
                'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                         'grants': {'operator': {self.repository_id: ['operator']}}},
                'ci_integrations': {self.repository_id: profile}}

    def test_cli_enqueues_real_durable_job_then_worker_uses_selected_adapter(self):
        registry, wire, profile = self.system('gitlab-ci')
        config = self.runtime_config(profile)
        path = self.root / 'runtime.json'
        path.write_text(json.dumps(config))
        path.chmod(0o600)
        command = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'inspect-ci', '--config', str(path),
                   '--repository-id', self.repository_id, '--run-id', '123', '--attempt', '1', '--revision', REVISION,
                   '--subject', 'operator', '--idempotency-key', 'ci-123-1']
        first = subprocess.run(command, capture_output=True, timeout=30)
        self.assertEqual(first.returncode, 0, first.stderr)
        submitted = json.loads(first.stdout)
        second = subprocess.run(command, capture_output=True, timeout=30)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(json.loads(second.stdout), submitted)
        app = create_runtime(config)
        app.ci = registry
        completed = app.jobs.run_one(app.handlers)
        self.assertEqual(completed['id'], submitted['job_id'])
        self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        self.assertEqual(completed['result']['ci']['provider'], 'gitlab-ci')
        self.assertEqual(len(wire.requests), 2)
        self.assertIsNone(app.jobs.run_one(app.handlers))
        self.assertNotIn('SYNTHETIC-CI-TOKEN', json.dumps(completed))

    def test_operator_revocation_after_submission_prevents_any_provider_access(self):
        registry, wire, profile = self.system()
        config = self.runtime_config(profile)
        app = create_runtime(config)
        app.ci = registry
        prepared = app.prepare_submission('inspect_ci', self.repository_id, SELECTOR)
        app.jobs.submit('inspect_ci', self.repository_id, prepared, idempotency_key='revoked',
                        actor=principal_key(config['oidc']['issuer'], 'operator'))
        config['oidc']['grants']['operator'] = {}
        completed = app.jobs.run_one(app.handlers)
        self.assertEqual((completed['state'], completed['error']), ('failed', 'operator_authority_revoked'))
        self.assertEqual(wire.requests, [])

    def test_failed_ci_run_is_a_successful_observation_and_missing_adapter_fails(self):
        registry, wire, profile = self.system('gitlab-ci')
        config = self.runtime_config(profile)
        app = create_runtime(config)
        app.ci = registry
        wire.run['status'] = 'failed'
        prepared = app.prepare_submission('inspect_ci', self.repository_id, SELECTOR)
        actor = principal_key(config['oidc']['issuer'], 'operator')
        app.jobs.submit('inspect_ci', self.repository_id, prepared, idempotency_key='failure', actor=actor)
        result = app.jobs.run_one(app.handlers)
        self.assertEqual(result['state'], 'succeeded')
        self.assertEqual(result['result']['ci']['conclusion'], 'failure')
        config['ci_integrations'] = {}
        app.ci = lambda: CIRegistry(config['ci_integrations'])
        app.jobs.submit('inspect_ci', self.repository_id, prepared, idempotency_key='missing', actor=actor)
        result = app.jobs.run_one(app.handlers)
        self.assertEqual((result['state'], result['error']), ('failed', 'ci_adapter_not_configured'))


if __name__ == '__main__':
    unittest.main()
