"""Signed HTTP DTO/approval and actual local CLI recovery boundaries.

Isolated synthetic repository/identity, real signed queue snapshots and workers.
No external SCM mutation or human operating acceptance is asserted.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_axiom_runtime_recovery import RecoveryFixture
from test_runtime_api import SigningFixture, request
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import JwtAccessVerifier
from lib.axiom_runtime.bootstrap import configured_policy, create_runtime
from lib.axiom_runtime.contracts import digest
from lib.axiom_runtime.providers import _derived


class RecoveryPipelineAPITests(RecoveryFixture, unittest.TestCase):
    def setUp(self):
        self.initialize()
        self.signing = SigningFixture()

    def api(self, runtime):
        oidc = self.config['oidc']
        verifier = JwtAccessVerifier(issuer=oidc['issuer'], audience=oidc['audience'],
            jwks_url=oidc['jwks_url'], policy=configured_policy(self.config), jwks_loader=self.signing.jwks)
        app = FastAPI()
        app.include_router(create_runtime_api(runtime.jobs, verifier, application=runtime))
        app.add_middleware(RuntimeRequestBoundary)
        return app

    def call(self, api, path, *, subject='reviewer', **kwargs):
        return request(api, path, token=self.signing.token(subject=subject,
            issuer=self.config['oidc']['issuer'], audience=self.config['oidc']['audience']), **kwargs)

    def saved_config(self, value, name):
        path = self.folder / name
        path.write_text(json.dumps(value)); path.chmod(0o600)
        return path

    def cli(self, config, action, *arguments, success=True):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': str(ROOT / 'scripts')}
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), action,
            '--config', str(config), '--subject', 'operator', *arguments], env=env,
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result

    def test_signed_restore_http_preserves_gate_and_requires_fresh_independent_exact_plan(self):
        raw = b'{"candidate":true}\n'
        plan = _derived({'version': 1, 'repository_id': self.repo_id, 'repository': self.repo,
            'base_revision': 'a' * 40, 'target_branch': 'main', 'evaluation_digest': 'b' * 128,
            'description': 'Isolated candidate bytes', 'title': 'Recovery candidate',
            'files': [{'path': 'axiom-candidates/report.json', 'content_base64': base64.b64encode(raw).decode(),
                'sha512': hashlib.sha512(raw).hexdigest(), 'size': len(raw)}]})
        evaluation = self.queue_evidence('evaluation')
        self.app.jobs.run_one(self.app.handlers)
        parent = self.app.jobs.submit('prepare_proposal', self.repo_id,
            {'evaluation_job_id': evaluation['id']}, actor=self.actor, idempotency_key='plan')
        self.app.jobs.run_one({'prepare_proposal': lambda *_: {'plan': plan, 'action': 'create_candidate_change'}})
        parent = self.app.jobs.get(parent['id'])
        job = self.app.jobs.submit('apply_proposal', self.repo_id,
            {'proposal_job_id': parent['id'], 'parent_result_digest': digest(parent['result'])},
            actor=self.actor, idempotency_key='apply')
        self.app.jobs.approve(job['id'], actor=self.reviewer, plan_digest=job['plan_digest'])
        path = self.capture(); self.restore(path)
        runtime = create_runtime(self.target())
        try:
            api = self.api(runtime)
            detail = self.call(api, '/jobs/' + job['id'])
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.json()['job']['recovery']['state'], 'blocked')
            listing = self.call(api, '/repositories/' + self.repo_id + '/jobs')
            self.assertEqual(listing.status_code, 200, listing.text)
            self.assertEqual(listing.json()['jobs'][0]['recovery']['checkpoint_id'], 'queue-1')
            review = self.call(api, '/jobs/' + job['id'] + '/proposal-review')
            self.assertEqual(review.status_code, 200, review.text)
            self.assertFalse(review.json()['approval_allowed'])
            blocked = self.call(api, '/jobs/' + job['id'] + '/approve', method='POST',
                body={'plan_digest': job['plan_digest']})
            self.assertEqual(blocked.status_code, 409, blocked.text)
        finally:
            runtime.close()
        self.resume()
        runtime = create_runtime(self.target())
        try:
            api = self.api(runtime)
            review = self.call(api, '/jobs/' + job['id'] + '/proposal-review')
            self.assertTrue(review.json()['approval_allowed'], review.text)
            own = self.call(api, '/jobs/' + job['id'] + '/approve', subject='operator', method='POST',
                body={'plan_digest': job['plan_digest']})
            self.assertEqual(own.status_code, 403, own.text)
            approved = self.call(api, '/jobs/' + job['id'] + '/approve', method='POST',
                body={'plan_digest': review.json()['approval_plan_digest']})
            self.assertEqual(approved.status_code, 200, approved.text)
            self.assertIsNone(approved.json()['job'].get('recovery'))
            calls = []
            result = runtime.jobs.run_one({'apply_proposal': lambda current, cancelled:
                calls.append(current['id']) or {'isolated_handler': True}})
            self.assertEqual(result['state'], 'succeeded'); self.assertEqual(calls, [job['id']])
            self.assertIsNone(runtime.jobs.run_one({'apply_proposal': lambda *_: self.fail('unexpected replay')}))
        finally:
            runtime.close()

    def test_actual_cli_inventory_resume_and_worker_with_private_source_configuration(self):
        job = self.queue_evidence(); path = self.capture(); self.restore(path)
        source = self.saved_config(self.config, 'source.json')
        target = self.saved_config(self.target(), 'target.json')
        inventory = self.cli(target, 'recovery-inventory')
        self.assertEqual(inventory['state'], 'blocked')
        arguments = ('--checkpoint-id', 'queue-1', '--inventory-digest', inventory['inventory_digest'])
        self.cli(target, 'recovery-resume', *arguments, success=False)
        admitted = self.cli(target, 'recovery-resume', *arguments, '--source-config', str(source))
        self.assertEqual(admitted['state'], 'admitted')
        self.assertEqual(admitted['resumable_job_ids'], [job['id']])
        runtime = create_runtime(self.target())
        try:
            result = runtime.jobs.run_one(runtime.handlers)
            self.assertEqual(result['id'], job['id']); self.assertEqual(result['state'], 'succeeded')
        finally:
            runtime.close()

    def test_actual_cli_discard_is_bound_to_current_inventory_and_exact_input_actor(self):
        upload = self.app.originals.begin(self.repo_id, maximum_bytes=64, actor=self.actor,
            idempotency_key='interrupted', attempt_id='interrupted', check=self.app.assert_operating_lease)
        upload.write(b'partial'); upload.stream.flush(); os.fsync(upload.stream.fileno())
        upload.stream.close(); upload.stream = None; upload.finished = True
        path = self.capture(); self.restore(path)
        target = self.saved_config(self.target(), 'target.json')
        source = self.saved_config(self.config, 'source.json')
        inventory = self.cli(target, 'recovery-inventory')
        arguments = ('--checkpoint-id', 'queue-1', '--inventory-digest', inventory['inventory_digest'],
            '--repository-id', self.repo_id, '--idempotency-key', 'interrupted', '--attempt-id', 'interrupted')
        self.cli(target, 'recovery-discard-attempt', *arguments, '--input-actor', 'foreign', success=False)
        result = self.cli(target, 'recovery-discard-attempt', *arguments, '--input-actor', self.actor)
        self.assertTrue(result['discarded'])
        fresh = self.cli(target, 'recovery-inventory')
        self.assertNotEqual(fresh['inventory_digest'], inventory['inventory_digest'])
        admitted = self.cli(target, 'recovery-resume', '--checkpoint-id', 'queue-1',
            '--inventory-digest', fresh['inventory_digest'], '--source-config', str(source))
        self.assertEqual(admitted['state'], 'admitted')

    def test_actual_queue_backup_restore_cli_requires_source_context_then_resumes_real_worker(self):
        job = self.queue_evidence()
        self.app.close()
        source = self.saved_config(self.config, 'source.json')
        target = self.saved_config(self.target(), 'target.json')
        registry = self.saved_config({'schema_version': 1, 'keys': [{
            'key_id': 'queue-test', 'public_key_path': str(self.public),
            'public_key_sha512': hashlib.sha512(self.public.read_bytes()).hexdigest(),
            'not_before': '2020-01-01T00:00:00Z', 'not_after': '2035-01-01T00:00:00Z'}]}, 'trust.json')
        encryption = self.folder / 'backup-encryption.key'
        encryption.write_bytes(self.backup_key); encryption.chmod(0o600)
        bundle = self.folder / 'cli-queue.checkpoint'
        arguments = ('--snapshot-profile', 'queue-v1', '--snapshot-file', str(bundle),
            '--backup-key-file', str(encryption), '--backup-trust-registry', str(registry),
            '--backup-signing-key-id', 'queue-test', '--deployment-id', 'queue-test',
            '--snapshot-id', 'queue-1', '--runtime-revision', 'b' * 40)
        captured = self.cli(source, 'backup-runtime', *arguments, '--backup-signing-key', str(self.private))
        self.assertEqual(captured['status'], 'completed')
        self.assertFalse(captured['keys_included']); self.assertFalse(captured['configuration_included'])
        self.cli(target, 'restore-runtime', *arguments, success=False)
        self.assertFalse(Path(self.target()['state_root']).exists())
        restored = self.cli(target, 'restore-runtime', *arguments, '--source-config', str(source))
        self.assertEqual(restored['status'], 'completed')
        self.assertTrue(restored['restored']['recovery_required'])
        inventory = self.cli(target, 'recovery-inventory')
        admitted = self.cli(target, 'recovery-resume', '--checkpoint-id', 'queue-1',
            '--inventory-digest', inventory['inventory_digest'], '--source-config', str(source))
        self.assertEqual(admitted['state'], 'admitted')
        runtime = create_runtime(self.target())
        try:
            actual = runtime.jobs.run_one(runtime.handlers)
            self.assertEqual(actual['id'], job['id']); self.assertEqual(actual['state'], 'succeeded')
        finally:
            runtime.close()
