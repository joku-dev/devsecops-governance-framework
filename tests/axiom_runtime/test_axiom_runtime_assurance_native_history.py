"""SYNTHETIC scanner-port qualification with genuine encrypted SQLite/manual records.

Historical child callbacks here are explicit boundary doubles, NOT actual native
family closure qualification. The integrator must qualify its mandatory adapter
against captured SQL projection and real immutable child stores separately.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from lib.axiom_runtime import assurance_native_history as scanner
from lib.axiom_runtime.application import RuntimeApplication
from lib.axiom_runtime.contracts import JobCancelled,RuntimeFault
from lib.axiom_runtime.evidence import EvidenceStore
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore


def child_boundary_double(application,record,*,inventory,check):
    """Successful PORT result only; does not assert actual child-rule execution."""
    return scanner.ChildClosure(record.identity,hashlib.sha512(record.raw).hexdigest(),
        scanner.inventory_source_digest(inventory),())


def physical_state(root):
    return {str(p.relative_to(root)):(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mode&0o777,p.stat().st_nlink)
            for p in root.rglob('*') if p.is_file() and not p.name.endswith(('-shm','-wal'))}


class NativeHistoryScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-native-history-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.key=b'\x19'*32
        self.store=SQLiteStore(self.root/'runtime.sqlite3',encryption_key=self.key)
        self.jobs=RuntimeJobs(self.store);self.evidence=EvidenceStore(self.root/'evidence',self.key)
        self.app=RuntimeApplication(self.jobs,self.evidence)
        self.addCleanup(self.app.close)
        self.repo=self.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'42','path':'SYNTHETIC/history'})['id']
        self.counter=0

    def enqueue(self,kind='inspect_ci',payload=None):
        self.counter+=1
        return self.jobs.submit(kind,self.repo,payload or {'synthetic':True},idempotency_key='SYNTHETIC-'+str(self.counter),actor='SYNTHETIC-old-actor')
    def scan(self,**kwargs):return scanner.scan_native_history(self.app,historical_children=kwargs.pop('historical_children',child_boundary_double),**kwargs)

    def test_complete_real_sealed_states_repositories_events_and_no_storage_mutation(self):
        succeeded=self.enqueue();self.jobs.run_one({'inspect_ci':lambda j,c:{'fixture':'SYNTHETIC'}},worker_id='SYNTHETIC-worker')
        failed=self.enqueue();self.jobs.run_one({'inspect_ci':lambda j,c:(_ for _ in ()).throw(RuntimeFault('SYNTHETIC-failure'))})
        queued=self.enqueue();cancelled=self.enqueue();self.jobs.cancel(cancelled['id'],actor='SYNTHETIC-old-actor')
        other=self.jobs.register_repository({'provider':'gitlab','instance':'https://gitlab.example','native_id':'43','path':'SYNTHETIC/other'})
        receipt=self.evidence.put(other['id'],b'SYNTHETIC private original',{'synthetic':True})
        before=physical_state(self.root);inventory=self.scan();after=physical_state(self.root)
        self.assertEqual(before,after);self.assertTrue(inventory.inventory_complete)
        self.assertEqual(inventory.source_versions,(4,))  # Current receiving schema; old2/3 capsules remain explicitly versioned.
        sql=[json.loads(r.raw) for r in inventory.records if r.kind=='sql_job']
        self.assertEqual({r['row']['id'] for r in sql},{succeeded['id'],failed['id'],queued['id'],cancelled['id']})
        self.assertEqual({r['row']['state'] for r in sql},{'succeeded','failed','queued','cancelled'})
        self.assertTrue(all(r['events'] for r in sql))
        self.assertEqual(len([r for r in inventory.records if r.kind=='repository']),2)
        for record in inventory.records:
            scanner.validate_captured_record(self.app,record,inventory=inventory,historical_children=child_boundary_double)
        with self.assertRaises(FrozenInstanceError):inventory.inventory_complete=False

    def test_unknown_ci_kept_and_tracked_set_never_filters_raw_jobs(self):
        job=self.enqueue('evaluate');self.jobs.run_one({'evaluate':lambda j,c:{'SYNTHETIC':'evaluator without CI identity'}})
        raw=self.scan();tracked=self.scan(tracked_job_ids=frozenset((job['id'],)))
        row=next(r for r in raw.records if r.source_job_id==job['id'])
        self.assertTrue(row.gaps);self.assertFalse(raw.replay_context_complete)
        self.assertEqual(len(raw.records),len(tracked.records));self.assertEqual(scanner.inventory_source_digest(raw),scanner.inventory_source_digest(tracked))
        self.assertNotEqual(raw.inventory_digest,tracked.inventory_digest)
        self.assertEqual(tracked.tracked_job_ids,(job['id'],))

    def test_all_authentication_before_kind_tracking_filters(self):
        job=self.enqueue()
        other=self.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'43','path':'SYNTHETIC/foreign'})['id']
        for column,value in [('kind','evaluate'),('state','succeeded'),('actor','foreign'),('repository_id',other)]:
            with self.store.transaction() as s:
                original=s.execute('SELECT '+column+' FROM axiom_runtime_jobs WHERE id=?',(job['id'],)).fetchone()[column]
                s.execute('UPDATE axiom_runtime_jobs SET '+column+'=? WHERE id=?',(value,job['id']))
            try:
                with self.assertRaises(RuntimeFault):self.scan(tracked_job_ids=frozenset((job['id'],)))
            finally:
                with self.store.transaction() as s:s.execute('UPDATE axiom_runtime_jobs SET '+column+'=? WHERE id=?',(original,job['id']))
        with self.store.transaction() as s:s.execute("UPDATE axiom_runtime_events SET actor='foreign' WHERE job_id=?",(job['id'],))
        with self.assertRaises(RuntimeFault):self.scan()

    def test_required_child_boundary_missing_bool_wrong_or_ambiguous_never_success(self):
        self.enqueue()
        for callback in (None,lambda *a,**k:True,lambda *a,**k:None,
                lambda a,r,**k:scanner.ChildClosure(r.identity,'0'*128,scanner.inventory_source_digest(k['inventory']),()),
                lambda a,r,**k:scanner.ChildClosure(r.identity,hashlib.sha512(r.raw).hexdigest(),scanner.inventory_source_digest(k['inventory']),('same','same'))):
            with self.assertRaises(RuntimeFault):self.scan(historical_children=callback)
        def missing(a,r,**k):raise RuntimeFault('SYNTHETIC-required-child-missing')
        with self.assertRaisesRegex(RuntimeFault,'required-child-missing'):self.scan(historical_children=missing)

    def test_receive_recomputes_raw_semantics_and_ignores_today_oldactor_grants(self):
        self.enqueue();inventory=self.scan();record=inventory.records[0]
        # Authorization exists only in current API/loader; scanner never calls it.
        self.app.authorize=lambda _:(_ for _ in ()).throw(AssertionError('today grants must not replay old actor'))
        scanner.validate_captured_record(self.app,record,inventory=inventory,historical_children=child_boundary_double)
        for replacement in (replace(record,classification='fabricated'),replace(record,claims=(b'{"fake":true}',)),replace(record,gaps=(b'{"fake":true}',))):
            altered=scanner._inventory(tuple(replacement if r==record else r for r in inventory.records),inventory.source_versions,inventory.tracked_job_ids)
            with self.assertRaises(RuntimeFault):scanner.validate_captured_record(self.app,replacement,inventory=altered,historical_children=child_boundary_double)

    def test_real_concurrent_sql_commit_causes_snapshot_refusal(self):
        self.enqueue();entered=threading.Event();finished=threading.Event();errors=[]
        def writer():
            entered.wait(10)
            try:self.enqueue()
            except BaseException as e:errors.append(e)
            finally:finished.set()
        thread=threading.Thread(target=writer);thread.start();once=[]
        def child(a,r,**kwargs):
            if not once:once.append(True);entered.set();self.assertTrue(finished.wait(10))
            return child_boundary_double(a,r,**kwargs)
        try:
            with self.assertRaisesRegex(RuntimeFault,'sql_snapshot_changed'):self.scan(historical_children=child)
        finally:entered.set();thread.join(10)
        self.assertEqual(errors,[])

    def test_concurrent_pure_snapshots_match_and_inputs_stay_unchanged(self):
        self.enqueue();self.evidence.put(self.repo,b'SYNTHETIC immutable bytes',{'synthetic':True})
        before=physical_state(self.root)
        with ThreadPoolExecutor(max_workers=4) as pool:values=list(pool.map(lambda _:self.scan(),range(8)))
        self.assertEqual(len({v.inventory_digest for v in values}),1);self.assertEqual(before,physical_state(self.root))

    def test_unknown_namespace_missing_blob_symlink_hardlink_fail_readonly(self):
        receipt=self.evidence.put(self.repo,b'SYNTHETIC body',{'synthetic':True})
        blob=self.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob')
        original=blob.read_bytes();blob.unlink()
        with self.assertRaises(RuntimeFault):self.scan()
        blob.write_bytes(original);blob.chmod(0o600)
        foreign=self.evidence.root/'receipts'/('0'*128);foreign.mkdir(mode=0o700)
        try:
            with self.assertRaises(RuntimeFault):self.scan()
        finally:foreign.rmdir()
        target=self.root/'outside';target.write_bytes(original);target.chmod(0o600);blob.unlink();blob.symlink_to(target)
        try:
            with self.assertRaises((RuntimeFault,ValueError,OSError)):self.scan()
        finally:blob.unlink();blob.write_bytes(original);blob.chmod(0o600)
        alias=blob.with_name('.'+'a'*32+'.tmp');os.link(blob,alias)
        before=physical_state(self.root);self.scan();self.assertTrue(alias.exists());self.assertEqual(before,physical_state(self.root))
        alias.unlink()
        bad=blob.with_name('unowned');os.link(blob,bad)
        with self.assertRaises((RuntimeFault,ValueError,OSError)):self.scan()

    def test_schema_auxiliary_capture_and_tamper_no_unknown_table_skip(self):
        job=self.enqueue();identifier='proof_'+'a'*64
        document={'id':identifier,'repository_id':self.repo,'request_digest':'b'*128,'synthetic':True}
        sealed=self.store.encode_document(document,table='assurance_proofs',column='document',record_id=identifier)
        with self.store.transaction() as s:s.execute('INSERT INTO axiom_runtime_assurance_proofs(id,repository_id,request_digest,document) VALUES(?,?,?,?)',(identifier,self.repo,'b'*128,sealed))
        inventory=self.scan();aux=next(r for r in inventory.records if r.kind=='sql_aux')
        self.assertEqual(json.loads(aux.raw)['row']['document'],sealed)
        with self.store.transaction() as s:s.execute('UPDATE axiom_runtime_assurance_proofs SET request_digest=? WHERE id=?',('c'*128,identifier))
        with self.assertRaises(RuntimeFault):self.scan()
        with self.store.transaction() as s:
            s.execute('DELETE FROM axiom_runtime_assurance_proofs');s.execute('CREATE TABLE axiom_runtime_unexpected(x TEXT)')
        with self.assertRaisesRegex(RuntimeFault,'sql_layout_invalid'):self.scan()

    def test_explicit_bounds_before_materialization_and_strict_canonical_inputs(self):
        self.enqueue()
        from unittest.mock import patch
        with patch.object(scanner,'MAX_JOBS',0):
            with self.assertRaises(RuntimeFault):self.scan()
        with patch.object(scanner,'MAX_TOTAL_BYTES',1):
            with self.assertRaises(RuntimeFault):self.scan()
        for raw in (b'{"a":1,"a":2}',b'{"a":1e999}',b'{"a":NaN}',b'\xff'):
            with self.assertRaises(RuntimeFault):scanner._json(raw)
        self.assertFalse(any(self.root.rglob('*.tmp')))

    def test_cancel_no_repair_or_write_and_empty_absence_not_success(self):
        self.enqueue();before=physical_state(self.root)
        with self.assertRaises(JobCancelled):self.scan(check=lambda:True)
        self.assertEqual(before,physical_state(self.root))
        with self.store.transaction() as s:
            s.execute('DELETE FROM axiom_runtime_events');s.execute('DELETE FROM axiom_runtime_jobs');s.execute('DELETE FROM axiom_runtime_repositories')
        with self.assertRaises(RuntimeFault):self.scan()

    def test_bulk_receive_regenerates_once_and_validates_every_required_child(self):
        for _ in range(8):self.enqueue()
        inventory=self.scan();calls=[]
        def child(a,r,**kwargs):
            calls.append(r.identity);return child_boundary_double(a,r,**kwargs)
        from unittest.mock import patch
        with patch.object(scanner,'_regenerate',wraps=scanner._regenerate) as real:
            closures=scanner.validate_captured_inventory(self.app,inventory,historical_children=child)
        self.assertEqual(real.call_count,1)
        self.assertEqual(tuple(c.record_identity for c in closures),tuple(r.identity for r in inventory.records))
        self.assertEqual(calls,[r.identity for r in inventory.records])
        with self.assertRaises(RuntimeFault):scanner.validate_captured_inventory(self.app,inventory,historical_children=lambda *a,**k:None)

    def test_shared_proposed_result_normalizer_uses_same_known_shapes_and_no_fakeruns(self):
        job=self.enqueue('evaluate')
        claims,gaps=scanner.claims_for_result({**job,'result':{'SYNTHETIC':'evaluator only'}})
        self.assertEqual(claims,());self.assertEqual(json.loads(gaps[0])['code'],'native_evaluator_without_complete_ci_context')
        with self.assertRaises(RuntimeFault):scanner.claims_for_result({'result':{'trust':{'fake':'shape'}}})
        # Request-shaped Trust at an unsupported result position is not CI history.
        trust={'model_id':'evidence-trust-model-v1','capture':{'evidence_type':'SYNTHETIC-report','source':
            {'repository_id':'SYNTHETIC/history','commit_id':'a'*40,'workflow_name':'SYNTHETIC-pipeline',
             'run_id':'100','run_attempt':2,'artifact_name':'SYNTHETIC-report'},'subjects':
            [{'id':'SYNTHETIC-actual-member','algorithm':'sha256','digest':'b'*64}]}}
        result={'trust':trust};raw_claims,raw_gaps=scanner.claims_for_result({**job,'result':result})
        self.assertEqual(raw_claims,());self.assertTrue(raw_gaps)
        done=self.jobs.run_one({'evaluate':lambda j,c:result})
        captured=next(r for r in self.scan().records if r.source_job_id==done['id'])
        self.assertEqual(captured.claims,raw_claims);self.assertEqual(captured.gaps,raw_gaps)

    def test_receiving_blob_alias_shape_and_ciphertext_bit_tamper_refuse(self):
        receipt=self.evidence.put(self.repo,b'SYNTHETIC actual cipher body',{'synthetic':True});inventory=self.scan()
        record=next(r for r in inventory.records if r.kind=='evidence_blob');value=json.loads(record.raw)
        value['file']['aliases']=['../foreign'];raw=scanner._encoded(value)
        bad=replace(record,raw=raw,reference='axiom-native-history-record-v1:'+hashlib.sha256(raw).hexdigest())
        altered=scanner._inventory(tuple(bad if r==record else r for r in inventory.records),inventory.source_versions)
        with self.assertRaises(RuntimeFault):scanner.validate_captured_inventory(self.app,altered,historical_children=child_boundary_double)
        path=self.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob');original=path.read_bytes();path.write_bytes(original[:-1]+bytes([original[-1]^1]))
        before=physical_state(self.root)
        with self.assertRaises(RuntimeFault):self.scan()
        self.assertEqual(before,physical_state(self.root))

    def test_signed_provider_facts_readonly_originalstore_no_current_signer_or_staging(self):
        import io
        from lib.axiom_runtime.originals import OriginalStore
        from lib.axiom_runtime import provider_fact_jobs
        from lib.axiom_runtime.crypto import CryptographySigner,KeyRegistry,TrustKey,hash_bytes
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        writer=OriginalStore(self.root/'originals',self.key,quota_bytes=16*1024*1024,deployment_id='SYNTHETIC',key_id='SYNTHETIC')
        self.addCleanup(writer.close)
        private=MLDSA65PrivateKey.generate();private_path=self.root/'SYNTHETIC-private.pem';public_path=self.root/'SYNTHETIC-public.pem'
        private_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private_path.chmod(0o600)
        public_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        registry=KeyRegistry({'SYNTHETIC':TrustKey('SYNTHETIC',public_path,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z',public_key_sha512=hash_bytes(public_path.read_bytes()).value)})
        signer=CryptographySigner(registry);self.app.originals=writer
        job=self.enqueue('capture_ci_facts',{'run_id':'100','attempt':2,'revision':'a'*40})
        facts={'profile':'SYNTHETIC-actual-captured-facts','repository':self.jobs.repository(self.repo),
               'ci':{'provider':'github-actions','instance':'https://github.com','native_id':'42','path':'SYNTHETIC/history','run_id':'100','attempt':2,'revision':'a'*40},
               'run':{'id':100,'name':'SYNTHETIC-pipeline','run_attempt':2,'head_sha':'a'*40}}
        body=scanner._encoded(facts)
        def execute(job,cancelled):
            with writer.begin(self.repo,maximum_bytes=len(body),attempt_id='SYNTHETIC-provider',actor=job['actor'],
                    idempotency_key=job['id'],expected_size=len(body),check=lambda:None,publish_guard=cancelled.publication_guard) as stream:
                stream.write(body);stream.finish();receipt=stream.publish(provider_fact_jobs.metadata(job),signer=signer,key_id='SYNTHETIC',private_key_path=private_path)
            return {'schema_version':1,'profile':'ci-provider-facts-capture-v1','repository_id':self.repo,
                    **provider_fact_jobs.receipt_projection(receipt),'ci':facts['ci'],'observed_profile':facts['profile'],
                    'authority':'provider_observed','producer_attestation':'not_verified','governance_assessment':False,'blocking_authorized':False}
        done=self.jobs.run_one({'capture_ci_facts':execute});self.assertEqual(done['state'],'succeeded',done.get('error'))
        class NoCurrentSigner:
            calls=0
            def verify(self,*args,**kwargs):self.calls+=1;raise AssertionError('Current signer must not re-evaluate historical receipt')
        poison=NoCurrentSigner()
        readonly=OriginalStore(writer.root,self.key,quota_bytes=writer.quota_bytes,deployment_id=writer.deployment_id,key_id=writer.key_id,
            max_original_bytes=writer.max_original_bytes,signer=poison,create=False,writable=False)
        self.app.originals=readonly;before=physical_state(writer.root)
        inventory=self.scan();self.assertEqual(poison.calls,0);self.assertEqual(before,physical_state(writer.root))
        row=next(json.loads(r.raw) for r in inventory.records if r.source_job_id==done['id'])
        self.assertNotIn('verification',row['provider_original']['receipt'])
        self.assertIsNotNone(row['provider_original']['receipt']['signature'])
        self.assertEqual(scanner._unb64(row['provider_original']['raw_base64']),body)
        scanner.validate_captured_inventory(self.app,inventory,historical_children=child_boundary_double)

    def test_raw_protocol_boolean_version_never_matches_integer_version(self):
        self.enqueue();inventory=self.scan();record=inventory.records[0];value=json.loads(record.raw);value['version']=True
        raw=scanner._encoded(value);bad=replace(record,raw=raw,reference='axiom-native-history-record-v1:'+hashlib.sha256(raw).hexdigest())
        altered=scanner._inventory(tuple(bad if r==record else r for r in inventory.records),inventory.source_versions)
        with self.assertRaises(RuntimeFault):scanner.validate_captured_inventory(self.app,altered,historical_children=child_boundary_double)

    def test_running_worker_snapshot_retained_without_finish_recovery_or_fake_ci(self):
        queued=self.enqueue();claimed,token=self.jobs._claim('SYNTHETIC-interrupted-worker',300)
        self.assertEqual(claimed['id'],queued['id']);self.assertEqual(claimed['state'],'running')
        before=physical_state(self.root);inventory=self.scan()
        record=next(r for r in inventory.records if r.source_job_id==queued['id'])
        row=json.loads(record.raw)
        self.assertEqual(row['row']['state'],'running');self.assertEqual(row['row']['claim_token'],token)
        self.assertIsNone(row['row']['result']);self.assertEqual(record.claims,())
        self.assertEqual(row['events'][-1]['kind'],'started');self.assertEqual(before,physical_state(self.root))


class NativeHistoryActualManualCorpusTests(unittest.TestCase):
    """Real OPA/report/deterministic storage; mandatorychild adapter remains a double."""
    def fixture(self,module_name,class_name):
        import importlib
        module=importlib.import_module(module_name);fixture=getattr(module,class_name)(methodName='runTest')
        fixture.setUp();self.addCleanup(fixture.doCleanups);return fixture
    def scan(self,fixture):return scanner.scan_native_history(fixture.app,historical_children=child_boundary_double)

    def test_actual_all_three_manual_families_measured_consolidated_and_duplicate(self):
        self.assertTrue(Path(os.environ['AXIOM_RUNTIME_TEST_OPA']).is_file(),'Actual pinned OPA required; no skipped qualification')
        legacy=self.fixture('test_axiom_runtime_native_result_intake','NativeManualIntakeFixture')
        domain=self.fixture('test_axiom_runtime_native_domain_intake','NativeDomainIntakeFixture')
        measured=self.fixture('test_axiom_runtime_native_measured_result_intake','MeasuredIntakeFixture')
        for f,report,expected in [(legacy,lambda:legacy.create_report(),'native-manual-devsecops-l1-intake-v1'),
                (domain,lambda:domain.create_report(domain='architecture',profile='repository-model'),'native-manual-domain-intake-v1'),
                (measured,lambda:measured.report('assess_measured'),'native-manual-measured-l1-intake-v1')]:
            value=report();done=f.run_intake(value);duplicate=f.run_intake(value)
            self.assertEqual(duplicate['result']['outcome'],'duplicate')
            before=physical_state(f.app.evidence.root);inventory=self.scan(f)
            self.assertEqual(before,physical_state(f.app.evidence.root))
            records=[r for r in inventory.records if r.classification=='native_manual_record']
            self.assertEqual(len(records),1)
            native=[r for r in inventory.records if r.classification.startswith('native_manual_')]
            self.assertEqual(len(native),5)
            self.assertEqual(len(scanner.validate_captured_inventory(f.app,inventory,historical_children=child_boundary_double)),len(inventory.records))
            blob=next(json.loads(r.raw) for r in inventory.records if r.kind=='evidence_blob' and 'raw_base64' in json.loads(r.raw)['file']
                and expected.encode() in f.app.evidence._decrypt(scanner._unb64(json.loads(r.raw)['file']['raw_base64']),
                  ('AXIOM-BLOB-v1:sha512:'+json.loads(r.raw)['file']['name'][:-5]).encode()))
            self.assertIn('raw_base64',blob['file'])
        consolidated_report=measured.report('assess_consolidated',full=True);measured.run_intake(consolidated_report)
        inventory=self.scan(measured)
        self.assertEqual(len([r for r in inventory.records if r.classification=='native_manual_record']),2)
        self.assertTrue(any(r.kind=='sql_job' and json.loads(r.raw)['row']['kind']=='assess_consolidated' for r in inventory.records))
        claims=[json.loads(c) for r in inventory.records if r.kind=='sql_job' for c in r.claims]
        self.assertTrue(claims,'Actual complete fullcontainer results must not be discarded for low Trust')
        subject_counts={len(c['trust']['capture']['subjects']) for c in claims}
        self.assertEqual(subject_counts,{35})
        for record in inventory.records:
            if record.kind!='sql_job' or not record.claims:continue
            raw=json.loads(record.raw);decoded=scanner._job(measured.app.jobs.store,raw)
            if decoded['kind']=='assess_measured':inner=decoded['result']['assessment']['measured_result']
            elif decoded['kind']=='assess_consolidated':inner=decoded['result']['assessment']['consolidated_result']['measured_result']
            else:continue
            originals=inner['container_evidence']['typed']
            for claim in map(json.loads,record.claims):
                kind=claim['trust']['capture']['evidence_type']
                expected=[{k:s[k] for k in ('id','algorithm','digest')} for s in originals[kind]['subjects']]
                self.assertEqual(claim['trust']['capture']['subjects'],expected)
        self.assertTrue(all(c['reserve_eligible'] is False for c in claims))
        self.assertTrue(all(c['trust']['capture']['source'].get('artifact_name')=='l1-control-coverage' for c in claims))


    def test_failed_after_real_finished_publication_and_missing_owned_core_refuse(self):
        f=self.fixture('test_axiom_runtime_native_result_intake','NativeManualIntakeFixture')
        report=f.create_report();queued=f.enqueue_intake(report)
        from lib.axiom_runtime import native_result_intake as intake
        def fail_after_finished(job,cancelled):
            intake.execute(f.app,job,cancelled)
            raise RuntimeFault('SYNTHETIC-after-finished-publication')
        done=f.app.jobs.run_one({**f.app.handlers,intake.KIND:fail_after_finished})
        self.assertEqual(done['id'],queued['id']);self.assertEqual(done['state'],'failed');self.assertIsNone(done['result'])
        inventory=self.scan(f)
        self.assertEqual(len([r for r in inventory.records if r.classification=='native_manual_record']),1)
        self.assertEqual(len([r for r in inventory.records if r.classification=='native_manual_attempt']),2)
        finished=[]
        for record in inventory.records:
            if record.classification=='native_manual_attempt':
                raw=json.loads(record.raw);receipt=scanner._receipt_value(f.app,raw)
                if receipt['metadata']['phase']=='finished':finished.append(receipt)
        self.assertEqual(len(finished),1)
        target=next(f.app.evidence.root.rglob(finished[0]['metadata']['owned_core']['id']+'.receipt'))
        target.unlink();before=physical_state(f.app.evidence.root)
        with self.assertRaises(RuntimeFault):self.scan(f)
        self.assertFalse(target.exists());self.assertEqual(before,physical_state(f.app.evidence.root))

    def test_actual_conflict_and_interrupted_started_receipts_stay_in_inventory(self):
        f=self.fixture('test_axiom_runtime_native_domain_intake','NativeDomainIntakeFixture')
        report=f.create_report()
        from lib.axiom_runtime import native_result_intake as intake
        from lib import native_manual_domain_result as core
        from lib.axiom_runtime.contracts import digest
        _,_,incoming,_=intake._graph(f.app,f.repo,report['id'],profile=core.PROFILE)
        earlier=deepcopy(incoming);earlier['source']['evaluation_digest']='0'*128;del earlier['source']['semantic_digest'];earlier['source']['semantic_digest']=digest(earlier);core.validate_record(earlier)
        # Explicit synthetic prior diagnostic core, not accepted first history.
        f.app.evidence.put_deterministic(f.repo,purpose=intake.RECORD_PURPOSE,key=earlier['processing_key'],content=core.encoded(earlier,core.CAPS['record']),metadata=intake._metadata('recorded_manual_result',earlier['processing_key'],profile=core.PROFILE))
        done=f.run_intake(report);self.assertEqual(done['result']['outcome'],'conflict')
        inventory=self.scan(f);self.assertEqual(len([r for r in inventory.records if r.classification=='native_manual_conflict']),1)
        other=f.create_report(domain='architecture',profile='released-l1');queued=f.enqueue_intake(other)
        from unittest.mock import patch
        actual=f.app.evidence.put_deterministic
        def interrupt(*args,**kwargs):
            result=actual(*args,**kwargs)
            if kwargs['metadata'].get('phase')=='started':raise RuntimeFault('SYNTHETIC-crash-after-started')
            return result
        with patch.object(f.app.evidence,'put_deterministic',side_effect=interrupt):failed=f.app.jobs.run_one(f.app.handlers)
        self.assertEqual(failed['id'],queued['id']);self.assertEqual(failed['state'],'failed')
        inventory=self.scan(f)
        self.assertTrue(any(json.loads(g)['code']=='manual_started_attempt_retained' for r in inventory.records for g in r.gaps))
        self.assertFalse(inventory.replay_context_complete)
