"""Completed public fixtures retain actual provider identity and bounded selection."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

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


if __name__ == '__main__':
    unittest.main()
