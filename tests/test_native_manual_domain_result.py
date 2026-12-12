"""Synthetic pure domain protocol fixtures; runtime tests own authentic graphs."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib import native_manual_domain_result as core, native_manual_result as legacy
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, repository_identity
from lib.portable_intake.candidate_index import project_native_manual_domain


def synthetic_record(domain='devsecops', profile='repository-model', *, findings=False, private='PRIVATE_SYNTHETIC_PROSE'):
    repo = {'provider':'github','instance':'https://github.com','native_id':'42','path':'team/service'}
    controls = [{'control_id': 'DSCB-L1-REQ-' + str(i).zfill(3), 'status': 'pass'} for i in range(1,47)] if domain=='devsecops' else []
    requirements = [] if domain=='devsecops' else [{'requirement_id':'ARCH-L1-REQ-'+str(i).zfill(3),'status':'not_individually_assessed'} for i in range(1,5 if profile=='released-l1' else 12)]
    gates = [] if domain=='devsecops' else [{'id':name,'status':'findings' if findings and i==0 else 'pass','finding_count':1 if findings and i==0 else 0,'remediation_ids':[]} for i,name in enumerate(core.GATE_IDS)]
    policies = [{'id':'dependency_source_control','status':'fail' if findings else 'pass','deny_count':1 if findings else 0}] if domain=='devsecops' else []
    summary = {'total_controls':46,'pass':46,'fail':0,'not_tested':0,'not_applicable':0,'applicable_controls':46,'tested_controls':46} if domain=='devsecops' else {'gate_count':4,'passed':3 if findings else 4,'with_findings':1 if findings else 0,'finding_count':1 if findings else 0}
    baseline = deepcopy(core.BASELINE) if (domain,profile)==('architecture','released-l1') else None
    binding = {'domain':domain,'profile':profile,'selected_item_count':46 if domain=='devsecops' else len(requirements),'baseline':baseline,'authority':'released_snapshot' if baseline else 'repository_source_snapshot_not_released_baseline','revision':'a'*40,'source_digest':'b'*128,'input_digest':'c'*128}
    evaluation = {'binding':binding,'controls':[{**row,'message':private} for row in controls], 'policy_results':{row['id']:{'status':row['status'],'deny_count':row['deny_count'],'deny_messages':[private] if findings else []} for row in policies},'release_gate':None,
        'gates':[{'id':row['id'],'status':row['status'],'findings':[private] if row['finding_count'] else [],'remediations':[]} for row in gates], 'requirements':requirements,'advisories':[],'summary':summary,'decision':'findings' if findings else 'no_findings_in_declared_input','private':private}
    parent = {'id':'job_'+'1'*32,'result':{'evaluation':evaluation}}
    bound = {'result_digest':digest(parent['result']),'result_content_digest':{'algorithm':'sha512','value':digest(parent['result'])},'input':{'reference':{'profile':'axiom-evidence-v1','id':'2'*32},'content_digest':{'algorithm':'sha512','value':'d'*128},'receipt_digest':'e'*128,'size_bytes':2}}
    public = {'export_profile':'governance-domain-native-report-v1','domain':domain,'source_profile':profile,'parent_result_digest':bound['result_digest'],'evaluation_digest':digest(evaluation),'input_binding_digest':binding['input_digest'],'result_content_digest':bound['result_content_digest'],'export_id':'f'*128,'baseline':{'id':baseline['id'] if baseline else None,'authority':binding['authority'],'source_digest':binding['source_digest']},'repository':repo,
        'controls':controls,'policies':policies,'release_gate':None,'gates':gates,'requirements':requirements,'advice':[],'summary':summary}
    report = {'id':'job_'+'3'*32,'repository_id':repository_identity(repo)[0],'updated_at':'2026-12-01T10:00:00+00:00','payload':{'export_binding':{'synthetic':True}},'result':{'native_export':{'export_id':'f'*128}}}
    return core.build_record(report=report,parent=parent,parent_binding=bound,projection=public,projection_sha512=hashlib.sha512((canonical_json(public)+'\n').encode()).hexdigest())


def reseal(value):
    del value['source']['semantic_digest']; value['source']['semantic_digest']=digest(value)
    return value


class NativeManualDomainResultTests(unittest.TestCase):
    def test_three_variants_keep46_controls_or4gates_and4or11_markers(self):
        for domain,profile in (('devsecops','repository-model'),('architecture','released-l1'),('architecture','repository-model')):
            record=synthetic_record(domain,profile,findings=True)
            self.assertEqual(len(record['assessment']['controls']),46 if domain=='devsecops' else 0)
            self.assertEqual(len(record['assessment']['gates']),0 if domain=='devsecops' else 4)
            self.assertEqual(len(record['source']['catalog']['ids']),46 if domain=='devsecops' else 4 if profile=='released-l1' else 11)
            self.assertEqual(record['assessment']['decision'],'findings')
            self.assertTrue(all(x in (False,None) for x in record['authority'].values()))
    def test_policy_only_findings_are_not_reduced_to_control_fail_count(self):
        record=synthetic_record(findings=True)
        self.assertEqual(record['assessment']['summary']['fail'],0)
        self.assertEqual(record['assessment']['policies'][0]['deny_count'],1)
        broken=deepcopy(record);broken['assessment']['decision']='no_findings_in_declared_input';reseal(broken)
        with self.assertRaises(RuntimeFault):core.validate_record(broken)
    def test_retained_catalog_validation_does_not_consult_current_models(self):
        record=synthetic_record()
        record['assessment']['controls'][0]['control_id']='DSCB-L3-REQ-099'
        catalog=record['source']['catalog'];catalog['ids']=sorted(row['control_id'] for row in record['assessment']['controls'])
        del catalog['catalog_digest'];catalog['catalog_digest']=digest(catalog);reseal(record)
        with patch('lib.axiom_runtime.domain_reports._catalog',side_effect=AssertionError('current catalog')):
            self.assertEqual(core.validate_record(record),record)
    def test_duplicate_ids_bad_counts_bool_catalog_baseline_and_authority_refused(self):
        for change in ('ids','counts','bool','catalog','baseline','authority'):
            value=synthetic_record()
            if change=='ids':value['assessment']['controls'][0]=deepcopy(value['assessment']['controls'][1])
            if change=='counts':value['assessment']['summary']['pass']=45
            if change=='bool':value['assessment']['summary']['fail']=False
            if change=='catalog':value['source']['catalog']['model_source_digest']='0'*128
            if change=='baseline':value['source']['baseline']=deepcopy(core.BASELINE)
            if change=='authority':value['authority']['official_latest']=True
            reseal(value)
            with self.subTest(change=change),self.assertRaises(RuntimeFault):core.validate_record(value)
    def test_full_semantics_conflict_but_actor_is_not_record_identity(self):
        first=synthetic_record(private='original');second=synthetic_record(private='changed private result')
        self.assertEqual(first['processing_key'],second['processing_key']);self.assertNotEqual(first['source']['semantic_digest'],second['source']['semantic_digest'])
        self.assertNotEqual(core.identity(first['repository_id'],first['source']['report_job_id']),legacy.identity(first['repository_id'],first['source']['report_job_id']))
        self.assertEqual(core.build_conflict(first,second)['profile'],core.PROFILE)
        with self.assertRaises(RuntimeFault):core.build_conflict(first,first)
    def test_private_prose_cannot_enter_record_or_separate_history(self):
        record=synthetic_record(private='SECRET_NATIVE_INPUT_CANARY')
        ref={'profile':'axiom-evidence-v1','id':'4'*32,'content_digest':{'algorithm':'sha512','value':digest(record)},'receipt_digest':'5'*128}
        entry=core.project_record(record,ref,'job_'+'6'*32)
        page=project_native_manual_domain([entry],repository_id=record['repository_id'])
        self.assertEqual(page['profile'],core.HISTORY_PROFILE);self.assertFalse(page['official_latest'])
        self.assertNotIn('SECRET_NATIVE_INPUT_CANARY',canonical_json(record));self.assertNotIn('SECRET_NATIVE_INPUT_CANARY',canonical_json(page))
        entry['advice'].append({'message':'private prose'})
        with self.assertRaises(RuntimeFault):project_native_manual_domain([entry],repository_id=record['repository_id'])
    def test_local_attempts_bind_phase_claimtime_and_new_profile_without_ci(self):
        record=synthetic_record();job={'id':'job_'+'7'*32,'repository_id':record['repository_id'],'actor':'actual-local-actor','attempt':1}
        attempt=core.build_attempt(job=job,processing_key=record['processing_key'],claim_time='2026-12-01T10:00:00+00:00',phase='finished',outcome='recorded')
        self.assertEqual(attempt['profile'],core.PROFILE);self.assertEqual(attempt['actor'],job['actor']);self.assertNotIn('run_id',attempt)
        with self.assertRaises(RuntimeFault):core.build_attempt(job=job,processing_key=record['processing_key'],claim_time=attempt['claim_time'],phase='started',outcome='recorded')
    def test_bounds_and_wrong_domain_downcast_fail_closed(self):
        with patch.object(legacy,'canonical_json',side_effect=AssertionError('serialized oversize')):
            with self.assertRaisesRegex(RuntimeFault,'byte_limit'):core.encoded({'a':['x'*20000]*8},128*1024)
        value=synthetic_record();value['assessment']['profile']='released-l1';reseal(value)
        with self.assertRaises(RuntimeFault):core.validate_record(value)
