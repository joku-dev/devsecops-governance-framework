"""Real durable synthetic O19 fixture; mocked cases test only HTTP boundaries."""
from copy import deepcopy
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'tests/axiom_runtime'))
import test_axiom_runtime_measured_case as fixture
from test_runtime_api import SigningFixture, request
from axiom_control_center.runtime_api import create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
from axiom_control_center.measured_case_view import project
from lib.axiom_runtime import measured_case
from lib.axiom_runtime.contracts import RuntimeFault


class MeasuredCaseApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stored = fixture.jobs.MeasuredJobsTests()
        cls.addClassCleanup(stored.doCleanups)
        stored.setUp()
        original = fixture.jobs.Wire.request
        def observed(wire, method, url, **kwargs):
            value = original(wire, method, url, **kwargs)
            if url.endswith('/attempts/1'):
                value['head_repository'] = deepcopy(value['repository'])
                value['workflow_id'] = 359811014
            return value
        with patch.object(fixture.jobs.Wire, 'request', observed):
            cls.selected = stored.run_job('assess_measured', stored.captured())
        cls.app, cls.repo, cls.config, cls.wire = stored.app, stored.repo, stored.config, stored.wire
        cls.signing = SigningFixture()

    def setUp(self):
        self.policy = AccessPolicy({'operator': {self.repo: ['operator']},
            'viewer': {self.repo: ['viewer']}, 'service': {self.repo: ['operator']}}, service_subjects=['service'])
        self.verifier = JwtAccessVerifier(issuer='https://identity.example', audience='axiom-runtime',
            jwks_url='https://identity.example/keys', policy=self.policy, jwks_loader=self.signing.jwks)
        self.web = FastAPI()
        self.web.include_router(create_runtime_api(self.app.jobs, self.verifier, application=self.app))
        self.path = '/jobs/'+self.selected['id']+'/measured-case'

    def get(self, subject='operator', path=None, method='GET'):
        return request(self.web, path or self.path, method=method, token=self.signing.token(subject=subject, issuer='https://identity.example'))

    def test_real_stored_case_is_small_read_only_and_no_provider_call(self):
        before = self.app.jobs.get(self.selected['id'])
        events = self.app.jobs.events(self.selected['id'])
        originals = sorted(self.app.originals.receipt_ids(self.repo))
        calls = list(self.wire.requests)
        with patch.object(measured_case, 'REPOSITORY_ID', 9):
            response = self.get()
        self.assertEqual(response.status_code, 200, response.text)
        value = response.json()
        self.assertEqual(value['profile'], 'axiom-measured-case-summary-v1')
        self.assertEqual(value['job_id'], self.selected['id'])
        self.assertEqual(value['repository_id'], self.repo)
        self.assertEqual(value['required_scan_refs'], 6)
        self.assertEqual(value['recorded_freshness']['result'], 'not_evaluated')
        self.assertEqual(value['current_freshness'], 'not_evaluated')
        self.assertLess(len(response.content), 2048)
        self.assertNotRegex(response.text, '/Users/|token|consent|role_binding|source/dependency|image-')
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(originals, sorted(self.app.originals.receipt_ids(self.repo)))
        self.assertEqual(calls, self.wire.requests)
        self.assertEqual(before, self.app.jobs.get(self.selected['id']))
        self.assertEqual(events, self.app.jobs.events(self.selected['id']))

    def test_unauthenticated_foreign_viewer_and_service_denied_before_reader(self):
        with patch.object(measured_case, 'prepare_case') as read:
            self.assertEqual(request(self.web, self.path).status_code, 401)
            self.assertEqual(self.get('unknown').status_code, 404)
            self.assertEqual(self.get('viewer').status_code, 403)
            self.assertEqual(self.get('service').status_code, 403)
            self.assertEqual(self.get(path='/jobs/unknown/measured-case').status_code, 404)
            self.assertEqual(self.get(method='POST').status_code, 405)
            with patch.object(self.app, 'operator_configuration', return_value={'oidc': {'issuer': 'https://other.invalid'}}):
                self.assertEqual(self.get().status_code, 403)
            read.assert_not_called()

    def test_ineligible_job_rejected_before_reader(self):
        for change in ({'kind': 'evaluate'}, {'state': 'failed'}):
            row={**self.selected,**change}
            with patch.object(self.app.jobs,'get',return_value=row), patch.object(measured_case,'prepare_case') as read:
                self.assertEqual(self.get().status_code,409);read.assert_not_called()

    def test_missing_original_is_not_disclosed_as_success(self):
        with patch.object(measured_case, 'REPOSITORY_ID', 9), patch.object(
                self.app.originals,'verify_closure',side_effect=RuntimeFault('original_unavailable',409)):
            self.assertEqual(self.get().status_code,409)

    def test_mocked_grant_revocation_and_job_drift_after_read_are_refused(self):
        # These mocks exercise post-read HTTP checks only, not evidence validity.
        for change in ('grant','job'):
            original=self.app.jobs.get
            row=deepcopy(self.selected)
            def read(*args,**kwargs):
                if change=='grant':self.policy.grants.pop('operator')
                else:row['updated_at']='changed'
                return {}
            def lookup(identifier):
                return deepcopy(row) if identifier==row['id'] else original(identifier)
            with patch.object(measured_case,'prepare_case',side_effect=read), patch.object(self.app.jobs,'get',side_effect=lookup):
                self.assertIn(self.get().status_code,(404,409))
            self.policy.grants['operator']={self.repo:frozenset(['operator'])}

    def test_mocked_parallel_read_is_bounded_and_slot_released(self):
        entered=threading.Event();release=threading.Event();responses=[]
        def read(*args,**kwargs):
            entered.set();self.assertTrue(release.wait(5));raise RuntimeFault('original_unavailable',409)
        with patch.object(measured_case,'prepare_case',side_effect=read):
            thread=threading.Thread(target=lambda:responses.append(self.get()));thread.start()
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.get().status_code,429)
            finally:release.set();thread.join(10)
        self.assertFalse(thread.is_alive());self.assertEqual(responses[0].status_code,409)
        with patch.object(measured_case,'prepare_case',side_effect=RuntimeFault('original_unavailable',409)):
            self.assertEqual(self.get().status_code,409)

    def test_projection_rejects_bad_binding_and_never_includes_extra_data(self):
        with patch.object(measured_case,'REPOSITORY_ID',9):
            value=measured_case.prepare_case(self.app,self.repo,self.selected['id'],subject='operator')
        value['arbitrary_action']='/Users/private/secret'
        self.assertNotIn('arbitrary_action',project(value,self.selected))
        for delta in ({'assessment_digest':'bad'},{'action_authorized':True},{'assessment_job_id':'foreign'}):
            with self.assertRaises(RuntimeFault):project({**value,**delta},self.selected)
