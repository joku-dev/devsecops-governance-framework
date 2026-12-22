"""Signed HTTP/CLI uploads -> separate durable worker -> exact originals."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import httpx

import test_source_lifecycle_api as source_fixture
ROOT = source_fixture.ROOT
from axiom_control_center.runtime_api import PREFIX


class OriginalStreamingAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_fixture.SourceLifecycleAPITests.setUpClass()

    def setUp(self):
        self.fixture = source_fixture.SourceLifecycleAPITests(methodName='test_caller_path_is_only_metadata_and_original_bytes_remain_exact')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.runtime.close()
        self.fixture.config['originals'] = {'quota_bytes': 256 * 1024**2, 'max_original_bytes': 64 * 1024**2,
            'deployment_id': 'http-original-test', 'key_id': 'test-runtime-key'}
        self.fixture.config['streaming_snapshot'] = {'max_bytes': 512 * 1024**2}
        self.fixture.save_config(); self.fixture.recompose()

    def upload(self, chunks, *, size=None, subject='alice', key='original-1', headers=None, repo=None):
        async def run():
            actual = {'Content-Type': 'application/octet-stream', 'Idempotency-Key': key, **(headers or {})}
            if subject is not None:
                actual['Authorization'] = 'Bearer ' + self.fixture.signing.token(subject=subject)
            if size is not None: actual['Content-Length'] = str(size)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.fixture.http), base_url='https://control.example') as client:
                return await client.post(PREFIX + '/repositories/' + (repo or self.fixture.repository_id) + '/originals/stages',
                                         content=chunks, headers=actual)
        return asyncio.run(run())

    def test_actual_32mib_chunked_http_and_separate_worker_reopen(self):
        piece = b'STREAMED-SUBJECT-' * 4096
        count = (32 * 1024**2 // len(piece)) + 1
        expected = hashlib.sha512()
        sent = []
        async def chunks():
            for _ in range(count):
                sent.append(len(piece)); expected.update(piece)
                yield piece
        response = self.upload(chunks(), key='large-http')
        self.assertEqual(response.status_code, 201, response.text)
        facts = response.json()['staged_facts']
        self.assertEqual(facts['size_bytes'], sum(sent))
        self.assertGreater(facts['size_bytes'], 24 * 1024**2)
        self.assertEqual(self.fixture.runtime.jobs.list_jobs(self.fixture.repository_id), [])
        imported = self.fixture.complete(self.fixture.submit('import_original', {'staged_facts': facts}, key='large-http'))
        self.assertNotIn('content_base64', json.dumps(imported['payload']))
        self.fixture.runtime.close(); self.fixture.recompose()
        with self.fixture.runtime.originals.open_verified(self.fixture.repository_id, facts['reference']['id']) as original:
            actual = hashlib.sha512(); size = 0
            while chunk := original.stream.read(1024**2): actual.update(chunk); size += len(chunk)
            self.assertEqual(size, sum(sent)); self.assertEqual(actual.digest(), expected.digest())
            self.assertEqual(original.receipt['metadata']['import_job_id'], imported['id'])
        replay = self.fixture.submit('import_original', {'staged_facts': facts}, key='large-http')
        self.assertEqual(replay.status_code, 202, replay.text)
        self.assertEqual(replay.json()['job']['id'], imported['id'])

    def test_permissions_are_checked_before_consuming_stream(self):
        for subject, repo, status in ((None, None, 401), ('reader', None, 403), ('foreign', None, 404)):
            touched = []
            async def chunks():
                touched.append(True); yield b'PRIVATE'
            response = self.upload(chunks(), subject=subject, repo=repo)
            self.assertEqual(response.status_code, status, response.text)
            self.assertEqual(touched, [])
        self.assertEqual(list(self.fixture.runtime.originals.receipt_ids(self.fixture.repository_id)), [])

    def test_length_media_encoding_and_job_fields_are_bounded(self):
        for headers, size, status in (({'Content-Type': 'application/json'}, None, 415),
                                      ({'Content-Encoding': 'gzip'}, None, 415),
                                      ({}, 65 * 1024**2, 413),
                                      ({'Content-Length': '-1'}, None, 400)):
            async def chunks(): yield b'raw'
            response = self.upload(chunks(), headers=headers, size=size)
            self.assertEqual(response.status_code, status, response.text)
        denied = self.fixture.submit('import_original', {'staged_facts': {}, 'path': '/private/secret'})
        self.assertEqual(denied.status_code, 400, denied.text)
        self.assertEqual(self.fixture.runtime.jobs.list_jobs(self.fixture.repository_id), [])

    def test_truncation_and_stream_failure_release_unfinished_attempt(self):
        async def truncated(): yield b'ab'
        self.assertEqual(self.upload(truncated(), size=3).status_code, 409)
        async def broken():
            yield b'part'; raise OSError('private transport detail')
        response = self.upload(broken())
        self.assertEqual(response.status_code, 503, response.text)
        self.assertNotIn('private transport', response.text)
        self.fixture.runtime.originals.assert_quiescent()

    def test_wrong_actor_key_and_revoked_worker_do_not_publish_receipt(self):
        async def chunks(): yield b'raw'
        response = self.upload(chunks(), key='actor-key')
        self.assertEqual(response.status_code, 201, response.text)
        facts = response.json()['staged_facts']
        wrong = self.fixture.submit('import_original', {'staged_facts': facts}, key='other-key')
        self.assertEqual(wrong.status_code, 409, wrong.text)
        queued = self.fixture.submit('import_original', {'staged_facts': facts}, key='actor-key')
        self.assertEqual(queued.status_code, 202, queued.text)
        self.fixture.config['oidc']['grants']['alice'] = {self.fixture.repository_id: ['viewer']}
        self.fixture.save_config(); self.fixture.worker()
        failed = self.fixture.runtime.jobs.get(queued.json()['job']['id'])
        self.assertEqual(failed['state'], 'failed')
        self.assertEqual(list(self.fixture.runtime.originals.receipt_ids(self.fixture.repository_id)), [])
        self.assertEqual(self.fixture.runtime.originals.staged_facts(self.fixture.repository_id, facts['staged_id']), facts)

    def test_lost_upload_response_can_be_recovered_and_resumed_without_second_upload(self):
        async def chunks(): yield b'recover-original'
        response = self.upload(chunks(), key='lost-response')
        self.assertEqual(response.status_code, 201, response.text)
        original = response.json()['staged_facts']
        self.fixture.runtime.close(); self.fixture.recompose()
        recovered = self.fixture.call('/repositories/' + self.fixture.repository_id + '/originals/stages/recover',
            method='POST', body={'idempotency_key': 'lost-response'})
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()['staged_inputs'], [original])
        foreign = self.fixture.call('/repositories/' + self.fixture.repository_id + '/originals/stages/recover',
            method='POST', subject='reader', body={'idempotency_key': 'lost-response'})
        self.assertEqual(foreign.status_code, 403)
        wrong = self.fixture.call('/repositories/' + self.fixture.repository_id + '/originals/stages/recover',
            method='POST', body={'idempotency_key': 'not-the-key'})
        self.assertEqual(wrong.json()['staged_inputs'], [])
        command = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'import-original',
            '--config', str(self.fixture.path), '--repository-id', self.fixture.repository_id,
            '--subject', 'alice', '--idempotency-key', 'lost-response', '--staged-id', original['staged_id']]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.fixture.worker()
        self.assertEqual(self.fixture.runtime.jobs.get(json.loads(result.stdout)['job_id'])['state'], 'succeeded')
        recovered = self.fixture.call('/repositories/' + self.fixture.repository_id + '/originals/stages/recover',
            method='POST', body={'idempotency_key': 'lost-response'})
        self.assertEqual(recovered.json()['staged_inputs'], [])
        self.fixture.runtime.originals.assert_quiescent()

    def discard(self, facts, *, key='discard-input'):
        return subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'discard-original-stage',
            '--config', str(self.fixture.path), '--repository-id', self.fixture.repository_id,
            '--subject', 'alice', '--idempotency-key', key, '--staged-id', facts['staged_id']],
            cwd=ROOT, capture_output=True, timeout=60)

    def test_quiescent_cli_discard_is_audited_and_refuses_live_services(self):
        async def chunks(): yield b'discard-unpublished'
        response = self.upload(chunks(), key='discard-input')
        self.assertEqual(response.status_code, 201, response.text)
        facts = response.json()['staged_facts']
        blocked = self.discard(facts)
        self.assertEqual(blocked.returncode, 2)
        self.assertEqual(self.fixture.runtime.originals.staged_facts(self.fixture.repository_id, facts['staged_id']), facts)
        self.fixture.runtime.close()
        completed = self.discard(facts)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result['status'], 'completed')
        self.assertFalse(result['published_originals_deleted'])
        self.fixture.recompose()
        self.fixture.runtime.originals.assert_quiescent()
        raw, receipt = self.fixture.runtime.evidence.get(self.fixture.repository_id, result['audit_evidence_id'])
        self.assertEqual(json.loads(raw)['intent_evidence_id'], result['intent_evidence_id'])
        self.assertEqual(receipt['metadata']['phase'], 'completed')

    def test_discard_refuses_queued_jobs_until_controlled_cancellation(self):
        async def chunks(): yield b'queued-input'
        response = self.upload(chunks(), key='discard-input')
        facts = response.json()['staged_facts']
        queued = self.fixture.submit('import_original', {'staged_facts': facts}, key='discard-input').json()['job']
        self.fixture.runtime.close()
        blocked = self.discard(facts)
        self.assertEqual(blocked.returncode, 2)
        self.fixture.recompose()
        self.assertEqual(self.fixture.runtime.originals.staged_facts(self.fixture.repository_id, facts['staged_id']), facts)
        self.fixture.runtime.jobs.cancel(queued['id'], actor=queued['actor'])
        self.fixture.runtime.close()
        completed = self.discard(facts)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.fixture.recompose()
        self.assertEqual(self.fixture.runtime.jobs.get(queued['id'])['state'], 'cancelled')
        self.fixture.runtime.originals.assert_quiescent()

    def test_discard_cannot_remove_a_published_original(self):
        async def chunks(): yield b'published-original'
        response = self.upload(chunks(), key='discard-input')
        facts = response.json()['staged_facts']
        imported = self.fixture.complete(self.fixture.submit('import_original', {'staged_facts': facts}, key='discard-input'))
        self.fixture.runtime.close()
        rejected = self.discard(facts)
        self.assertEqual(rejected.returncode, 2)
        self.fixture.recompose()
        with self.fixture.runtime.originals.open_verified(self.fixture.repository_id, imported['result']['original_reference']['id']) as original:
            self.assertEqual(original.stream.read(), b'published-original')

    def test_process_exit_before_finish_is_discoverable_and_explicitly_audited_via_cli(self):
        code = """
import os,sys
from lib.axiom_runtime.bootstrap import create_runtime,load_config,configured_policy
from lib.axiom_runtime.original_intake import begin_intake
config=load_config(sys.argv[1]);app=create_runtime(config)
actor=configured_policy(config).principal({'sub':'alice'},config['oidc']['issuer']).actor
writer=begin_intake(app,sys.argv[2],actor=actor,idempotency_key='partial-input')
writer.write(b'actual-unfinished-input');writer.stream.flush();os._exit(23)
"""
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api'))
        child = subprocess.run([sys.executable, '-c', code, str(self.fixture.path), self.fixture.repository_id],
                               cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(child.returncode, 23, child.stderr)
        recovered = self.fixture.call('/repositories/' + self.fixture.repository_id + '/originals/stages/recover',
            method='POST', body={'idempotency_key': 'partial-input'})
        self.assertEqual(recovered.json()['staged_inputs'], [])
        base = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py')]
        flags = ['--config', str(self.fixture.path), '--repository-id', self.fixture.repository_id,
                 '--subject', 'alice', '--idempotency-key', 'partial-input']
        live = subprocess.run(base + ['recover-original-attempts'] + flags, cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(live.returncode, 2)
        self.fixture.runtime.close()
        found = subprocess.run(base + ['recover-original-attempts'] + flags, cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(found.returncode, 0, found.stderr)
        inventory = json.loads(found.stdout)['unfinished_inputs']
        self.assertEqual(len(inventory), 1)
        self.assertFalse(inventory[0]['finished']); self.assertFalse(inventory[0]['published'])
        self.assertEqual(inventory[0]['reservation_version'], 2)
        completed = subprocess.run(base + ['discard-original-attempt'] + flags + ['--attempt-id', inventory[0]['attempt_id']],
                                   cwd=ROOT, env=env, capture_output=True, timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result['status'], 'completed'); self.assertFalse(result['published_originals_deleted'])
        self.fixture.recompose(); self.fixture.runtime.originals.assert_quiescent()
        raw, receipt = self.fixture.runtime.evidence.get(self.fixture.repository_id, result['audit_evidence_id'])
        self.assertEqual(receipt['metadata'], {'origin': 'original_attempt_reconciliation', 'phase': 'completed'})
        self.assertEqual(json.loads(raw)['operation'], 'discard_unfinished_original_attempt')

    def test_real_cli_operator_file_stream_has_no_path_in_job(self):
        source = self.fixture.root / 'operator-original.bin'
        piece = b'CLI-ORIGINAL-' * 8192
        with source.open('wb') as stream:
            for _ in range(32): stream.write(piece)
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'import-original',
            '--config', str(self.fixture.path), '--repository-id', self.fixture.repository_id,
            '--subject', 'alice', '--idempotency-key', 'cli-original', '--original-file', str(source)],
            cwd=ROOT, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        identifier = json.loads(result.stdout)['job_id']; self.fixture.worker()
        imported = self.fixture.runtime.jobs.get(identifier)
        self.assertEqual(imported['state'], 'succeeded', imported.get('error'))
        self.assertNotIn(str(source), json.dumps(imported))
        with self.fixture.runtime.originals.open_verified(self.fixture.repository_id, imported['result']['original_reference']['id']) as original:
            self.assertEqual(original.size_bytes, source.stat().st_size)
            self.assertEqual(original.stream.read(len(piece)), piece)


if __name__ == '__main__': unittest.main()
