"""Real durable original-intake jobs with current grants and DB publication fence."""
from contextlib import contextmanager
from copy import deepcopy
import base64
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key
from lib.axiom_runtime import original_jobs


class OriginalJobsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.folder=Path(temp.name)
        self.repo={'provider':'github','instance':'https://github.com','native_id':'901','path':'isolated/originals'}
        from lib.axiom_runtime.contracts import repository_identity
        self.repo_id=repository_identity(self.repo)[0];self.actor=principal_key('https://identity.example','operator')
        self.config={'state_root':str(self.folder/'runtime'),'database':{'driver':'sqlite'},
            'evidence_key_base64':base64.b64encode(os.urandom(32)).decode(),'repositories':[self.repo],
            'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
                'grants':{'operator':{self.repo_id:['operator']}}},
            'originals':{'deployment_id':'original-jobs-test','key_id':'runtime-key-1',
                'quota_bytes':64*1024**2,'max_original_bytes':2*1024**3+128*1024**2}}
        self.app=create_runtime(self.config);self.addCleanup(self.app.close)

    def stage(self,key='upload-1',actor=None):
        with self.app.originals.begin(self.repo_id,maximum_bytes=len(b'ACTUAL-ORIGINAL-CONTENT'),attempt_id='upload-stage',
                actor=actor or self.actor,idempotency_key=key,check=self.app.assert_operating_lease) as upload:
            upload.write(b'ACTUAL-ORIGINAL-CONTENT');return upload.finish()

    def prepared(self,facts,key=None):
        return self.app.prepare_submission('import_original',self.repo_id,{'staged_facts':facts},
            actor=self.actor,idempotency_key=key or facts['idempotency_key'])

    def submit(self,facts):
        return self.app.jobs.submit('import_original',self.repo_id,self.prepared(facts),
            idempotency_key=facts['idempotency_key'],actor=self.actor)

    def no_receipt(self,facts):
        with self.assertRaises(RuntimeFault) as caught:self.app.originals.get_receipt(self.repo_id,facts['staged_id'])
        self.assertEqual(caught.exception.status,404)

    def test_completed_stage_process_reopen_reaches_real_job_and_immutable_original(self):
        facts=self.stage();self.app.close();self.app=create_runtime(self.config);self.addCleanup(self.app.close)
        submitted=self.submit(facts);job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['id'],submitted['id']);self.assertEqual(job['state'],'succeeded',job.get('error'))
        result=job['result'];self.assertEqual(result['original_reference'],facts['reference'])
        self.assertFalse(result['derivation_authorized']);self.assertFalse(result['blocking_authorized'])
        self.assertNotIn('evaluation',result)
        with self.app.originals.open_verified(self.repo_id,facts['staged_id']) as original:
            self.assertEqual(original.stream.read(),b'ACTUAL-ORIGINAL-CONTENT')
            self.assertEqual(original.receipt['metadata'],{'origin':'original_intake','import_job_id':job['id'],'actor':self.actor,'authority':'declared_input'})
        original_jobs.validate_snapshot(SimpleNamespace(jobs=self.app.jobs,originals=self.app.originals),job)
        self.app.originals.assert_quiescent()

    def test_prepare_requires_exact_server_actor_idempotency_and_no_extra_authority(self):
        facts=self.stage()
        for actor,key in ((None,'upload-1'),(self.actor,None),('different','upload-1'),(self.actor,'different')):
            with self.subTest(actor=actor,key=key):
                with self.assertRaises(RuntimeFault):original_jobs.prepare(self.app,self.repo_id,{'staged_facts':facts},actor=actor,idempotency_key=key)
        for field,value in (('path','/private/forbidden'),('content',b'no'),('metadata',{'origin':'provider'})):
            with self.assertRaises(RuntimeFault):original_jobs.prepare(self.app,self.repo_id,{'staged_facts':facts,field:value},actor=self.actor,idempotency_key='upload-1')
        self.no_receipt(facts)

    def test_forged_stage_facts_and_other_repository_do_not_transfer_custody(self):
        facts=self.stage();other={**self.repo,'native_id':'902','path':'isolated/other'}
        other_id=self.app.jobs.register_repository(other)['id']
        with self.assertRaises(RuntimeFault):original_jobs.prepare(self.app,other_id,{'staged_facts':facts},actor=self.actor,idempotency_key='upload-1')
        forged=deepcopy(facts);forged['sha256']='0'*64
        with self.assertRaises(RuntimeFault):self.prepared(forged)
        self.no_receipt(facts)

    def test_revoked_grant_after_body_verification_prevents_publication(self):
        facts=self.stage();self.submit(facts);decrypt=self.app.originals._decrypt
        def revoke(*args,**kwargs):
            value=decrypt(*args,**kwargs);self.config['oidc']['grants']['operator'].pop(self.repo_id,None);return value
        with patch.object(self.app.originals,'_decrypt',side_effect=revoke):job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'operator_authority_revoked')
        self.no_receipt(facts);self.assertEqual(self.app.originals.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_grant_is_rechecked_inside_the_locked_publication_guard(self):
        facts=self.stage();self.submit(facts)
        def handler(job,cancelled):
            base=cancelled.publication_guard
            @contextmanager
            def revoke_inside():
                with base():
                    self.config['oidc']['grants']['operator'].pop(self.repo_id,None)
                    yield
            cancelled.publication_guard=revoke_inside
            return original_jobs.execute(self.app,job,cancelled)
        job=self.app.jobs.run_one({'import_original':handler})
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'operator_authority_revoked');self.no_receipt(facts)

    def test_operating_lease_loss_after_body_prevents_publication(self):
        facts=self.stage();self.submit(facts);decrypt=self.app.originals._decrypt;lost=[];original_check=self.app.assert_operating_lease
        def body(*args,**kwargs):
            value=decrypt(*args,**kwargs);lost.append(True);return value
        def check():
            if lost:raise RuntimeFault('runtime_operating_lease_lost',503)
            original_check()
        with patch.object(self.app.originals,'_decrypt',side_effect=body),patch.object(self.app,'assert_operating_lease',side_effect=check):job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'runtime_operating_lease_lost');self.no_receipt(facts)

    def test_cancel_before_publication_stops_worker_and_retains_finished_input(self):
        facts=self.stage();self.submit(facts);decrypt=self.app.originals._decrypt
        def cancel(*args,**kwargs):
            value=decrypt(*args,**kwargs)
            self.app.jobs.cancel(self.current_job_id,actor=self.actor);return value
        self.current_job_id=self.app.jobs.list_jobs(self.repo_id)[0]['id']
        with patch.object(self.app.originals,'_decrypt',side_effect=cancel):job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['state'],'cancelled');self.no_receipt(facts)
        self.assertEqual(self.app.originals.staged_facts(self.repo_id,facts['staged_id']),facts)
        with self.assertRaises(RuntimeFault):self.app.originals.assert_quiescent()

    def test_worker_rechecks_real_stored_job_idempotency_if_prepare_is_bypassed(self):
        facts=self.stage()
        self.app.jobs.submit('import_original',self.repo_id,{'staged_facts':facts},idempotency_key='other-key',actor=self.actor)
        job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'original_job_idempotency_mismatch');self.no_receipt(facts)

    def test_crash_after_receipt_before_job_completion_replays_same_stage_and_result(self):
        self.app.jobs.clock=lambda:100.0
        facts=self.stage();self.submit(facts)
        def crash(job,cancelled):
            original_jobs.execute(self.app,job,cancelled);raise SystemExit('isolated postreceipt crash')
        with self.assertRaises(SystemExit):self.app.jobs.run_one({'import_original':crash})
        receipt=self.app.originals.get_receipt(self.repo_id,facts['staged_id'])
        self.app.jobs.clock=lambda:401.0;self.app.jobs.recover()
        replay=self.submit(facts);job=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(job['id'],replay['id']);self.assertEqual(job['state'],'succeeded',job.get('error'))
        self.assertEqual(job['result']['original_reference']['id'],receipt['id'])
        self.assertEqual(len(list(self.app.originals.receipt_ids(self.repo_id))),1)

    def test_full_body_pass_never_runs_inside_db_publication_guard(self):
        facts=self.stage();self.submit(facts);inside=[];calls=[];decrypt=self.app.originals._decrypt
        def body(*args,**kwargs):
            self.assertFalse(inside);calls.append(True);return decrypt(*args,**kwargs)
        def handler(job,cancelled):
            guard=cancelled.publication_guard
            @contextmanager
            def tracked():
                with guard():
                    inside.append(True)
                    try:yield
                    finally:inside.pop()
            cancelled.publication_guard=tracked
            return original_jobs.execute(self.app,job,cancelled)
        with patch.object(self.app.originals,'_decrypt',side_effect=body):job=self.app.jobs.run_one({'import_original':handler})
        self.assertEqual(job['state'],'succeeded',job.get('error'));self.assertEqual(len(calls),1)

    def test_missing_live_fence_is_not_treated_as_ordinary_worker_permission(self):
        facts=self.stage();self.submit(facts)
        job=self.app.jobs.run_one({'import_original':lambda job,cancelled:original_jobs.execute(self.app,job,lambda:False)})
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'original_job_live_authority_or_fence_required');self.no_receipt(facts)

    def snapshot_options(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey
        key=MLDSA65PrivateKey.generate();private=self.folder/'backup-private';public=self.folder/'backup-public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        signer=CryptographySigner(KeyRegistry({'original-job-backup':TrustKey('original-job-backup',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}))
        self.config['streaming_snapshot']={'max_bytes':128*1024**2}
        return {'deployment_id':'original-jobs-test','runtime_revision':'a'*40,'snapshot_id':'original-chain',
            'encryption_key':os.urandom(32),'signer':signer,'key_id':'original-job-backup','private_key_path':private,
            'validate_closure':original_jobs.validate_snapshot}

    def test_complete_streaming_restore_retains_actual_original_job_result_and_events(self):
        from lib.axiom_runtime import streaming_snapshots
        facts=self.stage();self.submit(facts);job=self.app.jobs.run_one(self.app.handlers);events=self.app.jobs.events(job['id'])
        self.assertEqual(job['state'],'succeeded');self.app.close()
        options=self.snapshot_options();bundle=self.folder/'original-chain.axs'
        context=streaming_snapshots.snapshot_context(self.config,**{key:options[key] for key in ('deployment_id','runtime_revision','snapshot_id')},signing_key_id=options['key_id'])
        streaming_snapshots.backup_runtime(self.config,bundle,**options)
        target={**self.config,'state_root':str(self.folder/'restored')}
        restored=streaming_snapshots.restore_runtime(target,bundle,expected_context=context,encryption_key=options['encryption_key'],verifier=options['signer'],validate_closure=original_jobs.validate_snapshot)
        self.assertEqual(restored['jobs'],1)
        app=create_runtime(target);self.addCleanup(app.close)
        self.assertEqual(app.jobs.get(job['id']),job);self.assertEqual(app.jobs.events(job['id']),events)
        original_jobs.validate_snapshot(app,job)
        with app.originals.open_verified(self.repo_id,job['result']['original_reference']['id']) as original:self.assertEqual(original.stream.read(),b'ACTUAL-ORIGINAL-CONTENT')

    def test_real_queued_original_job_and_ready_stage_are_not_omitted_from_snapshot(self):
        from lib.axiom_runtime import streaming_snapshots
        from lib.axiom_runtime.backups import BackupError
        facts=self.stage();job=self.submit(facts);self.app.close();options=self.snapshot_options()
        with self.assertRaisesRegex(BackupError,'active_jobs'):
            streaming_snapshots.backup_runtime(self.config,self.folder/'forbidden.axs',**options)
        self.assertFalse((self.folder/'forbidden.axs').exists())
        app=create_runtime(self.config);self.addCleanup(app.close)
        self.assertEqual(app.jobs.get(job['id'])['state'],'queued');self.assertEqual(app.originals.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_historical_closure_keeps_original_result_without_current_grant_or_assessment(self):
        facts=self.stage();self.submit(facts);job=self.app.jobs.run_one(self.app.handlers)
        self.config['oidc']['grants']['operator'].pop(self.repo_id,None)
        with patch.object(self.app,'authorize',side_effect=AssertionError('Historical restore must not authorize new work')):
            original_jobs.validate_snapshot(self.app,job)
        changed=deepcopy(job);changed['result']['blocking_authorized']=True
        with self.assertRaises(RuntimeFault):original_jobs.validate_snapshot(self.app,changed)
        record=self.app.originals.get_receipt(self.repo_id,facts['staged_id'])
        (self.app.originals.root/'objects'/(record['object_id']+'.blob')).unlink()
        with self.assertRaises(RuntimeFault):original_jobs.validate_snapshot(self.app,job)


if __name__=='__main__':unittest.main()
