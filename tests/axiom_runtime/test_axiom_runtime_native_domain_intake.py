"""Actual domain report/intake graphs, synthetic provider wire; report-only."""
from copy import deepcopy
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_axiom_runtime_native_result_intake as legacy_fixture
import test_axiom_runtime_domain_report_jobs as general_fixture
from lib import native_manual_domain_result as core, native_manual_result as legacy
from lib.axiom_runtime import native_result_intake as intake, domain_reports, assessments
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, principal_key


class NativeDomainIntakeFixture(unittest.TestCase):
    """Composition only; no inherited test methods and no forged native parents."""
    def setUp(self):
        self.manual=legacy_fixture.NativeManualIntakeFixture(methodName='runTest')
        self.manual.setUp();self.addCleanup(self.manual.doCleanups)
        self.general=self.manual.general
        self.app,self.repo,self.actor=self.manual.app,self.manual.repo,self.manual.actor
        self.reviewer=self.general.reviewer
        self.folder,self.config,self.repository,self.wire=self.manual.folder,self.manual.config,self.manual.repository,self.manual.wire
        self.counter=0
    def use_application(self,application):
        self.app=application;self.manual.use_application(application)
    def create_parent(self,domain='devsecops',profile='repository-model',findings=False):
        return self.manual.create_parent(domain,profile,findings)
    def create_report(self,findings=False,*,domain='devsecops',profile='repository-model',ci=False):
        result=self.manual.create_report(findings,domain=domain,profile=profile,ci=ci)
        self.parent=self.manual.parent
        if ci:self.capture=self.manual.capture
        return result
    def enqueue_intake(self,report,*,actor=None,idempotency_key=None,profile=core.PROFILE):
        self.counter+=1;key=idempotency_key or 'native-domain-'+str(self.counter);actor=actor or self.actor
        payload={'profile':profile,'report_job_id':report['id']}
        prepared=self.app.prepare_submission(intake.KIND,self.repo,payload,actor=actor,idempotency_key=key)
        return self.app.jobs.submit(intake.KIND,self.repo,prepared,actor=actor,idempotency_key=key)
    def run_intake(self,report,*,actor=None,idempotency_key=None,profile=core.PROFILE):
        queued=self.enqueue_intake(report,actor=actor,idempotency_key=idempotency_key,profile=profile)
        done=self.app.jobs.run_one(self.app.handlers,worker_id='native-domain-fixture')
        self.assertEqual(done['id'],queued['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        return done
    def run_job(self,kind,payload):return self.general.run_job(kind,payload)
    def assert_finished_marker(self,completed):
        _,receipt=self.app.evidence.get(self.repo,completed['result']['attempts']['finished']['id'])
        self.assertEqual(receipt['metadata']['profile'],completed['result']['profile'])
        self.assertEqual(receipt['metadata']['owned_core'],completed['result']['record'])


@unittest.skipUnless(general_fixture.OPA.is_file(),'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeManualDomainIntakeTests(NativeDomainIntakeFixture):
    def test_actual_three_profiles_preserve_all_decisions_catalog_and_markers(self):
        for domain,profile in (('devsecops','repository-model'),('architecture','released-l1'),('architecture','repository-model')):
            with self.subTest(domain=domain,profile=profile):
                report=self.create_report(findings=True,domain=domain,profile=profile);parent=self.parent
                done=self.run_intake(report);entry=intake.read(self.app,done);self.assert_finished_marker(done)
                self.assertEqual(done['result']['profile'],core.PROFILE)
                evaluation=parent['result']['evaluation']
                self.assertEqual(entry['summary'],evaluation['summary']);self.assertEqual(entry['decision'],evaluation['decision'])
                self.assertEqual(entry['catalog']['model_source_digest'],evaluation['binding']['source_digest'])
                self.assertEqual(len(entry['controls']),46 if domain=='devsecops' else 0)
                self.assertEqual(len(entry['gates']),0 if domain=='devsecops' else 4)
                if domain=='architecture':self.assertTrue(all(row['status']=='not_individually_assessed' for row in entry['requirements']))
                intake.validate_snapshot(self.app,done)
        self.assertEqual(len(intake.history(self.app,self.repo,profile=core.PROFILE)['entries']),3)
        self.assertEqual(self.wire.writes,[])
    def test_key_protection_finding_survives_report_and_history_without_a_missing_signature(self):
        bundle = general_fixture.domain_fixture.bundle('devsecops', 'repository-model')
        bundle['payload']['required_platform_level'] = 'PRA-Level 2'
        bundle['payload']['artifact']['signature']['exists'] = True
        bundle['payload']['signing'] = {'keys_protected': False}
        original = self.run_job('intake_evidence', {
            'content_base64': base64.b64encode(canonical_json(bundle).encode()).decode(),
            'metadata': {'origin': 'synthetic-key-protection'},
        })
        parent = self.run_job('assess_evidence', {'evidence_id': original['result']['id']})
        report = self.general.prepare_report(parent)
        exported = next(f for f in report['result']['plan']['files'] if f['path'].endswith('/assessment.json'))
        public = json.loads(base64.b64decode(exported['content_base64']))
        done = self.run_intake(report)
        intake.validate_snapshot(self.app, done)
        saved = intake.read(self.app, done, verify_originals=True)
        for stage in (parent['result']['evaluation'], public, saved):
            statuses = {row['control_id']: row['status'] for row in stage['controls']}
            self.assertEqual(len(statuses), 46)
            self.assertEqual(statuses['DSCB-L2-REQ-007'], 'pass')
            self.assertEqual(statuses['DSCB-L2-REQ-008'], 'fail')
            self.assertEqual(stage['summary']['fail'], list(statuses.values()).count('fail'))
        signing = next(p for p in saved['policies'] if p['id'] == 'artifact_signing')
        self.assertEqual((signing['status'], signing['deny_count']), ('fail', 1))
        self.assertFalse(intake.history(self.app, self.repo, profile=core.PROFILE)['official_latest'])
        self.assertEqual(self.wire.writes, [])

    def test_old16_and_new_domain_histories_coexist_without_old_dto_change(self):
        oldreport=self.create_report(profile='released-l1');old=self.run_intake(oldreport,profile=legacy.PROFILE)
        report=self.create_report();new=self.run_intake(report)
        oldpage=intake.history(self.app,self.repo);newpage=intake.history(self.app,self.repo,profile=core.PROFILE)
        self.assertEqual(oldpage['profile'],legacy.HISTORY_PROFILE);self.assertEqual(newpage['profile'],core.HISTORY_PROFILE)
        self.assertEqual(len(oldpage['entries']),1);self.assertEqual(len(newpage['entries']),1)
        self.assertNotIn('catalog',oldpage['entries'][0]);self.assertEqual(len(oldpage['entries'][0]['controls']),16)
        self.assertEqual(intake.PROFILE,legacy.PROFILE)
        self.assertEqual(intake.read(self.app,old)['profile'],'released-l1');self.assertEqual(intake.read(self.app,new)['profile'],'repository-model')
    def test_policy_only_findings_survive_zero_failed_controls(self):
        bundle=general_fixture.domain_fixture.bundle('devsecops','repository-model')
        # Explicit TEST-ONLY claims complete the machine-readable L2 evidence.
        # Direct downloads would fail L2-006, so keep its genuine default False.
        initial_policy_input=deepcopy(bundle)
        initial_policy_input['payload']['pipeline']['external_direct_downloads_detected']=True
        self.policy_input_before=canonical_json(initial_policy_input).encode()
        bundle['payload']['environment']={'centrally_managed':True,'secure_workspace':True,
            'config_compliant':True,'configuration_baselines_defined':True}
        bundle['payload']['platform']={'central_identity_management':True}
        bundle['payload']['signing']={'keys_protected':True}
        # Declare a signature only in this synthetic waiver case so L3 passes DSCB-L2-REQ-007.
        bundle['payload']['artifact']['signature']['exists']=True
        bundle['payload']['monitoring']={'security_events_generated':True,
            'integration_enabled':True,'forwarded_to_monitoring':True}
        bundle['payload']['waivers']=[{'id':'TEST-ONLY-EXPIRED-WAIVER','scope':'synthetic-test-only',
            'object_id':'TEST-ONLY-UNRELATED-SUBJECT','affected_requirements':['DSCB-GOV-REQ-005'],
            'risk_classification':'low','justification':'Synthetic test-only expired waiver, not an actual approval.',
            'compensating_controls':['TEST-ONLY-SYNTHETIC-CONTROL'],
            'approval_authority':'DECLARED-TEST-ONLY','approved_by':'DECLARED-TEST-ONLY',
            'approved_on':'2026-01-01','expiry':'2026-01-02','expired':True,'status':'approved'}]
        self.policy_input_after=canonical_json(bundle).encode()
        original=self.run_job('intake_evidence',{'content_base64':base64.b64encode(canonical_json(bundle).encode()).decode(),'metadata':{'origin':'synthetic-domain-policy-only'}})
        parent=self.run_job('assess_evidence',{'evidence_id':original['result']['id']})
        self.policy_evaluation=parent['result']['evaluation']
        self.assertEqual(self.policy_evaluation['summary']['fail'],0)
        self.assertEqual(self.policy_evaluation['policy_results']['waiver_validity']['status'],'fail')
        self.assertGreater(self.policy_evaluation['summary']['not_tested'],0)
        self.assertGreater(self.policy_evaluation['summary']['not_applicable'],0)
        report=self.general.prepare_report(parent)
        done=self.run_intake(report);entry=intake.read(self.app,done)
        self.assertEqual(entry['summary']['fail'],0);self.assertEqual(entry['decision'],'findings')
        self.assertTrue(any(row['id']=='waiver_validity' and row['deny_count']>0 for row in entry['policies']))
    def test_exact_redelivery_actor_change_keeps_original_core_and_new_local_attempt(self):
        report=self.create_report(domain='architecture',profile='repository-model');first=self.run_intake(report)
        actor=principal_key('https://identity.example','second-operator');self.config['oidc']['grants']['second-operator']={self.repo:['viewer','operator']}
        for second in (self.run_intake(report),self.run_intake(report,actor=actor)):
            self.assertEqual(second['result']['outcome'],'duplicate');self.assertEqual(second['result']['record'],first['result']['record'])
            self.assertNotEqual(second['result']['attempts']['started'],first['result']['attempts']['started']);self.assert_finished_marker(second)
        self.assertEqual(len(intake.history(self.app,self.repo,profile=core.PROFILE)['entries']),1)
    def test_changed_semantics_conflicts_with_original_profile_bound_core(self):
        report=self.create_report();_,_,incoming,_=intake._graph(self.app,self.repo,report['id'],profile=core.PROFILE)
        earlier=deepcopy(incoming);earlier['source']['evaluation_digest']='0'*128;del earlier['source']['semantic_digest'];earlier['source']['semantic_digest']=digest(earlier);core.validate_record(earlier)
        old=self.app.evidence.put_deterministic(self.repo,purpose=intake.RECORD_PURPOSE,key=earlier['processing_key'],content=core.encoded(earlier,core.CAPS['record']),metadata=intake._metadata('recorded_manual_result',earlier['processing_key'],profile=core.PROFILE))
        done=self.run_intake(report);self.assertEqual(done['result']['outcome'],'conflict');self.assertEqual(done['result']['record']['id'],old['receipt']['id']);self.assert_finished_marker(done)
        self.assertEqual(intake.read(self.app,done)['entry_kind'],'conflict');intake.validate_snapshot(self.app,done)
    def test_wrong_profile_release16_cross_repo_and_extra_authority_are_refused(self):
        report=self.create_report(profile='released-l1')
        with self.assertRaises(RuntimeFault):self.enqueue_intake(report)
        valid=self.create_report();foreign=self.app.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'other','path':'team/other'})['id']
        for payload,repo in (({'profile':'unknown','report_job_id':valid['id']},self.repo),({'profile':core.PROFILE,'report_job_id':valid['id'],'trust':'verified'},self.repo),({'profile':core.PROFILE,'report_job_id':valid['id']},foreign)):
            with self.subTest(payload=payload,repo=repo),self.assertRaises(RuntimeFault):intake.prepare(self.app,repo,payload,actor=self.actor)
    def test_actual_ci_archive_corruption_after_metadata_prepare_prevents_retention(self):
        report=self.create_report(domain='architecture',profile='repository-model',ci=True);queued=self.enqueue_intake(report)
        _,receipt=self.app.evidence.get(self.repo,self.capture['result']['archive_evidence_id'])
        path=self.app.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob');raw=path.read_bytes();path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with patch.object(self.app.evidence,'put_deterministic',side_effect=AssertionError('published before custody closure')) as retained:
            failed=self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called();self.assertEqual(failed['state'],'failed');self.assertIsNone(failed['result'])
    def test_historical_read_uses_retained_catalog_and_no_current_rerender_or_grants(self):
        report=self.create_report(domain='architecture',profile='repository-model',ci=True);done=self.run_intake(report)
        original=intake.read(self.app,done);self.config['oidc']['grants']={}
        with patch.object(domain_reports,'_catalog',side_effect=AssertionError('current catalog')),patch.object(domain_reports,'render',side_effect=AssertionError('render')),patch.object(assessments,'assess',side_effect=AssertionError('assess')),patch.object(intake,'source_binding',side_effect=AssertionError('current source')):
            self.assertEqual(intake.read(self.app,done),original)
            self.assertEqual(intake.history(self.app,self.repo,profile=core.PROFILE)['entries'][0],original)
            intake.validate_snapshot(self.app,done)
    def test_failed_after_finished_ownership_remains_required_and_missing_core_is_not_recreated(self):
        report=self.create_report(domain='architecture',profile='released-l1');self.enqueue_intake(report)
        actual=self.app.evidence.put_deterministic;grants=deepcopy(self.config['oidc']['grants']['operator']);finished=[]
        def revoke(*args,**kwargs):
            result=actual(*args,**kwargs)
            if kwargs['metadata'].get('phase')=='finished':finished.append(result['receipt']);self.config['oidc']['grants']['operator']={self.repo:['viewer']}
            return result
        with patch.object(self.app.evidence,'put_deterministic',side_effect=revoke):failed=self.app.jobs.run_one(self.app.handlers)
        self.config['oidc']['grants']['operator']=grants
        self.assertEqual(failed['state'],'failed');self.assertIsNone(failed['result']);self.assertEqual(len(finished),1)
        self.assertEqual(intake.history(self.app,self.repo,profile=core.PROFILE)['entries'],[]);intake.validate_snapshot(self.app,failed)
        ref=finished[0]['metadata']['owned_core'];path=next(self.app.evidence.root.rglob(ref['id']+'.receipt'));path.unlink()
        self.enqueue_intake(report);fresh=self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(fresh['state'],'failed');self.assertFalse(path.exists());self.assertIsNone(fresh['result'])
        with self.assertRaises(RuntimeFault):intake.validate_snapshot(self.app,failed)
    def test_source_drift_and_cancel_before_commit_do_not_retain(self):
        report=self.create_report();self.enqueue_intake(report);real=intake.source_binding
        def changed(*args,**kwargs):
            value=real(*args,**kwargs);value['source_digest']='a'*128;return value
        with patch.object(intake,'source_binding',side_effect=changed),patch.object(self.app.evidence,'put_deterministic',side_effect=AssertionError('retention')) as retained:
            failed=self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called();self.assertEqual(failed['state'],'failed')
        queued=self.enqueue_intake(report);actual_get=self.app.evidence.get
        def cancel(repo,identifier):
            value=actual_get(repo,identifier);self.app.jobs.cancel(queued['id'],actor=self.actor);return value
        with patch.object(self.app.evidence,'get',side_effect=cancel),patch.object(self.app.evidence,'put_deterministic',side_effect=AssertionError('retention')) as retained:
            cancelled=self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called();self.assertEqual(cancelled['state'],'cancelled');self.assertEqual(self.wire.writes,[])
    def test_duplicate_across_pages_and_cross_profile_cursor_authority(self):
        first_report=self.create_report();first=self.run_intake(first_report)
        second_report=self.create_report(domain='architecture',profile='repository-model');second=self.run_intake(second_report)
        self.run_intake(first_report)
        firstpage=intake.history(self.app,self.repo,limit=1,profile=core.PROFILE)
        self.assertIsNotNone(firstpage['next_cursor']);secondpage=intake.history(self.app,self.repo,limit=1,cursor=firstpage['next_cursor'],profile=core.PROFILE)
        ids={firstpage['entries'][0]['record_reference']['id'],secondpage['entries'][0]['record_reference']['id']}
        self.assertEqual(ids,{first['result']['record']['id'],second['result']['record']['id']})
        with self.assertRaises(RuntimeFault):intake.history(self.app,self.repo,cursor=firstpage['next_cursor'])
    def test_missing_earlier_attempt_receipt_blocks_snapshot_even_after_redelivery(self):
        report=self.create_report();first=self.run_intake(report);second=self.run_intake(report)
        ref=first['result']['attempts']['started'];next(self.app.evidence.root.rglob(ref['id']+'.receipt')).unlink()
        with self.assertRaises(RuntimeFault):intake.validate_snapshot(self.app,first)
        self.assert_finished_marker(second)
