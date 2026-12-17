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
from lib.axiom_runtime import measured_action as action, measured_case as case
from lib.axiom_runtime.contracts import RuntimeFault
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

        with patch.object(jobs.fixture, 'fixture', timed_fixture):
            cls.job = f.run_job('assess_measured', f.captured())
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
