"""Signed HTTP native reports, exact reviewed draft and private attachment ACLs.

Actual runtime/receipt/provider-plan code uses synthetic local acquisition and
provider wire fixtures. No live consumer, hosted draft or human approval claimed.
"""
from copy import deepcopy
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))

from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
from lib.axiom_runtime.contracts import canonical_json, principal_key
from lib.axiom_runtime.native_reports import PROFILE
from test_axiom_runtime_native_report_jobs import NativeReportFixture
from test_runtime_api import SigningFixture, request


class NativeReportAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        self.fixture = NativeReportFixture(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.runtime, self.repo = self.fixture.app, self.fixture.repo
        oidc = self.fixture.config['oidc']; self.issuer, self.audience = oidc['issuer'], oidc['audience']
        oidc['grants'].update({'operator': {self.repo: ['operator', 'reviewer']},
            'reviewer': {self.repo: ['reviewer']}, 'reader': {self.repo: ['viewer']},
            'foreign': {}, 'ci': {self.repo: ['operator', 'reviewer']}})
        oidc['service_subjects'] = ['ci']
        policy = AccessPolicy(oidc['grants'], service_subjects=['ci'])
        verifier = JwtAccessVerifier(issuer=self.issuer, audience=self.audience,
            jwks_url=oidc['jwks_url'], policy=policy, jwks_loader=self.signing.jwks)
        self.api = FastAPI(); self.api.include_router(create_runtime_api(self.runtime.jobs, verifier, application=self.runtime))
        self.api.add_middleware(RuntimeRequestBoundary); self.sequence = 0

    def call(self, path, *, subject='operator', **kwargs):
        token = None if subject is None else self.signing.token(subject=subject, issuer=self.issuer, audience=self.audience)
        return request(self.api, path, token=token, **kwargs)

    def submit(self, kind, payload, *, subject='operator', expected=202):
        self.sequence += 1
        response = self.call('/jobs', subject=subject, method='POST',
            headers={'Idempotency-Key': 'native-api-' + str(self.sequence)},
            body={'kind': kind, 'repository_id': self.repo, 'payload': payload})
        self.assertEqual(expected, response.status_code, response.text)
        return response.json().get('job') if expected == 202 else response

    def prepare(self, parent):
        proposal = self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE})
        self.assertEqual('queued', proposal['state'])
        result = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(proposal['id'], result['id']); self.assertEqual('succeeded', result['state'], result)
        return result

    def test_signed_full105_consolidated_reports_review_and_independent_draft_delivery(self):
        parent = self.fixture.create_parent('assess_consolidated', full=True); saved = deepcopy(parent)
        events = self.runtime.jobs.events(parent['id']); proposal = self.prepare(parent)
        for name, media in [('assessment.json', 'application/json'), ('report.md', 'text/plain')]:
            response = self.call('/jobs/' + proposal['id'] + '/artifacts/' + name, subject='reader')
            self.assertEqual(200, response.status_code, response.text)
            self.assertEqual('no-store', response.headers['cache-control'])
            self.assertEqual('nosniff', response.headers['x-content-type-options'])
            self.assertEqual('attachment; filename="' + name + '"', response.headers['content-disposition'])
            self.assertTrue(response.headers['content-type'].startswith(media))
            if name == 'assessment.json': self.assertEqual(canonical_json(parent['result']).encode(), response.content)
            else:
                self.assertIn('Recorded technical controls', response.text)
                self.assertIn('Recorded assurance', response.text)
        self.assertEqual([], self.fixture.wire.publication.writes)
        apply = self.submit('apply_proposal', {'proposal_job_id': proposal['id']})
        self.assertEqual('awaiting_approval', apply['state'])
        review = self.call('/jobs/' + apply['id'] + '/proposal-review', subject='reviewer')
        self.assertEqual(200, review.status_code, review.text); review = review.json()
        self.assertTrue(review['approval_allowed']); self.assertEqual(2, len(review['files']))
        public = json.loads(next(item['content_utf8'] for item in review['files'] if item['path'].endswith('/assessment.json')))
        self.assertEqual(16, len(public['technical'])); self.assertEqual(16, len(public['assurance']))
        self.assertEqual(105, public['coverage']['measured_original_count']); self.assertFalse(public['governance_acceptance'])
        for subject in ['operator', 'ci']:
            rejected = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject=subject,
                body={'plan_digest': apply['plan_digest']})
            self.assertIn(rejected.status_code, (403, 409), rejected.text)
        approved = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject='reviewer',
            body={'plan_digest': apply['plan_digest']})
        self.assertEqual(200, approved.status_code, approved.text)
        done = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(apply['id'], done['id']); self.assertEqual('succeeded', done['state'], done)
        self.assertTrue(done['result']['verified']); self.assertTrue(done['result']['draft'])
        self.assertEqual(1, len(self.fixture.wire.publication.changes))
        self.assertEqual(saved, self.runtime.jobs.get(parent['id'])); self.assertEqual(events, self.runtime.jobs.events(parent['id']))

    def test_metadata_only_submission_and_named_private_artifact_repository_boundaries(self):
        parent = self.fixture.create_parent()
        with patch.object(self.runtime.originals, 'verify_closure', side_effect=AssertionError('HTTP prepare read large original')), \
                patch.object(self.runtime.originals, 'open_verified', side_effect=AssertionError('HTTP prepare read large original')):
            row = self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE})
        done = self.runtime.jobs.run_one(self.runtime.handlers); self.assertEqual(row['id'], done['id'])
        self.assertEqual('succeeded', done['state'], done)
        path = '/jobs/' + done['id'] + '/artifacts/report.md'
        self.assertEqual(401, self.call(path, subject=None).status_code)
        self.assertEqual(404, self.call(path, subject='foreign').status_code)
        self.assertEqual(200, self.call(path, subject='reader').status_code)
        for name in ['private.pem', 'original.json', 'report.md%2Fprivate', '%2e%2e']:
            response = self.call('/jobs/' + done['id'] + '/artifacts/' + name, subject='reader')
            self.assertIn(response.status_code, (400, 404, 422)); self.assertNotIn('MEASURED-TEST-TOKEN', response.text)
        for extra in [{'description': 'private free text'}, {'path': '/tmp/private'}, {'governance_acceptance': True}]:
            response = self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE, **extra}, expected=400)
            self.assertNotIn('private free text', response.text)
        denied = self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE}, subject='reader', expected=403)
        self.assertNotIn('assessment_evidence_id', denied.text)
        receipt = self.runtime.originals.get_receipt(self.repo,
            done['result']['native_export']['artifacts']['report.md']['reference']['id'])
        blob = self.runtime.originals.root / 'objects' / (receipt['object_id'] + '.blob')
        raw = blob.read_bytes(); blob.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        response = self.call(path, subject='reader')
        self.assertGreaterEqual(response.status_code, 400)
        self.assertNotIn('Recorded technical controls', response.text)

    def test_changed_publication_policy_after_approval_fails_before_any_remote_write(self):
        parent = self.fixture.create_parent(); proposal = self.prepare(parent)
        apply = self.submit('apply_proposal', {'proposal_job_id': proposal['id']})
        response = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject='reviewer', body={'plan_digest': apply['plan_digest']})
        self.assertEqual(200, response.status_code, response.text)
        self.runtime.providers.config[self.repo]['candidate_prefix'] = 'changed-candidates/'
        done = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(apply['id'], done['id']); self.assertEqual('failed', done['state'], done)
        self.assertEqual('native_report_binding_changed', done['error']); self.assertEqual([], self.fixture.wire.publication.writes)
        old = self.call('/jobs/' + proposal['id'] + '/artifacts/assessment.json', subject='reader')
        self.assertEqual(200, old.status_code, old.text); self.assertEqual(parent['result'], old.json())
