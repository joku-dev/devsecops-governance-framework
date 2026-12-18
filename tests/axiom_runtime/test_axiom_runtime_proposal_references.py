"""V2.1 metadata-only paging; actual native positive uses genuine durable OPA.

Synthetic terminal rows below are explicitly metadata-only trusted test handlers,
never fabricated native report parents or evidence/approval claims.
"""
from copy import deepcopy
import base64
import hashlib
import inspect
import json
import math
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests/axiom_runtime')]
import test_axiom_runtime_domain_report_jobs as general
from lib.axiom_runtime import proposal_references as refs,native_result_reads
from lib.axiom_runtime.contracts import RuntimeFault,digest
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime import recovery


class ProposalReferenceFixture(unittest.TestCase):
    """Composition fixture only; has no inherited product test methods."""
    def setUp(self):
        self.domain=general.GeneralReportFixture(methodName='runTest');self.domain.setUp();self.addCleanup(self.domain.doCleanups)
        for name in ('app','repo','actor','folder','config','repository','wire'):
            setattr(self,name,getattr(self.domain,name))
        self.metadata_counter=0
    def use_application(self,application):
        self.app=application;self.domain.app=application
    def run_job(self,kind,payload):return self.domain.run_job(kind,payload)
    def create_native_report(self,domain='devsecops',profile='released-l1'):
        self.last_parent=self.domain.create_parent(domain,profile)
        return self.domain.prepare_report(self.last_parent)
    def add_later_jobs(self,count=101):
        return [self.run_job('intake_evidence',{'content_base64':base64.b64encode(b'actual later retained input').decode(),
            'metadata':{'purpose':'genuine later discovery fixture input','index':index}}) for index in range(count)]
    def synthetic_references(self,count,*,created_at=None,repository_id=None):
        """Actual sealed jobs/events via a trusted metadata-only test handler.

        They intentionally claim no native output/parent/receipt/provider effect.
        """
        jobs=RuntimeJobs(self.app.jobs.store,clock=(lambda:created_at) if created_at is not None else time.time)
        saved=[]
        for index in range(count):
            self.metadata_counter+=1
            queued=jobs.submit('prepare_proposal',repository_id or self.repo,
                {'synthetic_metadata_fixture':self.metadata_counter},actor=self.actor,
                idempotency_key='metadata-reference-'+str(self.metadata_counter))
            finished=jobs.run_one({'prepare_proposal':lambda job,cancelled:{'synthetic_metadata_only':True}},worker_id='metadata-only-fixture')
            self.assertEqual(finished['id'],queued['id']);self.assertEqual(finished['state'],'succeeded')
            saved.append(finished)
        return saved


class ProposalReferenceTests(ProposalReferenceFixture):
    @unittest.skipUnless(general.OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_actual_native_report_older_than101_real_jobs_is_discovered_and_strongly_read(self):
        report=self.create_native_report();self.add_later_jobs(101)
        self.assertNotIn(report['id'],[j['id'] for j in self.app.jobs.list_jobs(self.repo)])
        page=self.app.jobs.proposal_references(self.repo)
        self.assertEqual([report['id']],[r['job_id'] for r in page['references']]);self.assertIsNone(page['next_cursor'])
        row=page['references'][0];self.assertEqual(row['native_classification'],'not_classified');self.assertEqual(row['report_body_verification'],'not_performed')
        candidate=native_result_reads.read(self.app,self.app.jobs.get(row['job_id']))
        self.assertEqual(candidate['report_job_id'],report['id']);self.assertEqual(len(candidate['recorded_projection']['controls']),16)
        self.assertFalse(candidate['official_latest']);self.assertEqual(candidate['history_completeness'],'not_established')

    def test_created_timestamp_ties_page20_21_and_last_returned_cursor_never_skip(self):
        jobs=self.synthetic_references(45,created_at=1700000000.123456)
        expected=sorted((j['id'] for j in jobs),reverse=True);found=[];cursor=None
        while True:
            page=self.app.jobs.proposal_references(self.repo,cursor=cursor);found.extend(r['job_id'] for r in page['references']);cursor=page['next_cursor']
            self.assertLessEqual(len(page['references']),20)
            if cursor is None:break
        self.assertEqual(found,expected);self.assertEqual(len(found),len(set(found)))
        for row in page['references']:
            self.assertEqual(row['job_metadata_binding'],'authenticated_header_state_events')
            self.assertEqual(len(row['recorded_result_ciphertext_digest']),128)
            self.assertNotEqual(row['recorded_result_ciphertext_digest'],digest({'synthetic_metadata_only':True}))

    def test_lookahead_and_every_returned_candidate_authenticates_event_headers(self):
        saved=self.synthetic_references(3);calls=[];actual=self.app.jobs._event_headers
        def observe(session,row):
            if inspect.currentframe().f_back.f_code.co_name=='proposal_references':calls.append(row['id'])
            return actual(session,row)
        with patch.object(self.app.jobs,'_event_headers',new=observe):page=self.app.jobs.proposal_references(self.repo,limit=2)
        self.assertEqual(len(calls),3);self.assertEqual(set(calls),{j['id'] for j in saved});self.assertEqual(len(page['references']),2)
        nextpage=self.app.jobs.proposal_references(self.repo,limit=2,cursor=page['next_cursor']);self.assertEqual(len(nextpage['references']),1)

    def test_limit_cursor_scope_tamper_and_unencrypted_store_fail_before_queries(self):
        self.synthetic_references(2);token=self.app.jobs.proposal_references(self.repo,limit=1)['next_cursor']
        wrong=self.app.jobs.register_repository({**self.repository,'native_id':'foreign-metadata','path':'other/repository'})['id']
        with patch.object(self.app.jobs.store,'transaction',side_effect=AssertionError('query before input validation')):
            for limit in (True,0,21,1.0):
                with self.subTest(limit=limit),self.assertRaises(RuntimeFault):self.app.jobs.proposal_references(self.repo,limit=limit)
            for cursor in ('',token[:-1]+'!',token+'x','x'*4097):
                with self.subTest(cursor=cursor[:8]),self.assertRaises(RuntimeFault):self.app.jobs.proposal_references(self.repo,cursor=cursor)
            with self.assertRaises(RuntimeFault):self.app.jobs.proposal_references(wrong,cursor=token)
            position=refs.cursor_for(self.app.jobs.store,self.repo,math.nextafter(1700000000.0,math.inf),'job_'+'1'*32)
            self.assertEqual(refs.request(self.app.jobs.store,self.repo,20,position)[0],math.nextafter(1700000000.0,math.inf))
        plain=SQLiteStore(':memory:');self.addCleanup(plain.close)
        with self.assertRaisesRegex(RuntimeFault,'encrypted_store_required'):RuntimeJobs(plain).proposal_references(self.repo)
        payload={'schema_version':1,'profile':refs.CURSOR_PROFILE,'repository_id':self.repo,'filter':{**refs.FILTER,'state':'failed'},'created_at':1700000000.,'job_id':'job_'+'1'*32}
        wrongfilter=self.app.jobs.store.encode_document(payload,table=refs.CURSOR_TABLE,column=refs.CURSOR_COLUMN,record_id=self.repo)
        with self.assertRaisesRegex(RuntimeFault,'cursor_invalid'):self.app.jobs.proposal_references(self.repo,cursor=wrongfilter)

    def test_repository_isolation_rename_and_legacy_metadata_are_not_native_outcomes(self):
        own=self.synthetic_references(2);other=self.app.jobs.register_repository({**self.repository,'native_id':'other-metadata','path':'other/project'})['id']
        self.synthetic_references(3,repository_id=other)
        page=self.app.jobs.proposal_references(self.repo);self.assertEqual({r['job_id'] for r in page['references']},{j['id'] for j in own})
        self.app.jobs.register_repository({**self.repository,'path':'team/renamed'})
        self.assertEqual(self.app.jobs.proposal_references(self.repo)['references'],page['references'])
        for flag in ('official_latest','governance_acceptance','blocking_authorized','freshness_renewed'):self.assertIs(page[flag],False)
        self.assertTrue(all(r['native_classification']=='not_classified' for r in page['references']))

    def test_actual_header_state_and_event_sql_changes_fail_closed(self):
        job=self.synthetic_references(1)[0]
        for table,column,where,args,value in (
                ('axiom_runtime_jobs','actor','id=?',(job['id'],),'changed-actor'),
                ('axiom_runtime_jobs','updated_at','id=?',(job['id'],),0.0),
                ('axiom_runtime_events','kind','job_id=? AND sequence=1',(job['id'],),'changed-event')):
            with self.app.jobs.store.transaction() as session:
                original=session.execute('SELECT '+column+' AS value FROM '+table+' WHERE '+where,args).fetchone()['value']
                session.execute('UPDATE '+table+' SET '+column+'=? WHERE '+where,(value,*args))
            try:
                with self.subTest(column=column),self.assertRaises(RuntimeFault):self.app.jobs.proposal_references(self.repo)
            finally:
                with self.app.jobs.store.transaction() as session:session.execute('UPDATE '+table+' SET '+column+'=? WHERE '+where,(original,*args))

    @unittest.skipUnless(general.OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
    def test_no_payload_result_or_receipt_graph_read_and_corrupt_body_fails_only_on_selection(self):
        report=self.create_native_report();actual=self.app.jobs.store.decode_document
        def no_body(value,**context):
            if context['table']=='jobs' and context['column'] in ('payload','result'):raise AssertionError('Discovery decrypted job body')
            return actual(value,**context)
        with patch.object(self.app.jobs.store,'decode_document',side_effect=no_body),patch.object(self.app.evidence,'get',side_effect=AssertionError('Evidence body')),patch.object(self.app.originals,'get_receipt',side_effect=AssertionError('Original graph')):
            page=self.app.jobs.proposal_references(self.repo)
        self.assertEqual(page['references'][0]['job_id'],report['id'])
        with self.app.jobs.store.transaction() as session:
            original=session.execute('SELECT result FROM axiom_runtime_jobs WHERE id=?',(report['id'],)).fetchone()['result']
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?',('corrupt result ciphertext',report['id']))
        try:
            self.assertEqual(self.app.jobs.proposal_references(self.repo)['references'],page['references'])
            with self.assertRaises(RuntimeFault):native_result_reads.read(self.app,report)
        finally:
            with self.app.jobs.store.transaction() as session:session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?',(original,report['id']))

    def test_strict_page_schema_repository_flags_and_protocol_cap(self):
        page=self.app.jobs.proposal_references(self.repo);self.assertEqual(page['references'],[]);self.assertIsNone(page['next_cursor'])
        for field in ('official_latest','governance_acceptance','blocking_authorized','freshness_renewed'):
            changed=deepcopy(page);changed[field]=True
            with self.assertRaises(RuntimeFault):refs.validate(changed)
        changed=deepcopy(page);changed['native_profile']='unproven'
        with self.assertRaises(RuntimeFault):refs.validate(changed)
        with patch.object(refs,'MAX_BYTES',1),self.assertRaises(RuntimeFault) as caught:refs.validate(page)
        self.assertEqual(caught.exception.status,413)
