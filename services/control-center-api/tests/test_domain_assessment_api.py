"""Signed HTTP intake -> durable native worker -> source-bound domain assessment.

Uses real pinned OPA and, for the positive flows, a separate CLI worker process.
The SCM proposal continuation uses an explicit synthetic wire fixture, not a
hosted SCM qualification or governance approval.
"""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_runtime_api import SigningFixture, ISSUER, AUDIENCE, request
from test_axiom_runtime_assessments import bundle, REPOSITORY
from test_axiom_runtime_providers import WireProvider
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from lib.axiom_runtime import assessments
from lib.axiom_runtime.bootstrap import configured_policy, create_runtime
from lib.axiom_runtime.contracts import repository_identity
from lib.axiom_runtime.providers import ProviderRegistry

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))
OTHER = {'provider': 'gitlab', 'instance': 'https://gitlab.example', 'native_id': '42', 'path': 'group/other'}


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class DomainAssessmentAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing = SigningFixture()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='axiom-domain-api-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository_id = repository_identity(REPOSITORY)[0]
        self.other_id = repository_identity(OTHER)[0]
        self.config = {'state_root': str(self.root / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
            'repositories': [deepcopy(REPOSITORY), deepcopy(OTHER)], 'opa': str(OPA),
            'oidc': {'issuer': ISSUER, 'audience': AUDIENCE, 'jwks_url': 'https://identity.example/jwks',
                'grants': {'alice': {self.repository_id: ['viewer', 'operator']},
                           'reader': {self.repository_id: ['viewer']},
                           'reviewer': {self.repository_id: ['reviewer']},
                           'foreign': {self.other_id: ['viewer', 'operator']}}}}
        self.config_path = self.root / 'config.json'
        self.apps = []
        self.addCleanup(self.close_apps)
        self.recompose()
        self.counter = 0

    def close_apps(self):
        for app in self.apps: app.close()

    def recompose(self):
        self.runtime = create_runtime(self.config)
        self.apps.append(self.runtime)
        self.http = FastAPI()
        self.http.include_router(create_runtime_api(self.runtime.jobs,
            self.signing.verifier(configured_policy(self.config)), application=self.runtime))
        self.http.add_middleware(RuntimeRequestBoundary)

    def call(self, path, *, subject='alice', **kwargs):
        token = self.signing.token(subject=subject) if subject is not None else None
        return request(self.http, path, token=token, **kwargs)

    def submit(self, kind, payload, *, subject='alice', repository_id=None, key=None):
        self.counter += 1
        return self.call('/jobs', method='POST', subject=subject,
            headers={'Idempotency-Key': key or ('domain-request-' + str(self.counter))},
            body={'kind': kind, 'repository_id': repository_id or self.repository_id, 'payload': payload})

    def run_cli_worker(self):
        self.config_path.write_text(json.dumps(self.config)); self.config_path.chmod(0o600)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api'))
        worker = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'worker',
            '--config', str(self.config_path), '--once'], cwd=ROOT, env=env,
            capture_output=True, timeout=60)
        self.assertEqual(worker.returncode, 0, worker.stderr)
        self.assertNotIn(self.config['evidence_key_base64'].encode(), worker.stdout + worker.stderr)

    def intake(self, value):
        response = self.submit('intake_evidence', {'content_base64': base64.b64encode(json.dumps(value).encode()).decode(),
            'metadata': {'origin': 'explicitly_declared_test_input', 'fixture': 'synthetic-domain-api'}})
        self.assertEqual(response.status_code, 202, response.text)
        job_id = response.json()['job']['id']
        self.run_cli_worker()
        completed = self.call('/jobs/' + job_id).json()['job']
        self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        self.assertEqual(completed['result']['verification']['provenance'], 'unverified')
        return completed['result']['id']

    def enqueue_assessment(self, value, *, key=None):
        evidence_id = self.intake(value)
        response = self.submit('assess_evidence', {'evidence_id': evidence_id}, key=key)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()['job']['state'], 'queued')
        return response.json()['job'], evidence_id

    def test_both_domains_flow_through_signed_http_and_separate_durable_worker(self):
        for domain in ('devsecops', 'architecture'):
            with self.subTest(domain=domain):
                queued, evidence_id = self.enqueue_assessment(bundle(domain, 'released-l1'))
                self.assertEqual(queued['payload']['binding']['domain'], domain)
                self.assertEqual(queued['payload']['binding']['opa']['version'], '1.18.2')
                self.run_cli_worker()
                response = self.call('/jobs/' + queued['id'] + '/result', subject='reader')
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                result = response.json()['result']
                self.assertEqual(result['evaluation']['execution'], 'complete')
                self.assertEqual(result['evaluation']['requested_enforcement'], 'report-only')
                self.assertEqual(result['evaluation']['summary']['total_controls' if domain == 'devsecops' else 'gate_count'],
                                 16 if domain == 'devsecops' else 4)
                self.assertEqual(result['provenance'], 'declared_input')
                self.assertEqual(result['evidence_trust'], 'unverified')
                self.assertFalse(result['blocking_authorized'])
                self.assertFalse(result['governance_acceptance'])
                self.assertFalse(result['evaluation']['full_baseline_assessment'])
                receipt = self.call('/repositories/' + self.repository_id + '/evidence/' + evidence_id, subject='reader')
                self.assertEqual(receipt.status_code, 200)
        saved = self.call('/jobs/' + queued['id'] + '/result').json()
        self.runtime.close(); self.recompose()
        self.assertEqual(self.call('/jobs/' + queued['id'] + '/result').json(), saved)

    def test_reader_foreign_repository_and_anonymous_cannot_submit_or_read_foreign_work(self):
        queued, evidence_id = self.enqueue_assessment(bundle(profile='released-l1'))
        for subject in ('reader', 'reviewer'):
            denied = self.submit('assess_evidence', {'evidence_id': evidence_id}, subject=subject)
            self.assertEqual(denied.status_code, 403, denied.text)
        for subject, repository_id in [('alice', self.other_id), ('foreign', self.repository_id)]:
            denied = self.submit('assess_evidence', {'evidence_id': evidence_id}, subject=subject, repository_id=repository_id)
            self.assertEqual(denied.status_code, 404, denied.text)
        self.assertEqual(self.call('/jobs/' + queued['id'], subject='foreign').status_code, 404)
        self.assertEqual(self.call('/jobs/' + queued['id'], subject=None).status_code, 401)
        self.assertEqual(self.submit('assess_evidence', {'evidence_id': evidence_id}, subject=None).status_code, 401)

    def test_assessment_submission_is_idempotent_and_cannot_select_handlers_or_blocking(self):
        value = bundle(profile='released-l1'); evidence_id = self.intake(value)
        first = self.submit('assess_evidence', {'evidence_id': evidence_id}, key='repeat-assessment')
        second = self.submit('assess_evidence', {'evidence_id': evidence_id}, key='repeat-assessment')
        self.assertEqual(first.status_code, 202); self.assertEqual(second.status_code, 202)
        self.assertEqual(first.json()['job']['id'], second.json()['job']['id'])
        for injected in ({'mode': 'block-on-error'}, {'handler': 'arbitrary'}, {'binding': {}}):
            response = self.submit('assess_evidence', {'evidence_id': evidence_id, **injected})
            self.assertEqual(response.status_code, 400, response.text)

    def test_nested_subject_contradiction_is_rejected_at_http_preparation(self):
        for domain in ('devsecops', 'architecture'):
            value = bundle(domain, 'released-l1')
            value['payload']['target_repository']['commit'] = 'b' * 40
            evidence_id = self.intake(value)
            response = self.submit('assess_evidence', {'evidence_id': evidence_id})
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(response.json()['detail']['code'], 'assessment_payload_subject_mismatch')

    def test_worker_refuses_model_binding_drift_after_http_submission(self):
        queued, _ = self.enqueue_assessment(bundle(profile='released-l1'))
        original = assessments._source_profile
        def changed(*args):
            source, controls, schema, binding = original(*args)
            return source, controls, schema, {**binding, 'source_digest': 'f' * 128}
        with patch.object(assessments, '_source_profile', side_effect=changed), patch.object(assessments, '_query') as query:
            completed = self.runtime.jobs.run_one(self.runtime.handlers)
            query.assert_not_called()
        self.assertEqual((completed['id'], completed['state'], completed['error']),
            (queued['id'], 'failed', 'assessment_binding_changed'))
        response = self.call('/jobs/' + queued['id'])
        self.assertIsNone(response.json()['job']['result'])

    def test_worker_refuses_changed_bundle_bytes_after_http_submission(self):
        value = bundle(profile='released-l1'); queued, evidence_id = self.enqueue_assessment(value)
        original = self.runtime.evidence.get
        changed = deepcopy(value); changed['payload']['operations']['security_events_recorded'] = False
        def current(repository_id, selected_id):
            raw, receipt = original(repository_id, selected_id)
            return (json.dumps(changed).encode(), receipt) if selected_id == evidence_id else (raw, receipt)
        with patch.object(self.runtime.evidence, 'get', side_effect=current), patch.object(assessments, '_query') as query:
            completed = self.runtime.jobs.run_one(self.runtime.handlers)
            query.assert_not_called()
        self.assertEqual((completed['id'], completed['state'], completed['error']),
            (queued['id'], 'failed', 'assessment_binding_changed'))
        self.assertEqual(original(self.repository_id, evidence_id)[0], json.dumps(value).encode())

    def test_operator_revocation_is_rechecked_by_the_real_cli_worker(self):
        queued, _ = self.enqueue_assessment(bundle(profile='released-l1'))
        self.config['oidc']['grants']['alice'] = {}
        self.run_cli_worker()
        row = self.runtime.jobs.get(queued['id'])
        self.assertEqual((row['state'], row['error']), ('failed', 'operator_authority_revoked'))
        self.assertIsNone(row['result'])

    def test_assessment_can_prepare_a_reviewable_scm_candidate_without_remote_writes(self):
        queued, _ = self.enqueue_assessment(bundle(profile='released-l1'))
        self.run_cli_worker()
        token = self.root / 'scm-token'; token.write_text('EXPLICIT-SYNTHETIC-SCM-TOKEN'); token.chmod(0o600)
        wire = WireProvider(REPOSITORY, 'EXPLICIT-SYNTHETIC-SCM-TOKEN')
        self.runtime.providers = ProviderRegistry({self.repository_id: {'token_file': str(token),
            'candidate_prefix': 'axiom-candidates/', 'target_branch': 'main'}}, wire)
        response = self.submit('prepare_proposal', {'evaluation_job_id': queued['id'],
            'description': 'Review the explicitly declared domain-assessment findings'})
        self.assertEqual(response.status_code, 202, response.text)
        completed = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        planned = self.call('/jobs/' + completed['id'] + '/result', subject='reviewer')
        self.assertEqual(planned.status_code, 200, planned.text)
        plan = planned.json()['result']['plan']
        self.assertEqual(plan['repository_id'], self.repository_id)
        self.assertEqual(plan['base_revision'], 'a' * 40)
        candidate = json.loads(base64.b64decode(plan['files'][0]['content_base64']))
        self.assertEqual(candidate['evaluation']['evaluation']['domain'], 'devsecops')
        self.assertFalse(candidate['official_acceptance'])
        self.assertFalse(candidate['blocking_authorized'])
        self.assertEqual(wire.writes, [])
        self.assertNotIn('EXPLICIT-SYNTHETIC-SCM-TOKEN', planned.text)


if __name__ == '__main__': unittest.main()
