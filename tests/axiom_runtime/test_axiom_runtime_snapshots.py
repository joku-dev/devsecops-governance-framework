"""Actual quiesced runtime state capture/restore, not merely envelope round trips."""
from copy import deepcopy
from dataclasses import replace
import base64
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lib.axiom_runtime.backups import BackupError, SIGNING_CONTEXT, open_snapshot, seal_snapshot
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.evidence import EvidenceStore
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.snapshots import RuntimeLease, backup_runtime, restore_runtime, snapshot_context, RESTORE_MARKER, LEASE_NAME
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime.contracts import repository_identity


class NativeSnapshotTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.folder=Path(self.temporary.name);self.source=self.folder/'source';self.source.mkdir(mode=0o700)
        key=MLDSA65PrivateKey.generate();self.private=self.folder/'backup-private.pem';self.public=self.folder/'backup-public.pem'
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));self.private.chmod(0o600)
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        self.signing_key=TrustKey('backup-test',self.public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')
        self.signer=CryptographySigner(KeyRegistry({self.signing_key.key_id:self.signing_key}))
        self.runtime_key=os.urandom(32);self.backup_key=os.urandom(32)
        self.repository={'provider':'github','instance':'https://github.com','native_id':'17','path':'team/source'}
        self.repo_id=repository_identity(self.repository)[0]
        self.config={'state_root':str(self.source),'database':{'driver':'sqlite'},'evidence_key_base64':base64.b64encode(self.runtime_key).decode(),'repositories':[self.repository]}
        self.context=snapshot_context(self.config,deployment_id='isolated-native-test',runtime_revision='a'*40,snapshot_id='snapshot-1',signing_key_id='backup-test')
        self.dbkey=HKDF(algorithm=hashes.SHA512(),length=32,salt=None,info=b'axiom-runtime/database/v1').derive(self.runtime_key)
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey)
        jobs=RuntimeJobs(store);jobs.register_repository(self.repository)
        with EvidenceStore(self.source/'evidence',self.runtime_key) as evidence:
            item=jobs.submit('intake_evidence',self.repo_id,{'fixture':'actual-encrypted-state'},idempotency_key='initial-evidence',actor='test-operator')
            result=jobs.run_one({'intake_evidence':lambda job,cancelled:evidence.put(self.repo_id,b'ACTUAL-RESTORED-CONTENT',{'source':'snapshot-test'})})
            self.evidence_id=result['result']['id'];self.job_id=item['id']
        store.session_put('active-session',{'sensitive':'must-reauthenticate'},expires_at=4000000000)
        self.original_job=jobs.get(self.job_id);self.original_events=jobs.events(self.job_id)
        store.close()

    def seal(self):
        return backup_runtime(self.config,deployment_id=self.context['deployment_id'],runtime_revision=self.context['runtime_revision'],snapshot_id=self.context['snapshot_id'],encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)

    def target(self,name='target'):
        return {**self.config,'state_root':str(self.folder/name)}

    def restore(self,bundle,config=None,**kwargs):
        return restore_runtime(config or self.target(),bundle,expected_context=self.context,encryption_key=self.backup_key,verifier=self.signer,**kwargs)

    def source_chain(self):
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.contracts import principal_key
        self.config['oidc']={'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
            'grants':{'operator':{self.repo_id:['operator']},'reviewer':{self.repo_id:['reviewer']}}}
        with create_runtime(self.config) as app:
            def run(kind,payload,subject='operator'):
                actor=principal_key(self.config['oidc']['issuer'],subject)
                frozen=app.prepare_submission(kind,self.repo_id,payload,actor=actor)
                job=app.jobs.submit(kind,self.repo_id,frozen,idempotency_key='source-'+str(len(app.jobs.list_jobs(self.repo_id))),actor=actor)
                app.jobs.run_one(app.handlers)
                completed=app.jobs.get(job['id']);self.assertEqual(completed['state'],'succeeded',completed.get('error'))
                return completed
            before=run('intake_source',{'source_id':'POLICY','source_path':'original/policy.txt','format':'text','version':'1',
                'content_base64':base64.b64encode(b'[DSCB-L1-REQ-001] Retain evidence for30days.').decode()})
            after=run('intake_source',{'source_id':'POLICY','source_path':'original/policy.txt','format':'text','version':'2',
                'content_base64':base64.b64encode(b'[DSCB-L1-REQ-001] Retain evidence for90days.').decode()})
            compared=run('compare_sources',{'old_source_job_id':before['id'],'new_source_job_id':after['id']})
            reviewed=run('record_source_review',{'comparison_job_id':compared['id'],
                'comparison_digest':compared['result']['comparison']['comparison_digest'],
                'decision':'request_changes','rationale':'Owner must decide changed retention.'},'reviewer')
            return before,after,compared,reviewed

    def test_source_original_comparison_and_independent_review_restore_as_one_bound_chain(self):
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.source_jobs import comparison,original,validate_snapshot
        chain=self.source_chain();bundle=self.seal();self.restore(bundle)
        with create_runtime(self.target()) as app:
            for job in chain:
                self.assertEqual(app.jobs.get(job['id']),job)
                validate_snapshot(app,job)
            _,version,_=original(app,self.repo_id,chain[0]['id'])
            self.assertEqual(version.original_bytes,b'[DSCB-L1-REQ-001] Retain evidence for30days.')
            _,delta,_,_=comparison(app,self.repo_id,chain[2]['id'])
            self.assertEqual(delta['summary']['changed'],1)
            self.assertFalse(app.jobs.get(chain[3]['id'])['result']['review']['derivation_authorized'])

    def test_each_missing_source_receipt_blocks_capture_and_signed_restore(self):
        from lib.axiom_runtime.snapshots import _state_bytes
        chain=self.source_chain();bundle=self.seal()
        pristine=json.loads(open_snapshot(bundle,self.context,encryption_key=self.backup_key,verifier=self.signer))
        references=[(chain[0],'original_evidence_id'),(chain[2],'comparison_evidence_id'),(chain[3],'review_evidence_id')]
        for number,(job,field) in enumerate(references):
            evidence_id=job['result'][field]
            relative=next(item['path'] for item in pristine['evidence'] if item['path'].endswith('/'+evidence_id+'.receipt'))
            path=self.source/'evidence'/relative;raw=path.read_bytes();path.unlink()
            try:
                with self.assertRaises(BackupError):self.seal()
            finally:path.write_bytes(raw);path.chmod(0o600)
            payload=deepcopy(pristine);payload['evidence']=[item for item in payload['evidence'] if item['path']!=relative]
            forged=seal_snapshot(_state_bytes(payload),self.context,encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)
            target=self.target('missing-source-'+str(number))
            with self.assertRaises(BackupError):self.restore(forged,target)
            self.assertFalse(Path(target['state_root']).exists())

    def assurance_chain(self):
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.contracts import principal_key
        self.config['oidc']={'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
            'grants':{'operator':{self.repo_id:['operator']}}}
        with create_runtime(self.config) as app:
            actor=principal_key(self.config['oidc']['issuer'],'operator')
            def run(kind,payload):
                frozen=app.prepare_submission(kind,self.repo_id,payload,actor=actor)
                job=app.jobs.submit(kind,self.repo_id,frozen,idempotency_key='assurance-'+str(len(app.jobs.list_jobs(self.repo_id))),actor=actor)
                app.jobs.run_one(app.handlers)
                completed=app.jobs.get(job['id']);self.assertEqual(completed['state'],'succeeded',completed.get('error'))
                return completed
            scan=json.dumps({'scanner':'Trivy','produced_at':'2020-01-01T00:00:00Z',
                'findings':[{'id':'SYNTHETIC-CVE','severity':'critical'}],'max_severity':'low'}).encode()
            parents=[]
            for raw in (scan,b'ACTUAL-ASSURANCE-SUBJECT'):
                parents.append(run('intake_evidence',{'content_base64':base64.b64encode(raw).decode(),
                    'metadata':{'origin':'declared_snapshot_fixture'}}))
            verified=run('verify_evidence',{'profile':'vulnerability-scan-v1','revision':'a'*40,
                'scan_evidence_id':parents[0]['result']['id'],'subject_evidence_id':parents[1]['result']['id']})
            return [*parents,verified]

    def test_typed_verification_originals_and_historical_result_restore_without_reassessment(self):
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime import evidence_assurance
        from lib.axiom_runtime.evidence_assurance_jobs import validate_snapshot
        chain=self.assurance_chain()
        with patch.object(evidence_assurance,'verify',side_effect=AssertionError('Historical restore must not rerun newer assessment rules')):
            bundle=self.seal();self.restore(bundle)
        with create_runtime(self.target()) as app:
            for job in chain:self.assertEqual(app.jobs.get(job['id']),job)
            restored=app.jobs.get(chain[-1]['id']);validate_snapshot(app,restored)
            typed=restored['result']['verification']['typed_result']
            self.assertEqual(typed['observations']['observed_max_severity'],'critical')
            self.assertEqual(typed['trust']['effective_level'],'integrity_verified')
            self.assertFalse(typed['production_approval'])
            self.assertFalse(typed['full_measured_assessment'])

    def test_missing_typed_result_receipt_blocks_capture_and_signed_restore(self):
        from lib.axiom_runtime.snapshots import _state_bytes
        chain=self.assurance_chain();bundle=self.seal()
        payload=json.loads(open_snapshot(bundle,self.context,encryption_key=self.backup_key,verifier=self.signer))
        evidence_id=chain[-1]['result']['verification_evidence_id']
        relative=next(item['path'] for item in payload['evidence'] if item['path'].endswith('/'+evidence_id+'.receipt'))
        path=self.source/'evidence'/relative;raw=path.read_bytes();path.unlink()
        try:
            with self.assertRaises(BackupError):self.seal()
        finally:path.write_bytes(raw);path.chmod(0o600)
        payload['evidence']=[item for item in payload['evidence'] if item['path']!=relative]
        forged=seal_snapshot(_state_bytes(payload),self.context,encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)
        target=self.target('missing-typed-result')
        with self.assertRaises(BackupError):self.restore(forged,target)
        self.assertFalse(Path(target['state_root']).exists())

    def test_actual_state_restored_and_native_sessions_are_not_reactivated(self):
        bundle=self.seal();self.assertNotIn(b'ACTUAL-RESTORED-CONTENT',bundle)
        result=self.restore(bundle);self.assertTrue(result['restored']);self.assertFalse(result['sessions_restored'])
        target=self.folder/'target';store=SQLiteStore(target/'runtime.sqlite3',encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store)
            self.assertEqual(jobs.get(self.job_id),self.original_job)
            self.assertEqual(jobs.events(self.job_id),self.original_events)
            self.assertIsNone(store.session_get('active-session'))
            with EvidenceStore(target/'evidence',self.runtime_key) as evidence:
                self.assertEqual(evidence.get(self.repo_id,self.evidence_id)[0],b'ACTUAL-RESTORED-CONTENT')
        finally:store.close()
        original=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey)
        try:self.assertIsNotNone(original.session_get('active-session'))
        finally:original.close()
        self.assertFalse((target/RESTORE_MARKER).exists())

    def test_active_shared_lease_refuses_capture_and_restore(self):
        with RuntimeLease(self.source):
            with self.assertRaisesRegex(BackupError,'runtime_active'):self.seal()
        bundle=self.seal();target=self.target()
        with RuntimeLease(target['state_root']):
            with self.assertRaisesRegex(BackupError,'runtime_active'):self.restore(bundle,target)
        self.assertEqual(set((self.folder/'target').iterdir()),{self.folder/'target'/LEASE_NAME})

    def test_lock_or_root_replacement_is_detected_and_bad_permissions_rejected(self):
        with RuntimeLease(self.source) as lease:
            (self.source/LEASE_NAME).unlink();(self.source/LEASE_NAME).touch(mode=0o600)
            with self.assertRaisesRegex(BackupError,'lease_replaced'):lease.assert_current()
        (self.source/LEASE_NAME).chmod(0o644)
        with self.assertRaisesRegex(BackupError,'private_owned'):RuntimeLease(self.source)
        (self.source/LEASE_NAME).unlink();outside=self.folder/'outside';outside.write_bytes(b'')
        (self.source/LEASE_NAME).symlink_to(outside)
        with self.assertRaises(BackupError):RuntimeLease(self.source)

    def test_queued_jobs_and_partial_state_fail_closed(self):
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey);jobs=RuntimeJobs(store)
        jobs.submit('evaluate',self.repo_id,{},idempotency_key='queued',actor='test-operator');store.close()
        with self.assertRaisesRegex(BackupError,'active_jobs'):self.seal()

    def test_unknown_root_entries_and_evidence_links_not_captured(self):
        (self.source/'accidental-private-key').write_text('must-never-be-backed-up')
        with self.assertRaisesRegex(BackupError,'unexpected_state'):self.seal()
        (self.source/'accidental-private-key').unlink()
        blob=next((self.source/'evidence'/'blobs').iterdir())
        blob.unlink();blob.symlink_to(self.private)
        with self.assertRaises(BackupError):self.seal()

    def test_restore_refuses_existing_destination_without_changing_it(self):
        bundle=self.seal();target=self.folder/'target';target.mkdir(mode=0o700)
        sentinel=target/'keep';sentinel.write_text('USER-STATE')
        with self.assertRaisesRegex(BackupError,'fresh_destination'):self.restore(bundle)
        self.assertEqual(sentinel.read_text(),'USER-STATE');self.assertFalse((target/RESTORE_MARKER).exists())

    def test_other_trusted_signer_is_rejected_before_restore_staging_or_target_creation(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        other=MLDSA65PrivateKey.generate();private=self.folder/'other-authority-private.pem';public=self.folder/'other-authority-public.pem'
        private.write_bytes(other.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(other.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        other_key=TrustKey('other-authority',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')
        verifier=CryptographySigner(KeyRegistry({'backup-test':self.signing_key,'other-authority':other_key}))
        envelope=json.loads(self.seal());envelope.pop('signature')
        unsigned=json.dumps(envelope,sort_keys=True,separators=(',',':')).encode()
        envelope['signature']=verifier.sign(unsigned,SIGNING_CONTEXT,key_id='other-authority',private_key_path=private)
        forged=json.dumps(envelope,sort_keys=True,separators=(',',':')).encode()
        with patch('lib.axiom_runtime.snapshots._stage_state') as stage:
            with self.assertRaisesRegex(BackupError,'signer_context_mismatch'):
                restore_runtime(self.target(),forged,expected_context=self.context,encryption_key=self.backup_key,verifier=verifier)
            stage.assert_not_called()
        self.assertFalse((self.folder/'target').exists())

    def test_bad_key_context_and_signature_fail_before_creating_destination(self):
        bundle=self.seal()
        changed={**self.target(),'evidence_key_base64':base64.b64encode(os.urandom(32)).decode()}
        with self.assertRaisesRegex(BackupError,'context_mismatch'):self.restore(bundle,changed)
        self.assertFalse((self.folder/'target').exists())
        envelope=json.loads(bundle);envelope['signature']['signature']='A'+envelope['signature']['signature'][1:]
        # Ensure actual different first base64 byte.
        original=json.loads(bundle)['signature']['signature'];envelope['signature']['signature']=('B' if original[0]=='A' else 'A')+original[1:]
        raw=json.dumps(envelope,sort_keys=True,separators=(',',':')).encode()
        with self.assertRaisesRegex(BackupError,'signature_invalid'):self.restore(raw)
        self.assertFalse((self.folder/'target').exists())

    def test_corrupted_authenticated_source_record_is_rejected(self):
        connection=sqlite3.connect(self.source/'runtime.sqlite3')
        try:
            connection.execute('UPDATE axiom_runtime_jobs SET state_document=? WHERE id=?',('{"corrupt":true}',self.job_id));connection.commit()
        finally:connection.close()
        with self.assertRaises(BackupError):self.seal()

    def test_directory_payload_substitution_in_signed_bundle_rejected_before_target(self):
        bundle=self.seal();raw=open_snapshot(bundle,self.context,encryption_key=self.backup_key,verifier=self.signer)
        payload=json.loads(raw);payload['evidence'][0]['path']='../../private-config'
        forged=seal_snapshot(json.dumps(payload,sort_keys=True,separators=(',',':')).encode(),self.context,encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)
        with self.assertRaises(BackupError):self.restore(forged)
        self.assertFalse((self.folder/'target').exists())

    def test_interrupted_publication_keeps_marker_and_blocks_startup(self):
        bundle=self.seal();target=self.folder/'target'
        original=os.fsync
        def fail(fd):
            # After marker creation, interrupt before publication completes.
            if (target/RESTORE_MARKER).exists() and (target/'runtime.sqlite3').exists():raise OSError('synthetic confidential native detail')
            return original(fd)
        with patch('lib.axiom_runtime.snapshots.os.fsync',side_effect=fail):
            with self.assertRaisesRegex(BackupError,'snapshot_restore_failed'):self.restore(bundle)
        self.assertTrue((target/RESTORE_MARKER).exists())
        self.assertFalse((target/'runtime.sqlite3').exists())
        with self.assertRaisesRegex(BackupError,'restore_incomplete'):RuntimeLease(target)

    def test_missing_receipt_and_missing_archive_fail_capture_before_signing(self):
        receipt=next((self.source/'evidence'/'receipts').rglob('*.receipt'))
        receipt.unlink()
        with self.assertRaises(BackupError):self.seal()

    def test_missing_collected_archive_blocks_capture_and_signed_restore(self):
        import io,zipfile
        from lib.axiom_runtime.snapshots import _state_bytes
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey);jobs=RuntimeJobs(store)
        captured={}
        with EvidenceStore(self.source/'evidence',self.runtime_key) as evidence:
            def collect(job,cancelled):
                buffer=io.BytesIO()
                with zipfile.ZipFile(buffer,'w') as archive:archive.writestr('member.json',b'{}')
                original=evidence.put(self.repo_id,buffer.getvalue(),{'role':'original_archive'})
                member=evidence.put(self.repo_id,b'{}',{'role':'archive_member','member':'member.json','archive_evidence_id':original['id']})
                captured.update(original=original,member=member)
                return {'archive_evidence_id':original['id'],'members':[{'name':'member.json','evidence_id':member['id']}]}
            jobs.submit('collect_ci',self.repo_id,{'run_id':'1','attempt':1,'revision':'a'*40,'job_id':'2','artifact_id':'3'},idempotency_key='capture',actor='test-operator')
            self.assertEqual(jobs.run_one({'collect_ci':collect})['state'],'succeeded')
        store.close()
        bundle=self.seal();payload=json.loads(open_snapshot(bundle,self.context,encryption_key=self.backup_key,verifier=self.signer))
        archive=captured['original'];digest=archive['content_digest']['value']
        payload['evidence']=[item for item in payload['evidence'] if not item['path'].endswith('/'+archive['id']+'.receipt') and item['path']!='blobs/'+digest+'.blob']
        forged=seal_snapshot(_state_bytes(payload),self.context,encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)
        with self.assertRaises(BackupError):self.restore(forged)
        self.assertFalse((self.folder/'target').exists())
        for path in (self.source/'evidence').rglob(archive['id']+'.receipt'):path.unlink()
        (self.source/'evidence'/'blobs'/(digest+'.blob')).unlink()
        with self.assertRaises(BackupError):self.seal()

    def test_missing_proposal_parent_job_is_not_silently_restored(self):
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey);jobs=RuntimeJobs(store)
        jobs.submit('prepare_proposal',self.repo_id,{'evaluation_job_id':'job_'+'b'*32},idempotency_key='orphan-proposal',actor='test-operator')
        self.assertEqual(jobs.run_one({'prepare_proposal':lambda job,cancelled:{'candidate':True}})['state'],'succeeded')
        store.close()
        with self.assertRaises(BackupError):self.seal()

    def test_schema_number_alone_does_not_admit_unexpected_owned_table(self):
        connection=sqlite3.connect(self.source/'runtime.sqlite3')
        try:connection.execute('CREATE TABLE axiom_runtime_future_state(id TEXT)');connection.commit()
        finally:connection.close()
        with self.assertRaisesRegex(BackupError,'database_layout'):self.seal()

    def test_valid_maximum_evidence_blob_is_captured_and_restored(self):
        maximum=b'Z'*(16*1024*1024)
        with EvidenceStore(self.source/'evidence',self.runtime_key) as evidence:
            record=evidence.put(self.repo_id,maximum,{'case':'maximum-admitted-runtime-evidence'})
        self.restore(self.seal())
        with EvidenceStore(self.folder/'target'/'evidence',self.runtime_key) as evidence:
            self.assertEqual(evidence.get(self.repo_id,record['id'])[0],maximum)

    def test_backup_key_must_be_separate_from_runtime_key(self):
        with self.assertRaisesRegex(BackupError,'separate_backup_key'):
            backup_runtime(self.config,deployment_id='test',runtime_revision='a'*40,snapshot_id='one',encryption_key=self.runtime_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)


@unittest.skipUnless(os.environ.get('AXIOM_SNAPSHOT_TEST_POSTGRES_SOURCE_DSN') and os.environ.get('AXIOM_SNAPSHOT_TEST_POSTGRES_TARGET_DSN'), 'Two explicitly isolated PostgreSQL snapshot databases required')
class PostgresSnapshotTests(unittest.TestCase):
    assurance_chain=NativeSnapshotTests.assurance_chain
    test_typed_verification_originals_and_historical_result_restore_without_reassessment=NativeSnapshotTests.test_typed_verification_originals_and_historical_result_restore_without_reassessment
    source_chain=NativeSnapshotTests.source_chain
    test_source_original_comparison_and_independent_review_restore_as_one_bound_chain=NativeSnapshotTests.test_source_original_comparison_and_independent_review_restore_as_one_bound_chain
    seal=NativeSnapshotTests.seal
    restore=NativeSnapshotTests.restore

    def setUp(self):
        import psycopg
        from lib.axiom_runtime.snapshots import TABLES,SCHEMA,_read_tables
        NativeSnapshotTests.setUp(self)
        self.source_dsn=os.environ['AXIOM_SNAPSHOT_TEST_POSTGRES_SOURCE_DSN']
        self.target_dsn=os.environ['AXIOM_SNAPSHOT_TEST_POSTGRES_TARGET_DSN']
        if self.source_dsn==self.target_dsn:raise RuntimeError('Isolated source and target databases must differ')
        self.clean_databases()
        self.addCleanup(self.clean_databases)
        connection=sqlite3.connect(self.source/'runtime.sqlite3')
        try:tables=_read_tables(connection)
        finally:connection.close()
        with psycopg.connect(self.source_dsn) as connection:
            for statement in SCHEMA:connection.execute(statement)
            for name,columns in TABLES.items():
                for row in tables[name]:connection.execute('INSERT INTO '+name+'('+','.join(columns)+') VALUES ('+','.join('%s' for _ in columns)+')',row)
        for name in ('runtime.sqlite3','runtime.sqlite3-wal','runtime.sqlite3-shm'):
            (self.source/name).unlink(missing_ok=True)
        self.config['database']={'driver':'postgresql','dsn':self.source_dsn}
        self.context=snapshot_context(self.config,deployment_id='isolated-native-test',runtime_revision='a'*40,snapshot_id='snapshot-1',signing_key_id='backup-test')

    def clean_databases(self):
        import psycopg
        from lib.axiom_runtime.snapshots import TABLES
        for dsn,role in ((self.source_dsn,'source'),(self.target_dsn,'target')):
            with psycopg.connect(dsn) as connection:
                if not re.fullmatch('snapshot_'+role+r'(?:_[a-z0-9]+)?',connection.info.dbname):
                    raise RuntimeError('Snapshot tests require explicitly named disposable snapshot_source/snapshot_target databases')
                for name in reversed(TABLES):connection.execute('DROP TABLE IF EXISTS '+name+' CASCADE')

    def target(self,name='target'):
        return {**self.config,'state_root':str(self.folder/name),'database':{'driver':'postgresql','dsn':self.target_dsn}}

    def test_actual_postgres_restore_preserves_worker_job_events_and_evidence(self):
        from lib.axiom_runtime.store import PostgresStore
        result=self.restore(self.seal());self.assertTrue(result['restored'])
        store=PostgresStore(self.target_dsn,encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store)
            self.assertEqual(jobs.get(self.job_id),self.original_job)
            self.assertEqual(jobs.events(self.job_id),self.original_events)
            with EvidenceStore(self.folder/'target'/'evidence',self.runtime_key) as evidence:
                self.assertEqual(evidence.get(self.repo_id,self.evidence_id)[0],b'ACTUAL-RESTORED-CONTENT')
        finally:store.close()

    def test_postgres_shared_lease_across_different_roots_blocks_snapshot(self):
        with RuntimeLease(self.folder/'another-root',database=self.config['database']):
            with self.assertRaisesRegex(BackupError,'runtime_active'):self.seal()

    def test_lost_postgres_lease_fails_closed(self):
        import psycopg
        lease=RuntimeLease(self.source,database=self.config['database'])
        try:
            pid=lease.connection.execute('SELECT pg_backend_pid()').fetchone()[0]
            with psycopg.connect(self.source_dsn,autocommit=True) as connection:
                self.assertTrue(connection.execute('SELECT pg_terminate_backend(%s)',(pid,)).fetchone()[0])
            with self.assertRaises(BackupError):lease.assert_current()
        finally:lease.close()

    def test_existing_postgres_destination_refused_and_marker_blocks_activation(self):
        import psycopg
        from lib.axiom_runtime.store import PostgresStore
        bundle=self.seal();store=PostgresStore(self.target_dsn,encryption_key=self.dbkey);store.close()
        with self.assertRaisesRegex(BackupError,'fresh_database'):self.restore(bundle)
        self.assertTrue((self.folder/'target'/RESTORE_MARKER).exists())
        with psycopg.connect(self.target_dsn) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM axiom_runtime_jobs').fetchone()[0],0)
        with self.assertRaisesRegex(BackupError,'restore_incomplete'):RuntimeLease(self.folder/'target',database=self.target()['database'])


if __name__=='__main__':unittest.main()
