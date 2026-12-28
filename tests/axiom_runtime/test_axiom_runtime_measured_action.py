"""Synthetic O19 review requests through real durable jobs and read-only adapters."""
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import test_axiom_runtime_measured_jobs as jobs
from test_axiom_runtime_joined_measured_jobs import history_source
from lib.axiom_runtime import assurance_history, assurance_links
from lib.axiom_runtime import measured_action as action, measured_case as case
from lib.axiom_runtime.contracts import RuntimeFault
from lib.governance_lifecycle.contracts import canonical_digest, finding_id
from lib.governance_lifecycle.measured_action import review_request


class MeasuredActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = jobs.MeasuredJobsTests()
        cls.addClassCleanup(f.doCleanups)
        f.setUp()
        cls.fixture = f
        cls.app, cls.repo = f.app, f.repo
        cls.at = datetime.now(timezone.utc).replace(microsecond=0)
        make = jobs.fixture.fixture

        def timed_fixture(**kwargs):
            inputs, context, legacy = make(**kwargs)
            legacy.run.update(workflow_id=359811014, head_repository=deepcopy(legacy.run['repository']),
                              created_at=cls.instant(-120), updated_at=cls.instant(-20))
            for group, (files, _) in legacy.bundles.items():
                if group == 'source' or group.startswith('image-'):
                    manifest = json.loads(files['manifest.json'])
                    manifest['context']['observed_at'] = cls.instant(-60)
                    files['manifest.json'] = json.dumps(manifest).encode()
            return inputs, context, legacy

        cutoff = history_source(f)
        with patch.object(jobs.fixture, 'fixture', timed_fixture):
            captured = f.captured()
            cls.previous = f.run_job('assess_measured', captured)
            cls.job = f.run_job('assess_measured', captured)
            cls.joined = f.run_job('assess_measured', {
                **captured, 'profile': assurance_links.MEASURED, 'history_capture_job_id': cutoff['id'],
                'proof_jobs': {}, 'producer_context_jobs': {}})
        cls.wire = f.wire
        with patch.object(case, 'REPOSITORY_ID', 9):
            cls.verified = case._verified_case(f.app, f.repo, cls.job['id'], subject='operator')

    @classmethod
    def instant(cls, seconds):
        return (cls.at + timedelta(seconds=seconds)).isoformat().replace('+00:00', 'Z')

    def setUp(self):
        self.calls = []
        self.mutate = lambda path, data: None
        original = self.wire.request

        def wire(method, url, **kwargs):
            self.assertEqual('GET', method)
            self.assertEqual('Bearer ' + self.wire.token, kwargs['headers']['Authorization'])
            path = urlsplit(url).path.split(self.fixture.repository['path'])[1]
            self.calls.append(path)
            if path == '/git/ref/heads/main':
                result = {'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': 'a' * 40}}
            elif path == '/actions/workflows/359811014/runs':
                self.assertEqual('branch=main&event=push&per_page=1', urlsplit(url).query)
                result = {'workflow_runs': [deepcopy(self.wire.legacy.run)]}
            else:
                result = original(method, url, **kwargs)
            self.mutate(path, result)
            return result

        for replacement in (patch.object(self.wire, 'request', wire), patch.object(case, 'REPOSITORY_ID', 9)):
            replacement.start()
            self.addCleanup(replacement.stop)

    def prepare(self, **kwargs):
        return action.prepare_action(self.app, self.repo, self.job['id'], subject='operator', **kwargs)

    def test_joined_case_binds_published_result_without_transferring_authority(self):
        job = self.joined
        draft = case.prepare_case(self.app, self.repo, job['id'], subject='operator')
        self.assertEqual([], self.calls)
        self.assertEqual(job['id'], draft['assessment_job_id'])
        self.assertEqual(job['result']['assessment']['measured_result']['result_digest'],
                         draft['assessment_digest'])
        result = action.prepare_action(self.app, self.repo, job['id'], subject='operator',
                                       compare_job_id=self.job['id'])
        request = result['request']
        self.assertEqual(draft, request['body']['case'])
        self.assertEqual('same_delivery', request['body']['comparison']['relation'])
        self.assertEqual('report_only', request['enforcement'])
        self.assertEqual('absent', request['consent'])
        self.assertEqual('unverified', request['producer_provenance'])
        self.assertFalse(request['action_authorized'])

    def test_joined_and_plain_assessment_of_same_run_are_not_successive_scans(self):
        with self.assertRaisesRegex(RuntimeFault, 'order_unconfirmed'):
            case.compare_scans(self.app, self.repo, self.joined['id'], subject='operator',
                               previous_job_id=self.job['id'])
        self.assertEqual([], self.calls)

    def test_joined_case_requires_history_before_provider_reads(self):
        lookup = assurance_history.find_publication

        def without_assessment(view, job_id):
            return None if job_id == self.joined['id'] else lookup(view, job_id)

        with patch.object(assurance_history, 'find_publication', without_assessment):
            with self.assertRaisesRegex(RuntimeFault, 'historical_publication_missing'):
                action.prepare_action(self.app, self.repo, self.joined['id'], subject='operator')
        self.assertEqual([], self.calls)

    def test_joined_case_rejects_replaced_result(self):
        replaced = deepcopy(self.joined)
        replaced['result'] = self.job['result']
        parent = case.measured_jobs._parent

        def substitute(app, repo, job_id, kind):
            return replaced if job_id == replaced['id'] else parent(app, repo, job_id, kind)

        with patch.object(case.measured_jobs, '_parent', substitute):
            with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
                case.prepare_case(self.app, self.repo, self.joined['id'], subject='operator')
        self.assertEqual([], self.calls)

    def test_operator_cli_rechecks_bound_request_without_writes_or_authority(self):
        import axiom_runtime
        before = sorted(self.app.originals.receipt_ids(self.repo))
        first = self.prepare()
        output = io.StringIO()
        with patch('lib.axiom_runtime.bootstrap.load_config', return_value=self.fixture.config), patch(
                'lib.axiom_runtime.bootstrap.create_runtime', return_value=nullcontext(self.app)), redirect_stdout(output):
            self.assertEqual(0, axiom_runtime.main(['prepare-measured-action', '--config', 'synthetic',
                '--repository-id', self.repo, '--subject', 'operator', '--job-id', self.job['id'],
                '--expected-request-digest', first['request_digest']]))
        second = json.loads(output.getvalue())
        self.assertEqual(first['request'], second['request'])
        self.assertEqual(4, self.calls.count('/git/ref/heads/main'))
        self.assertEqual(4, self.calls.count('/actions/workflows/359811014/runs'))
        request = second['request']
        self.assertEqual('absent', request['consent'])
        self.assertEqual('unverified', request['producer_provenance'])
        self.assertEqual('DSCB-L1-REQ-010', request['finding']['key']['rule_id'])
        self.assertEqual(6, len(request['body']['manifest_times']))
        self.assertEqual('report_only', request['enforcement'])
        self.assertFalse(any(request[k] for k in ('action_authorized', 'closure_authorized',
                         'blocking_authorized', 'official_state', 'latest_eligible', 'risk_acceptance')))
        self.assertNotIn(self.wire.token, output.getvalue())
        self.assertEqual(before, sorted(self.app.originals.receipt_ids(self.repo)))

    def test_operator_cli_compares_two_real_jobs_and_binds_the_review(self):
        import axiom_runtime
        previous_id = self.previous['id']
        before = sorted(self.app.originals.receipt_ids(self.repo))
        single = self.prepare()
        compared = self.prepare(compare_job_id=previous_id)
        request = compared['request']
        self.assertEqual('axiom-v2.1-measured-action-request/2', request['profile'])
        self.assertEqual('1', request['finding']['fingerprint_version'])
        self.assertEqual('finding:edcf28279c42746541b28c2c10d5da24e80b9a6016c86b5a397635de06be8a01',
                         request['finding']['finding_id'])
        body = request['body']
        self.assertEqual('same_delivery', body['comparison']['relation'])
        self.assertTrue(body['comparison']['historical_only'])
        self.assertEqual(body['delivery'], body['comparison']['delivery'])
        self.assertEqual(previous_id, body['comparison']['assessment_job_id'])
        self.assertEqual(self.previous['result']['assessment']['measured_result']['result_digest'],
                         body['comparison']['assessment_digest'])
        self.assertNotEqual(single['request_digest'], compared['request_digest'])
        with self.assertRaisesRegex(RuntimeFault, 'request_changed'):
            self.prepare(expected_digest=compared['request_digest'])
        out = io.StringIO()
        with patch('lib.axiom_runtime.bootstrap.load_config', return_value=self.fixture.config), patch(
                'lib.axiom_runtime.bootstrap.create_runtime', return_value=nullcontext(self.app)), redirect_stdout(out):
            self.assertEqual(0, axiom_runtime.main(['prepare-measured-action', '--config', 'synthetic',
                '--repository-id', self.repo, '--job-id', self.job['id'], '--subject', 'operator',
                '--compare-measured-job-id', previous_id, '--expected-request-digest', compared['request_digest']]))
        self.assertEqual(request, json.loads(out.getvalue())['request'])
        self.assertEqual(before, sorted(self.app.originals.receipt_ids(self.repo)))
        self.assertEqual(self.previous['result'], self.app.jobs.get(previous_id)['result'])

    def test_different_run_keeps_finding_but_not_delivery_or_request(self):
        draft = deepcopy(self.verified[0])
        older = deepcopy(draft)
        older['run']['id'] = '41'
        older['assessment_job_id'] = self.previous['id']
        times = dict.fromkeys(draft['evidence'], self.instant(-60))
        result = review_request(draft, times, previous=older, observed_at=self.instant(0), provider_digest='a' * 128)
        request = result['request']
        body = request['body']
        self.assertEqual('different_run', body['comparison']['relation'])
        self.assertNotEqual(body['delivery']['delivery_key'], body['comparison']['delivery']['delivery_key'])
        self.assertEqual(self.prepare()['request']['finding'], request['finding'])
        self.assertFalse(request['closure_authorized'])
        draft['run'].clear()
        times.clear()
        self.assertEqual(result['request_digest'], canonical_digest(request))

    def test_conflicting_redelivery_and_foreign_producer_are_refused(self):
        for field in ('commit', 'evidence_binding', 'evidence', 'workflow_id', 'repository_native_id', 'repository'):
            other = deepcopy(self.verified[0])
            other['assessment_job_id'] = self.previous['id']
            if field == 'commit':
                other['run']['commit'] = 'b' * 40
            elif field == 'evidence':
                next(iter(other[field].values()))['sha256'] = '0' * 64
            elif field == 'repository':
                other[field] = other[field].lower()
            elif field == 'evidence_binding':
                other[field] = '0' * 64
            else:
                other[field] += 1
            error = 'delivery_conflict' if field in ('commit', 'evidence_binding', 'evidence') else 'input_invalid'
            with self.subTest(field=field), patch.object(case, 'prepare_case', return_value=other), \
                    self.assertRaisesRegex(RuntimeFault, error):
                self.prepare(compare_job_id=self.previous['id'])

    def test_no_self_comparison_wrong_job_or_legacy_digest(self):
        for job_id in ('', self.job['id'], self.job['payload']['run_facts_job_id']):
            with self.subTest(job_id=job_id), self.assertRaises(RuntimeFault):
                self.prepare(compare_job_id=job_id)
        self.assertFalse(self.calls)
        old = self.prepare()['request']
        old['profile'] = 'axiom-v2.1-measured-action-request/1'
        old['body'].pop('comparison')
        old['body'].pop('delivery')
        key = old['finding']['key']
        key.pop('finding_type')
        key['repository_id'] = old['body']['case']['repository']
        old['finding'] = {'key': key, 'finding_id': finding_id(key)}
        with self.assertRaisesRegex(RuntimeFault, 'request_changed'):
            self.prepare(expected_digest=canonical_digest(old))

    def test_superseded_attempt_changed_main_and_catalog_are_rejected(self):
        for suffix, change in (
                ('/runs', lambda x: x['workflow_runs'][0].update(run_attempt=2)),
                ('/runs', lambda x: x['workflow_runs'][0].update(run_attempt=True)),
                ('/runs', lambda x: x['workflow_runs'][0]['head_repository'].update(id=7)),
                ('/runs', lambda x: x.update(workflow_runs=[])),
                ('/heads/main', lambda x: x.update(ref='refs/heads/other')),
                ('/heads/main', lambda x: x['object'].update(sha='b' * 40)),
                ('/heads/main', lambda x: x['object'].update(type='tag')),
                ('/artifacts', lambda x: x['artifacts'][1].update(expired=True)),
                ('/jobs', lambda x: x['jobs'][0].update(name='changed'))):
            self.calls.clear()
            def mutate(path, row):
                if path.endswith(suffix) and (suffix in ('/jobs', '/artifacts') or self.calls.count(path) == 2):
                    change(row)
            self.mutate = mutate
            with self.subTest(suffix=suffix), self.assertRaises(RuntimeFault):
                action._current_source(self.app, self.repo, self.verified[0], self.verified[2], lambda: False)

    def test_preview_includes_both_run_boundaries_with_equivalent_offsets(self):
        draft = deepcopy(self.verified[0])
        draft['run'].update(created_at='2026-09-16T10:00:00.0000001Z', updated_at='2026-09-16T10:01:00Z')
        times = dict.fromkeys(draft['evidence'], '2026-09-16T12:00:00.00000010+02:00')
        times['source/dependency-audit.json'] = '2026-09-16T05:01:00-05:00'
        result = review_request(draft, times, observed_at='2026-09-17T10:00:00.0000001Z',
                                provider_digest='a' * 128)
        self.assertEqual('pass', result['scan_freshness'])
        self.assertEqual(times, result['request']['body']['manifest_times'])
        self.assertEqual('absent', result['request']['consent'])
        self.assertFalse(result['request']['action_authorized'])

    def test_preview_rejects_malformed_and_out_of_run_clocks_before_provider_access(self):
        draft, job, facts = deepcopy(self.verified)
        draft['run'].update(created_at='2026-09-16T10:00:00.0000001Z', updated_at='2026-09-16T10:01:00Z')
        observed = '2026-09-16T10:05:00Z'
        for ref in ('source/dependency-audit.json', 'image-query-api/vulnerabilities.json'):
            manifest = job['payload']['originals'][ref.split('/')[0] + '/manifest.json']
            for value in ('2026-09-16T10:01Z', '2026-09-16T11:00:30+00:60', '2026-09-16T10:00:00Z',
                          '2026-09-16T12:01:00.0000001+02:00'):
                def read_clock(app, repo, role, check):
                    return {'context': {'observed_at': value if role == manifest else '2026-09-16T10:00:30Z'}}

                with self.subTest(ref=ref, value=value), \
                        patch.object(case, '_verified_case', return_value=(draft, job, facts)), \
                        patch.object(action.measured_jobs, '_read_fact', read_clock), \
                        patch.object(action, '_now', return_value=observed), \
                        patch.object(action, '_current_source', return_value='a' * 128) as provider:
                    with self.assertRaises(RuntimeFault) as raised:
                        self.prepare()
                    self.assertEqual('measured_action_input_invalid', raised.exception.code)
                    provider.assert_not_called()
        self.assertEqual([], self.calls)

    def test_preview_rejects_ambiguous_run_and_observation_clocks(self):
        draft = deepcopy(self.verified[0])
        times = dict.fromkeys(draft['evidence'], '2026-09-16T10:00:30Z')
        for start, end, at in (
                ('2026-09-16T10:00Z', '2026-09-16T10:01:00Z', '2026-09-16T10:02:00Z'),
                ('2026-09-16T10:00:00Z', '2026-09-16T11:01:00+00:60', '2026-09-16T10:02:00Z'),
                ('2026-09-16T10:00:00Z', '2026-09-16T10:01:00Z', '2026-09-16T10:02Z'),
                ('2026-09-16T10:00:00Z', '2026-09-16T10:01:00.0000001Z', '2026-09-16T10:01:00Z')):
            draft['run'].update(created_at=start, updated_at=end)
            with self.subTest(start=start, end=end, at=at), self.assertRaisesRegex(ValueError, 'Invalid scan timeline'):
                review_request(draft, times, observed_at=at, provider_digest='a' * 128)

    def test_every_manifest_clock_must_be_current(self):
        draft = self.verified[0]
        times = dict.fromkeys(draft['evidence'], self.instant(-60))
        def evaluate(at):
            return review_request(draft, times, observed_at=at, provider_digest='a' * 128)
        self.assertEqual('pass', evaluate(self.instant(86340))['scan_freshness'])
        with self.assertRaises(ValueError):
            evaluate(self.instant(86340.000001))
        for ref in times:
            for value in (None, 'invalid', self.instant(-121), self.instant(-19), self.instant(1)):
                times[ref] = value
                with self.subTest(ref=ref, value=value), self.assertRaises(ValueError):
                    evaluate(self.instant(0))
            times[ref] = self.instant(-60)

    def test_revocation_expiry_and_request_mismatch_fail_closed(self):
        revoked = deepcopy(self.fixture.config)
        revoked['oidc']['grants'].clear()
        with patch.object(case, '_verified_case', return_value=self.verified):
            with patch.object(action, '_now', return_value=self.instant(86400)), self.assertRaises(RuntimeFault):
                self.prepare()
            self.assertFalse(self.calls)
            with self.assertRaisesRegex(RuntimeFault, 'request_changed'):
                self.prepare(expected_digest='changed')
            with patch.object(self.app, 'operator_configuration', side_effect=[self.fixture.config, revoked]):
                with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'):
                    self.prepare()
            with patch.object(action, '_now', side_effect=[self.instant(0), self.instant(86400)]):
                with self.assertRaises(RuntimeFault):
                    self.prepare()
