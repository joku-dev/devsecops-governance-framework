"""Synthetic O19 diagnostics using the full durable capture and assessment path."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import Mock, patch

import test_axiom_runtime_measured_jobs as jobs
from lib.axiom_runtime import measured_case as case
from lib.axiom_runtime.contracts import RuntimeFault
from lib.governance_lifecycle.measured_case import scan_case, scan_summary


class MeasuredCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Both durable jobs share one private runtime. All case reads are non-mutating.
        fixture = jobs.MeasuredJobsTests()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        request = jobs.Wire.request

        def observed(wire, method, url, **kwargs):
            result = request(wire, method, url, **kwargs)
            if url.endswith('/attempts/1'):
                result['head_repository'] = deepcopy(result['repository'])
                result['workflow_id'] = 359811014
            return result

        with patch.object(jobs.Wire, 'request', observed):
            cls.selected = fixture.run_job('assess_measured', fixture.captured())
            cls.full = fixture.run_job('assess_measured', fixture.captured(full=True))
        cls.app, cls.repo, cls.config = fixture.app, fixture.repo, fixture.config
        cls.wire = fixture.wire
        _, _, cls.facts, _ = case.measured_jobs._fact_parent(
            cls.app, cls.repo, cls.selected['payload']['run_facts_job_id'],
            case.provider_fact_jobs.CI_KIND, lambda: False, read=True)

    def read(self, job):
        with patch.object(case, 'REPOSITORY_ID', 9):
            return case.prepare_case(self.app, self.repo, job['id'], subject='operator')

    def test_control_draft_is_read_only_and_does_not_transfer_trust(self):
        job = self.selected
        before = sorted(self.app.originals.receipt_ids(self.repo))
        calls = list(self.wire.requests)
        result = self.read(job)
        self.assertEqual('DSCB-L1-REQ-010', result['control_id'])
        self.assertEqual('findings', result['assessment'])
        self.assertEqual(6, len(result['evidence']))
        self.assertEqual(5, result['image_scan_entries_by_severity']['HIGH'])
        self.assertEqual('unverified', result['producer_provenance'])
        self.assertEqual('not_evaluated', result['historical_freshness']['result'])
        self.assertEqual('not_evaluated', result['current_freshness'])
        self.assertFalse(any(result[k] for k in ('official_state', 'action_authorized',
                                               'blocking_authorized', 'closure_authorized', 'risk_acceptance')))
        self.assertEqual(before, sorted(self.app.originals.receipt_ids(self.repo)))
        self.assertEqual(calls, self.wire.requests)
        self.assertEqual(job['result'], self.app.jobs.get(job['id'])['result'])

    def test_wrong_consumer_or_absent_grant_fails_before_job_lookup(self):
        with patch.object(self.app.jobs, 'get', side_effect=AssertionError):
            for subject in ('operator', 'unassigned'):
                with self.assertRaises(RuntimeFault):
                    case.prepare_case(self.app, self.repo, 'unknown', subject=subject)

    def test_wrong_missing_or_foreign_producer_is_refused(self):
        for field, value in (('workflow_id', 1), ('workflow_id', None), ('head_repository', {'id': 8}),
                             ('run_attempt', True), ('run_attempt', 1.0), ('run_attempt', 2), ('head_sha', 'b' * 40), ('head_branch', 'other')):
            facts = deepcopy(self.facts)
            if value is None:
                del facts['run'][field]
            else:
                facts['run'][field] = value
            with self.subTest(field=field, value=value), patch.object(case, 'REPOSITORY_ID', 9):
                with self.assertRaises(ValueError):
                    case._project(self.selected, facts)

    def test_revoked_during_read(self):
        revoked = deepcopy(self.config)
        revoked['oidc']['grants'].clear()
        with patch.object(self.app, 'operator_configuration', side_effect=[self.config, revoked]):
            with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                self.read(self.selected)

    def test_unavailable_original_stops_draft(self):
        job = self.selected
        with patch.object(self.app.originals, 'verify_closure', side_effect=RuntimeFault('original_unavailable', 409)):
            with self.assertRaisesRegex(RuntimeFault, 'original_unavailable'):
                self.read(job)

    def test_result_replacement_and_contradiction_refused(self):
        job = self.selected
        altered = deepcopy(job)
        data = altered['result']['assessment']['measured_result']
        data['measured_assessment']['controls'][9]['assessment'] = 'measured'
        with self.assertRaises(ValueError):
            scan_case(data)
        get = self.app.jobs.get
        with patch.object(self.app.jobs, 'get', side_effect=lambda jid: altered if jid == job['id'] else get(jid)):
            with self.assertRaisesRegex(RuntimeFault, 'historical_result_binding_mismatch'):
                self.read(job)

    def test_cli_reopens_full_assessment_and_checks_current_grant(self):
        import axiom_runtime
        job = self.full
        config = deepcopy(self.config)
        stream = io.StringIO()
        with patch.object(case, 'REPOSITORY_ID', 9), patch(
                'lib.axiom_runtime.bootstrap.load_config', return_value=config), redirect_stdout(stream):
            args = ['prepare-measured-case', '--config', 'synthetic', '--repository-id', self.repo,
                    '--subject', 'operator', '--job-id', job['id']]
            self.assertEqual(0, axiom_runtime.main(args))
            config['oidc']['grants'].clear()
            with self.assertRaises(RuntimeFault):
                axiom_runtime.main(args)
        result = json.loads(stream.getvalue())
        self.assertEqual('container_verified', result['scope'])
        self.assertEqual(job['id'], result['assessment_job_id'])
        self.assertNotIn(self.wire.token, stream.getvalue())

    def test_compare_rejects_mismatched_times_and_partial_or_non_integral_counts(self):
        for key in ('created_at', 'updated_at'):
            facts = deepcopy(self.facts)
            facts['run'][key] = '2026-01-01T10:00:00Z'
            with patch.object(case, 'REPOSITORY_ID', 9), self.assertRaisesRegex(RuntimeFault, 'producer_mismatch'):
                case._project(self.selected, facts, comparison=True)
        for group, key, value in (('dependency_inventory', 'execution_ok', False),
                                  ('dependency_inventory', 'vulnerability_count', False),
                                  ('dependency_inventory', 'vulnerability_count', -1),
                                  ('vulnerability_counts', 'INFO', None),
                                  ('vulnerability_counts', 'LOW', 0.0)):
            assessment = deepcopy(self.selected['result']['assessment']['measured_result'])
            bucket = assessment['measured_assessment']['observations'][group]
            if value is None:
                del bucket[key]
            else:
                bucket[key] = value
            with self.subTest(key=key, value=value), self.assertRaises((ValueError, case.ValidationError)):
                scan_summary(assessment)


class ComparisonBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock(spec=['jobs', 'operator_configuration', 'assert_operating_lease'])
        self.app.jobs.get.side_effect = lambda name: {'id': name}
        self.left = dict(id='7', created_at='2026-01-01T00:00:00Z', updated_at='2026-01-01T00:00:01.0000001Z')
        self.right = dict(id='8', created_at='2026-01-01T01:00:01.0000002+01:00', updated_at='2026-01-01T00:00:02Z')

    def compare(self):
        rows = [({'assessment': 'measured', 'run': run}, {'id': key}, {})
                for key, run in (('a', self.left), ('b', self.right))]
        with patch.object(case, '_verified_case', side_effect=rows):
            return case.compare_scans(self.app, 'repo', 'b', previous_job_id='a', subject='operator')

    def test_submicrosecond_order_and_unchanged_selection(self):
        with patch.object(case, 'require_operator') as grant:
            self.assertEqual('zero_in_both', self.compare()['relation'])
            grant.assert_called_once()
            self.app.assert_operating_lease.assert_called_once()
            self.app.jobs.get.side_effect = lambda name: {'id': name, 'changed': True}
            with self.assertRaisesRegex(RuntimeFault, 'selection_changed'):
                self.compare()

    def test_equal_reversed_incomplete_overlapping_or_same_run_rejected(self):
        for key, value in (('created_at', '2026-01-01T01:00:01.00000010+01:00'),
                           ('created_at', '2026-01-01T00:00:01Z'), ('created_at', None),
                           ('updated_at', '2026-01-01T00:00:00Z'), ('id', self.left['id'])):
            with self.subTest(key=key, value=value), patch.dict(self.right, {key: value}):
                with self.assertRaisesRegex(RuntimeFault, 'order_unconfirmed'):
                    self.compare()

    def test_comparison_options_are_scoped_before_opening_a_runtime(self):
        import axiom_runtime
        for args in (['compare-measured-scans'],
                     ['prepare-measured-case', '--compare-measured-job-id', 'a'],
                     ['compare-measured-scans', '--compare-measured-job-id', 'a', '--expected-request-digest', 'x']):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                axiom_runtime.main(args)
            self.assertEqual(2, exc.exception.code)
