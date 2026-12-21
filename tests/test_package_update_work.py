"""Pure versioned update semantics; synthetic rows never assert runtime authority."""
from copy import deepcopy
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from lib import package_update_work as work
from lib.axiom_runtime.contracts import JOB_KINDS, RuntimeFault, digest

JOB='job_'+'1'*32
REPO='repo_'+'2'*128
ID='3'*32
REF={'profile':'axiom-original-stream-v1','id':ID}


def payloads():
    selector={'run_id':'12','attempt':1,'revision':'a'*40}
    return {
        'capture_assurance_history':{'source_id':'SYN-complete-cutoff','revision':'a'*40,'source_binding':'7'*128,'domain_binding':'8'*128},
        'verify_assurance_proof':{'profile':'native-legacy-subject-proof-v1','subject_kind':'vulnerability_scan_report',
            'run_facts_job_id':JOB,'source_job_id':'job_'+'4'*32,
            'attestation':dict(REF),'subject':{'profile':'axiom-evidence-v1','id':'6'*32},
            'input_binding':'7'*128,'domain_binding':'8'*128},
        'intake_evidence':{'content_base64':'ZGF0YQ==','metadata':{'authority':'declared_input'}},
        'intake_source':{'source_id':'TEST-SOURCE','format':'text','content_base64':'ZGF0YQ==','version':None},
        'compare_sources':{'old_source_job_id':JOB,'new_source_job_id':'job_'+'4'*32,'source_bindings':[{'old':'private'}]},
        'record_source_review':{'comparison_job_id':JOB,'comparison_digest':'5'*128,'decision':'defer','rationale':'private source prose','comparison_binding':{'old':'private'}},
        'evaluate':{'evidence_id':ID,'binding':{'source':'old'}},
        'assess_evidence':{'evidence_id':ID,'binding':{'source':'old'}},
        'verify_evidence':{'profile':'vulnerability-v1','scan_evidence_id':ID,'subject_evidence_id':'6'*32,'revision':'a'*40,'input_binding':'old','domain_binding':{}},
        'inspect_ci':dict(selector),'catalog_ci':dict(selector),
        'capture_ci_facts':dict(selector),'capture_scm_source':{'commit':'a'*40,'path':'src/app.py'},
        'collect_ci':{**selector,'job_id':'13','artifact_id':'14'},
        'collect_ci_originals':{**selector,'job_id':'13','artifact_id':'14'},
        'import_original':{'staged_facts':{'staged_id':ID,'actor':'private-old-actor','idempotency_key':'private-old-key'}},
        'assess_measured':{'profile':'measured-v1','scope':'L1','run_facts_job_id':JOB,'source_job_id':JOB,'originals':{'source':dict(REF)},'input_binding':'old','domain_binding':{}},
        'assess_consolidated':{'profile':'consolidated-v1','measured_job_id':JOB,'staging_originals':{'checks':dict(REF)},'compose_original':dict(REF),'input_binding':'old','domain_binding':{}},
        'prepare_proposal':{'evaluation_job_id':JOB,'description':'private free description','parent_result_digest':'old'},
        'apply_proposal':{'proposal_job_id':JOB,'parent_result_digest':'old'},
        'intake_native_result':{'profile':'manual-result-v1','report_job_id':JOB,'intake_binding':{'source':'old'}},
    }


def row(kind='intake_evidence',state='queued'):
    return {'id':JOB,'repository_id':REPO,'kind':kind,'state':state,'payload':deepcopy(payloads()[kind]),
            'actor':'old actor','attempt':0,'result':{'never':'copied'},'idempotency_key':'old-key'}


def intent():
    return {'schema_version':1,'profile':work.PROFILE,'record_type':'intent','update_id':'a'*32,'phase':None,
        'actor':{'issuer':'https://identity.example','subject':'operator'},'operation_key_digest':'b'*128,
        'deployment_identity':'c'*128,'pair':{'source':{'release_id':'d'*128},'target':{'release_id':'e'*128}},
        's0_digest':'f'*128,'s1_digest':None,'intent_reference':None,'previous_reference':None,'checkpoint':None,'restore':None}


def evidence_ref():
    return {'profile':'axiom-evidence-v1','id':ID,'content_digest':{'algorithm':'sha512','value':'4'*128},'receipt_digest':'5'*128}


class PackageUpdateWorkTests(unittest.TestCase):
    def test_all_nineteen_kinds_project_only_public_fields_without_mutation(self):
        # Historical coverage identifier; exact current JOB_KINDS set remains mandatory.
        # Retain this historical functional-coverage symbol; the exact set
        # assertion below includes every current kind, including the twentieth.
        self.assertEqual(set(payloads()),set(JOB_KINDS))
        for kind in sorted(JOB_KINDS):
            with self.subTest(kind=kind):
                original=row(kind);before=deepcopy(original);value=work.project_request(original)
                self.assertEqual(original,before);self.assertEqual(value['source_payload_digest'],digest(original['payload']))
                self.assertEqual(set(value['public_request']['payload'])&work.SERVER_FIELDS.get(kind,set()),set())
                public=work.public_work(value)
                self.assertEqual(set(public),{'job_id','kind','state','disposition','reason_code','dependencies'})
                self.assertNotIn('private',str(public));self.assertNotIn('actor',public)
                self.assertTrue(all('field' not in dep for dep in public['dependencies']))

    def test_joined_profiles_keep_exact_history_and_per_role_proof_dependencies(self):
        for kind, profile in work.JOINED_PROFILES.items():
            with self.subTest(kind=kind):
                original=row(kind);original['payload'].update(profile=profile,history_capture_job_id='job_'+'7'*32,
                    proof_jobs={'scan':'job_'+'8'*32},producer_context_jobs={'subject':'job_'+'9'*32},join_binding='f'*128)
                if kind=='verify_evidence':original['payload'].update(run_facts_job_id=JOB,source_job_id='job_'+'4'*32)
                saved=deepcopy(original);value=work.project_request(original)
                self.assertEqual(original,saved);self.assertNotIn('join_binding',value['public_request']['payload'])
                by_field={tuple(d['field']):d for d in value['dependencies']}
                self.assertEqual(by_field[('history_capture_job_id',)]['id'],'job_'+'7'*32)
                self.assertEqual(by_field[('proof_jobs','scan')]['kind'],'job')
                self.assertEqual(by_field[('producer_context_jobs','subject')]['id'],'job_'+'9'*32)
                broken=deepcopy(original);broken['payload']['profile']='unrecognized-joined-profile'
                with self.assertRaises(RuntimeFault):work.project_request(broken)

    def test_proof_keeps_four_typed_dependencies_without_old_server_bindings(self):
        source=row('verify_assurance_proof');value=work.project_request(source)
        dependencies=[{'field':['run_facts_job_id'],'kind':'job','id':JOB},
            {'field':['source_job_id'],'kind':'job','id':'job_'+'4'*32},
            {'field':['attestation'],'kind':'original','id':ID,'profile':'axiom-original-stream-v1'},
            {'field':['subject'],'kind':'original','id':'6'*32,'profile':'axiom-evidence-v1'}]
        self.assertEqual(value['dependencies'],dependencies)
        expected=deepcopy(source['payload']);expected.pop('input_binding');expected.pop('domain_binding')
        self.assertEqual(value['public_request'],{'kind':'verify_assurance_proof','payload':expected})
        self.assertEqual(value['disposition'],'reprepare')
        self.assertEqual(work.public_work(value)['dependencies'],
            [{key:item for key,item in dep.items() if key!='field'} for dep in dependencies])
        malformed=deepcopy(value);malformed['dependencies'][2]['kind']='evidence'
        with self.assertRaises(RuntimeFault):work.validate_disposition(malformed)

    def test_producer_claim_marker_is_bound_but_never_forwarded(self):
        for marker in work.PRODUCER_CLAIMS:
            for state in work.STATES:
                with self.subTest(marker=marker, state=state):
                    source = row('verify_assurance_proof', state)
                    source['payload']['profile'] = work.PRODUCER_PROOF
                    historical = work.project_request(source)
                    source['payload']['claim_profile'] = marker
                    before = deepcopy(source)
                    projected = work.project_request(source)
                    self.assertEqual(source, before)
                    self.assertNotEqual(projected['source_payload_digest'], historical['source_payload_digest'])
                    self.assertEqual(projected, dict(historical, source_payload_digest=digest(source['payload'])))
                    self.assertEqual(work.public_work(projected), work.public_work(historical))
                    if projected['public_request']:
                        payload = projected['public_request']['payload']
                        self.assertNotIn('claim_profile', payload)
                        payload['claim_profile'] = marker
                        with self.assertRaises(RuntimeFault):
                            work.validate_disposition(projected)

    def test_producer_claim_marker_is_restricted_to_prepared_producer_proofs(self):
        semantic, dependency = work.PRODUCER_CLAIMS
        for profile, marker, missing in (
                ('native-legacy-subject-proof-v1', semantic, None),
                ('native-container-subject-proof-v1', dependency, None),
                (work.PRODUCER_PROOF, 'unknown', None),
                (work.PRODUCER_PROOF, None, None),
                (work.PRODUCER_PROOF, semantic, 'input_binding'),
                (work.PRODUCER_PROOF, dependency, 'domain_binding')):
            with self.subTest(profile=profile, marker=marker, missing=missing):
                source = row('verify_assurance_proof')
                source['payload'].update(profile=profile, claim_profile=marker)
                if missing:
                    del source['payload'][missing]
                with self.assertRaisesRegex(RuntimeFault, 'request_fields_invalid'):
                    work.project_request(source)

    def test_actual_eight_states_preserve_terminal_and_unknown_effects(self):
        for state in work.STATES:
            with self.subTest(state=state):
                value=work.project_request(row(state=state))
                self.assertEqual(value['state'],state)
                if state in ('succeeded','failed','cancelled'):
                    self.assertEqual(value['disposition'],'retained_history');self.assertIsNone(value['public_request'])
                elif state=='outcome_unknown':self.assertEqual(value['disposition'],'held_unknown')
                elif state in ('running','cancellation_requested'):self.assertEqual(value['disposition'],'refused')
        changed=work.project_request(row());changed.update(state='succeeded')
        with self.assertRaises(RuntimeFault):work.validate_disposition(changed)
        changed.update(state='cancelled',source_state='queued')
        self.assertEqual(work.public_work(changed)['state'],'cancelled')
        changed['source_state']='outcome_unknown'
        with self.assertRaises(RuntimeFault):work.validate_disposition(changed)

    def test_native_and_legacy_proposals_keep_exact_separate_request_shapes(self):
        legacy=work.project_request(row('prepare_proposal'))['public_request']['payload']
        self.assertEqual(set(legacy),{'evaluation_job_id','description'})
        source=row('prepare_proposal');source['payload']={'evaluation_job_id':JOB,'export_profile':'governance-domain-native-report-v1','parent_result_digest':'old','export_binding':{}}
        self.assertEqual(set(work.project_request(source)['public_request']['payload']),{'evaluation_job_id','export_profile'})
        source['payload']['description']='unrequested'
        with self.assertRaises(RuntimeFault):work.project_request(source)
        for field in ('claim_token','approval','authority','path'):
            source=row();source['payload'][field]=True
            with self.assertRaises(RuntimeFault):work.project_request(source)

    def test_dependency_maps_are_typed_and_full_role_sets_remain_private(self):
        source=row('assess_measured');source['payload']['originals']={f'role-{i:03d}':dict(REF) for i in range(105)}
        result=work.project_request(source);self.assertEqual(len(result['dependencies']),107)
        bad=deepcopy(result);bad['dependencies'][0]['profile']='axiom-evidence-v1'
        with self.assertRaises(RuntimeFault):work.validate_disposition(bad)
        bad=deepcopy(result);bad['public_request']['payload']['domain_binding']={'launder':'old'}
        with self.assertRaises(RuntimeFault):work.validate_disposition(bad)
        bad=deepcopy(result);bad['dependencies'][-1]['id']=JOB
        with self.assertRaises(RuntimeFault):work.validate_disposition(bad)

    def test_preflight_refuses_aggregate_and_escaped_payloads_before_serialization(self):
        for payload in ({'x':['x'*(1024**2)]*25},{'x':'\0'*(5*1024**2)}):
            with self.subTest(kind=type(payload['x']).__name__),patch.object(work,'canonical_json',side_effect=AssertionError('serialization must not start')):
                with self.assertRaises(RuntimeFault) as caught:work._bounded(payload)
                self.assertEqual(caught.exception.status,413)
        with self.assertRaises(RuntimeFault):work._bounded({'x':float('nan')})
        with self.assertRaises(RuntimeFault):work._bounded({'x':'\ud800'})

    def test_intent_is_acyclic_and_strictly_distinct_from_transition(self):
        original=intent();self.assertEqual(work.validate_update_record(original),original)
        for key,value in (('phase','blocked'),('s1_digest','1'*128),('checkpoint',{'content_digest':'1'*128,'context_digest':'2'*128,'size_bytes':1}),('schema_version',True),('self_digest','3'*128)):
            bad=deepcopy(original);bad[key]=value
            with self.subTest(key=key),self.assertRaises(RuntimeFault):work.validate_update_record(bad)
        bad=deepcopy(original);bad['pair']['target']=bad['pair']['source']
        with self.assertRaises(RuntimeFault):work.validate_update_record(bad)

    def test_checkpoint_and_fresh_restore_commitments_are_phase_specific(self):
        blocked={**intent(),'record_type':'transition','phase':'blocked','intent_reference':evidence_ref(),'previous_reference':evidence_ref()}
        work.validate_update_record(blocked)
        captured={**blocked,'phase':'captured','s1_digest':'6'*128,'checkpoint':{'content_digest':'7'*128,'context_digest':'8'*128,'size_bytes':10}}
        work.validate_update_record(captured)
        restored={**captured,'phase':'restore_verified','restore':{'checkpoint_digest':'7'*128,'s1_digest':'6'*128,'closure_digest':'9'*128}}
        work.validate_update_record(restored)
        for key,value in (('restore',None),('s1_digest','0'*128)):
            bad=deepcopy(restored);bad[key]=value
            with self.assertRaises(RuntimeFault):work.validate_update_record(bad)
        with self.assertRaises(RuntimeFault):work.validate_update_record({**blocked,'checkpoint':captured['checkpoint']})
        with self.assertRaises(RuntimeFault):work.validate_update_record({**captured,'restore':restored['restore']})
