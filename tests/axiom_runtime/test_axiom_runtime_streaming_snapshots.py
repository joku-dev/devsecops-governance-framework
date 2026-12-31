"""Complete real state recovery with framed DB rows and large originals."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import test_axiom_runtime_snapshots as fixture
from lib.axiom_runtime import streaming_snapshots as streams
from lib.axiom_runtime.snapshots import RuntimeLease, RESTORE_MARKER, LEASE_NAME
from lib.axiom_runtime.originals import OriginalStore
from lib.axiom_runtime.crypto import canonical_bytes, CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime.backups import BackupError
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime.jobs import RuntimeJobs


class StreamingSnapshotTests(unittest.TestCase):
    def setUp(self):
        fixture.NativeSnapshotTests.setUp(self)
        self.config['originals']={'quota_bytes':256*1024**2,'max_original_bytes':2*1024**3+128*1024**2,
            'deployment_id':'streaming-test','key_id':'runtime-key-1'}
        self.config['streaming_snapshot']={'max_bytes':512*1024**2}
        with self.originals(self.source) as originals:
            with originals.begin(self.repo_id,maximum_bytes=19,attempt_id='original-test',actor='operator',idempotency_key='original-1',check=lambda:None,publish_guard=nullcontext) as importer:
                importer.write(b'STREAMED-ORIGINAL!!');facts=importer.finish()
                self.original=importer.publish({'origin':'declared-test'})
        self.context=streams.snapshot_context(self.config,deployment_id='isolated-native-test',runtime_revision='a'*40,snapshot_id='stream-1',signing_key_id='backup-test')
        self.counter=0

    def originals(self,root,*,create=True):
        return OriginalStore(root/'originals',self.runtime_key,create=create,**self.config['originals'])

    def target(self,name='target'):return {**self.config,'state_root':str(self.folder/name)}

    def seal(self,**changes):
        self.counter+=1;path=self.folder/('stream-'+str(self.counter)+'.axs')
        result=streams.backup_runtime(self.config,path,deployment_id=self.context['deployment_id'],runtime_revision=self.context['runtime_revision'],snapshot_id=self.context['snapshot_id'],encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private,**changes)
        self.assertTrue(result['created']);return path

    def restore(self,bundle,config=None,**changes):
        return streams.restore_runtime(config or self.target(),bundle,expected_context=self.context,encryption_key=self.backup_key,verifier=self.signer,**changes)

    def variant(self,path,mutate,*,signer=None,key_id='backup-test',private=None):
        with path.open('rb') as source:
            magic=source.read(len(streams.MAGIC));length=struct.unpack('>I',source.read(4))[0]
            header=json.loads(source.read(length));rest=source.read()
        header.pop('signature');mutate(header)
        header['signature']=(signer or self.signer).sign(canonical_bytes(header),streams.SIGNING_CONTEXT,key_id=key_id,private_key_path=private or self.private)
        raw=canonical_bytes(header);out=path.with_suffix('.variant');out.write_bytes(magic+struct.pack('>I',len(raw))+raw+rest);out.chmod(0o600);return out

    def test_complete_real_jobs_events_small_evidence_and_original_restore(self):
        bundle=self.seal();restored=self.restore(bundle)
        self.assertEqual(restored['destination'],'fresh');self.assertFalse(restored['sessions_restored'])
        target=self.folder/'target'
        with self.originals(target) as originals:
            with originals.open_verified(self.repo_id,self.original['id']) as original:self.assertEqual(original.stream.read(),b'STREAMED-ORIGINAL!!')
        store=SQLiteStore(target/'runtime.sqlite3',encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store);self.assertEqual(jobs.get(self.job_id),self.original_job);self.assertEqual(jobs.events(self.job_id),self.original_events)
            self.assertIsNone(store.session_get('active-session'))
        finally:store.close()

    def test_actual_database_larger_than_64mib_is_not_whole_state_json(self):
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store)
            for index in range(50):
                jobs.submit('intake_evidence',self.repo_id,{'sized_fixture':'x'*(1024**2)},idempotency_key='db-stream-'+str(index),actor='isolated-db-test')
                completed=jobs.run_one({'intake_evidence':lambda job,cancelled:{'id':self.evidence_id}})
                self.assertEqual(completed['state'],'succeeded')
        finally:store.close()
        self.assertGreater((self.source/'runtime.sqlite3').stat().st_size,64*1024**2)
        bundle=self.seal();result=self.restore(bundle);self.assertEqual(result['jobs'],51)
        self.assertGreater(bundle.stat().st_size,64*1024**2)
        store=SQLiteStore(self.folder/'target'/'runtime.sqlite3',encryption_key=self.dbkey)
        try:
            with store.transaction(write=False) as session:self.assertEqual(session.execute('SELECT COUNT(*) AS count FROM axiom_runtime_jobs').fetchone()['count'],51)
        finally:store.close()

    def test_actual_large_original_capture_and_fresh_restore_capacity(self):
        import hashlib,resource,sys
        size=int(os.environ.get('AXIOM_SNAPSHOT_ORIGINAL_CAPACITY_BYTES',str(32*1024**2+11)))
        self.config['originals']['quota_bytes']=3*size+32*1024**2
        self.config['streaming_snapshot']['max_bytes']=3*size+32*1024**2
        chunk=os.urandom(1024**2);digest=hashlib.sha512()
        with self.originals(self.source) as originals:
            with originals.begin(self.repo_id,maximum_bytes=size,expected_size=size,attempt_id='capacity',actor='operator',idempotency_key='snapshot-capacity',check=lambda:None,publish_guard=nullcontext) as importer:
                left=size
                while left:
                    piece=chunk[:min(left,len(chunk))];digest.update(piece);importer.write(piece);left-=len(piece)
                facts=importer.finish();receipt=importer.publish({'origin':'declared-capacity'})
        bundle=self.seal();self.assertGreater(bundle.stat().st_size,size)
        self.restore(bundle)
        with self.originals(self.folder/'target') as originals:
            with originals.open_verified(self.repo_id,receipt['id']) as original:
                actual=hashlib.sha512();count=0
                while piece:=original.stream.read(1024**2):actual.update(piece);count+=len(piece)
        self.assertEqual(count,size);self.assertEqual(actual.hexdigest(),digest.hexdigest())
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if sys.platform=='darwin' else 1024)
        print(json.dumps({'snapshot_original_bytes':size,'snapshot_file_bytes':bundle.stat().st_size,'peak_rss_mib':rss,'job_policy':'terminal_only','profile':streams.PROFILE}),flush=True)

    def test_sealed_stage_and_queued_job_refuse_capture_without_omission(self):
        with self.originals(self.source) as originals:
            with originals.begin(self.repo_id,maximum_bytes=3,attempt_id='queued-stage',actor='operator',idempotency_key='stage-queued',check=lambda:None) as importer:
                importer.write(b'raw');facts=importer.finish()
        store=SQLiteStore(self.source/'runtime.sqlite3',encryption_key=self.dbkey)
        try:RuntimeJobs(store).submit('intake_evidence',self.repo_id,{'staged_id':facts['staged_id']},idempotency_key='queued-stage',actor='operator')
        finally:store.close()
        with self.assertRaisesRegex(BackupError,'active_jobs'):self.seal()
        self.assertFalse((self.folder/'stream-1.axs').exists())
        with self.originals(self.source) as originals:self.assertEqual(originals.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_ready_stage_without_job_requires_explicit_reconciliation(self):
        with self.originals(self.source) as originals:
            with originals.begin(self.repo_id,maximum_bytes=3,attempt_id='orphan-stage',actor='operator',idempotency_key='stage',check=lambda:None) as importer:importer.write(b'raw');importer.finish()
        with self.assertRaisesRegex(BackupError,'unfinished_imports'):self.seal()

    def test_corrupted_or_missing_original_prevents_signing_any_successful_capture(self):
        blob=self.source/'originals'/'objects'/(self.original['object_id']+'.blob');raw=blob.read_bytes()
        for replacement in (raw[:-1],bytes([raw[0]^1])+raw[1:]):
            blob.write_bytes(replacement)
            with patch.object(self.signer,'sign',wraps=self.signer.sign) as sign:
                with self.assertRaises(BackupError):self.seal()
                sign.assert_not_called()
        blob.unlink()
        with self.assertRaises(BackupError):self.seal()

    def test_foreign_signer_even_trusted_is_rejected_before_target_creation(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key=MLDSA65PrivateKey.generate();private=self.folder/'other-private';public=self.folder/'other-public'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        other=TrustKey('other',public,'2020-01-01T00:00:00Z','2100-01-01T00:00:00Z')
        registry=CryptographySigner(KeyRegistry({'other':other,'backup-test':self.signing_key}))
        bundle=self.variant(self.seal(),lambda header:None,signer=registry,key_id='other',private=private)
        with self.assertRaises(BackupError):streams.restore_runtime(self.target(),bundle,expected_context=self.context,encryption_key=self.backup_key,verifier=registry)
        self.assertFalse((self.folder/'target').exists())

    def test_signed_wrong_tag_hash_and_cipher_truncation_fail_before_target(self):
        bundle=self.seal()
        for field in ('tag','content_sha512','cipher_sha512'):
            with self.subTest(field=field):
                changed=self.variant(bundle,lambda header:header.update({field:'0'*len(header[field])}))
                with self.assertRaises(BackupError):self.restore(changed)
                self.assertFalse((self.folder/'target').exists())
        truncated=self.folder/'truncated.axs';truncated.write_bytes(bundle.read_bytes()[:-1]);truncated.chmod(0o600)
        with self.assertRaises(BackupError):self.restore(truncated)
        self.assertFalse((self.folder/'target').exists())

    def test_active_runtime_and_existing_destination_are_preserved(self):
        with RuntimeLease(self.source):
            with self.assertRaises(BackupError):self.seal()
        bundle=self.seal();target=self.folder/'target';target.mkdir(mode=0o700);(target/'sentinel').write_bytes(b'keep')
        with self.assertRaises(BackupError):self.restore(bundle)
        self.assertEqual((target/'sentinel').read_bytes(),b'keep')

    def test_interrupted_publication_keeps_restore_marker_and_blocks_runtime(self):
        bundle=self.seal()
        with patch.object(streams,'_copy',side_effect=SystemExit('isolated publish crash')):
            with self.assertRaises(SystemExit):self.restore(bundle)
        self.assertTrue((self.folder/'target'/RESTORE_MARKER).is_file())
        self.assertFalse((self.folder/'target'/'runtime.sqlite3').exists())
        with self.assertRaises(BackupError):RuntimeLease(self.folder/'target')

    def test_graph_validation_never_repairs_missing_schema_row_or_table(self):
        import shutil,sqlite3
        for mode in ('missing-row','missing-table'):
            folder=self.folder/mode;shutil.copytree(self.source,folder)
            connection=sqlite3.connect(folder/'runtime.sqlite3')
            try:
                connection.execute('DELETE FROM axiom_runtime_schema' if mode=='missing-row' else 'DROP TABLE axiom_runtime_schema');connection.commit()
            finally:connection.close()
            with self.assertRaises((BackupError,sqlite3.Error)):streams._validate_graph(self.config,folder)
            connection=sqlite3.connect(folder/'runtime.sqlite3')
            try:
                if mode=='missing-row':self.assertEqual(connection.execute('SELECT * FROM axiom_runtime_schema').fetchall(),[])
                else:self.assertEqual(connection.execute("SELECT name FROM sqlite_master WHERE name='axiom_runtime_schema'").fetchall(),[])
            finally:connection.close()

    def test_declared_snapshot_budget_never_exceeds_actual_gcm_message_limit(self):
        from cryptography.hazmat.primitives.ciphers import modes
        self.assertLessEqual(streams.MAX_PAYLOAD_BYTES,modes.GCM._MAX_ENCRYPTED_BYTES)
        self.assertEqual(streams._limits({**self.config,'streaming_snapshot':{'max_bytes':streams.MAX_PAYLOAD_BYTES}})['max_bytes'],streams.MAX_PAYLOAD_BYTES)
        with self.assertRaises(BackupError):streams._limits({**self.config,'streaming_snapshot':{'max_bytes':streams.MAX_PAYLOAD_BYTES+1}})

    def test_explicit_total_limits_and_context_fail_closed(self):
        config={**self.config,'streaming_snapshot':{'max_bytes':16}}
        with self.assertRaises(BackupError):streams.backup_runtime(config,self.folder/'too-small.axs',deployment_id='isolated-native-test',runtime_revision='a'*40,snapshot_id='stream-1',encryption_key=self.backup_key,signer=self.signer,key_id='backup-test',private_key_path=self.private)
        bundle=self.seal();target=self.target();target['originals']={**target['originals'],'key_id':'different'}
        with self.assertRaises(BackupError):self.restore(bundle,target)
        self.assertFalse(Path(target['state_root']).exists())


class PostgreSQLStreamingSnapshotTests(unittest.TestCase):
    """Optional destructive fixtures ONLY in the two explicitly dedicated databases."""
    originals=StreamingSnapshotTests.originals
    seal=StreamingSnapshotTests.seal
    restore=StreamingSnapshotTests.restore

    def setUp(self):
        import fcntl
        from lib.axiom_runtime.evidence import EvidenceStore
        from lib.axiom_runtime.store import PostgresStore
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        configured=os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not configured:self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path=Path(configured)
        if not path.is_file():raise RuntimeError('dedicated_postgres_test_config_not_found')
        settings=json.loads(path.read_text());self.source_dsn=settings['source_dsn'];self.target_dsn=settings['target_dsn']
        # Never reset arbitrary operator/runtime databases based on an env typo.
        if (conninfo_to_dict(self.source_dsn).get('dbname')!='snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname')!='snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        lock=os.open(path.parent/'snapshot-tests.lock',os.O_RDWR|os.O_CREAT,0o600)
        fcntl.flock(lock,fcntl.LOCK_EX);self.addCleanup(os.close,lock)
        try:
            for dsn,expected in ((self.source_dsn,'snapshot_source'),(self.target_dsn,'snapshot_target')):
                with psycopg.connect(dsn,autocommit=True) as connection:
                    if connection.execute('SELECT current_database()').fetchone()[0]!=expected:raise RuntimeError('isolated_database_required')
                    connection.execute('DROP TABLE IF EXISTS '+','.join(reversed(streams.legacy.TABLES)))
        except Exception:raise RuntimeError('isolated_postgres_test_setup_unavailable') from None
        StreamingSnapshotTests.setUp(self)
        for suffix in ('','-wal','-shm'):
            try:(self.source/('runtime.sqlite3'+suffix)).unlink()
            except FileNotFoundError:pass
        self.config['database']={'driver':'postgresql','dsn':self.source_dsn}
        store=PostgresStore(self.source_dsn,encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store);jobs.register_repository(self.repository)
            with EvidenceStore(self.source/'evidence',self.runtime_key) as evidence:
                job=jobs.submit('intake_evidence',self.repo_id,{'fixture':'actual-pg-streaming'},idempotency_key='pg-evidence',actor='isolated-pg-operator')
                complete=jobs.run_one({'intake_evidence':lambda job,cancelled:evidence.get(self.repo_id,self.evidence_id)[1]})
                self.assertEqual(complete['state'],'succeeded')
            self.job_id=job['id'];self.original_job=jobs.get(self.job_id);self.original_events=jobs.events(self.job_id)
            store.session_put('active-session',{'sensitive':'must-reauthenticate'},expires_at=4000000000)
        finally:store.close()
        self.context=streams.snapshot_context(self.config,deployment_id='isolated-native-test',runtime_revision='a'*40,snapshot_id='stream-1',signing_key_id='backup-test')

    def target(self,name='target'):
        return {**self.config,'state_root':str(self.folder/name),'database':{'driver':'postgresql','dsn':self.target_dsn}}

    def test_actual_postgres_worker_events_original_and_evidence_recover_to_fresh_database(self):
        from lib.axiom_runtime.store import PostgresStore
        from lib.axiom_runtime.evidence import EvidenceStore
        bundle=self.seal();restored=self.restore(bundle);self.assertEqual(restored['jobs'],1)
        target=self.folder/'target';store=PostgresStore(self.target_dsn,encryption_key=self.dbkey)
        try:
            jobs=RuntimeJobs(store);self.assertEqual(jobs.get(self.job_id),self.original_job);self.assertEqual(jobs.events(self.job_id),self.original_events)
            self.assertIsNone(store.session_get('active-session'))
        finally:store.close()
        with EvidenceStore(target/'evidence',self.runtime_key) as evidence:self.assertEqual(evidence.get(self.repo_id,self.evidence_id)[0],b'ACTUAL-RESTORED-CONTENT')
        with self.originals(target) as originals:
            with originals.open_verified(self.repo_id,self.original['id']) as original:self.assertEqual(original.stream.read(),b'STREAMED-ORIGINAL!!')

    test_actual_large_original_capture_and_fresh_restore_capacity=StreamingSnapshotTests.test_actual_large_original_capture_and_fresh_restore_capacity

    def test_database_shared_lease_across_separate_roots_excludes_streaming_capture(self):
        with RuntimeLease(self.folder/'other-runtime-root',database=self.config['database']):
            with self.assertRaises(BackupError):self.seal()

    def test_database_lease_loss_fails_closed_even_while_local_shared_lock_remains(self):
        import psycopg
        with RuntimeLease(self.source,database=self.config['database']) as lease:
            pid=lease.connection.execute('SELECT pg_backend_pid()').fetchone()[0]
            with psycopg.connect(self.source_dsn,autocommit=True) as operator:
                self.assertTrue(operator.execute('SELECT pg_terminate_backend(%s)',(pid,)).fetchone()[0])
            with self.assertRaises(BackupError):lease.assert_current()
            with self.assertRaises(BackupError):self.seal()

    def test_existing_or_wrong_database_is_refused_without_mutating_previous_state(self):
        from lib.axiom_runtime.store import PostgresStore
        import psycopg
        bundle=self.seal();store=PostgresStore(self.target_dsn,encryption_key=self.dbkey);store.close()
        with self.assertRaises(BackupError):self.restore(bundle)
        with psycopg.connect(self.target_dsn) as connection:
            self.assertEqual(connection.execute('SELECT version FROM axiom_runtime_schema').fetchone()[0],streams.SCHEMA_VERSION)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM axiom_runtime_jobs').fetchone()[0],0)
        wrong={**self.target('wrong-database'),'database':self.config['database']}
        with self.assertRaises(BackupError):self.restore(bundle,wrong)
        store=PostgresStore(self.source_dsn,encryption_key=self.dbkey)
        try:self.assertEqual(RuntimeJobs(store).get(self.job_id),self.original_job)
        finally:store.close()


if __name__=='__main__':unittest.main()
