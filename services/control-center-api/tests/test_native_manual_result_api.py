"""Actual encrypted native-result intake and authenticated HTTP history."""
from pathlib import Path
import sys
import unittest
from urllib.parse import quote
from unittest.mock import patch
from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_axiom_runtime_native_result_intake import NativeManualIntakeFixture
from test_axiom_runtime_domain_report_jobs import OPA
from test_runtime_api import SigningFixture, request
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
from lib.axiom_runtime import native_result_intake as intake
from lib.native_manual_result import PROFILE


class NativeManualResultAPITests(NativeManualIntakeFixture):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        super().setUp(); oidc = self.config['oidc']
        self.grants = {'reader':{self.repo:['viewer']}, 'operator':{self.repo:['viewer','operator']}, 'foreign':{}}
        self.verifier = JwtAccessVerifier(issuer=oidc['issuer'], audience=oidc['audience'],
            jwks_url=oidc['jwks_url'], policy=AccessPolicy(self.grants, service_subjects=['operator']), jwks_loader=self.signing.jwks)
        self.http = FastAPI(); self.http.include_router(create_runtime_api(self.app.jobs,self.verifier,application=self.app))
        self.http.add_middleware(RuntimeRequestBoundary)

    def call(self, path=None, subject='reader', **kwargs):
        oidc = self.config['oidc']
        token = None if subject is None else self.signing.token(subject=subject,issuer=oidc['issuer'],audience=oidc['audience'])
        return request(self.http,path or '/repositories/'+self.repo+'/native-manual-results',token=token,**kwargs)

    def test_authentication_and_repository_grant_precede_history_or_cursor_work(self):
        for subject,status in ((None,401),('foreign',404)):
            with patch.object(intake,'history',side_effect=AssertionError('history before ACL')):
                self.assertEqual(self.call('/repositories/'+self.repo+'/native-manual-results?cursor=malformed',subject).status_code,status)
        self.verifier.policy = AccessPolicy({'reader':{}})
        with patch.object(intake,'history',side_effect=AssertionError('revoked history')):
            self.assertEqual(self.call().status_code,404)

    def test_empty_history_shape_bounds_and_safe_failures(self):
        response = self.call(); self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers['cache-control'],'no-store'); self.assertEqual(response.headers['x-content-type-options'],'nosniff')
        self.assertEqual(response.json()['entries'],[]); self.assertFalse(response.json()['official_latest'])
        for suffix in ('?limit=0','?limit=21','?cursor=invalid','?cursor='+'x'*4097):
            invalid = self.call('/repositories/'+self.repo+'/native-manual-results'+suffix)
            self.assertEqual(invalid.status_code,400,invalid.text)
            self.assertNotIn(str(self.folder),invalid.text); self.assertNotIn(self.config['evidence_key_base64'],invalid.text)

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_real_native_report_is_submitted_through_http_then_recorded_and_read_with16_decisions(self):
        report = self.create_report(findings=True)
        payload = {'profile':PROFILE,'report_job_id':report['id']}
        denied = self.call('/jobs',method='POST',body={'kind':intake.KIND,'repository_id':self.repo,'payload':payload},headers={'Idempotency-Key':'reader-refused'})
        self.assertEqual(denied.status_code,403)
        # The worker authenticates the actual runtime actor; the fixture grant is
        # explicitly local and does not establish a producer or human approval.
        self.config['oidc']['grants']['operator'] = {self.repo:['viewer','operator']}
        response = self.call('/jobs',subject='operator',method='POST',body={'kind':intake.KIND,'repository_id':self.repo,'payload':payload},headers={'Idempotency-Key':'native-http-1'})
        self.assertEqual(response.status_code,202,response.text)
        completed = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(completed['id'],response.json()['job']['id']); self.assertEqual(completed['state'],'succeeded',completed.get('error'))
        page = self.call(); self.assertEqual(page.status_code,200,page.text)
        entry = page.json()['entries'][0]
        self.assertEqual(entry['source_report_job_id'],report['id']); self.assertEqual(len(entry['controls']),16)
        self.assertEqual(entry['controls'], [{'control_id':row['control_id'],'status':row['status']} for row in self.parent['result']['evaluation']['controls']])
        self.assertEqual(entry['source_graph_verification'],'recorded_at_intake'); self.assertEqual(self.wire.writes,[])
        self.assertNotIn('actor',page.text); self.assertNotIn(str(self.folder),page.text)

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_missing_owned_record_fails_http_history_without_legacy_or_empty_success(self):
        completed = self.run_intake(self.create_report())
        ref = completed['result']['record']; raw,receipt = self.app.evidence.get(self.repo,ref['id'])
        path = self.app.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob')
        saved = path.read_bytes(); path.write_bytes(b'corrupt-owned-record')
        try:
            response = self.call(); self.assertGreaterEqual(response.status_code,400,response.text)
            self.assertNotIn('entries',response.json()); self.assertNotIn(str(self.folder),response.text)
        finally: path.write_bytes(saved)


from test_axiom_runtime_native_domain_intake import NativeDomainIntakeFixture
from lib.native_manual_domain_result import PROFILE as DOMAIN_PROFILE


class NativeDomainResultAPITests(NativeDomainIntakeFixture):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        super().setUp(); oidc = self.config['oidc']
        self.grants = {'reader': {self.repo: ['viewer']}, 'operator': {self.repo: ['viewer', 'operator']}, 'foreign': {}}
        self.verifier = JwtAccessVerifier(issuer=oidc['issuer'], audience=oidc['audience'],
            jwks_url=oidc['jwks_url'], policy=AccessPolicy(self.grants, service_subjects=['operator']), jwks_loader=self.signing.jwks)
        self.http = FastAPI(); self.http.include_router(create_runtime_api(self.app.jobs, self.verifier, application=self.app))
        self.http.add_middleware(RuntimeRequestBoundary)

    call = NativeManualResultAPITests.call

    def domain_path(self, suffix=''):
        return '/repositories/' + self.repo + '/native-manual-results?profile=' + DOMAIN_PROFILE + suffix

    def test_domain_auth_and_repository_grant_precede_profile_and_cursor_processing(self):
        for suffix in ('&cursor=malformed', '&limit=1'):
            for subject, status in ((None, 401), ('foreign', 404)):
                with patch.object(intake, 'history', side_effect=AssertionError('domain history before ACL')):
                    self.assertEqual(self.call(self.domain_path(suffix), subject).status_code, status)
        self.verifier.policy = AccessPolicy({'reader': {}})
        with patch.object(intake, 'history', side_effect=AssertionError('revoked domain history')):
            self.assertEqual(self.call(self.domain_path()).status_code, 404)

    def test_domain_history_is_explicit_bounded_and_keeps_default_legacy_shape(self):
        page = self.call(self.domain_path())
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual(page.json()['profile'], 'axiom-native-manual-domain-history-v1')
        self.assertEqual(page.json()['entries'], [])
        self.assertEqual(page.headers['cache-control'], 'no-store')
        self.assertEqual(page.headers['x-content-type-options'], 'nosniff')
        self.assertEqual(self.call().json()['profile'], 'axiom-native-manual-result-history-v1')
        for path in (self.domain_path('&limit=0'), self.domain_path('&limit=21'), self.domain_path('&cursor=bad'),
                     '/repositories/' + self.repo + '/native-manual-results?profile=unknown',
                     '/repositories/' + self.repo + '/native-manual-results?profile='):
            invalid = self.call(path)
            self.assertEqual(invalid.status_code, 400, invalid.text)
            self.assertNotIn(str(self.folder), invalid.text)
            self.assertNotIn(self.config['evidence_key_base64'], invalid.text)

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_real_three_domain_profiles_flow_through_http_and_remain_separate_from_legacy(self):
        self.config['oidc']['grants']['operator'] = {self.repo: ['viewer', 'operator']}
        expected = {}
        for domain, profile in (('devsecops', 'repository-model'), ('architecture', 'released-l1'), ('architecture', 'repository-model')):
            report = self.create_report(domain=domain, profile=profile, findings=True)
            expected[report['id']] = (domain, profile)
            body = {'kind': intake.KIND, 'repository_id': self.repo,
                    'payload': {'profile': DOMAIN_PROFILE, 'report_job_id': report['id']}}
            denied = self.call('/jobs', method='POST', body=body, headers={'Idempotency-Key': 'domain-reader-' + domain + profile})
            self.assertEqual(denied.status_code, 403)
            submitted = self.call('/jobs', subject='operator', method='POST', body=body,
                headers={'Idempotency-Key': 'domain-http-' + domain + profile})
            self.assertEqual(submitted.status_code, 202, submitted.text)
            done = self.app.jobs.run_one(self.app.handlers)
            self.assertEqual(done['id'], submitted.json()['job']['id'])
            self.assertEqual(done['state'], 'succeeded', done.get('error'))
        response = self.call(self.domain_path())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()['entries']), 3)
        for row in response.json()['entries']:
            domain, profile = expected[row['source_report_job_id']]
            self.assertEqual((row['domain'], row['profile']), (domain, profile))
            self.assertEqual(row['source_graph_verification'], 'recorded_at_intake')
            self.assertEqual(row['decision'], 'findings')
            ids = [r['control_id'] for r in row['controls']] if domain == 'devsecops' else [r['requirement_id'] for r in row['requirements']]
            self.assertEqual(sorted(ids), row['catalog']['ids'])
            self.assertEqual(len(ids), 46 if domain == 'devsecops' else (4 if profile == 'released-l1' else 11))
            self.assertEqual(len(row['gates']), 0 if domain == 'devsecops' else 4)
            self.assertEqual(row['baseline_id'], 'architecture-baseline-l1-v0.1.0' if domain == 'architecture' and profile == 'released-l1' else None)
        self.assertEqual(self.call().json()['entries'], [])
        cursor = self.call(self.domain_path('&limit=1')).json()['next_cursor']
        self.assertTrue(cursor)
        foreign_cursor = self.call('/repositories/' + self.repo + '/native-manual-results?cursor=' + quote(cursor, safe=''))
        self.assertEqual(foreign_cursor.status_code, 400, foreign_cursor.text)
        self.assertNotIn('actor', response.text)
        self.assertNotIn(str(self.folder), response.text)
        self.assertEqual(self.wire.writes, [])

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_missing_owned_domain_core_fails_http_without_empty_or_legacy_fallback(self):
        completed = self.run_intake(self.create_report(domain='architecture', profile='repository-model'))
        ref = completed['result']['record']
        _, receipt = self.app.evidence.get(self.repo, ref['id'])
        path = self.app.evidence.root / 'blobs' / (receipt['content_digest']['value'] + '.blob')
        before = path.read_bytes(); path.write_bytes(b'corrupt-domain-core')
        try:
            response = self.call(self.domain_path())
            self.assertEqual(response.status_code, 409, response.text)
            self.assertNotIn('entries', response.json())
            self.assertNotIn(str(self.folder), response.text)
        finally: path.write_bytes(before)
