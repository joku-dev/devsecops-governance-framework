"""Authenticated source custody -> comparison -> separate reviewer and CLI worker."""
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
from test_runtime_api import SigningFixture, ISSUER, AUDIENCE, request
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from lib.axiom_runtime.bootstrap import configured_policy, create_runtime, load_config
from lib.axiom_runtime.contracts import repository_identity
from lib.axiom_runtime.source_jobs import comparison, original

REPOSITORY = {'provider': 'github', 'instance': 'https://github.com', 'native_id': 'source-test', 'path': 'team/source'}
OTHER = {**REPOSITORY, 'native_id': 'other', 'path': 'team/other'}


class SourceLifecycleAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-source-api-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repository_id = repository_identity(REPOSITORY)[0]
        self.other_id = repository_identity(OTHER)[0]
        self.config = {'state_root': str(self.root / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
            'repositories': [deepcopy(REPOSITORY), deepcopy(OTHER)],
            'oidc': {'issuer': ISSUER, 'audience': AUDIENCE, 'jwks_url': 'https://identity.example/jwks',
                'service_subjects': ['service'],
                'grants': {'alice': {self.repository_id: ['operator', 'reviewer']},
                           'reader': {self.repository_id: ['viewer']},
                           'reviewer': {self.repository_id: ['reviewer']},
                           'service': {self.repository_id: ['operator', 'reviewer']},
                           'foreign': {self.other_id: ['operator', 'reviewer']}}}}
        self.path = self.root / 'config.json'
        self.save_config()
        self.apps = []
        self.addCleanup(lambda: [app.close() for app in self.apps])
        self.recompose()
        self.counter = 0

    def save_config(self):
        self.path.write_text(json.dumps(self.config)); self.path.chmod(0o600)

    def recompose(self):
        self.runtime = create_runtime(load_config(self.path)); self.apps.append(self.runtime)
        self.http = FastAPI()
        self.http.include_router(create_runtime_api(self.runtime.jobs,
            self.signing.verifier(configured_policy(self.config)), application=self.runtime))
        self.http.add_middleware(RuntimeRequestBoundary)

    def call(self, path, *, subject='alice', **kwargs):
        token = self.signing.token(subject=subject) if subject is not None else None
        return request(self.http, path, token=token, **kwargs)

    def submit(self, kind, payload, *, subject='alice', repo=None, key=None):
        self.counter += 1
        return self.call('/jobs', method='POST', subject=subject,
            headers={'Idempotency-Key': key or ('source-' + str(self.counter))},
            body={'kind': kind, 'repository_id': repo or self.repository_id, 'payload': payload})

    def worker(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api'))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'worker',
            '--config', str(self.path), '--once'], cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(self.config['evidence_key_base64'].encode(), result.stdout + result.stderr)

    def complete(self, response):
        self.assertEqual(response.status_code, 202, response.text)
        job_id = response.json()['job']['id']; self.worker()
        job = self.runtime.jobs.get(job_id)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        return job

    def intake(self, version, statement, *, path='incoming/policy.txt', format='text'):
        raw = ('[DSCB-L1-REQ-001] ' + statement + '\n').encode()
        job = self.complete(self.submit('intake_source', {'source_id': 'DECLARED-POLICY',
            'source_path': path, 'format': format, 'version': version,
            'content_base64': base64.b64encode(raw).decode()}))
        return job, raw

    def compared(self):
        before, _ = self.intake('1', 'Retain evidence for30days.')
        after, _ = self.intake('2', 'Retain evidence for90days.')
        return self.complete(self.submit('compare_sources', {'old_source_job_id': before['id'], 'new_source_job_id': after['id']}))

    def review_payload(self, job):
        return {'comparison_job_id': job['id'], 'comparison_digest': job['result']['comparison']['comparison_digest'],
            'decision': 'request_changes', 'rationale': 'The changed retention needs a separate owner decision.'}

    def test_signed_http_original_custody_comparison_separate_reviewer_survive_restart(self):
        compared = self.compared()
        value = compared['result']['comparison']
        self.assertEqual(value['summary']['changed'], 1)
        self.assertEqual(value['before']['source']['version'], '1')
        self.assertEqual(value['after']['source']['version'], '2')
        self.assertFalse(value['governance_source_decision_verified'])
        reviewed = self.complete(self.submit('record_source_review', self.review_payload(compared), subject='reviewer'))
        self.assertEqual(reviewed['result']['review']['review_semantics'], 'recommendation_only')
        self.assertEqual(reviewed['result']['review']['reviewer_authentication'], 'runtime_grant_rechecked')
        self.assertFalse(reviewed['result']['review']['derivation_authorized'])
        self.assertTrue(reviewed['result']['review']['source_owner_decision_required'])
        self.runtime.close(); self.recompose()
        _, restored, _, _ = comparison(self.runtime, self.repository_id, compared['id'])
        self.assertEqual(restored, value)
        result = self.call('/jobs/' + reviewed['id'] + '/result', subject='reader')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['result'], reviewed['result'])

    def test_caller_path_is_only_metadata_and_original_bytes_remain_exact(self):
        sentinel = self.root / 'private.txt'; sentinel.write_bytes(b'NEVER-READ-THIS-LOCAL-FILE')
        imported, raw = self.intake('declared-version', 'Retain original bytes.', path=str(sentinel))
        _, version, _ = original(self.runtime, self.repository_id, imported['id'])
        self.assertEqual(version.original_bytes, raw)
        self.assertNotIn(b'NEVER-READ', version.original_bytes)
        self.assertEqual(version.source.source_path, str(sentinel))
        self.assertEqual(imported['result']['source']['source']['identifier_origin'], 'unverified')
        self.assertEqual(imported['result']['authority'], 'candidate')

    def test_reader_operator_service_and_importer_cannot_record_review(self):
        compared = self.compared(); payload = self.review_payload(compared)
        for subject in ('reader', 'service', 'alice'):
            with self.subTest(subject=subject):
                denied = self.submit('record_source_review', payload, subject=subject)
                self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(self.submit('record_source_review', payload, subject='foreign').status_code, 404)
        self.assertEqual(self.submit('record_source_review', payload, subject=None).status_code, 401)
        self.assertEqual(self.submit('compare_sources', {'old_source_job_id': 'x', 'new_source_job_id': 'y'}, subject='reviewer').status_code, 403)

    def test_review_digest_actor_and_derivation_payload_cannot_be_substituted(self):
        compared = self.compared()
        for change in ({'comparison_digest': 'f' * 128}, {'reviewer_actor': 'fake'},
                       {'derivation_authorized': True}, {'decision': 'approve_source'}):
            payload = {**self.review_payload(compared), **change}
            response = self.submit('record_source_review', payload, subject='reviewer')
            self.assertEqual(response.status_code, 400, response.text)

    def test_worker_rechecks_revoked_reviewer_service_classification_and_issuer(self):
        for change in ('grant', 'service', 'issuer'):
            with self.subTest(change=change):
                # Separate temporary runtime per case avoids restoring a revoked grant on a queued job.
                if change != 'grant':
                    self.config['oidc']['grants']['reviewer'] = {self.repository_id: ['reviewer']}
                    self.config['oidc']['service_subjects'] = ['service']
                    self.config['oidc']['issuer'] = ISSUER
                    self.save_config(); self.runtime.close(); self.recompose()
                compared = self.compared()
                response = self.submit('record_source_review', self.review_payload(compared), subject='reviewer')
                self.assertEqual(response.status_code, 202, response.text)
                if change == 'grant': self.config['oidc']['grants'].pop('reviewer')
                elif change == 'service': self.config['oidc']['service_subjects'].append('reviewer')
                else: self.config['oidc']['issuer'] = 'https://other-issuer.example'
                self.save_config(); self.worker()
                job = self.runtime.jobs.get(response.json()['job']['id'])
                self.assertEqual(job['state'], 'failed')
                self.assertEqual(job['error'], 'reviewer_authority_revoked')
                self.assertIsNone(job['result'])

    def test_comparison_requires_same_repository_successful_distinct_originals(self):
        imported, _ = self.intake('1', 'Retain bytes.')
        for left, right in ((imported['id'], imported['id']), (imported['id'], 'missing')):
            response = self.submit('compare_sources', {'old_source_job_id': left, 'new_source_job_id': right})
            self.assertIn(response.status_code, (400, 404, 409))
        response = self.submit('compare_sources', {'old_source_job_id': imported['id'], 'new_source_job_id': 'missing'}, subject='foreign', repo=self.other_id)
        self.assertIn(response.status_code, (404, 409))

    def test_local_cli_comparison_and_reviewer_use_the_same_durable_services(self):
        before,_=self.intake('1','Retain evidence for30days.')
        after,_=self.intake('2','Retain evidence for90days.')
        def cli(action,subject,*flags):
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',
                PYTHONPATH=str(ROOT/'scripts')+os.pathsep+str(ROOT/'services/control-center-api'))
            result=subprocess.run([sys.executable,str(ROOT/'scripts/axiom_runtime.py'),action,
                '--config',str(self.path),'--repository-id',self.repository_id,'--subject',subject,
                '--idempotency-key','cli-'+action,*flags],cwd=ROOT,env=env,capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.worker()
            job=self.runtime.jobs.get(json.loads(result.stdout)['job_id'])
            self.assertEqual(job['state'],'succeeded',job.get('error'))
            return job
        compared=cli('compare-sources','alice','--old-source-job-id',before['id'],'--new-source-job-id',after['id'])
        reviewed=cli('record-source-review','reviewer','--comparison-job-id',compared['id'],
            '--comparison-digest',compared['result']['comparison']['comparison_digest'],
            '--decision','request_changes','--rationale','Changed retention requires owner decision.')
        self.assertEqual(reviewed['result']['review']['review_semantics'],'recommendation_only')
        self.assertFalse(reviewed['result']['review']['governance_source_decision_verified'])

    def test_cancellation_after_parsing_does_not_publish_an_original_receipt(self):
        from lib.axiom_runtime import source_jobs
        response=self.submit('intake_source',{'source_id':'CANCEL','format':'text',
            'content_base64':base64.b64encode(b'[DSCB-L1-REQ-001] Retain bytes.').decode()})
        self.assertEqual(response.status_code,202,response.text)
        job_id=response.json()['job']['id'];real_import=source_jobs.import_version
        def parsing(*args,**kwargs):
            value=real_import(*args,**kwargs)
            self.runtime.jobs.cancel(job_id,actor='test-cancellation')
            return value
        with patch.object(source_jobs,'import_version',side_effect=parsing),patch.object(self.runtime.evidence,'put') as put:
            self.runtime.jobs.run_one(self.runtime.handlers)
            put.assert_not_called()
        self.assertEqual(self.runtime.jobs.get(job_id)['state'],'cancelled')

    def test_legacy_intake_has_no_retroactive_original_custody(self):
        payload = {'source_id': 'legacy', 'format': 'text', 'content_base64': base64.b64encode(b'old').decode()}
        legacy = self.runtime.jobs.submit('intake_source', self.repository_id, payload, idempotency_key='legacy', actor='legacy')
        self.runtime.jobs.run_one({'intake_source': lambda *_: {'source': {}, 'authority': 'candidate', 'derivation_authorized': False}})
        imported, _ = self.intake('1', 'Retain bytes.')
        response = self.submit('compare_sources', {'old_source_job_id': legacy['id'], 'new_source_job_id': imported['id']})
        self.assertEqual(response.status_code, 409)
        self.assertIn('source_original_reimport_required', response.text)

    def test_review_submission_is_idempotent_for_exact_comparison_and_rationale(self):
        compared = self.compared(); payload = self.review_payload(compared)
        first = self.submit('record_source_review', payload, subject='reviewer', key='one-review')
        second = self.submit('record_source_review', payload, subject='reviewer', key='one-review')
        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(first.json()['job']['id'], second.json()['job']['id'])
        self.assertEqual(self.submit('record_source_review', {**payload, 'rationale': 'Different review'}, subject='reviewer', key='one-review').status_code, 409)
