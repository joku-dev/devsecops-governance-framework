"""Signed HTTP general assessments, private reports and reviewed candidate bytes.

Real pinned OPA and separate installed/source CLI workers evaluate declared
fixture inputs. SCM writes use an explicit local wire, not a hosted producer
or human-governance qualification. Fixture composition inherits no test methods.
"""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))

from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
from lib.axiom_runtime.contracts import canonical_json
from lib.axiom_runtime.providers import ProviderRegistry
from lib.axiom_runtime.domain_reports import PROFILE
from test_axiom_runtime_assessments import bundle
from test_axiom_runtime_domain_report_jobs import GeneralReportFixture
from test_axiom_runtime_providers import WireProvider
from test_runtime_api import SigningFixture, request

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class DomainReportAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        self.fixture = GeneralReportFixture(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.runtime, self.repo = self.fixture.app, self.fixture.repo
        oidc = self.fixture.config['oidc']; self.issuer, self.audience = oidc['issuer'], oidc['audience']
        oidc['grants'].update({'operator': {self.repo: ['operator', 'reviewer', 'viewer']},
            'reviewer': {self.repo: ['reviewer']}, 'reader': {self.repo: ['viewer']},
            'foreign': {}, 'ci': {self.repo: ['operator', 'reviewer']}})
        oidc['service_subjects'] = ['ci']
        policy = AccessPolicy(oidc['grants'], service_subjects=['ci'])
        verifier = JwtAccessVerifier(issuer=self.issuer, audience=self.audience,
            jwks_url=oidc['jwks_url'], policy=policy, jwks_loader=self.signing.jwks)
        self.api = FastAPI(); self.api.include_router(create_runtime_api(self.runtime.jobs, verifier, application=self.runtime))
        self.api.add_middleware(RuntimeRequestBoundary); self.sequence = 0
        token = self.fixture.folder / 'domain-api.token'; token.write_text('EXPLICIT-SYNTHETIC-DOMAIN-API-TOKEN'); token.chmod(0o600)
        self.wire = WireProvider(self.fixture.repository, token.read_text())
        self.runtime.providers = ProviderRegistry({self.repo: {'token_file': str(token),
            'candidate_prefix': 'axiom-candidates/', 'target_branch': 'main'}}, self.wire)

    def call(self, path, *, subject='operator', **kwargs):
        token = None if subject is None else self.signing.token(subject=subject, issuer=self.issuer, audience=self.audience)
        return request(self.api, path, token=token, **kwargs)

    def submit(self, kind, payload, *, subject='operator', expected=202):
        self.sequence += 1
        response = self.call('/jobs', subject=subject, method='POST',
            headers={'Idempotency-Key': 'domain-report-api-' + str(self.sequence)},
            body={'kind': kind, 'repository_id': self.repo, 'payload': payload})
        self.assertEqual(expected, response.status_code, response.text)
        return response.json().get('job') if expected == 202 else response

    def worker(self):
        config = self.fixture.folder / 'domain-report-api-config.json'
        config.write_text(json.dumps(self.fixture.config)); config.chmod(0o600)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api'))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'worker',
            '--config', str(config), '--once'], cwd=ROOT, env=env, capture_output=True, timeout=90)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(self.fixture.config['evidence_key_base64'].encode(), result.stdout + result.stderr)

    def parent(self, domain='devsecops', profile='released-l1', *, findings=False):
        value = bundle(domain, profile, findings=findings)
        intake = self.submit('intake_evidence', {'content_base64': base64.b64encode(json.dumps(value).encode()).decode(),
            'metadata': {'origin': 'explicitly_declared_test_input', 'fixture': 'synthetic-general-report-api'}})
        self.worker(); intake = self.runtime.jobs.get(intake['id'])
        self.assertEqual('succeeded', intake['state'], intake)
        row = self.submit('assess_evidence', {'evidence_id': intake['result']['id']})
        self.worker(); parent = self.runtime.jobs.get(row['id'])
        self.assertEqual('succeeded', parent['state'], parent)
        self.assertEqual('declared_input', parent['result']['provenance'])
        self.assertEqual('unverified', parent['result']['evidence_trust'])
        return parent

    def report(self, parent):
        with patch.object(self.runtime.evidence, 'get', side_effect=AssertionError('HTTP report preparation read input bytes')), \
                patch.object(self.runtime.originals, 'open_verified', side_effect=AssertionError('HTTP report preparation read artifact bytes')):
            row = self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE})
        result = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(row['id'], result['id']); self.assertEqual('succeeded', result['state'], result)
        return result

    def test_signed_general_domains_and_both_model_profiles_download_complete_private_reports(self):
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    parent = self.parent(domain, profile, findings=domain == 'architecture')
                    saved = deepcopy(parent); events = self.runtime.jobs.events(parent['id'])
                    proposal = self.report(parent)
                    self.assertEqual(PROFILE, proposal['result']['native_export']['profile'])
                    for name, media in [('assessment.json', 'application/json'), ('report.md', 'text/plain')]:
                        response = self.call('/jobs/' + proposal['id'] + '/artifacts/' + name, subject='reader')
                        self.assertEqual(200, response.status_code, response.text)
                        self.assertEqual('no-store', response.headers['cache-control'])
                        self.assertEqual('nosniff', response.headers['x-content-type-options'])
                        self.assertEqual('attachment; filename="' + name + '"', response.headers['content-disposition'])
                        self.assertTrue(response.headers['content-type'].startswith(media))
                        if name == 'assessment.json':
                            self.assertEqual(canonical_json(parent['result']).encode(), response.content)
                        else:
                            rows = parent['result']['evaluation']['controls' if domain == 'devsecops' else 'gates']
                            self.assertEqual(16 if domain == 'devsecops' and profile == 'released-l1' else 46 if domain == 'devsecops' else 4, len(rows))
                            for row in rows:
                                self.assertIn(row['control_id' if domain == 'devsecops' else 'id'], response.text)
                    public_files = proposal['result']['plan']['files']
                    self.assertEqual(2, len(public_files)); self.assertLessEqual(sum(row['size'] for row in public_files), 128 * 1024)
                    public = json.loads(base64.b64decode(next(row['content_base64'] for row in public_files if row['path'].endswith('/assessment.json'))))
                    self.assertEqual(PROFILE, public['export_profile'])
                    self.assertEqual((domain, profile), (public['domain'], public['source_profile']))
                    key = 'controls' if domain == 'devsecops' else 'gates'
                    identity = 'control_id' if domain == 'devsecops' else 'id'
                    self.assertEqual({row[identity]: row['status'] for row in parent['result']['evaluation'][key]},
                        {row[identity]: row['status'] for row in public[key]})
                    if domain == 'architecture':
                        self.assertTrue(all(row['status'] == 'not_individually_assessed' for row in public['requirements']))
                    self.assertFalse(public['governance_acceptance']); self.assertFalse(public['blocking_authorized'])
                    self.assertEqual(saved, self.runtime.jobs.get(parent['id'])); self.assertEqual(events, self.runtime.jobs.events(parent['id']))
        self.assertEqual([], self.wire.writes)

    def test_general_report_independent_review_applies_exact_two_public_candidate_files(self):
        parent = self.parent('architecture', 'repository-model', findings=True); proposal = self.report(parent)
        self.assertEqual([], self.wire.writes)
        apply = self.submit('apply_proposal', {'proposal_job_id': proposal['id']})
        self.assertEqual('awaiting_approval', apply['state'])
        review = self.call('/jobs/' + apply['id'] + '/proposal-review', subject='reviewer')
        self.assertEqual(200, review.status_code, review.text); review = review.json()
        self.assertTrue(review['approval_allowed']); self.assertEqual(2, len(review['files']))
        expected = {item['path']: base64.b64decode(item['content_base64']).decode() for item in proposal['result']['plan']['files']}
        self.assertEqual(expected, {item['path']: item['content_utf8'] for item in review['files']})
        for subject in ('operator', 'ci'):
            denied = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject=subject,
                body={'plan_digest': apply['plan_digest']})
            self.assertIn(denied.status_code, (403, 409), denied.text)
        approved = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject='reviewer',
            body={'plan_digest': apply['plan_digest']})
        self.assertEqual(200, approved.status_code, approved.text)
        done = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(apply['id'], done['id']); self.assertEqual('succeeded', done['state'], done)
        self.assertTrue(done['result']['verified']); self.assertTrue(done['result']['draft'])
        for key in ('merged', 'blocking_authorized', 'baseline_activated'): self.assertFalse(done['result'][key])
        self.assertEqual(1, len(self.wire.changes))

    def test_private_general_report_acl_and_postreview_policy_changes_preserve_historical_download(self):
        parent = self.parent(); proposal = self.report(parent)
        path = '/jobs/' + proposal['id'] + '/artifacts/report.md'
        self.assertEqual(401, self.call(path, subject=None).status_code)
        self.assertEqual(404, self.call(path, subject='foreign').status_code)
        self.assertEqual(200, self.call(path, subject='reader').status_code)
        for name in ('original.json', 'private.pem', 'report.md%2Fprivate'):
            self.assertIn(self.call('/jobs/' + proposal['id'] + '/artifacts/' + name, subject='reader').status_code, (400, 404, 422))
        self.submit('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': PROFILE}, subject='reader', expected=403)
        apply = self.submit('apply_proposal', {'proposal_job_id': proposal['id']})
        approved = self.call('/jobs/' + apply['id'] + '/approve', method='POST', subject='reviewer', body={'plan_digest': apply['plan_digest']})
        self.assertEqual(200, approved.status_code, approved.text)
        self.runtime.providers.config[self.repo]['candidate_prefix'] = 'changed-candidates/'
        done = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(apply['id'], done['id']); self.assertEqual('failed', done['state'], done)
        self.assertEqual([], self.wire.writes)
        historical = self.call('/jobs/' + proposal['id'] + '/artifacts/assessment.json', subject='reader')
        self.assertEqual(200, historical.status_code, historical.text); self.assertEqual(parent['result'], historical.json())


if __name__ == '__main__': unittest.main()
