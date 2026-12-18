"""Receipt-bound scanner verification through signed HTTP and separate native workers."""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_source_lifecycle_api as fixture
ROOT = Path(__file__).resolve().parents[3]
REVISION = 'a' * 40


class EvidenceAssuranceAPITests(unittest.TestCase):
    # Reuse only common authenticated runtime fixture methods, never its test cases.
    setUpClass = classmethod(fixture.SourceLifecycleAPITests.setUpClass.__func__)
    setUp = fixture.SourceLifecycleAPITests.setUp
    save_config = fixture.SourceLifecycleAPITests.save_config
    recompose = fixture.SourceLifecycleAPITests.recompose
    call = fixture.SourceLifecycleAPITests.call
    submit = fixture.SourceLifecycleAPITests.submit
    worker = fixture.SourceLifecycleAPITests.worker
    complete = fixture.SourceLifecycleAPITests.complete

    def originals(self, *, produced_at='now', extra=None):
        value = {'scanner': {'name': 'Trivy', 'version': 'SYNTHETIC-API-TEST'},
            'artifact': 'app.bin', 'findings': [{'id': 'SYNTHETIC-CVE-CRITICAL', 'severity': 'critical'}],
            'max_severity': 'low'}
        if produced_at == 'now': value['produced_at'] = datetime.now(timezone.utc).isoformat()
        elif produced_at is not None: value['produced_at'] = produced_at
        if extra: value.update(extra)
        scan = json.dumps(value).encode(); subject = b'ACTUAL-ORIGINAL-SUBJECT-API-TEST'
        ids = []
        for raw in (scan, subject):
            job = self.complete(self.submit('intake_evidence', {'content_base64': base64.b64encode(raw).decode(),
                'metadata': {'origin': 'explicitly_declared_test_input'}}))
            ids.append(job['result']['id'])
        return {'profile': 'vulnerability-scan-v1', 'scan_evidence_id': ids[0],
            'subject_evidence_id': ids[1], 'revision': REVISION}, scan, subject

    def test_signed_http_worker_recomputes_originals_and_keeps_scope_after_restart(self):
        payload, scan, subject = self.originals()
        job = self.complete(self.submit('verify_evidence', payload))
        wrapper = job['result']['verification']; typed = wrapper['typed_result']
        self.assertEqual(typed['observations']['observed_max_severity'], 'critical')
        self.assertFalse(typed['observations']['severity_consistent'])
        self.assertEqual(typed['observations']['subject_binding']['mode'], 'selected_receipt_pair')
        self.assertFalse(typed['observations']['subject_binding']['scanner_attested'])
        for role, raw in (('scan', scan), ('subject', subject)):
            self.assertEqual(typed['originals'][role]['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(typed['originals'][role]['sha512'], hashlib.sha512(raw).hexdigest())
        self.assertEqual(wrapper['evidence_trust'], 'integrity_verified')
        self.assertFalse(wrapper['official_compliance_result'])
        self.assertFalse(wrapper['production_approval'])
        self.assertFalse(wrapper['risk_acceptance'])
        self.assertFalse(wrapper['governance_acceptance'])
        checks = {row['id']: row['result'] for row in typed['trust']['checks']}
        for name in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run',
                     'baseline_ref_resolved', 'replay_key_unique', 'attestation_signature_valid'):
            self.assertEqual(checks[name], 'not_evaluated')
        self.assertFalse(typed['full_measured_assessment'])
        self.runtime.close(); self.recompose()
        response = self.call('/jobs/' + job['id'] + '/result', subject='reader')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result'], job['result'])
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.submit('prepare_proposal', {'evaluation_job_id': job['id'], 'description': 'Cannot approve from typed verification'}).status_code, 409)

    def test_optimistic_producer_proof_does_not_replace_missing_independent_evidence(self):
        payload, _, _ = self.originals(extra={'trust': {'effective_level': 'attested', 'checks': [{'id': 'producer_run_resolved', 'result': 'pass'}]},
            'official_compliance_result': True, 'production_approval': True})
        typed = self.complete(self.submit('verify_evidence', payload))['result']['verification']['typed_result']
        self.assertEqual(typed['trust']['effective_level'], 'integrity_verified')
        self.assertEqual(typed['trust']['producer_provenance'], 'unverified')
        self.assertFalse(typed['official_compliance_result'])
        self.assertIn('scanner_subject_relationship_unattested', typed['scope_unknowns'])

    def test_missing_stale_and_future_production_times_never_use_intake_time(self):
        for stamp in (None, (datetime.now(timezone.utc)-timedelta(days=2)).isoformat(),
                      (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()):
            with self.subTest(stamp=stamp):
                payload, _, _ = self.originals(produced_at=stamp)
                typed = self.complete(self.submit('verify_evidence', payload))['result']['verification']['typed_result']
                check = next(row for row in typed['trust']['checks'] if row['id'] == 'freshness_evaluated')
                self.assertNotEqual(check['result'], 'pass')
                self.assertEqual(typed['trust']['effective_level'], 'integrity_verified')
                self.assertEqual(typed['produced_at'], stamp)

    def test_viewer_reviewer_foreign_and_anonymous_cannot_submit_or_read_foreign_inputs(self):
        payload, _, _ = self.originals()
        for subject in ('reader', 'reviewer'):
            response = self.submit('verify_evidence', payload, subject=subject)
            self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.submit('verify_evidence', payload, subject='foreign').status_code, 404)
        self.assertEqual(self.submit('verify_evidence', payload, subject=None).status_code, 401)
        self.assertIn(self.submit('verify_evidence', payload, subject='foreign', repo=self.other_id).status_code, (404,409))

    def test_profile_caller_paths_overrides_and_unsupported_handler_claims_rejected(self):
        payload, _, _ = self.originals()
        for change in ({'profile': 'arbitrary-code'}, {'scan_path': '/etc/passwd'}, {'produced_at': datetime.now(timezone.utc).isoformat()},
                       {'origin': 'provider_observed'}, {'handler': 'os.system'}, {'revision': 'short'}):
            with self.subTest(change=change):
                response = self.submit('verify_evidence', {**payload, **change})
                self.assertEqual(response.status_code, 400, response.text)

    def test_worker_rechecks_revoked_operator_before_any_derived_receipt(self):
        payload, _, _ = self.originals()
        response = self.submit('verify_evidence', payload)
        self.assertEqual(response.status_code, 202, response.text)
        self.config['oidc']['grants']['alice'] = {self.repository_id: ['viewer']}; self.save_config()
        self.worker(); job = self.runtime.jobs.get(response.json()['job']['id'])
        self.assertEqual(job['state'], 'failed')
        self.assertEqual(job['error'], 'operator_authority_revoked')
        self.assertIsNone(job['result'])

    def test_prepared_model_change_is_rejected_at_worker_execution(self):
        from lib.axiom_runtime import evidence_assurance
        payload, _, _ = self.originals()
        response = self.submit('verify_evidence', payload); self.assertEqual(response.status_code, 202, response.text)
        # Never mutate a model in the checkout: the mocked loader changes the apparent bytes in this process only.
        original = evidence_assurance._read
        def changed(name):
            value = original(name)
            return value+b'\n# Simulated model replacement\n' if name == evidence_assurance.MODEL else value
        with patch.object(evidence_assurance, '_read', side_effect=changed):
            self.runtime.jobs.run_one(self.runtime.handlers)
        job = self.runtime.jobs.get(response.json()['job']['id'])
        self.assertEqual(job['state'], 'failed'); self.assertEqual(job['error'], 'assurance_binding_changed')
        self.assertIsNone(job['result'])

    def test_local_cli_submission_uses_the_same_receipts_and_native_worker(self):
        payload, _, _ = self.originals()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT/'scripts')+os.pathsep+str(ROOT/'services/control-center-api'))
        command = [sys.executable,str(ROOT/'scripts/axiom_runtime.py'),'verify-evidence','--config',str(self.path),
            '--repository-id',self.repository_id,'--subject','alice','--idempotency-key','typed-cli',
            '--scan-evidence-id',payload['scan_evidence_id'],'--subject-evidence-id',payload['subject_evidence_id'],
            '--revision',REVISION]
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        self.worker(); job = self.runtime.jobs.get(json.loads(result.stdout)['job_id'])
        self.assertEqual(job['state'],'succeeded',job.get('error'))
        self.assertFalse(job['result']['verification']['production_approval'])

    def test_idempotency_binds_exact_original_receipts_and_revision(self):
        payload, _, _ = self.originals()
        first = self.submit('verify_evidence',payload,key='typed-once')
        second = self.submit('verify_evidence',payload,key='typed-once')
        self.assertEqual(first.status_code,202,first.text)
        self.assertEqual(first.json()['job']['id'],second.json()['job']['id'])
        changed = self.submit('verify_evidence',{**payload,'revision':'b'*40},key='typed-once')
        self.assertEqual(changed.status_code,409,changed.text)
