"""Completed public fixtures retain actual provider identity and bounded selection."""
from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('ci_artifact_qualifier', ROOT / 'tests/ci_artifacts/qualify_github.py')
qualifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(qualifier)


class CompletedArtifactQualificationTests(unittest.TestCase):
    route = '/repos/example/governance'

    def artifact(self, run_id):
        return {'id': int(run_id) + 100, 'name': 'agent-review-status', 'expired': False,
                'digest': 'sha256:' + 'd' * 64, 'size_in_bytes': 1200,
                'workflow_run': {'id': int(run_id)}}

    def source_run(self, run_id, *, status='completed', attempt=2):
        return {'status': status, 'run_attempt': attempt, 'head_sha': f'{int(run_id):040x}'}

    def catalog(self, artifact, *, state='completed', job_status='completed'):
        return {'ci': {'state': state}, 'jobs': [{'id': '4242', 'status': job_status}],
                'artifacts': [{'id': str(artifact['id']), 'expired': False,
                               'digest': artifact['digest'], 'job_id': None}]}

    def select(self, artifacts, runs, catalogs):
        reader = Mock()
        def get(path):
            if path == self.route + '/actions/artifacts?name=agent-review-status&per_page=10':
                return {'artifacts': deepcopy(artifacts)}
            return deepcopy(runs[path.rsplit('/', 1)[-1]])
        reader.get.side_effect = get
        catalog_for = Mock(side_effect=lambda selector: deepcopy(catalogs[selector['run_id']]))
        result = qualifier.completed_fixture(reader, self.route, catalog_for)
        return result, reader, catalog_for

    def test_running_newest_source_is_skipped_for_completed_older_source(self):
        newest, older = self.artifact('2'), self.artifact('1')
        result, reader, catalog_for = self.select([newest, older],
            {'2': self.source_run('2', status='in_progress'), '1': self.source_run('1', attempt=3)},
            {'1': self.catalog(older)})
        selected, selector, job = result
        self.assertEqual(selected, older)
        self.assertEqual(selector, {'run_id': '1', 'attempt': 3, 'revision': f'{1:040x}'})
        self.assertEqual(job['id'], '4242')
        catalog_for.assert_called_once_with(selector)
        self.assertEqual(reader.get.call_count, 3)

    def test_all_unavailable_reports_specific_fault_without_retry(self):
        artifact = self.artifact('2')
        reader = Mock()
        reader.get.side_effect = [{'artifacts': [artifact]}, self.source_run('2', status='in_progress')]
        catalog_for = Mock()
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            qualifier.completed_fixture(reader, self.route, catalog_for)
        self.assertEqual(raised.exception.code, 'github_qualification_completed_public_metadata_fixture_unavailable')
        self.assertEqual(reader.get.call_count, 2)
        catalog_for.assert_not_called()

    def test_completed_run_without_completed_catalog_job_is_skipped(self):
        newest, older = self.artifact('2'), self.artifact('1')
        result, _, catalog_for = self.select([newest, older],
            {'2': self.source_run('2'), '1': self.source_run('1')},
            {'2': self.catalog(newest, job_status='in_progress'), '1': self.catalog(older)})
        self.assertEqual(result[0], older)
        self.assertEqual(catalog_for.call_count, 2)
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            self.select([newest], {'2': self.source_run('2')},
                        {'2': self.catalog(newest, job_status='in_progress')})
        self.assertEqual(raised.exception.code, 'github_qualification_completed_public_metadata_fixture_unavailable')

    def test_completed_path_preserves_exact_attempt_revision_and_digest(self):
        artifact = self.artifact('52')
        run = self.source_run('52', attempt=7)
        result, reader, catalog_for = self.select([artifact], {'52': run}, {'52': self.catalog(artifact)})
        self.assertEqual(result[0], artifact)
        self.assertEqual(result[1], {'run_id': '52', 'attempt': 7, 'revision': run['head_sha']})
        self.assertEqual(result[0]['digest'], artifact['digest'])
        self.assertNotIn('attempt', result[0])
        self.assertNotIn('job_id', result[0])
        self.assertEqual(reader.get.call_count, 2)
        catalog_for.assert_called_once_with(result[1])

    def test_candidate_budget_does_not_visit_eleventh_entry(self):
        artifacts = [self.artifact(str(i)) for i in range(1, 12)]
        reader = Mock()
        reader.get.side_effect = [{'artifacts': artifacts}] + [self.source_run(str(i), status='in_progress') for i in range(1, 11)]
        catalog_for = Mock()
        with self.assertRaises(qualifier.RuntimeFault):
            qualifier.completed_fixture(reader, self.route, catalog_for)
        self.assertEqual(reader.get.call_count, 11)
        self.assertNotIn(self.route + '/actions/runs/11', [call.args[0] for call in reader.get.call_args_list])
        catalog_for.assert_not_called()

    def test_incomplete_or_changed_catalog_is_not_accepted(self):
        artifact = self.artifact('2')
        for edit in ('running', 'missing', 'expired', 'digest'):
            with self.subTest(edit=edit):
                catalog = self.catalog(artifact)
                if edit == 'running':
                    catalog['ci']['state'] = 'running'
                elif edit == 'missing':
                    catalog['artifacts'] = []
                elif edit == 'expired':
                    catalog['artifacts'][0]['expired'] = True
                else:
                    catalog['artifacts'][0]['digest'] = 'sha256:' + 'e' * 64
                with self.assertRaises(qualifier.RuntimeFault):
                    self.select([artifact], {'2': self.source_run('2')}, {'2': catalog})

    def test_invalid_artifact_rows_are_skipped_before_provider_requests(self):
        artifact = self.artifact('2')
        for edit in ({'expired': True}, {'size_in_bytes': True}, {'size_in_bytes': 65537},
                     {'digest': None}, {'name': 'different'}):
            with self.subTest(edit=edit):
                invalid = {**artifact, **edit}
                reader, catalog_for = Mock(), Mock()
                reader.get.return_value = {'artifacts': [invalid]}
                with self.assertRaises(qualifier.RuntimeFault):
                    qualifier.completed_fixture(reader, self.route, catalog_for)
                self.assertEqual(reader.get.call_count, 1)
                catalog_for.assert_not_called()

    def test_provider_failure_propagates_instead_of_switching_credentials(self):
        reader = Mock()
        reader.get.side_effect = [{'artifacts': [self.artifact('2'), self.artifact('1')]},
                                  qualifier.RuntimeFault('ci_provider_http_401', 503)]
        catalog_for = Mock()
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            qualifier.completed_fixture(reader, self.route, catalog_for)
        self.assertEqual(raised.exception.code, 'ci_provider_http_401')
        self.assertEqual(reader.get.call_count, 2)
        catalog_for.assert_not_called()


class NegativeArtifactQualificationTests(unittest.TestCase):
    """SYNTHETIC local orchestration only; no live provider evidence is claimed."""
    repository = {'provider': 'github', 'instance': 'https://github.com',
                  'native_id': '42', 'path': 'SYNTHETIC/fixture'}
    selector = {'run_id': '123', 'attempt': 2, 'revision': 'a'*40}

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(); self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.evidence = self.root/'SYNTHETIC-evidence'; self.evidence.mkdir()
        (self.evidence/'existing').write_bytes(b'SYNTHETIC retained bytes, not real encrypted evidence')
        self.secret = self.root/'SYNTHETIC-selected-token'
        self.secret.touch(mode=0o600); self.secret.write_text('SYNTHETIC-SELECTED-DO-NOT-LOG')
        self.profile = {'provider': 'github-actions', 'instance': 'https://github.com',
            'native_id': '42', 'path': 'SYNTHETIC/fixture', 'token_file': str(self.secret)}
        self.identity = qualifier.repository_identity(self.repository)[0]
        self.submissions = []
        self.outcomes = {}
        self.app = Mock()
        self.app.evidence = SimpleNamespace(root=self.evidence)
        self.app.prepare_submission.side_effect = lambda kind, identity, payload: deepcopy(payload)
        self.app.handlers = {'SYNTHETIC': 'never executed by this double'}
        def submit(kind, identity, payload, *, idempotency_key, actor):
            row = {'id': idempotency_key, 'kind': kind, 'repository_id': identity,
                   'payload': deepcopy(payload), 'actor': actor}
            self.submissions.append(row)
            return row
        def run(handlers):
            self.assertIs(handlers, self.app.handlers)
            row = self.submissions[-1]
            catalog = {'jobs': [{'id': '7', 'status': 'completed'}],
                       'artifacts': [{'id': '1'}, {'id': '2'}, {'id': '99'}]}
            default = ({'state': 'succeeded', 'error': None, 'result': catalog}
                       if row['kind'] == 'catalog_ci' else {'state': 'failed', 'result': None,
                       'error': 'ci_run_binding_mismatch' if row['id'] == 'negative-wrong-revision' else 'ci_selection_not_found'})
            changed = self.outcomes.get(row['id'], {})
            if isinstance(changed, BaseException): raise changed
            if callable(changed): changed = changed()
            return {**row, **default, **changed}
        self.app.jobs.submit.side_effect = submit
        self.app.jobs.run_one.side_effect = run
        self.registry = Mock()
        def reject(repository, selector):
            self.assertEqual(repository, self.repository)
            self.assertEqual(selector, self.selector)
            raise qualifier.RuntimeFault('ci_provider_http_401', 503)
        self.registry.inspect.side_effect = reject

    def qualify(self):
        def registry(config):
            profile = config[self.identity]
            invalid = Path(profile['token_file'])
            self.assertNotEqual(invalid, self.secret)
            self.assertEqual(stat.S_IMODE(invalid.stat().st_mode), 0o600)
            self.assertEqual(invalid.read_text(), 'SYNTHETIC-NeverLive-not-a-GitHub-credential')
            self.assertEqual({key: value for key, value in profile.items() if key != 'token_file'},
                             {key: value for key, value in self.profile.items() if key != 'token_file'})
            return self.registry
        with patch.object(qualifier, 'CIRegistry', side_effect=registry):
            return qualifier.qualify_negative_reads(self.app, self.repository, self.profile,
                self.selector, '7', '99', 'SYNTHETIC-operator', self.root)

    def test_exact_refusals_use_distinct_revision_actual_catalog_and_private_invalid_credential(self):
        profile, selector = deepcopy(self.profile), deepcopy(self.selector)
        before = qualifier.evidence_snapshot(self.evidence)
        output = io.StringIO()
        with contextlib.redirect_stdout(output): result = self.qualify()
        self.assertEqual(output.getvalue(), '')
        self.assertEqual(result, {'negative_checks': {name: {'rejected': True, 'reason': reason}
            for name, reason in qualifier.NEGATIVE_REASONS.items()}, 'negative_evidence_unchanged': True})
        wrong, catalog, absent = self.submissions
        self.assertNotEqual(wrong['payload']['revision'], selector['revision'])
        self.assertRegex(wrong['payload']['revision'], r'^[a-f0-9]{40}$')
        self.assertEqual(wrong['payload']['artifact_id'], '99')
        self.assertEqual(catalog['payload'], selector)
        self.assertEqual(absent['payload'], {**selector, 'job_id': '7', 'artifact_id': '3'})
        self.assertTrue(all(row['kind'] in ('collect_ci', 'catalog_ci') for row in self.submissions))
        self.assertEqual(self.profile, profile); self.assertEqual(self.selector, selector)
        self.assertEqual(self.secret.read_text(), 'SYNTHETIC-SELECTED-DO-NOT-LOG')
        self.assertFalse((self.root/'SYNTHETIC-NeverLive-invalid-token').exists())
        self.assertEqual(qualifier.evidence_snapshot(self.evidence), before)
        text = json.dumps(result)
        for private in (str(self.root), self.secret.read_text(), profile['instance'], selector['revision']):
            self.assertNotIn(private, text)

    def test_unexpected_success_in_either_negative_job_never_passes(self):
        for key in ('negative-wrong-revision', 'negative-absent-artifact'):
            self.outcomes = {key: {'state': 'succeeded', 'error': None, 'result': {'SYNTHETIC': True}}}
            with self.subTest(key=key), self.assertRaises(qualifier.RuntimeFault) as raised:
                self.qualify()
            self.assertEqual(raised.exception.code, 'github_qualification_negative_unexpected_success')

    def test_wrong_reason_cancellation_unknown_or_partial_capture_never_passes(self):
        cases = ({'error': 'handler_failed'}, {'error': 'ci_provider_http_403'},
                 {'error': 'ci_provider_http_429'}, {'error': 'provider_deadline_exceeded'}, {'state': 'cancelled'},
                 {'state': 'outcome_unknown'}, {'result': {'archive_evidence_id': 'SYNTHETIC'}})
        for changed in cases:
            self.outcomes = {'negative-wrong-revision': changed}
            with self.subTest(changed=changed), self.assertRaises(qualifier.RuntimeFault) as raised:
                self.qualify()
            self.assertEqual(raised.exception.code, 'github_qualification_negative_reason_mismatch')

    def test_wrong_job_result_cannot_stand_in_for_the_requested_negative(self):
        for changed in ({'id': 'SYNTHETIC-other-job'}, {'kind': 'apply_proposal'},
                        {'repository_id': 'SYNTHETIC-other-repository'}):
            self.outcomes = {'negative-wrong-revision': changed}
            with self.subTest(changed=changed), self.assertRaises(qualifier.RuntimeFault) as raised:
                self.qualify()
            self.assertEqual(raised.exception.code, 'github_qualification_negative_execution_invalid')

    def test_catalog_failure_missing_original_selection_or_active_job_refuses(self):
        for changed in ({'state': 'failed'}, {'result': {'jobs': [], 'artifacts': [{'id': '99'}]}},
                        {'result': {'jobs': [{'id': '7', 'status': 'in_progress'}], 'artifacts': [{'id': '99'}]}},
                        {'result': {'jobs': [{'id': '7', 'status': 'completed'}], 'artifacts': []}}):
            self.outcomes = {'negative-actual-catalog': changed}
            with self.subTest(changed=changed), self.assertRaises(qualifier.RuntimeFault) as raised:
                self.qualify()
            self.assertEqual(raised.exception.code, 'github_qualification_negative_catalog_changed')

    def test_only_actual_401_counts_as_invalid_credential_refusal(self):
        for reason in ('ci_provider_http_403', 'ci_provider_http_404', 'ci_provider_http_429',
                       'provider_transport_failed', 'provider_credential_unavailable'):
            self.registry.inspect.side_effect = qualifier.RuntimeFault(reason)
            with self.subTest(reason=reason), self.assertRaises(qualifier.RuntimeFault) as raised:
                self.qualify()
            self.assertEqual(raised.exception.code, 'github_qualification_negative_reason_mismatch')
            self.assertFalse((self.root/'SYNTHETIC-NeverLive-invalid-token').exists())
        self.registry.inspect.side_effect = None
        self.registry.inspect.return_value = {'state': 'SYNTHETIC unexpected success'}
        with self.assertRaises(qualifier.RuntimeFault) as raised: self.qualify()
        self.assertEqual(raised.exception.code, 'github_qualification_negative_unexpected_success')

    def test_unexpected_exceptions_propagate_and_are_sanitized_without_secret_output(self):
        sentinel = 'https://SYNTHETIC-SECRET.invalid/token/DO-NOT-LOG'
        self.outcomes['negative-wrong-revision'] = TimeoutError(sentinel)
        with self.assertRaises(TimeoutError) as raised: self.qualify()
        self.assertEqual(qualifier.failure_summary(raised.exception),
                         {'qualification_status': 'failed', 'reason': 'github_qualification_unexpected_failure'})
        self.outcomes.clear()
        self.registry.inspect.side_effect = RuntimeError(sentinel)
        with self.assertRaises(RuntimeError) as raised: self.qualify()
        self.assertNotIn(sentinel, json.dumps(qualifier.failure_summary(raised.exception)))
        self.assertNotIn(sentinel, json.dumps(qualifier.failure_summary(qualifier.RuntimeFault(sentinel))))
        self.assertFalse((self.root/'SYNTHETIC-NeverLive-invalid-token').exists())

    def test_matching_refusal_with_evidence_side_effect_is_not_a_pass(self):
        def side_effect():
            (self.evidence/'SYNTHETIC-unexpected-receipt').write_bytes(b'must fail qualification')
            return {}
        self.outcomes['negative-absent-artifact'] = side_effect
        with self.assertRaises(qualifier.RuntimeFault) as raised: self.qualify()
        self.assertEqual(raised.exception.code, 'github_qualification_negative_evidence_changed')

    def test_existing_application_registry_and_adapter_emit_exact_reasons_with_gets_only(self):
        """Real adapter/application code over explicit SYN wire data, never a live read."""
        from lib.axiom_runtime.application import RuntimeApplication
        from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
        from lib.axiom_runtime.providers import ProviderHTTPError
        calls = []
        route = 'https://api.github.com/repos/SYNTHETIC/fixture'
        repository = {'id': 42, 'full_name': self.profile['path']}
        run = {'id': 123, 'run_attempt': 2, 'head_sha': self.selector['revision'],
               'repository': repository, 'status': 'completed', 'conclusion': 'success'}
        def request(method, url, *, headers, payload=None):
            self.assertEqual(method, 'GET'); self.assertIsNone(payload)
            calls.append(method)
            if headers['Authorization'] != 'Bearer '+self.secret.read_text():
                raise ProviderHTTPError(401)
            if url == route: return deepcopy(repository)
            if url == route+'/actions/runs/123/attempts/2': return deepcopy(run)
            if url.startswith(route+'/actions/runs/123/attempts/2/jobs?'):
                return {'jobs': [{'id': 7, 'run_id': 123, 'head_sha': run['head_sha'],
                                  'name': 'SYNTHETIC job', 'status': 'completed'}]}
            if url.startswith(route+'/actions/runs/123/artifacts?'):
                return {'artifacts': [{'id': 99, 'name': 'SYNTHETIC artifact', 'expired': False,
                    'workflow_run': {'id': 123, 'repository_id': 42, 'head_sha': run['head_sha']},
                    'digest': 'sha256:'+'d'*64}]}
            raise AssertionError('unexpected SYNTHETIC read route')
        wire = Mock(); wire.request.side_effect = request
        binary = Mock(); binary.download.side_effect = AssertionError('binary download must not occur')
        adapter = GitHubActionsAdapter(wire, binary)
        registry = qualifier.CIRegistry({self.identity: self.profile}, adapters={'github-actions': adapter})
        self.app.jobs.repository.return_value = self.repository
        app = RuntimeApplication(self.app.jobs, None, ci=registry)
        wrong = {**self.selector, 'revision': 'b'*40, 'job_id': '7', 'artifact_id': '99'}
        prepared = app.prepare_submission('collect_ci', self.identity, wrong)
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            app.execute({'kind': 'collect_ci', 'repository_id': self.identity, 'payload': prepared}, lambda: False)
        self.assertEqual(raised.exception.code, qualifier.NEGATIVE_REASONS['wrong_revision'])
        catalog = registry.catalog(self.repository, self.selector)
        self.assertEqual(catalog['artifacts'][0]['job_id'], None)
        self.assertEqual(catalog['ci']['revision_role'], 'unknown')
        absent = {**self.selector, 'job_id': '7', 'artifact_id': '1'}
        self.assertNotIn(absent['artifact_id'], [row['id'] for row in catalog['artifacts']])
        prepared = app.prepare_submission('collect_ci', self.identity, absent)
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            app.execute({'kind': 'collect_ci', 'repository_id': self.identity, 'payload': prepared}, lambda: False)
        self.assertEqual(raised.exception.code, qualifier.NEGATIVE_REASONS['absent_artifact'])
        invalid = self.root/'SYNTHETIC-other-invalid-token'; invalid.touch(mode=0o600)
        invalid.write_text('SYNTHETIC-NeverLive-invalid')
        invalid_registry = qualifier.CIRegistry({self.identity: {**self.profile, 'token_file': str(invalid)}},
                                               adapters={'github-actions': adapter})
        prepared = app.prepare_submission('inspect_ci', self.identity, self.selector)
        with self.assertRaises(qualifier.RuntimeFault) as raised:
            invalid_registry.inspect(self.repository, prepared)
        self.assertEqual(raised.exception.code, qualifier.NEGATIVE_REASONS['invalid_credential'])
        binary.download.assert_not_called()
        self.assertTrue(calls); self.assertEqual(set(calls), {'GET'})


if __name__ == '__main__':
    unittest.main()
