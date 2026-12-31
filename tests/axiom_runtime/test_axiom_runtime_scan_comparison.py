"""Synthetic O19 scan history via real capture, assessment and local SQLite reads."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch

import test_axiom_runtime_measured_jobs as jobs
from lib.axiom_runtime import measured_action, measured_case
from lib.axiom_runtime.contracts import RuntimeFault


def _capture(fixture, run_id, minute, *, clean):
    """Vary the single-run Wire fixture before any original is captured or assessed."""
    legacy = jobs.fixture.legacy_fixture.MeasuredL1Tests
    setup, request, submit = legacy.setUp, jobs.Wire.request, fixture.run_job

    def originals(source):
        setup(source)
        source.run.update(id=run_id, workflow_id=359811014, head_repository=deepcopy(source.run['repository']),
                          created_at=f'2026-09-16T10:{minute:02}:00Z', updated_at=f'2026-09-16T10:{minute:02}:59Z')
        source.context['run_id'] = str(run_id)
        for artifact in [source.report_artifact, *(item for _, item in source.bundles.values())]:
            artifact['id'] += run_id * 100
            artifact['workflow_run']['id'] = run_id
        for group, (files, _) in source.bundles.items():
            if clean and group.startswith('image-'):
                scan = json.loads(files['vulnerabilities.json'])
                scan['Results'][0]['Vulnerabilities'] = []
                source.change(group, 'vulnerabilities.json', scan)
            source.seal(group)
        if clean:
            source.report['vulnerability_severities'] = {}
        runtime = json.loads(source.bundles['runtime'][0]['deployment.json'])
        source.change('runtime', 'deployment.json', dict(runtime, run_id=str(run_id)))
        platform = json.loads(source.bundles['platform'][0]['run.json'])
        platform['data']['id'] = run_id
        source.change('platform', 'run.json', platform)

    def wire(w, method, url, **kwargs):
        # Wire routes its synthetic run through /42/. Keep returned provider facts
        # and selectors bound to the run whose original bytes are being collected.
        result = request(w, method, url.replace(f'/actions/runs/{run_id}/', '/actions/runs/42/'), **kwargs)
        if url.endswith('/attempts/1'):
            result['html_url'] = result['html_url'].rsplit('/', 1)[0] + '/' + str(run_id)
        elif '/attempts/1/jobs' in url:
            result['jobs'][0]['run_id'] = run_id
        return result

    def selected(kind, payload):
        if 'run_id' in payload:
            payload = dict(payload, run_id=str(run_id))
        return submit(kind, payload)

    with patch.object(legacy, 'setUp', originals), patch.object(jobs.Wire, 'request', wire), \
            patch.object(fixture, 'run_job', selected):
        return submit('assess_measured', fixture.captured())


class ScanComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = jobs.MeasuredJobsTests()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        cls.first = _capture(fixture, 42, 0, clean=False)
        cls.zero = _capture(fixture, 43, 2, clean=True)
        cls.later = _capture(fixture, 44, 4, clean=False)
        cls.app, cls.repo, cls.config = fixture.app, fixture.repo, fixture.config

    def setUp(self):
        for replacement in (patch.object(measured_case, 'REPOSITORY_ID', 9),
                            patch.object(jobs.Wire, 'request', side_effect=AssertionError('provider read')),
                            patch.object(jobs.Wire, 'download_to', side_effect=AssertionError('download')),
                            patch('socket.socket.connect', side_effect=AssertionError('network'))):
            replacement.start()
            self.addCleanup(replacement.stop)

    def compare(self, previous, current, subject='operator'):
        return measured_case.compare_scans(self.app, self.repo, current['id'], subject=subject,
                                           previous_job_id=previous['id'])

    def check_result(self, result, previous, current, relation):
        self.assertEqual('axiom-v2.1-measured-scan-comparison/1', result['profile'])
        self.assertEqual(relation, result['relation'])
        for key in ('official_state', 'action_authorized', 'closure_authorized',
                    'reopening_authorized', 'risk_acceptance', 'blocking_authorized'):
            self.assertIs(False, result[key])
        for side, job in (('previous', previous), ('current', current)):
            row = result[side]
            assessment = job['result']['assessment']['measured_result']
            self.assertEqual(job['id'], row['assessment_job_id'])
            self.assertEqual(assessment['result_digest'], row['assessment_digest'])
            self.assertEqual(assessment['measured_assessment']['run'], row['run'])
            self.assertEqual('measured' if job is self.zero else 'findings', row['assessment'])
            self.assertEqual(0 if job is self.zero else 5, row['image_entries'])
            self.assertEqual(0, row['dependency_entries'])
            self.assertEqual(6, row['required_scan_refs'])

    def test_findings_zero_and_return_are_read_only(self):
        receipts = sorted(self.app.originals.receipt_ids(self.repo))
        jobs_before = self.app.jobs.list_jobs(self.repo)
        for previous, current, relation in ((self.first, self.zero, 'findings_to_zero'),
                                            (self.zero, self.later, 'zero_to_findings'),
                                            (self.first, self.later, 'findings_in_both')):
            with self.subTest(relation=relation):
                self.check_result(self.compare(previous, current), previous, current, relation)
        self.assertEqual(receipts, sorted(self.app.originals.receipt_ids(self.repo)))
        self.assertEqual(jobs_before, self.app.jobs.list_jobs(self.repo))

    def test_zero_never_becomes_a_case_or_action(self):
        for prepare in (measured_case.prepare_case, measured_action.prepare_action):
            with self.subTest(prepare=prepare.__name__), self.assertRaises(RuntimeFault):
                prepare(self.app, self.repo, self.zero['id'], subject='operator')
        draft = measured_case.prepare_case(self.app, self.repo, self.first['id'], subject='operator')
        self.assertEqual('findings', draft['assessment'])
        self.assertIs(False, draft['action_authorized'])

    def test_comparison_requires_grant_and_distinct_ordered_runs(self):
        with patch.object(self.app.jobs, 'get', side_effect=AssertionError('unauthorized read')):
            with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                self.compare(self.first, self.zero, subject='unassigned')
        for previous in (self.zero, self.later):
            with self.assertRaises(RuntimeFault):
                self.compare(previous, self.zero)

    def test_cli_reopens_both_jobs_and_rechecks_grant(self):
        import axiom_runtime
        args = ['compare-measured-scans', '--config', 'synthetic', '--repository-id', self.repo,
                '--subject', 'operator', '--job-id', self.later['id'], '--compare-measured-job-id', self.zero['id']]
        config, stream = deepcopy(self.config), io.StringIO()
        with patch('lib.axiom_runtime.bootstrap.load_config', return_value=config), redirect_stdout(stream):
            self.assertEqual(0, axiom_runtime.main(args))
            config['oidc']['grants'].clear()
            with self.assertRaises(RuntimeFault):
                axiom_runtime.main(args)
        self.check_result(json.loads(stream.getvalue()), self.zero, self.later, 'zero_to_findings')
