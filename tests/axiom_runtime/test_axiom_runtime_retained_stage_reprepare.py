"""Real finished-stage authentication/restaging; no update-kernel authority mock."""
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import base64
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.original_intake import begin_intake, restage_retained
from lib.axiom_runtime.originals import CHUNK_BYTES, MAX_RECEIPT_BYTES, MAX_RESERVATION_BYTES


class RetainedStageFixture(unittest.TestCase):
    """Composition only: callers reuse actual SQLite/grants/OriginalStore ports."""
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.folder=Path(temp.name)
        self.repository={'provider':'github','instance':'https://github.com','native_id':'901','path':'test/retained-stage'}
        self.repo=repository_identity(self.repository)[0];self.actor=principal_key('https://identity.example','operator')
        self.config={'state_root':str(self.folder/'runtime'),'database':{'driver':'sqlite'},
            'evidence_key_base64':base64.b64encode(os.urandom(32)).decode(),'repositories':[self.repository],
            'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
                    'grants':{'operator':{self.repo:['operator']}}},
            'originals':{'deployment_id':'retained-stage-test','key_id':'runtime-key-1','quota_bytes':64*1024**2,'max_original_bytes':2*1024**3+128*1024**2}}
        self.app=create_runtime(self.config);self.addCleanup(self.app.close)

    def stage(self,raw=b'ACTUAL retained original bytes',key='old-key',actor=None):
        with begin_intake(self.app,self.repo,actor=actor or self.actor,idempotency_key=key,expected_size=len(raw)) as writer:
            for i in range(0,len(raw),CHUNK_BYTES):writer.write(raw[i:i+CHUNK_BYTES])
            return writer.finish()

    def restage(self,facts,**changes):
        options={'expected_stage_digest':facts['stage_digest'],'actor':self.actor,'new_idempotency_key':'new-key',
                 'check':lambda:None,'publish_guard':nullcontext,**changes}
        return restage_retained(self.app,self.repo,facts['staged_id'],**options)

    def stage_files(self,facts):
        private=self.app.originals._load_stage(self.repo,facts['staged_id'],'.stage')
        root=self.app.originals.root/'staging'
        return {name:(root/name).read_bytes() for name in (facts['staged_id']+'.stage',private['object_id']+'.data',private['object_id']+'.reserve')}

    def assert_no_scratch(self):
        self.assertFalse(any(p.suffix=='.scratch' for p in (self.app.originals.root/'staging').iterdir()))


class RetainedStageReprepareTests(RetainedStageFixture):
    def test_real_authenticated_restage_preserves_old_bytes_and_publishes_new_original(self):
        old=self.stage();before=self.stage_files(old);fresh=self.restage(old)['staged_facts']
        self.assertNotEqual(fresh['staged_id'],old['staged_id']);self.assertEqual(fresh['content_digest'],old['content_digest'])
        self.assertEqual(self.stage_files(old),before);self.assertEqual(self.app.originals.staged_facts(self.repo,old['staged_id']),old)
        prepared=self.app.prepare_submission('import_original',self.repo,{'staged_facts':fresh},actor=self.actor,idempotency_key='new-key')
        submitted=self.app.jobs.submit('import_original',self.repo,prepared,actor=self.actor,idempotency_key='new-key')
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],submitted['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        with self.app.originals.open_verified(self.repo,fresh['staged_id']) as verified:
            self.assertEqual(verified.stream.read(),b'ACTUAL retained original bytes')
            self.assertEqual(verified.receipt['verification']['provenance'],'not_established')
        self.assertEqual(self.stage_files(old),before);self.assert_no_scratch()

    def test_same_content_different_parent_does_not_reconcile_same_new_key(self):
        first=self.stage();second=self.stage(key='second-old-key');fresh=self.restage(first)
        self.assertEqual(first['content_digest'],second['content_digest'])
        with self.assertRaisesRegex(RuntimeFault,'original_restage_key_conflict'):self.restage(second)
        self.assertEqual(self.restage(first),fresh)
        self.assertEqual(len(self.app.originals.staged_inputs(self.repo,actor=self.actor,idempotency_key='new-key')),1)

    def test_lost_response_reuses_exact_stage_and_authenticates_both_bodies(self):
        old=self.stage();before=self.stage_files(old)
        @contextmanager
        def lost():
            yield
            raise RuntimeFault('test_lost_response',503)
        with self.assertRaisesRegex(RuntimeFault,'test_lost_response'):self.restage(old,publish_guard=lost)
        pending=self.app.originals.staged_inputs(self.repo,actor=self.actor,idempotency_key='new-key');self.assertEqual(len(pending),1)
        decrypt=self.app.originals._decrypt;seen=[]
        def tracked(record,*args,**kwargs):
            seen.append(record['id']);return decrypt(record,*args,**kwargs)
        with patch.object(self.app.originals,'_decrypt',side_effect=tracked):recovered=self.restage(old)
        self.assertEqual(recovered['staged_facts'],pending[0]);self.assertEqual(seen,[old['staged_id'],pending[0]['staged_id']])
        self.assertEqual(self.stage_files(old),before);self.assert_no_scratch()

    def test_foreign_actor_and_old_key_are_refused_before_any_body(self):
        old=self.stage();foreign=principal_key('https://identity.example','foreign')
        self.config['oidc']['grants']['foreign']={self.repo:['operator']}
        with patch.object(self.app.originals,'_decrypt',side_effect=AssertionError('no body for unauthorized owner')):
            with self.assertRaisesRegex(RuntimeFault,'original_restage_owner_required'):self.restage(old,actor=foreign)
            with self.assertRaisesRegex(RuntimeFault,'original_restage_new_key_required'):self.restage(old,new_idempotency_key='old-key')
            with self.assertRaises(RuntimeFault):restage_retained(self.app,'foreign',old['staged_id'],expected_stage_digest=old['stage_digest'],actor=self.actor,new_idempotency_key='new-key',check=lambda:None,publish_guard=nullcontext)

    def test_cipher_tamper_never_yields_provisional_plaintext_or_new_stage(self):
        old=self.stage(b'x'*(CHUNK_BYTES+10));private=self.app.originals._load_stage(self.repo,old['staged_id'],'.stage')
        path=self.app.originals.root/'staging'/(private['object_id']+'.data')
        with path.open('r+b') as stream:
            stream.seek(4);byte=stream.read(1);stream.seek(4);stream.write(bytes([byte[0]^1]))
        yielded=[]
        with self.assertRaisesRegex(RuntimeFault,'original_authentication_failed'):
            with self.app.originals.open_verified_stage(self.repo,old['staged_id'],expectedfacts=old):yielded.append(True)
        self.assertEqual(yielded,[])
        with self.assertRaisesRegex(RuntimeFault,'original_authentication_failed'):self.restage(old)
        self.assertEqual(self.app.originals.staged_inputs(self.repo,actor=self.actor,idempotency_key='new-key'),[])
        self.assert_no_scratch()

    def test_parent_binding_and_stable_source_inode_tamper_are_refused(self):
        old=self.stage();fresh=self.restage(old)['staged_facts'];private=self.app.originals._load_stage(self.repo,fresh['staged_id'],'.stage')
        private['retained_stage']['source_stage_id']='a'*32
        # Replace only this test-owned record to inject authenticated wrong-parent metadata.
        (self.app.originals.root/'staging'/(fresh['staged_id']+'.stage')).unlink()
        self.app.originals._save_stage(self.repo,fresh['staged_id'],private,'.stage')
        with self.assertRaisesRegex(RuntimeFault,'original_restage_key_conflict'):self.restage(old)
        source=self.app.originals._load_stage(self.repo,old['staged_id'],'.stage');path=self.app.originals.root/'staging'/(source['object_id']+'.data')
        replaced=[]
        def replace():
            if not replaced:
                replaced.append(True);path.rename(path.with_suffix('.retained'));path.write_bytes(path.with_suffix('.retained').read_bytes());path.chmod(0o600)
        # Replacement occurs after the descriptor opened, at its chunk callback.
        decrypt=self.app.originals._decrypt
        def swap(record,sink,check,**options):
            def during_read():
                check();replace()
            return decrypt(record,sink,during_read,**options)
        with patch.object(self.app.originals,'_decrypt',side_effect=swap):
            with self.assertRaisesRegex(RuntimeFault,'original_object_(changed|replaced)'):
                with self.app.originals.open_verified_stage(self.repo,old['staged_id'],expectedfacts=old):pass
        self.assert_no_scratch()

    def test_partial_tagless_input_remains_opaque_and_legacy_finished_shape_unchanged(self):
        store=self.app.originals
        legacy=self.stage();private=store._load_stage(self.repo,legacy['staged_id'],'.stage');self.assertNotIn('retained_stage',private)
        with store.begin(self.repo,maximum_bytes=32,attempt_id='partial',actor=self.actor,idempotency_key='partial',check=lambda:None) as pending:
            pending.write(b'not completed');pending.stream.flush();os.fsync(pending.stream.fileno())
            before=(store.root/'staging'/(pending.object_id+'.data')).read_bytes()
            with self.assertRaisesRegex(RuntimeFault,'original_stage_not_found'):
                with store.open_verified_stage(self.repo,pending.id,expectedfacts={}):pass
            inventory=store.checkpoint_inventory({self.repo})
            partial=[r for r in inventory['entries'] if r.get('attempt_id')=='partial']
            self.assertTrue(partial);self.assertEqual((store.root/'staging'/(pending.object_id+'.data')).read_bytes(),before)
        self.assertEqual(store.staged_facts(self.repo,legacy['staged_id']),legacy)

    def test_cancel_or_revoked_authority_prevents_return_and_keeps_old_stage(self):
        old=self.stage();before=self.stage_files(old);calls=[]
        def cancel():
            calls.append(True)
            return len(calls)>3
        with self.assertRaisesRegex(RuntimeFault,'original_restage_cancelled'):self.restage(old,check=cancel)
        self.assertEqual(self.stage_files(old),before);self.assert_no_scratch()
        decrypt=self.app.originals._decrypt
        def revoke(*args,**kwargs):
            result=decrypt(*args,**kwargs);self.config['oidc']['grants']['operator'].clear();return result
        with patch.object(self.app.originals,'_decrypt',side_effect=revoke):
            with self.assertRaisesRegex(RuntimeFault,'operator_authority_revoked'):self.restage(old)
        self.assertEqual(self.stage_files(old),before)

    def test_quota_charges_old_scratch_and_new_and_retry_has_one_scratch_at_a_time(self):
        old=self.stage(b'x'*(1024**2));store=self.app.originals;usage=store._usage()
        scratch=old['size_bytes']+MAX_RESERVATION_BYTES;new=old['size_bytes']+3*MAX_RECEIPT_BYTES+4096
        store.quota_bytes=usage+scratch+new-1
        with self.assertRaisesRegex(RuntimeFault,'original_quota_exceeded'):self.restage(old)
        self.assertEqual(store.staged_facts(self.repo,old['staged_id']),old);self.assert_no_scratch()
        store.quota_bytes=usage+scratch+new+1024
        fresh=self.restage(old);store.quota_bytes=store._usage()+scratch+1024
        reservations=[];reserve=store._reserve
        def track(*args,**kwargs):
            value=reserve(*args,**kwargs)
            reservations.append(len([p for p in (store.root/'staging').iterdir() if p.suffix=='.scratch']))
            return value
        with patch.object(store,'_reserve',side_effect=track):self.assertEqual(self.restage(old),fresh)
        self.assertLessEqual(max(reservations),0);self.assert_no_scratch()
