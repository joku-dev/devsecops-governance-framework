"""Actual acquisition retention and recovery under real durable worker claims."""
from contextlib import contextmanager
import hashlib
import io
from copy import deepcopy
import unittest
from unittest.mock import patch

import test_axiom_runtime_original_jobs as original_fixture
from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime import original_custody as custody


class OriginalCustodyTests(unittest.TestCase):
    setUp=original_fixture.OriginalJobsTests.setUp
    raw=b'ACTUAL-ACQUISITION-ORIGINAL'

    def submit(self,key='capture'):
        return self.app.jobs.submit('collect_ci',self.repo_id,{'fixture':'trusted-acquisition'},idempotency_key=key,actor=self.actor)

    def expected(self,job,**changes):
        return {'size_bytes':len(self.raw),'content_digest':{'algorithm':'sha512','value':hashlib.sha512(self.raw).hexdigest()},
            'sha256':hashlib.sha256(self.raw).hexdigest(),'metadata':{'origin':'fixture-acquisition','capture_job_id':job['id'],'role':'archive'},'slot':'archive',**changes}

    def run_capture(self,*,changes=None,body=None):
        def handler(job,cancelled):
            reader=io.BytesIO(self.raw if body is None else body);reader.seek(3)
            result=custody.retain_stream(self.app,job,reader,cancelled=cancelled,**self.expected(job,**(changes or {})))
            self.assertEqual(reader.tell(),3);return result
        return self.app.jobs.run_one({'collect_ci':handler})

    def test_receipt_scan_rechecks_claim_expiry_and_state_without_resealing_fresh_lease(self):
        jobs = self.app.jobs
        jobs.clock = lambda: 100.0
        job_id = self.submit()['id']
        _, token = jobs._claim('reader', 3)
        def row():
            with jobs.store.transaction(write=False) as session:
                return dict(session.execute('SELECT * FROM axiom_runtime_jobs WHERE id=?', (job_id,)).fetchone())
        def poll():
            return jobs._heartbeat(job_id, token, 3, receipt_scan=True)
        initial = row()
        jobs.clock = lambda: 100.25
        self.assertFalse(poll())
        self.assertEqual(row(), initial)
        with self.assertRaises(RuntimeFault) as bad:
            jobs._heartbeat(job_id, 'wrong', 3, receipt_scan=True)
        self.assertEqual(bad.exception.code, 'worker_lease_lost')
        jobs.clock = lambda: 100.5
        self.assertFalse(poll())
        self.assertEqual(row()['lease_until'], 103.5)
        self.assertNotEqual(row()['state_document'], initial['state_document'])
        jobs.clock = lambda: 103.5
        with self.assertRaises(RuntimeFault) as expired:
            poll()
        self.assertEqual(expired.exception.code, 'worker_lease_lost')

    def test_receipt_scan_authenticates_again_even_during_fresh_lease(self):
        jobs = self.app.jobs
        jobs.clock = lambda: 100.0
        job_id = self.submit()['id']
        _, token = jobs._claim('reader', 300)
        self.assertFalse(jobs._heartbeat(job_id, token, 300, receipt_scan=True))
        with jobs.store.transaction() as session:
            session.execute('UPDATE axiom_runtime_jobs SET lease_until=? WHERE id=?', (401.0, job_id))
        with self.assertRaises(RuntimeFault) as changed:
            jobs._heartbeat(job_id, token, 300, receipt_scan=True)
        self.assertEqual(changed.exception.code, 'job_execution_integrity_failed')

    def test_receipt_walk_honours_wrapped_cancellation_before_first_read(self):
        from functools import wraps
        self.submit('seed')
        self.assertEqual(self.run_capture()['state'], 'succeeded')
        self.submit('wrapped')
        calls = []

        def handler(job, cancelled):
            @wraps(cancelled)
            def bounded():
                calls.append('check')
                return len(calls) == 2 or cancelled()
            return custody.retain_stream(self.app, job, io.BytesIO(self.raw),
                                         cancelled=bounded, **self.expected(job))

        with patch.object(self.app.originals, 'get_receipt', wraps=self.app.originals.get_receipt) as read:
            result = self.app.jobs.run_one({'collect_ci': handler})
        self.assertEqual(result['state'], 'cancelled')
        self.assertEqual(calls, ['check', 'check'])
        read.assert_not_called()


    def test_receipt_walk_observes_committed_cancellation_before_next_read(self):
        jobs = self.app.jobs
        jobs.clock = lambda: 100.0
        for i in range(2):
            self.submit('seed-' + str(i))
            self.assertEqual(self.run_capture()['state'], 'succeeded')
        job_id = self.submit('interrupted')['id']
        original = self.app.originals.get_receipt
        seen = []
        def read(repo, identifier):
            receipt = original(repo, identifier)
            seen.append(identifier)
            if len(seen) == 1:
                jobs.cancel(job_id, actor=self.actor)
            return receipt
        with patch.object(self.app.originals, 'get_receipt', side_effect=read):
            result = self.run_capture()
        self.assertEqual(result['state'], 'cancelled')
        self.assertEqual(len(seen), 1)
        self.assertEqual(len(list(self.app.originals.receipt_ids(self.repo_id))), 2)

    def test_receipt_scan_bound_does_not_change_default_renewal_or_publication_fence(self):
        jobs = self.app.jobs
        jobs.clock = lambda: 100.0
        self.submit()
        observed = []
        def handler(job, cancelled):
            with patch.object(jobs, '_seal_state', wraps=jobs._seal_state) as seal:
                jobs.clock = lambda: 100.5
                cancelled.receipt_scan()
                observed.append(seal.call_count)
                jobs.clock = lambda: 101.0
                cancelled.receipt_scan()
                observed.append(seal.call_count)
                cancelled()
                observed.append(seal.call_count)
                with cancelled.publication_guard():
                    with patch.object(jobs, '_heartbeat', side_effect=AssertionError('nested heartbeat')):
                        observed.append(cancelled.receipt_scan())
            return {}
        result = jobs.run_one({'collect_ci': handler})
        self.assertEqual(result['state'], 'succeeded', result.get('error'))
        self.assertEqual(observed, [0, 1, 2, False])


    def test_actual_retention_preserves_exact_root_metadata_and_reader_position(self):
        submitted=self.submit();job=self.run_capture();self.assertEqual(job['state'],'succeeded',job.get('error'))
        receipt=job['result'];self.assertEqual(receipt['metadata'],self.expected(submitted)['metadata'])
        self.assertEqual(receipt['stage_facts']['idempotency_key'],custody.custody_key(submitted['id'],'archive'))
        with self.app.originals.open_verified(self.repo_id,receipt['id']) as original:self.assertEqual(original.stream.read(),self.raw)
        self.app.originals.assert_quiescent()

    def test_postpublication_crash_retry_physically_adopts_same_receipt(self):
        self.app.jobs.clock=lambda:100.0;self.submit()
        first=[]
        def crash(job,cancelled):
            first.append(custody.retain_stream(self.app,job,io.BytesIO(self.raw),cancelled=cancelled,**self.expected(job)))
            raise SystemExit('isolated acquisition crash')
        with self.assertRaises(SystemExit):self.app.jobs.run_one({'collect_ci':crash})
        self.app.jobs.clock=lambda:401.0;self.app.jobs.recover()
        with patch.object(self.app.originals,'verify_closure',wraps=self.app.originals.verify_closure) as verify:
            job=self.run_capture()
        self.assertEqual(job['state'],'succeeded',job.get('error'));self.assertEqual(job['result']['id'],first[0]['id'])
        self.assertEqual(verify.call_count,1);self.assertEqual(len(list(self.app.originals.receipt_ids(self.repo_id))),1)

    def test_finished_stage_after_lost_response_is_reused_by_server_job_slot_key(self):
        submitted=self.submit();key=custody.custody_key(submitted['id'],'archive')
        with self.app.originals.begin(self.repo_id,maximum_bytes=len(self.raw),attempt_id='lost-response',actor=self.actor,idempotency_key=key,check=self.app.assert_operating_lease) as stage:
            stage.write(self.raw);facts=stage.finish()
        with patch.object(self.app.originals,'begin',side_effect=AssertionError('Must reuse finished stage')):job=self.run_capture()
        self.assertEqual(job['state'],'succeeded',job.get('error'));self.assertEqual(job['result']['id'],facts['staged_id'])
        self.app.originals.assert_quiescent()

    def test_identical_bytes_in_another_job_do_not_transfer_receipt_or_custody(self):
        self.submit('first');first=self.run_capture();self.submit('second');second=self.run_capture()
        self.assertEqual(first['state'],second['state']);self.assertEqual(second['state'],'succeeded')
        self.assertNotEqual(first['result']['id'],second['result']['id']);self.assertNotEqual(first['result']['object_id'],second['result']['object_id'])

    def test_changed_slot_metadata_and_changed_reader_are_not_adopted_on_retry(self):
        for variant in ('metadata','reader'):
            with self.subTest(variant=variant):
                self.app.jobs.clock=lambda:100.0;self.submit(variant)
                def crash(job,cancelled):
                    custody.retain_stream(self.app,job,io.BytesIO(self.raw),cancelled=cancelled,**self.expected(job));raise SystemExit('fixture')
                with self.assertRaises(SystemExit):self.app.jobs.run_one({'collect_ci':crash})
                self.app.jobs.clock=lambda:401.0;self.app.jobs.recover()
                if variant=='metadata':job=self.run_capture(changes={'metadata':{'origin':'changed'}})
                else:job=self.run_capture(body=b'WRONG-READER')
                self.assertEqual(job['state'],'failed')
                self.assertIn(job['error'],('original_custody_slot_changed','original_custody_reader_digest_mismatch','original_custody_reader_size_mismatch'))
        self.assertEqual(len(list(self.app.originals.receipt_ids(self.repo_id))),2)

    def test_bad_expected_hash_never_seals_a_ready_stage_or_authoritative_receipt(self):
        self.submit();job=self.run_capture(changes={'sha256':'0'*64})
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'original_custody_reader_digest_mismatch')
        self.assertEqual(list(self.app.originals.receipt_ids(self.repo_id)),[]);self.app.originals.assert_quiescent()

    def test_corrupted_existing_original_cannot_be_adopted(self):
        self.app.jobs.clock=lambda:100.0;self.submit();saved=[]
        def crash(job,cancelled):
            saved.append(custody.retain_stream(self.app,job,io.BytesIO(self.raw),cancelled=cancelled,**self.expected(job)));raise SystemExit('fixture')
        with self.assertRaises(SystemExit):self.app.jobs.run_one({'collect_ci':crash})
        path=self.app.originals.root/'objects'/(saved[0]['object_id']+'.blob');raw=path.read_bytes();path.write_bytes(bytes([raw[0]^1])+raw[1:])
        self.app.jobs.clock=lambda:401.0;self.app.jobs.recover();job=self.run_capture()
        self.assertEqual(job['state'],'failed');self.assertEqual(job['error'],'original_authentication_failed')

    def test_ambiguous_finished_slot_and_foreign_actor_are_fail_closed(self):
        for variant in ('ambiguous','foreign'):
            submitted=self.submit(variant);key=custody.custody_key(submitted['id'],'archive')
            for index in range(2 if variant=='ambiguous' else 1):
                with self.app.originals.begin(self.repo_id,maximum_bytes=len(self.raw),attempt_id=variant+str(index),actor=self.actor if variant=='ambiguous' else 'foreign-actor',idempotency_key=key,check=self.app.assert_operating_lease) as stage:
                    stage.write(self.raw);stage.finish()
                    if variant=='foreign':
                        from contextlib import nullcontext
                        self.app.originals.publish_staged(self.repo_id,stage.id,self.expected(submitted)['metadata'],expectedfacts=stage.facts,check=lambda:None,publish_guard=nullcontext)
            job=self.run_capture();self.assertEqual(job['state'],'failed');self.assertIn(job['error'],('original_custody_stage_ambiguous','original_custody_slot_changed'))

    def test_live_grant_is_checked_inside_guard_after_reader_and_original_checks(self):
        self.submit()
        def handler(job,cancelled):
            base=cancelled.publication_guard
            @contextmanager
            def revoke():
                with base():
                    self.config['oidc']['grants']['operator'].pop(self.repo_id,None)
                    yield
            cancelled.publication_guard=revoke
            return custody.retain_stream(self.app,job,io.BytesIO(self.raw),cancelled=cancelled,**self.expected(job))
        result=self.app.jobs.run_one({'collect_ci':handler})
        self.assertEqual(result['state'],'failed');self.assertEqual(result['error'],'operator_authority_revoked')
        self.assertEqual(list(self.app.originals.receipt_ids(self.repo_id)),[])

    def test_no_body_read_or_hash_inside_publication_guard(self):
        self.submit();inside=[]
        class Reader(io.BytesIO):
            def read(reader,size=-1):
                self.assertFalse(inside);return super().read(size)
        def handler(job,cancelled):
            base=cancelled.publication_guard
            @contextmanager
            def tracked():
                with base():
                    inside.append(True)
                    try:yield
                    finally:inside.pop()
            cancelled.publication_guard=tracked
            return custody.retain_stream(self.app,job,Reader(self.raw),cancelled=cancelled,**self.expected(job))
        result=self.app.jobs.run_one({'collect_ci':handler});self.assertEqual(result['state'],'succeeded',result.get('error'))

    def test_actual_large_seekable_reader_is_retained_without_growing_job_payload(self):
        import os,resource,sys,tempfile,json
        size=int(os.environ.get('AXIOM_CUSTODY_CAPACITY_BYTES',str(32*1024**2+7)))
        self.config['originals']['quota_bytes']=3*size+32*1024**2;self.app.originals.quota_bytes=self.config['originals']['quota_bytes']
        chunk=os.urandom(1024**2);h512=hashlib.sha512();h256=hashlib.sha256();baseline=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        with tempfile.TemporaryFile() as reader:
            remaining=size
            while remaining:
                piece=chunk[:min(remaining,len(chunk))];reader.write(piece);h512.update(piece);h256.update(piece);remaining-=len(piece)
            reader.flush();reader.seek(17);self.submit('actual-capacity')
            def handler(job,cancelled):
                return custody.retain_stream(self.app,job,reader,cancelled=cancelled,**self.expected(job,size_bytes=size,
                    content_digest={'algorithm':'sha512','value':h512.hexdigest()},sha256=h256.hexdigest()))
            result=self.app.jobs.run_one({'collect_ci':handler});self.assertEqual(result['state'],'succeeded',result.get('error'))
            self.assertEqual(reader.tell(),17)
        verified=self.app.originals.verify_closure(self.repo_id,result['result']['id'])
        self.assertEqual(verified['size_bytes'],size);self.assertEqual(verified['content_digest']['value'],h512.hexdigest())
        maximum=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        delta=(maximum-baseline)/(1024**2 if sys.platform=='darwin' else 1024)
        self.assertLess(delta,128)
        print(json.dumps({'custody_bytes':size,'rss_delta_mib':delta,'scope':'trusted-reader-job-slot-retention'}),flush=True)

    def test_missing_fence_or_unseekable_reader_never_receives_publication_permission(self):
        for variant in ('fence','reader'):
            self.submit(variant)
            def handler(job,cancelled):
                reader=io.BytesIO(self.raw) if variant=='fence' else object()
                return custody.retain_stream(self.app,job,reader,cancelled=(lambda:False) if variant=='fence' else cancelled,**self.expected(job))
            result=self.app.jobs.run_one({'collect_ci':handler});self.assertEqual(result['state'],'failed')
        self.assertEqual(list(self.app.originals.receipt_ids(self.repo_id)),[])


if __name__=='__main__':unittest.main()
