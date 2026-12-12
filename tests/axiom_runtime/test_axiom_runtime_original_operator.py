"""Local quiescent discard and audit over real SQLite/dedicated PostgreSQL state."""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault,principal_key,repository_identity
from lib.axiom_runtime.evidence import EvidenceStore
from lib.axiom_runtime.originals import OriginalStore
from lib.axiom_runtime.original_operator import discard_stage
from lib.axiom_runtime import original_jobs
from lib.axiom_runtime.snapshots import RuntimeLease,TABLES
from lib.axiom_runtime.backups import BackupError


class OperatorFixture:
    def initialize(self,database):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.folder=Path(temp.name)
        self.key=os.urandom(32);self.repo={'provider':'github','instance':'https://github.com','native_id':'771','path':'isolated/operator'}
        self.repo_id=repository_identity(self.repo)[0];self.actor=principal_key('https://identity.example','operator')
        self.config={'state_root':str(self.folder/'runtime'),'database':database,'evidence_key_base64':base64.b64encode(self.key).decode(),
            'repositories':[self.repo],'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks',
                'grants':{'operator':{self.repo_id:['operator']}}},
            'originals':{'deployment_id':'operator-test','key_id':'runtime-key-1','quota_bytes':64*1024**2,'max_original_bytes':2*1024**3+128*1024**2}}
        self.app=create_runtime(self.config);self.addCleanup(self.app.close)

    def stage(self,key='discard-1'):
        with self.app.originals.begin(self.repo_id,maximum_bytes=4,attempt_id='operator-upload',actor=self.actor,idempotency_key=key,check=self.app.assert_operating_lease) as writer:
            writer.write(b'data');return writer.finish()

    def submit(self,facts):
        payload=self.app.prepare_submission('import_original',self.repo_id,{'staged_facts':facts},actor=self.actor,idempotency_key=facts['idempotency_key'])
        return self.app.jobs.submit('import_original',self.repo_id,payload,idempotency_key=facts['idempotency_key'],actor=self.actor)

    def discard(self,facts,**changes):
        return discard_stage(self.config,self.repo_id,subject='operator',idempotency_key=facts['idempotency_key'],staged_id=facts['staged_id'],**changes)

    def existing(self):return OriginalStore(Path(self.config['state_root'])/'originals',self.key,create=False,**self.config['originals'])

    def audits(self):
        with EvidenceStore(Path(self.config['state_root'])/'evidence',self.key) as evidence:
            return [evidence.get(self.repo_id,row['id']) for row in evidence.list(self.repo_id) if row['metadata'].get('origin')=='original_stage_reconciliation']

    def raw(self):
        if self.config['database']['driver']=='sqlite':return sqlite3.connect(Path(self.config['state_root'])/'runtime.sqlite3')
        import psycopg
        return psycopg.connect(self.config['database']['dsn'],autocommit=True)

    def test_api_shared_lease_blocks_local_discard(self):
        facts=self.stage()
        with self.assertRaises((RuntimeFault,BackupError)):self.discard(facts)
        self.assertEqual(self.app.originals.staged_facts(self.repo_id,facts['staged_id']),facts)
        self.assertEqual(self.audits(),[])

    def test_queued_job_blocks_discard_after_services_close_then_cancel_allows_audited_discard(self):
        facts=self.stage();job=self.submit(facts);self.app.close()
        with self.assertRaisesRegex(RuntimeFault,'original_operator_active_jobs_present'):self.discard(facts)
        with self.existing() as store:self.assertEqual(store.staged_facts(self.repo_id,facts['staged_id']),facts)
        app=create_runtime(self.config);self.addCleanup(app.close);app.jobs.cancel(job['id'],actor=self.actor);self.assertEqual(app.jobs.get(job['id'])['state'],'cancelled');app.close()
        result=self.discard(facts);self.assertEqual(result['status'],'completed');self.assertFalse(result['published_originals_deleted'])
        audits=self.audits();self.assertEqual({row['metadata']['phase'] for _,row in audits},{'intent','completed'})
        documents={receipt['metadata']['phase']:json.loads(raw) for raw,receipt in audits}
        self.assertEqual(documents['intent']['stage_facts'],facts);self.assertEqual(documents['intent']['actor'],self.actor)
        self.assertEqual(documents['completed']['intent_evidence_id'],next(receipt['id'] for _,receipt in audits if receipt['metadata']['phase']=='intent'))
        with self.existing() as store:store.assert_quiescent();self.assertEqual(list(store.receipt_ids(self.repo_id)),[])
        reopened=create_runtime(self.config);self.addCleanup(reopened.close);self.assertEqual(reopened.jobs.get(job['id'])['state'],'cancelled')

    def test_published_original_is_never_deleted_as_a_stage(self):
        facts=self.stage();self.submit(facts);job=self.app.jobs.run_one(self.app.handlers);self.assertEqual(job['state'],'succeeded',job.get('error'));self.app.close()
        with self.assertRaises(RuntimeFault) as caught:self.discard(facts)
        self.assertEqual(caught.exception.status,404);self.assertEqual(self.audits(),[])
        with self.existing() as store:self.assertEqual(store.verify_closure(self.repo_id,facts['staged_id'])['size_bytes'],4)

    def test_foreign_actor_or_key_cannot_discard_or_generate_completion_audit(self):
        facts=self.stage();self.app.close()
        with self.assertRaises(RuntimeFault):discard_stage(self.config,self.repo_id,subject='ungranted',idempotency_key='discard-1',staged_id=facts['staged_id'])
        with self.assertRaises(RuntimeFault):discard_stage(self.config,self.repo_id,subject='operator',idempotency_key='wrong-key',staged_id=facts['staged_id'])
        self.assertEqual(self.audits(),[])
        with self.existing() as store:self.assertEqual(store.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_missing_schema_row_is_rejected_without_repair(self):
        facts=self.stage();self.app.close();raw=self.raw()
        try:raw.execute('DELETE FROM axiom_runtime_schema');raw.commit()
        finally:raw.close()
        with self.assertRaisesRegex(RuntimeFault,'original_operator_schema_invalid'):self.discard(facts)
        raw=self.raw()
        try:self.assertEqual(raw.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall(),[])
        finally:raw.close()
        self.assertEqual(self.audits(),[])
        with self.existing() as store:self.assertEqual(store.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_grant_revocation_at_discard_keeps_input_and_records_no_completion(self):
        facts=self.stage();self.app.close();base=OriginalStore.discard_staged
        def revoke(store,*args,**kwargs):
            self.config['oidc']['grants']['operator'].pop(self.repo_id,None)
            return base(store,*args,**kwargs)
        with patch.object(OriginalStore,'discard_staged',new=revoke):
            with self.assertRaises(RuntimeFault):self.discard(facts)
        self.assertEqual([receipt['metadata']['phase'] for _,receipt in self.audits()],['intent'])
        with self.existing() as store:self.assertEqual(store.staged_facts(self.repo_id,facts['staged_id']),facts)

    def test_actual_worker_claim_guard_allows_checkpoints_but_stale_guard_is_fenced(self):
        facts=self.stage();self.submit(facts);saved=[]
        def handler(job,cancelled):
            saved.append(cancelled.publication_guard)
            with cancelled.publication_guard():self.assertFalse(cancelled());self.assertFalse(cancelled())
            return original_jobs.execute(self.app,job,cancelled)
        job=self.app.jobs.run_one({'import_original':handler});self.assertEqual(job['state'],'succeeded',job.get('error'))
        with self.assertRaisesRegex(RuntimeFault,'worker_lease_lost'):
            with saved[0]():self.fail('stale claim entered')
        self.assertEqual(self.app.originals.verify_closure(self.repo_id,facts['staged_id'])['size_bytes'],4)


class OriginalOperatorSQLiteTests(OperatorFixture,unittest.TestCase):
    def setUp(self):self.initialize({'driver':'sqlite'})


class OriginalOperatorPostgreSQLTests(OperatorFixture,unittest.TestCase):
    def setUp(self):
        import fcntl
        from psycopg.conninfo import conninfo_to_dict
        import psycopg
        configured=os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not configured:self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path=Path(configured)
        if not path.is_file():raise RuntimeError('dedicated_postgres_test_config_not_found')
        dsn=json.loads(path.read_text())['runtime_dsn']
        if conninfo_to_dict(dsn).get('dbname')!='runtime_test':raise RuntimeError('dedicated_runtime_test_database_required')
        fd=os.open(path.parent/'runtime-operator-tests.lock',os.O_RDWR|os.O_CREAT,0o600);fcntl.flock(fd,fcntl.LOCK_EX);self.addCleanup(os.close,fd)
        try:
            with psycopg.connect(dsn,autocommit=True) as connection:
                if connection.execute('SELECT current_database()').fetchone()[0]!='runtime_test':raise RuntimeError('dedicated_runtime_test_database_required')
                connection.execute('DROP TABLE IF EXISTS '+','.join(reversed(TABLES)))
        except Exception:raise RuntimeError('isolated_runtime_test_setup_unavailable') from None
        def release_disposable_database():
            with psycopg.connect(dsn,autocommit=True) as connection:
                if connection.execute('SELECT current_database()').fetchone()[0]!='runtime_test':raise RuntimeError('dedicated_runtime_test_database_required')
                connection.execute('DROP TABLE IF EXISTS '+','.join(reversed(TABLES)))
        self.addCleanup(release_disposable_database)
        self.initialize({'driver':'postgresql','dsn':dsn})

    def test_database_shared_lease_from_other_root_blocks_local_discard(self):
        facts=self.stage();self.app.close()
        with RuntimeLease(self.folder/'other-runtime',database=self.config['database']):
            with self.assertRaises((RuntimeFault,BackupError)):self.discard(facts)
        with self.existing() as store:self.assertEqual(store.staged_facts(self.repo_id,facts['staged_id']),facts)


if __name__=='__main__':unittest.main()
