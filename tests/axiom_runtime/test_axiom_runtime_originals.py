"""Actual encrypted streaming originals, stage replay, fencing and corruption."""
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
import unittest
from unittest.mock import patch

from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime.originals import OriginalStore, CHUNK_BYTES, PROFILE


class OriginalStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'originals';self.key=os.urandom(32)
        self.options={'quota_bytes':256*1024**2,'deployment_id':'isolated-test','key_id':'runtime-key-1'}
        self.store=self.open();self.addCleanup(self.store.close)

    def tearDown(self):
        self.store.close()

    def open(self,**changes):return OriginalStore(self.root,self.key,**{**self.options,**changes})

    def stage(self,raw=b'original bytes',**changes):
        options={'maximum_bytes':len(raw),'attempt_id':'attempt-1','actor':'actor-1',
            'idempotency_key':'import-1','check':lambda:None,'publish_guard':nullcontext,**changes}
        with self.store.begin('repo',**options) as importer:
            for offset in range(0,len(raw),CHUNK_BYTES):importer.write(raw[offset:offset+CHUNK_BYTES])
            return importer.finish()

    def publish(self,facts,metadata=None,**changes):
        return self.store.publish_staged('repo',facts['staged_id'],metadata or {'origin':'declared'},
            expectedfacts=facts,check=lambda:None,publish_guard=nullcontext,**changes)

    def test_ready_stage_survives_reopen_and_publication_is_exactly_bound(self):
        facts=self.stage();self.store.close();self.store=self.open()
        self.assertEqual(self.store.staged_facts('repo',facts['staged_id']),facts)
        with self.assertRaises(RuntimeFault):self.store.get_receipt('repo',facts['staged_id'])
        receipt=self.publish(facts)
        self.assertEqual(receipt['profile'],PROFILE);self.assertEqual(receipt['id'],facts['staged_id'])
        with self.store.open_verified('repo',receipt['id']) as original:
            self.assertEqual(original.stream.read(),b'original bytes')
            with self.assertRaises(OSError):os.write(original.stream.fileno(),b'write-forbidden')
        self.assertEqual(self.publish(facts)['id'],receipt['id'])
        with self.assertRaisesRegex(RuntimeFault,'publication_binding'):self.publish(facts,{'origin':'forged-provider'})
        with self.assertRaisesRegex(RuntimeFault,'publication_binding'):self.publish({**facts,'actor':'other'})
        self.store.assert_quiescent()

    def test_same_bytes_have_distinct_objects_receipts_and_no_authority_transfer(self):
        first=self.publish(self.stage());second=self.publish(self.stage())
        self.assertNotEqual(first['id'],second['id']);self.assertNotEqual(first['object_id'],second['object_id'])
        self.assertEqual(first['content_digest'],second['content_digest'])
        self.assertEqual(second['verification']['provenance'],'not_established')
        with self.assertRaises(RuntimeFault) as caught:self.store.get_receipt('foreign',first['id'])
        self.assertEqual(caught.exception.status,404)

    def test_stage_claim_mismatch_and_missing_guard_cannot_publish(self):
        facts=self.stage()
        with self.assertRaisesRegex(RuntimeFault,'stage_binding'):
            self.publish({**facts,'idempotency_key':'different'})
        with self.assertRaisesRegex(RuntimeFault,'publication_guard_required'):
            self.store.publish_staged('repo',facts['staged_id'],{},expectedfacts=facts,check=lambda:None,publish_guard=None)
        with self.assertRaises(RuntimeFault):self.store.get_receipt('repo',facts['staged_id'])

    def test_recovery_lookup_is_metadata_only_scope_bound_and_survives_reopen(self):
        facts=self.stage();other_actor=self.stage(actor='other-actor',idempotency_key='same-key')
        other_key=self.stage(idempotency_key='different-key')
        self.store.close();self.store=self.open()
        with patch.object(self.store,'_decrypt',side_effect=AssertionError('Recovery must not read large bodies')):
            self.assertEqual(self.store.staged_inputs('repo',actor='actor-1',idempotency_key='import-1'),[facts])
            self.assertEqual(self.store.staged_inputs('foreign-repo',actor='actor-1',idempotency_key='import-1'),[])
            self.assertEqual(self.store.staged_inputs('repo',actor='actor-1',idempotency_key='different-key'),[other_key])
            self.assertEqual(self.store.staged_inputs('repo',actor='unrelated',idempotency_key='import-1'),[])
        self.publish(facts)
        self.assertEqual(self.store.staged_inputs('repo',actor='actor-1',idempotency_key='import-1'),[])
        self.assertEqual(self.store.staged_inputs('repo',actor='other-actor',idempotency_key='same-key'),[other_actor])

    def test_recovery_lookup_preserves_active_and_torn_stages_without_exposing_them(self):
        ready=self.stage();active=self.store.begin('repo',maximum_bytes=4,attempt_id='active',actor='actor-1',idempotency_key='import-1',check=lambda:None)
        active.write(b'data')
        torn=self.stage();stagefile=self.root/'staging'/(torn['staged_id']+'.stage');stagefile.write_bytes(b'broken')
        before=set((self.root/'staging').iterdir())
        self.assertEqual(self.store.staged_inputs('repo',actor='actor-1',idempotency_key='import-1'),[ready])
        self.assertEqual(set((self.root/'staging').iterdir()),before);self.assertEqual(stagefile.read_bytes(),b'broken')
        active.abort()
        self.store.discard_attempt('attempt-1',publish_guard=nullcontext,check=lambda:None)
        self.store.assert_quiescent()

    def test_existing_writable_without_create_can_discard_but_never_initializes_storage(self):
        facts=self.stage();self.store.close()
        with self.open(create=False) as readonly:
            with self.assertRaisesRegex(RuntimeFault,'readonly_store'):
                readonly.discard_staged('repo',facts['staged_id'],expectedfacts=facts,check=lambda:None,publish_guard=nullcontext)
        with self.open(create=False,writable=True) as operator:
            operator.discard_staged('repo',facts['staged_id'],expectedfacts=facts,check=lambda:None,publish_guard=nullcontext)
            operator.assert_quiescent()
        missing=Path(self.temp.name)/'must-not-exist'
        with self.assertRaises((RuntimeFault,OSError)):
            OriginalStore(missing,self.key,create=False,writable=True,**self.options)
        self.assertFalse(missing.exists())
        with self.assertRaises(RuntimeFault):self.open(create=False,writable='yes')
        self.store=self.open()

    def crash_partial_process(self,*,actor='actor-1',key='partial-key',attempt='crashed-attempt'):
        import base64,subprocess
        script="""
import base64,json,os,sys
from lib.axiom_runtime.originals import OriginalStore
cfg=json.loads(sys.stdin.read())
store=OriginalStore(cfg['root'],base64.b64decode(cfg['key']),**cfg['options'])
upload=store.begin('repo',maximum_bytes=1024,attempt_id=cfg['attempt'],actor=cfg['actor'],idempotency_key=cfg['idempotency_key'],check=lambda:None)
upload.write(b'12345678901234567890123')
upload.stream.flush();os.fsync(upload.stream.fileno())
os._exit(23)
"""
        root=Path(__file__).resolve().parents[2]
        value={'root':str(self.root),'key':base64.b64encode(self.key).decode(),'options':self.options,
            'attempt':attempt,'actor':actor,'idempotency_key':key}
        process=subprocess.run([sys.executable,'-c',script],cwd=root,
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(root/'scripts')},
            input=json.dumps(value).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(process.returncode,23,process.stderr.decode(errors='replace'))

    def test_real_os_exit_partial_input_reopens_with_scoped_inventory_and_exact_discard(self):
        self.crash_partial_process();self.crash_partial_process(actor='foreign',key='foreign-key')
        self.store.close();self.store=self.open(create=False,writable=True)
        before=set((self.root/'staging').iterdir())
        with patch.object(self.store,'_decrypt',side_effect=AssertionError('Inventory must not read bodies')):
            inventory=self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='partial-key')
            self.assertEqual(self.store.staged_inputs('repo',actor='actor-1',idempotency_key='partial-key'),[])
            self.assertEqual(self.store.incomplete_inputs('other-repo',actor='actor-1',idempotency_key='partial-key'),[])
            self.assertEqual(self.store.incomplete_inputs('repo',actor='wrong',idempotency_key='partial-key'),[])
        self.assertEqual(set((self.root/'staging').iterdir()),before);self.assertEqual(len(inventory),1)
        facts=inventory[0];self.assertFalse(facts['finished']);self.assertFalse(facts['published']);self.assertEqual(facts['reservation_version'],2)
        self.assertEqual((self.root/'staging'/(facts['object_id']+'.data')).stat().st_size,23)
        with self.assertRaises(RuntimeFault):self.store.discard_attempt('crashed-attempt',check=lambda:None,publish_guard=nullcontext)
        wrong={**facts,'reservation_digest':'0'*128}
        with self.assertRaises(RuntimeFault):self.store.discard_attempt('crashed-attempt',repository_id='repo',actor='actor-1',idempotency_key='partial-key',expectedfacts=[wrong],check=lambda:None,publish_guard=nullcontext)
        self.store.discard_attempt('crashed-attempt',repository_id='repo',actor='actor-1',idempotency_key='partial-key',expectedfacts=inventory,check=lambda:None,publish_guard=nullcontext)
        self.assertEqual(self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='partial-key'),[])
        foreign=self.store.incomplete_inputs('repo',actor='foreign',idempotency_key='foreign-key');self.assertEqual(len(foreign),1)
        self.store.discard_attempt('crashed-attempt',repository_id='repo',actor='foreign',idempotency_key='foreign-key',expectedfacts=foreign,check=lambda:None,publish_guard=nullcontext)
        self.store.assert_quiescent()

    def rewrite_reservation_as_legacy(self,identifier):
        from lib.axiom_runtime.originals import _key,PROFILE
        from lib.axiom_runtime.crypto import canonical_bytes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        descriptor=self.store._directory(self.store.root_fd,'staging')
        try:value=self.store._reservation(descriptor,identifier+'.reserve')
        finally:os.close(descriptor)
        legacy={key:value[key] for key in ('bytes','attempt_id','staged_id','repository_id')};nonce=os.urandom(12)
        raw=b'AXQ1'+nonce+AESGCM(_key(self.key,identifier,purpose=b'reservation',deployment_id=self.options['deployment_id'],key_id=self.options['key_id'])).encrypt(
            nonce,canonical_bytes(legacy),canonical_bytes([PROFILE,'reservation',self.options['deployment_id'],self.options['key_id'],identifier]))
        path=self.root/'staging'/(identifier+'.reserve');path.write_bytes(raw);return raw

    def test_legacy_finished_reservation_remains_readable_without_relabeling(self):
        facts=self.stage();inventory=self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='import-1')
        identifier=inventory[0]['object_id'];before=self.rewrite_reservation_as_legacy(identifier)
        legacy=self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='import-1')
        self.assertEqual(len(legacy),1);self.assertEqual(legacy[0]['reservation_version'],1);self.assertTrue(legacy[0]['finished'])
        self.assertEqual((self.root/'staging'/(identifier+'.reserve')).read_bytes(),before)
        self.assertEqual(self.store.staged_facts('repo',facts['staged_id']),facts)
        receipt=self.publish(facts);self.assertEqual(receipt['id'],facts['staged_id'])

    def test_legacy_partial_without_authenticated_owner_is_not_assigned_or_deleted(self):
        self.crash_partial_process()
        inventory=self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='partial-key');identifier=inventory[0]['object_id']
        before=self.rewrite_reservation_as_legacy(identifier)
        self.assertEqual(self.store.incomplete_inputs('repo',actor='actor-1',idempotency_key='partial-key'),[])
        with self.assertRaisesRegex(RuntimeFault,'legacy_attempt_scope_unavailable'):
            self.store.discard_attempt('crashed-attempt',check=lambda:None,publish_guard=nullcontext)
        self.assertEqual((self.root/'staging'/(identifier+'.reserve')).read_bytes(),before)
        self.assertEqual((self.root/'staging'/(identifier+'.data')).stat().st_size,23)

    def test_exact_fact_and_metadata_binding_rejects_boolean_integer_aliases(self):
        facts=self.stage(raw=b'x')
        with self.assertRaises(RuntimeFault):self.publish({**facts,'size_bytes':True})
        self.publish(facts,{'value':1})
        with self.assertRaises(RuntimeFault):self.publish(facts,{'value':True})

    def test_cancellation_inside_final_claim_guard_prevents_authoritative_receipt(self):
        facts=self.stage();inside=[]
        @contextmanager
        def fence():
            inside.append(True)
            yield
        def check():
            if inside:raise RuntimeFault('worker_lease_lost',409)
        with self.assertRaisesRegex(RuntimeFault,'worker_lease_lost'):
            self.store.publish_staged('repo',facts['staged_id'],{},expectedfacts=facts,check=check,publish_guard=fence)
        self.assertEqual(self.store.staged_facts('repo',facts['staged_id']),facts)
        with self.assertRaises(RuntimeFault):self.store.get_receipt('repo',facts['staged_id'])

    def test_crash_after_object_publish_keeps_authenticated_stage_and_resumes(self):
        facts=self.stage();original=self.store._write
        def crash(directory,name,raw):
            if name.endswith('.receipt'):raise SystemExit('isolated crash')
            return original(directory,name,raw)
        with patch.object(self.store,'_write',side_effect=crash):
            with self.assertRaises(SystemExit):self.publish(facts)
        self.assertEqual(self.store.staged_facts('repo',facts['staged_id']),facts)
        self.assertTrue(list((self.root/'staging').glob('*.reserve')))
        with self.assertRaisesRegex(RuntimeFault,'unfinished_imports'):self.store.assert_quiescent()
        self.store.close();self.store=self.open();receipt=self.publish(facts)
        self.assertEqual(self.store.verify_closure('repo',receipt['id'])['content_digest'],facts['content_digest'])
        self.store.assert_quiescent()

    def test_receipt_commit_then_cleanup_crash_replay_removes_remaining_stage_metadata(self):
        facts=self.stage();unlink=os.unlink
        def crash(name,*args,**kwargs):
            if str(name).endswith('.publication'):raise SystemExit('cleanup crash')
            return unlink(name,*args,**kwargs)
        with patch('lib.axiom_runtime.originals.os.unlink',side_effect=crash):
            with self.assertRaises(SystemExit):self.publish(facts)
        self.assertEqual(self.store.get_receipt('repo',facts['staged_id'])['stage_facts'],facts)
        self.publish(facts);self.store.assert_quiescent()

    def test_incomplete_abort_and_explicit_finished_abort_release_reservations(self):
        with self.assertRaisesRegex(RuntimeFault,'byte_limit'):
            with self.store.begin('repo',maximum_bytes=2,attempt_id='abort',actor='a',idempotency_key='i',check=lambda:None) as importer:importer.write(b'123')
        self.store.assert_quiescent()
        facts=self.stage();self.store.discard_staged('repo',facts['staged_id'],expectedfacts=facts,check=lambda:None,publish_guard=nullcontext)
        self.store.assert_quiescent()

    def test_torn_stage_record_reconciliation_removes_only_authenticated_own_attempt(self):
        importer=self.store.begin('repo',maximum_bytes=4,attempt_id='torn-own',actor='a',idempotency_key='torn',check=lambda:None)
        importer.write(b'data')
        original=self.store._write
        def partial(directory,name,raw):
            if name.endswith('.stage'):
                descriptor=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=directory)
                with os.fdopen(descriptor,'wb') as output:output.write(raw[:19])
                raise SystemExit('simulated historical torn stage')
            return original(directory,name,raw)
        with patch.object(self.store,'_write',side_effect=partial):
            with self.assertRaises(SystemExit):importer.finish()
        other=self.stage(attempt_id='other-live')
        staged_path=self.root/'staging'/(importer.id+'.stage')
        self.assertTrue(staged_path.exists())
        self.store.close();self.store=self.open()
        self.store.discard_attempt('unrelated',publish_guard=nullcontext,check=lambda:None)
        self.assertTrue(staged_path.exists())
        self.store.discard_attempt('torn-own',publish_guard=nullcontext,check=lambda:None)
        self.assertFalse(staged_path.exists());self.assertEqual(self.store.staged_facts('repo',other['staged_id']),other)
        self.store.discard_staged('repo',other['staged_id'],expectedfacts=other,check=lambda:None,publish_guard=nullcontext)
        self.store.assert_quiescent()

    def test_failed_atomic_stage_publication_exposes_no_partial_record(self):
        with self.assertRaises(SystemExit):
            with self.store.begin('repo',maximum_bytes=4,attempt_id='atomic-stage',actor='a',idempotency_key='atomic',check=lambda:None) as importer:
                importer.write(b'data')
                with patch('lib.axiom_runtime.originals.os.rename',side_effect=SystemExit('atomic publication crash')):importer.finish()
        self.store.assert_quiescent()

    def test_real_manifest_signature_and_signed_crash_replay(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey
        key=MLDSA65PrivateKey.generate();private=Path(self.temp.name)/'private';public=Path(self.temp.name)/'public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        signer=CryptographySigner(KeyRegistry({'manifest-test':TrustKey('manifest-test',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')}));self.store.signer=signer
        facts=self.stage();original=self.store._write
        def crash(directory,name,raw):
            if name.endswith('.receipt'):raise SystemExit('signed crash')
            return original(directory,name,raw)
        options={'signer':signer,'key_id':'manifest-test','private_key_path':private}
        with patch.object(self.store,'_write',side_effect=crash):
            with self.assertRaises(SystemExit):self.publish(facts,**options)
        record=self.publish(facts,**options)
        self.assertEqual(record['verification']['signature'],'verified')
        self.assertEqual(self.store.verify_closure('repo',record['id'])['verification']['content'],'sha512_verified')

    def test_quota_scan_overlaps_verified_scratch_unlink(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from lib.axiom_runtime import originals

        for published in (False, True):
            with self.subTest(published=published):
                facts = self.stage()
                if published:
                    self.publish(facts)
                initial = self.store._usage()
                ready, resume, unlinked, release = (Event() for _ in range(4))

                def read(store, check):
                    if published:
                        return store.open_verified('repo', facts['staged_id'], check=check)
                    return store.open_verified_stage('repo', facts['staged_id'], expectedfacts=facts, check=check)

                def checkpoint():
                    if not ready.is_set() and any((self.root/'staging').glob('*.scratch')):
                        ready.set()
                        self.assertTrue(resume.wait(10))

                def first_reader():
                    with self.open() as store, read(store, checkpoint) as handle:
                        unlinked.set()
                        self.assertTrue(release.wait(10))
                        return handle.stream.read()

                list_names = originals._names

                def overlap(directory):
                    names = list_names(directory)
                    if any(name.endswith('.scratch') for name in names):
                        resume.set()
                        self.assertTrue(unlinked.wait(10))
                    return names

                with ThreadPoolExecutor(max_workers=1) as pool:
                    first = pool.submit(first_reader)
                    try:
                        self.assertTrue(ready.wait(10))
                        with patch.object(originals, '_names', overlap), read(self.store, lambda: None) as handle:
                            self.assertTrue(unlinked.is_set())
                            self.assertEqual(handle.stream.read(), b'original bytes')
                    finally:
                        resume.set()
                        release.set()
                    self.assertEqual(first.result(), b'original bytes')
                self.assertEqual(self.store._usage(), initial)

    def test_vanished_stage_files_still_charge_the_authenticated_reservation(self):
        from lib.axiom_runtime import originals

        facts = self.stage()
        staged = self.store._load_stage('repo', facts['staged_id'], '.stage')
        initial = self.store._usage()
        temporary = '.' + facts['staged_id'] + '.stage.' + 'a'*32 + '.tmp'
        list_names = originals._names

        def overlap(directory):
            names = list_names(directory)
            if any(name.endswith('.reserve') for name in names):
                names.append(temporary)
            return names

        with patch.object(originals, '_names', overlap), self.open(quota_bytes=initial) as limited:
            with self.assertRaisesRegex(RuntimeFault, 'quota_exceeded'):
                with limited.open_verified_stage('repo', facts['staged_id'], expectedfacts=facts):
                    self.fail('existing reservation was not charged')
            with self.assertRaises(FileNotFoundError):
                limited._usage()
            reservation = self.root/'staging'/(staged['object_id'] + '.reserve')
            reservation.write_bytes(b'corrupt')
            with self.assertRaisesRegex(RuntimeFault, 'original_reservation_integrity_invalid'):
                limited._reserve('b'*32, 1, 'reader', repository_id='repo', actor='a', idempotency_key='k')

    def test_vanished_uncovered_or_private_storage_violations_are_not_ignored(self):
        from lib.axiom_runtime import originals

        staging = self.root/'staging'
        identifier = 'a'*32
        self.store._reserve(identifier, 1024, 'reader', repository_id='repo', actor='a', idempotency_key='k')
        list_names = originals._names

        def scan():
            with self.store._lock():
                return self.store._usage(reserving=True)

        def overlap(directory):
            names = list_names(directory)
            if identifier + '.reserve' in names:
                names.append(missing)
            return names

        for missing in ('b'*32 + '.scratch', identifier + '.data', identifier + '.stage',
                        identifier + '.publication', 'b'*32 + '.reserve'):
            with self.subTest(missing=missing), patch.object(originals, '_names', overlap):
                with self.assertRaises(FileNotFoundError):
                    scan()
        path = staging/(identifier + '.scratch')
        path.symlink_to(staging/(identifier + '.reserve'))
        with self.assertRaisesRegex(RuntimeFault, 'private_storage_required'):
            scan()
        path.unlink()
        (staging/'unknown.scratch').touch(mode=0o600)
        with self.assertRaisesRegex(RuntimeFault, 'unexpected_storage_entry'):
            scan()


    def test_quota_and_expected_byte_limits_are_actual(self):
        with self.open(quota_bytes=10) as store:
            with self.assertRaisesRegex(RuntimeFault,'quota_exceeded'):
                store.begin('repo',maximum_bytes=11,attempt_id='a',actor='a',idempotency_key='i',check=lambda:None)
        with self.assertRaisesRegex(RuntimeFault,'expected_size_mismatch'):
            with self.store.begin('repo',maximum_bytes=20,expected_size=10,attempt_id='a',actor='a',idempotency_key='i',check=lambda:None) as importer:
                importer.write(b'no');importer.finish()
        self.store.assert_quiescent()

    def test_cipher_tamper_truncation_and_wrong_key_never_yield_plaintext_handle(self):
        for mode in ('tamper','truncated','wrong-key'):
            with self.subTest(mode=mode):
                receipt=self.publish(self.stage());blob=self.root/'objects'/(receipt['object_id']+'.blob');raw=blob.read_bytes()
                if mode=='tamper':blob.write_bytes(bytes([raw[0]^1])+raw[1:])
                elif mode=='truncated':blob.write_bytes(raw[:-1])
                selected=self.store if mode!='wrong-key' else OriginalStore(self.root,b'x'*32,**self.options)
                yielded=[]
                try:
                    with self.assertRaises(RuntimeFault):
                        with selected.open_verified('repo',receipt['id']):yielded.append(True)
                    self.assertFalse(yielded)
                finally:
                    if selected is not self.store:selected.close()

    def test_authenticated_receipt_digest_or_tag_change_still_fails_full_read(self):
        from lib.axiom_runtime.originals import _key,_receipt_aad
        from lib.axiom_runtime.crypto import canonical_bytes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        for field in ('tag','sha256','content_digest'):
            receipt=self.publish(self.stage());record={key:value for key,value in receipt.items() if key!='verification'}
            record[field]=({'algorithm':'sha512','value':'0'*128} if field=='content_digest' else '0'*len(record[field]))
            nonce=os.urandom(12)
            raw=b'AXR2'+nonce+AESGCM(_key(self.key,receipt['id'],purpose=b'receipt',deployment_id=self.options['deployment_id'],key_id=self.options['key_id'])).encrypt(nonce,canonical_bytes(record),_receipt_aad('repo',receipt['id'],self.options['deployment_id'],self.options['key_id']))
            file=next((self.root/'receipts').rglob(receipt['id']+'.receipt'));file.write_bytes(raw)
            yielded=[]
            with self.assertRaises(RuntimeFault):
                with self.store.open_verified('repo',receipt['id']):yielded.append(True)
            self.assertFalse(yielded)

    def test_symlinks_hardlinks_root_replacement_and_deployment_binding_fail(self):
        receipt=self.publish(self.stage());blob=self.root/'objects'/(receipt['object_id']+'.blob')
        link=Path(self.temp.name)/'hardlink';os.link(blob,link)
        with self.assertRaisesRegex(RuntimeFault,'private_storage'):self.store.verify_closure('repo',receipt['id'])
        link.unlink()
        with self.open(deployment_id='other') as other:
            with self.assertRaises(RuntimeFault):other.get_receipt('repo',receipt['id'])
        raw=blob.read_bytes();blob.unlink();blob.symlink_to(link)
        with self.assertRaises((RuntimeFault,OSError)):self.store.verify_closure('repo',receipt['id'])
        blob.unlink();blob.write_bytes(raw);blob.chmod(0o600)
        moved=self.root.with_name('moved');self.root.rename(moved);self.root.mkdir(mode=0o700)
        with self.assertRaisesRegex(RuntimeFault,'root_replaced'):self.store.get_receipt('repo',receipt['id'])

    def test_real_capacity_round_trip_and_bounded_resident_memory(self):
        size=int(os.environ.get('AXIOM_ORIGINAL_CAPACITY_BYTES',str(32*1024**2+19)))
        self.store.close();self.store=self.open(quota_bytes=size*3+20*1024**2)
        chunk=os.urandom(CHUNK_BYTES);expected=hashlib.sha512();expected256=hashlib.sha256()
        baseline=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        with self.store.begin('repo',maximum_bytes=size,expected_size=size,attempt_id='capacity',actor='a',idempotency_key='capacity',check=lambda:None,publish_guard=nullcontext) as importer:
            remaining=size
            while remaining:
                piece=chunk[:min(remaining,len(chunk))];importer.write(piece);expected.update(piece);expected256.update(piece);remaining-=len(piece)
            facts=importer.finish()
        receipt=self.publish(facts);self.assertEqual(receipt['size_bytes'],size)
        self.store.close();self.store=self.open(quota_bytes=size*3+20*1024**2)
        with self.store.open_verified('repo',receipt['id']) as original:
            actual=hashlib.sha512();count=0
            while piece:=original.stream.read(CHUNK_BYTES):actual.update(piece);count+=len(piece)
        self.assertEqual(count,size);self.assertEqual(actual.hexdigest(),expected.hexdigest());self.assertEqual(receipt['sha256'],expected256.hexdigest())
        maximum=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        delta=(maximum-baseline)/(1024**2 if sys.platform=='darwin' else 1024)
        self.assertLess(delta,128,'Streaming resident memory grew by128MiB or more')
        print(json.dumps({'capacity_bytes':size,'rss_delta_mib':delta,'cipher_bytes':(self.root/'objects'/(receipt['object_id']+'.blob')).stat().st_size,'profile':PROFILE}),flush=True)


    def test_readonly_bounded_bytes_exact32mib_without_reservation_or_store_mutation(self):
        raw=b'R'*(32*1024**2);receipt=self.publish(self.stage(raw))
        def contents():
            return {str(p.relative_to(self.root)):(p.stat().st_ino,p.stat().st_mode,p.stat().st_size,
                p.stat().st_mtime_ns,p.stat().st_ctime_ns,hashlib.sha256(p.read_bytes()).hexdigest())
                for p in self.root.rglob('*') if p.is_file()}
        before=contents()
        with self.open(create=False) as reader, patch.object(OriginalStore,'_reserve',side_effect=AssertionError('readonly read reserved storage')):
            actual,verified=reader.read_verified('repo',receipt['id'],maximum_bytes=len(raw))
            self.assertFalse(reader.writable);self.assertEqual(raw,actual)
            self.assertEqual('sha512_verified',verified['verification']['content'])
            self.assertEqual(receipt['content_digest'],verified['content_digest'])
            self.assertEqual('not_established',verified['verification']['provenance'])
            with self.assertRaisesRegex(RuntimeFault,'readonly_handle_requires_writable_scratch'):
                with reader.open_verified('repo',receipt['id']):self.fail('large scratch handle unexpectedly allowed')
        self.assertEqual(before,contents());self.store.assert_quiescent()

    def test_readonly_bounded_limit_and_repository_reject_before_decryption(self):
        receipt=self.publish(self.stage(b'x'*(CHUNK_BYTES+1)))
        with self.open(create=False) as reader, patch.object(reader,'_decrypt',side_effect=AssertionError('disallowed body was read')):
            for limit in (False,-1,32*1024**2+1,1.0,'12'):
                with self.subTest(limit=limit),self.assertRaisesRegex(RuntimeFault,'read_limit_invalid'):
                    reader.read_verified('repo',receipt['id'],maximum_bytes=limit)
            with self.assertRaisesRegex(RuntimeFault,'read_byte_limit'):
                reader.read_verified('repo',receipt['id'],maximum_bytes=CHUNK_BYTES)
            with self.assertRaises(RuntimeFault) as caught:reader.read_verified('foreign',receipt['id'],maximum_bytes=32*1024**2)
            self.assertEqual(404,caught.exception.status)
            with self.assertRaisesRegex(RuntimeFault,'read_check_invalid'):
                reader.read_verified('repo',receipt['id'],maximum_bytes=32*1024**2,check=None)
        empty=self.publish(self.stage(b''))
        with self.open(create=False) as reader:self.assertEqual(b'',reader.read_verified('repo',empty['id'],maximum_bytes=0)[0])

    def test_readonly_bounded_cipher_truncation_and_wrong_key_never_return_plaintext(self):
        for mode in ('cipher','truncated','key'):
            with self.subTest(mode=mode):
                receipt=self.publish(self.stage(b'private'*200000));blob=self.root/'objects'/(receipt['object_id']+'.blob');raw=blob.read_bytes()
                if mode=='cipher':blob.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
                elif mode=='truncated':blob.write_bytes(raw[:-1])
                with OriginalStore(self.root,b'x'*32 if mode=='key' else self.key,create=False,**self.options) as reader:
                    returned=[]
                    with self.assertRaises(RuntimeFault):returned.append(reader.read_verified('repo',receipt['id'],maximum_bytes=2*CHUNK_BYTES))
                    self.assertEqual([],returned)

    def test_readonly_bounded_resealed_tag_and_digest_never_return_plaintext(self):
        from lib.axiom_runtime.originals import _key,_receipt_aad
        from lib.axiom_runtime.crypto import canonical_bytes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        for field in ('tag','sha256','content_digest'):
            with self.subTest(field=field):
                receipt=self.publish(self.stage(b'private report'));record={k:v for k,v in receipt.items() if k!='verification'}
                record[field]=({'algorithm':'sha512','value':'0'*128} if field=='content_digest' else '0'*len(record[field]))
                nonce=os.urandom(12)
                sealed=b'AXR2'+nonce+AESGCM(_key(self.key,receipt['id'],purpose=b'receipt',deployment_id=self.options['deployment_id'],key_id=self.options['key_id'])).encrypt(nonce,canonical_bytes(record),_receipt_aad('repo',receipt['id'],self.options['deployment_id'],self.options['key_id']))
                next((self.root/'receipts').rglob(receipt['id']+'.receipt')).write_bytes(sealed)
                with self.open(create=False) as reader:
                    returned=[]
                    with self.assertRaises(RuntimeFault):returned.append(reader.read_verified('repo',receipt['id'],maximum_bytes=CHUNK_BYTES))
                    self.assertEqual([],returned)

    def test_readonly_bounded_cancel_and_midread_inode_replacement_never_return_plaintext(self):
        for mode in ('cancel','replacement'):
            with self.subTest(mode=mode):
                receipt=self.publish(self.stage(b'Z'*(CHUNK_BYTES+5)));blob=self.root/'objects'/(receipt['object_id']+'.blob')
                calls=[]
                def check():
                    calls.append(True)
                    if len(calls)==2:
                        if mode=='cancel':raise RuntimeFault('test_read_cancelled')
                        saved=Path(self.temp.name)/('saved-'+receipt['id']);blob.rename(saved);blob.write_bytes(saved.read_bytes());blob.chmod(0o600)
                with self.open(create=False) as reader:
                    returned=[]
                    with self.assertRaisesRegex(RuntimeFault,'test_read_cancelled' if mode=='cancel' else r'original_object_(?:changed|replaced)'):
                        returned.append(reader.read_verified('repo',receipt['id'],maximum_bytes=2*CHUNK_BYTES,check=check))
                    self.assertEqual([],returned)


if __name__=='__main__':unittest.main()
