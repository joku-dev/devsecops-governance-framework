"""Protected current GRQ/DCR support over actual encrypted source review jobs."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_axiom_runtime_source_case_reads import SourceCaseFixture
from test_runtime_api import SigningFixture, request
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier


class SourceCaseAPITests(SourceCaseFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        self.initialize()
        oidc = self.config['oidc']
        self.verifier = JwtAccessVerifier(issuer=oidc['issuer'], audience=oidc['audience'],
            jwks_url=oidc['jwks_url'], policy=AccessPolicy({'reader': {self.repo: ['viewer']}, 'foreign': {}}),
            jwks_loader=self.signing.jwks)
        self.http = FastAPI(); self.http.include_router(create_runtime_api(self.app.jobs, self.verifier, application=self.app))
        self.http.add_middleware(RuntimeRequestBoundary)

    def call(self, job, subject='reader'):
        oidc = self.config['oidc']
        token = None if subject is None else self.signing.token(subject=subject, issuer=oidc['issuer'], audience=oidc['audience'])
        return request(self.http, '/jobs/' + job['id'] + '/source-case', token=token)

    def test_real_review_runs_current_catalog_and_retains_unregistered_and_owner_boundaries(self):
        before, after, compared, reviewed = self.chain()
        saved = {job['id']: (deepcopy(job), self.app.jobs.events(job['id'])) for job in self.app.jobs.list_jobs(self.repo)}
        response = self.call(reviewed)
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual('no-store', response.headers['cache-control']); self.assertEqual('nosniff', response.headers['x-content-type-options'])
        value = response.json(); self.assertEqual('axiom-source-case-support-v1', value['profile'])
        self.assertEqual(reviewed['id'], value['graph']['review_job_id']); self.assertEqual(compared['id'], value['graph']['comparison_job_id'])
        self.assertEqual('current_decision_support', value['classification'])
        self.assertGreater(len(value['grq']['rows']), 0)
        self.assertEqual({'before', 'after'}, {row['side'] for row in value['registrations']})
        self.assertTrue(all(row['state'] == 'unknown' for row in value['registrations']))
        self.assertEqual('not_run', value['dcr']['execution']); self.assertIsNone(value['dcr']['report'])
        for flag in ('source_register_updated', 'formal_grq_case_created', 'source_adoption_verified', 'derivation_authorized', 'blocking_authorized', 'governance_acceptance'):
            self.assertIs(value[flag], False)
        self.assertLessEqual(len(response.content), 1024**2)
        self.assertNotIn(str(ROOT), response.text); self.assertNotIn(self.config['evidence_key_base64'], response.text)
        self.assertEqual(saved, {job['id']: (job, self.app.jobs.events(job['id'])) for job in self.app.jobs.list_jobs(self.repo)})

    def test_anonymous_and_foreign_viewer_are_denied_before_reader_and_context(self):
        *_, reviewed = self.chain()
        for subject, code in ((None, 401), ('foreign', 404)):
            with patch('lib.axiom_runtime.source_case_reads.read', side_effect=AssertionError('Reader called before ACL')):
                self.assertEqual(code, self.call(reviewed, subject).status_code)
        self.assertEqual(409, self.call(self.app.jobs.get(reviewed['payload']['comparison_job_id'])).status_code)

    def test_missing_physical_review_receipt_and_tampered_graph_have_no_fallback_or_disclosure(self):
        *_, reviewed = self.chain()
        receipt = self.app.evidence.root / 'receipts' / self.app.evidence._repo(self.repo) / (reviewed['result']['review_evidence_id'] + '.receipt')
        raw = receipt.read_bytes(); receipt.unlink()
        try:
            response = self.call(reviewed)
            self.assertEqual(409, response.status_code, response.text)
            self.assertNotIn(str(self.folder), response.text); self.assertNotIn('Traceback', response.text)
        finally: receipt.write_bytes(raw); receipt.chmod(0o600)
        # Controlled changed persisted-row view; physical ciphertext/receipt
        # mutations are independently covered by the real reader tests.
        actual_get = self.app.jobs.get
        def changed_row(job_id):
            value = actual_get(job_id)
            if job_id == reviewed['id']:
                value = deepcopy(value)
                value['payload']['comparison_binding']['result_digest'] = '0' * 128
            return value
        with patch.object(self.app.jobs, 'get', side_effect=changed_row):
            response = self.call(reviewed)
            self.assertEqual(409, response.status_code, response.text)
            self.assertNotIn(str(self.folder), response.text)
