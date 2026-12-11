"""Protected retained-reference discovery over real encrypted runtime jobs.

The native positive executes actual OPA/report work and101 later jobs. Synthetic
terminal metadata rows in other cases claim no native output or producer trust.
"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import quote
from fastapi import FastAPI

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tests/axiom_runtime'))
from test_axiom_runtime_proposal_references import ProposalReferenceFixture
from test_axiom_runtime_domain_report_jobs import OPA
from test_runtime_api import SigningFixture,request
from axiom_control_center.runtime_api import RuntimeRequestBoundary,create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy,JwtAccessVerifier


class ProposalReferenceAPITests(ProposalReferenceFixture):
    @classmethod
    def setUpClass(cls):cls.signing=SigningFixture()

    def setUp(self):
        super().setUp();oidc=self.config['oidc']
        self.grants={'reader':{self.repo:['viewer']},'foreign':{}}
        self.verifier=JwtAccessVerifier(issuer=oidc['issuer'],audience=oidc['audience'],
            jwks_url=oidc['jwks_url'],policy=AccessPolicy(self.grants),jwks_loader=self.signing.jwks)
        self.http=FastAPI();self.http.include_router(create_runtime_api(self.app.jobs,self.verifier,application=self.app))
        self.http.add_middleware(RuntimeRequestBoundary)

    def call(self,path=None,subject='reader'):
        oidc=self.config['oidc'];token=None if subject is None else self.signing.token(subject=subject,issuer=oidc['issuer'],audience=oidc['audience'])
        return request(self.http,path or '/repositories/'+self.repo+'/proposal-references',token=token)

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_real_older_report_is_discovered_then_unchanged_selected_reader_returns_exact_saved_projection(self):
        report=self.create_native_report();self.add_later_jobs(101)
        generic=self.call('/repositories/'+self.repo+'/jobs')
        self.assertEqual(generic.status_code,200);self.assertEqual(len(generic.json()['jobs']),100)
        self.assertNotIn(report['id'],[j['id'] for j in generic.json()['jobs']])
        before=deepcopy(self.app.jobs.get(report['id']));events=self.app.jobs.events(report['id'])
        response=self.call();self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers['cache-control'],'no-store');self.assertEqual(response.headers['x-content-type-options'],'nosniff')
        page=response.json();self.assertEqual([r['job_id'] for r in page['references']],[report['id']])
        self.assertLessEqual(len(response.content),128*1024)
        self.assertEqual(page['references'][0]['report_body_verification'],'not_performed')
        selected=self.call('/jobs/'+report['id']);self.assertEqual(selected.status_code,200);self.assertEqual(selected.json()['job']['result'],report['result'])
        viewed=self.call('/jobs/'+report['id']+'/native-result');self.assertEqual(viewed.status_code,200,viewed.text)
        candidate=viewed.json()['native_result_candidates'][0]
        self.assertEqual(candidate['report_job_id'],report['id']);self.assertEqual(len(candidate['recorded_projection']['controls']),16)
        self.assertEqual(candidate['verification_scope'],'retained_parent_and_report_bytes')
        self.assertFalse(candidate['official_latest']);self.assertFalse(candidate['governance_acceptance'])
        self.assertEqual(self.app.jobs.get(report['id']),before);self.assertEqual(self.app.jobs.events(report['id']),events)
        self.assertEqual(self.wire.writes,[])

    def test_anonymous_foreign_and_revoked_viewer_fail_before_page_query_or_cursor_decode(self):
        path='/repositories/'+self.repo+'/proposal-references?cursor=malformed'
        for subject,status in ((None,401),('foreign',404)):
            with patch.object(self.app.jobs,'proposal_references',side_effect=AssertionError('page work before ACL')):
                self.assertEqual(self.call(path,subject).status_code,status)
        self.verifier.policy=AccessPolicy({'reader':{},'foreign':{}})
        with patch.object(self.app.jobs,'proposal_references',side_effect=AssertionError('revoked page work')):
            self.assertEqual(self.call(path).status_code,404)

    def test_page_boundary_cursor_failures_and_safe_errors_have_no_native_fallback(self):
        jobs=self.synthetic_references(21,created_at=1700000000.123456)
        response=self.call();self.assertEqual(response.status_code,200,response.text)
        first=response.json();self.assertEqual(len(first['references']),20)
        second=self.call('/repositories/'+self.repo+'/proposal-references?cursor='+quote(first['next_cursor'],safe=''))
        self.assertEqual(second.status_code,200,second.text);self.assertEqual(len(second.json()['references']),1)
        self.assertEqual({r['job_id'] for r in first['references']+second.json()['references']},{j['id'] for j in jobs})
        for suffix in ('?limit=0','?limit=21','?cursor=malformed','?cursor='+'x'*4097):
            invalid=self.call('/repositories/'+self.repo+'/proposal-references'+suffix)
            self.assertEqual(invalid.status_code,400,invalid.text)
            self.assertNotIn(str(self.folder),invalid.text);self.assertNotIn(self.config['evidence_key_base64'],invalid.text)
        # A legacy metadata reference is discoverable but the real reader refuses
        # it explicitly. Discovery never invents an empty native result.
        refused=self.call('/jobs/'+jobs[0]['id']+'/native-result');self.assertEqual(refused.status_code,409)
        self.assertNotIn('native_result_candidates',refused.json())

    @unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_actual_corrupt_stored_result_is_unread_by_page_and_rejected_on_selection(self):
        report=self.create_native_report();before=self.call().json()
        with self.app.jobs.store.transaction() as session:
            saved=session.execute('SELECT result FROM axiom_runtime_jobs WHERE id=?',(report['id'],)).fetchone()['result']
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?',('damaged-ciphertext',report['id']))
        try:
            response=self.call();self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json(),before)
            selected=self.call('/jobs/'+report['id']);self.assertEqual(selected.status_code,503,selected.text)
            viewed=self.call('/jobs/'+report['id']+'/native-result');self.assertEqual(viewed.status_code,503,viewed.text)
            self.assertNotIn(str(self.folder),viewed.text);self.assertNotIn('Traceback',viewed.text)
        finally:
            with self.app.jobs.store.transaction() as session:session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?',(saved,report['id']))
