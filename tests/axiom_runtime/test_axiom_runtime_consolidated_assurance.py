"""Synthetic local profile fixtures; not real ha deployment/approval evidence."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import yaml
from jsonschema import Draft202012Validator,ValidationError

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'tests'))
import test_axiom_runtime_measured_assurance as mf
from lib.axiom_runtime import consolidated_assurance as service
from lib.axiom_runtime.contracts import RuntimeFault,JobCancelled,canonical_json,digest,repository_identity

AT=mf.AT


def encoded(value):return json.dumps(value,sort_keys=True).encode()


def parent_result(*,full=True):
    inputs,context,_=mf.fixture(full=full)
    return mf.service.assess_measured(inputs,context,verified_at=AT)['measured_result']


def original_bytes(parent,*,verified_at=AT,mutate=None):
    """Every byte is generated synthetic test content, including the two logs."""
    stamp=datetime.fromisoformat(verified_at.replace('Z','+00:00'))
    def at(seconds):return (stamp+timedelta(seconds=seconds)).isoformat().replace('+00:00','Z')
    controls=parent['measured_assessment'];run=controls['run'];counts=controls['observations']['vulnerability_counts']
    runtime={name:'sha256:'+hashlib.sha256(('synthetic-engine-transport-'+name).encode()).hexdigest() for name in ('query-api','neo4j')}
    compose={'services':{'query-api':{'image':'${QUERY_IMAGE:?verified image ID required}','pull_policy':'never','ports':['127.0.0.1:18080:8000'],
        'user':'10001:10001','read_only':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],'networks':['backend']},
        'neo4j':{'image':'${NEO4J_IMAGE:?verified image ID required}','pull_policy':'never','security_opt':['no-new-privileges:true'],'networks':['backend']}},
        'networks':{'backend':{'internal':True}},'volumes':{}}
    approval={'schema_version':'1.0','decision':'approved_for_staging','approved_at':at(-120),
        'approved_by':'synthetic descriptive claimant','approval_basis':'synthetic fixture; not authenticated human authority',
        'risk_context':{'critical_findings':counts['CRITICAL'],'high_findings':counts['HIGH'],'enforcement':'report_only','scope':'staging_only','risk_acceptance':False},
        'subject':{'repository':'joku-dev/ha-CPsWMS','commit':run['commit'],'evidence_run_id':run['id'],'evidence_run_attempt':run['attempt']},
        'target':{'hostname':'synthetic-staging-host','address':'192.0.2.17','environment':'staging'},
        'components':{name:{'runtime_image_id':value} for name,value in runtime.items()}}
    receipt={'schema_version':'1.0.0','evidence_type':'staging_deployment','status':'pass','enforcement':'report_only',
        'context':{'repository':'joku-dev/ha-CPsWMS','commit':run['commit'],'source_run_id':run['id'],'source_attempt':run['attempt'],'environment':'staging'},
        'approval':{'decision':'approved_for_staging','critical_findings_acknowledged':counts['CRITICAL'],'high_findings_acknowledged':counts['HIGH'],'risk_acceptance':False,'record':'deployment-approval.json'},
        'target':{'hostname':'synthetic-staging-host','address':'192.0.2.17','os':'synthetic x86_64','docker_version':'synthetic'},
        'deployment':{'started_at':at(-60),'finished_at':at(-10),'project':'ha-cpswms-staging','api_binding':'127.0.0.1:18080','neo4j_host_port':None},
        'components':{name:{'runtime_image_id':value,'health':'healthy'} for name,value in runtime.items()},
        'tests':{'pass':19,'fail':0,'database_outage_http_status':500,'database_recovery_http_status':200},
        'security_boundaries':{name:True for name in ('query_api_non_root','query_api_read_only_rootfs','capabilities_dropped','no_new_privileges','api_loopback_only','neo4j_not_published','backend_network_internal')},
        'observations':[],'limitations':['synthetic bytes, not real target observations']}
    raw={'checks.txt':''.join('PASS '+label+'\n' for label in service.EXPECTED_CHECKS).encode(),
        'capabilities.json':encoded({'capabilities':[]}), 'simulation-readiness.json':encoded({'readiness_assessments':[]}),
        'what-if-zigbee.json':encoded({'scenario':'synthetic-zigbee','impacted_entities':[]}),
        'query-api.log':b'synthetic query-api log only\n','neo4j.log':b'synthetic neo4j log only\n',
        'health.json':encoded({'status':'ok'}),'health-after-recovery.json':encoded({'status':'ok'}),
        'health-after-api-restart.json':encoded({'status':'ok'}),'health-during-db-outage.json':encoded({'error':'synthetic dependency unavailable','detail':'synthetic'})}
    if mutate is not None:mutate(raw,receipt,approval,compose)
    raw['compose']=yaml.safe_dump(compose).encode();receipt['deployment']['compose_sha256']=hashlib.sha256(raw['compose']).hexdigest()
    raw['deployment-approval.json']=encoded(approval)
    receipt['artifacts']={name:{'sha256':hashlib.sha256(value).hexdigest(),'bytes':len(value)} for name,value in raw.items() if name!='compose'}
    raw['deployment-receipt.json']=encoded(receipt)
    raw['SHA256SUMS']=''.join(hashlib.sha256(raw[name]).hexdigest()+'  '+name+'\n' for name in sorted(raw) if name!='compose').encode()
    return raw


def fixture(*,parent=None,mutate=None,verified_at=AT):
    parent=parent_result() if parent is None else deepcopy(parent);raw=original_bytes(parent,verified_at=verified_at,mutate=mutate)
    repo=repository_identity(parent['repository'])[0];roles={};inputs={}
    for index,(name,value) in enumerate(sorted(raw.items()),1001):
        source={'repository_id':repo,'commit':'a'*40 if name=='compose' else 'b'*40,
            'path':'deployment/staging/compose.yml' if name=='compose' else 'deployment/staging/evidence/synthetic-run-42-attempt-1/'+name,
            'git_blob_sha1':hashlib.sha1(b'blob '+str(len(value)).encode()+b'\0'+value,usedforsecurity=False).hexdigest()}
        facts={'reference':{'profile':'axiom-original-stream-v1','id':f'{index:032x}'},'content_digest':{'algorithm':'sha512','value':hashlib.sha512(value).hexdigest()},
            'sha256':hashlib.sha256(value).hexdigest(),'size_bytes':len(value),'receipt_digest':hashlib.sha512(name.encode()).hexdigest(),
            'verification':{'content':'not_read','signature':'unsigned','provenance':'not_established'},
            'custody':{'origin':'scm_source_acquisition','source_facts':source}}
        roles[name]=facts;inputs[name]=mf.service.OriginalInput(facts,content=value)
    context={'repository':deepcopy(parent['repository']),'measured_source':{'job_id':'job_'+'c'*32,'result_digest':'d'*128,
        'evidence_id':'e'*32,'content_digest':{'algorithm':'sha512','value':'f'*128},'receipt_digest':'8'*128,
        'verification':{'content':'verified','signature':'unsigned'}},'roles':roles,
        'evidence_source':{'kind':'scm_commit','commit':'b'*40,'binding':{'prefix':'deployment/staging/evidence/synthetic-run-42-attempt-1/','repository_id':repo}}}
    return inputs,parent,context,raw


class ConsolidatedAssuranceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.parent=parent_result()

    def case(self,**kwargs):return fixture(parent=self.parent,**kwargs)

    def assess(self,inputs,parent,context,**kwargs):
        binding=service.prepare_consolidation(inputs,parent,context)
        return service.assess_consolidation(inputs,parent,context,expected_binding=binding,verified_at=kwargs.pop('verified_at',AT),**kwargs)['consolidated_result']

    def test_exact14_originals_join16_technical_and16_assurance_without_mutating_parent(self):
        inputs,parent,context,_=self.case();saved=deepcopy(parent);result=self.assess(inputs,parent,context)
        self.assertEqual(saved,result['measured_result']);self.assertEqual(saved,parent)
        self.assertEqual(16,len(result['technical_consolidation']['controls']));self.assertEqual(16,len(result['control_assurance']['controls']))
        controls={row['control_id']:row for row in result['technical_consolidation']['controls']}
        self.assertEqual('measured',controls['DSCB-L1-REQ-013']['assessment']);self.assertEqual('measured',controls['DSCB-L1-REQ-014']['assessment']);self.assertEqual('partial',controls['DSCB-L1-REQ-016']['assessment'])
        assurance={row['control_id']:row for row in result['control_assurance']['controls']}
        self.assertEqual('unverified',assurance['DSCB-L1-REQ-016']['effective_level'])
        self.assertEqual('not_evaluated',assurance['DSCB-L1-REQ-013']['freshness']['result'])
        self.assertEqual('not_evaluated',assurance['DSCB-L1-REQ-014']['provenance'])
        for key in ('official_compliance_result','production_approval','risk_acceptance','governance_acceptance','blocking_authorized'):self.assertFalse(result[key])
        self.assertEqual('technical_candidate',result['confidence']['qualification'])
        self.assertEqual('not_evaluated',next(row for row in result['confidence']['checks'] if row['id']=='build_config_to_runtime_transport_equivalence')['result'])
        self.assertNotEqual(parent['measured_assessment']['observations']['images']['query-api']['image_id'],result['staging_result']['components']['query-api']['runtime_image_id'])

    def test_approval_attempt_actor_and_rich_trust_are_claims_not_authority(self):
        def mutate(raw,receipt,approval,compose):
            approval['approved_by']='synthetic admin claimant';approval['trust']={'effective_level':'attested','replay':'pass'}
            receipt['trust']={'effective_level':'attested'}
        inputs,parent,ctx,_=self.case(mutate=mutate);result=self.assess(inputs,parent,ctx)
        self.assertFalse(result['staging_result']['approval_claims']['actor_authenticated'])
        self.assertEqual('not_evaluated',next(row for row in result['confidence']['checks'] if row['id']=='approval_actor_authority')['result'])
        def omit(raw,receipt,approval,compose):approval['subject'].pop('evidence_run_attempt')
        inputs,parent,ctx,_=self.case(mutate=omit);result=self.assess(inputs,parent,ctx)
        self.assertEqual('not_evaluated',next(row for row in result['confidence']['checks'] if row['id']=='approval_attempt_claim_matches')['result'])

    def test_checksum_consistent_wrong_attempt_target_same_kind_id_counts_or_boundary_fails(self):
        changes=[lambda raw,r,a,c:a['subject'].__setitem__('evidence_run_attempt',2),
            lambda raw,r,a,c:a['target'].__setitem__('address','192.0.2.99'),
            lambda raw,r,a,c:a['components']['query-api'].__setitem__('runtime_image_id','sha256:'+'1'*64),
            lambda raw,r,a,c:r['tests'].__setitem__('pass',20),
            lambda raw,r,a,c:r['context'].__setitem__('source_attempt',True),
            lambda raw,r,a,c:a['risk_context'].__setitem__('high_findings',999),
            lambda raw,r,a,c:r['security_boundaries'].__setitem__('api_loopback_only',False),
            lambda raw,r,a,c:c['services']['query-api'].__setitem__('user','root:root'),
            lambda raw,r,a,c:c['services']['neo4j'].__setitem__('security_opt',['no-new-privileges:false'])]
        for index,change in enumerate(changes):
            inputs,parent,ctx,_=self.case(mutate=change)
            with self.subTest(change=index),self.assertRaises(RuntimeFault):self.assess(inputs,parent,ctx)

    def test_hash_bound_compose_types_and_known_elevation_cannot_claim_static_pass(self):
        changes=[('substring_cap_drop',lambda c:c['services']['query-api'].__setitem__('cap_drop','NOTALL')),
            ('boolean_user',lambda c:c['services']['query-api'].__setitem__('user',False)),
            ('numeric_zero_user',lambda c:c['services']['query-api'].__setitem__('user','00:10001')),
            ('capabilities_readded',lambda c:c['services']['query-api'].__setitem__('cap_add',['ALL'])),
            ('privileged',lambda c:c['services']['query-api'].__setitem__('privileged',True)),
            ('boolean_privileged',lambda c:c['services']['query-api'].__setitem__('privileged','false')),
            ('security_opt_scalar',lambda c:c['services']['query-api'].__setitem__('security_opt','no-new-privileges:true')),
            ('conflicting_security_opt',lambda c:c['services']['query-api'].__setitem__('security_opt',['no-new-privileges:true','no-new-privileges:false'])),
            ('host_network',lambda c:c['services']['query-api'].__setitem__('network_mode','host')),
            ('scalar_ports',lambda c:c['services']['query-api'].__setitem__('ports','127.0.0.1:18080:8000')),
            ('external_internal_network',lambda c:c['networks']['backend'].__setitem__('external',True))]
        for name,change in changes:
            def mutate(raw,receipt,approval,compose):change(compose)
            inputs,parent,ctx,raw=self.case(mutate=mutate)
            receipt=json.loads(raw['deployment-receipt.json'])
            self.assertEqual(hashlib.sha256(raw['compose']).hexdigest(),receipt['deployment']['compose_sha256'])
            self.assertEqual(hashlib.sha512(raw['compose']).hexdigest(),ctx['roles']['compose']['content_digest']['value'])
            with self.subTest(shape=name),self.assertRaisesRegex(RuntimeFault,'consolidated_compose_boundary_conflict'):
                self.assess(inputs,parent,ctx)
        # Supported numeric UID and an explicitly empty cap_add retain the same
        # technical meaning; these are synthetic configurations, not deployments.
        def supported(raw,receipt,approval,compose):
            compose['services']['query-api'].update(user=10001,cap_add=[],privileged=False)
        inputs,parent,ctx,_=self.case(mutate=supported)
        result=self.assess(inputs,parent,ctx)
        self.assertTrue(all(result['staging_result']['compose']['static_boundaries'].values()))
        self.assertEqual(16,len(result['control_assurance']['controls']))

    def test_failed_duplicate_or_missing_runtime_role_cannot_be_hidden_by_receipt_pass(self):
        changes=[lambda raw,r,a,c:raw.__setitem__('checks.txt',raw['checks.txt'].replace(b'PASS ',b'FAIL ',1)),
            lambda raw,r,a,c:raw.__setitem__('checks.txt',raw['checks.txt']+raw['checks.txt'].splitlines()[0]+b'\n'),
            lambda raw,r,a,c:raw.__setitem__('health.json',encoded({'status':'failed'})),
            lambda raw,r,a,c:raw.__setitem__('neo4j.log',b''),
            lambda raw,r,a,c:raw.__setitem__('health-during-db-outage.json',encoded({'error':{'not':'a string'},'detail':'synthetic'})),
            lambda raw,r,a,c:raw.__setitem__('what-if-zigbee.json',encoded({'scenario':['not-a-string'],'impacted_entities':[]}))]
        for index,change in enumerate(changes):
            inputs,parent,ctx,_=self.case(mutate=change)
            with self.subTest(change=index),self.assertRaises(RuntimeFault):self.assess(inputs,parent,ctx)
        inputs,parent,ctx,_=self.case();inputs.pop('query-api.log')
        with self.assertRaises(RuntimeFault):service.prepare_consolidation(inputs,parent,ctx)

    def test_unexpected_or_aliased_refs_and_forged_bytes_are_rejected(self):
        inputs,parent,ctx,_=self.case();left,right=list(inputs)[:2]
        ctx['roles'][right]['reference']=deepcopy(ctx['roles'][left]['reference']);inputs[right]=mf.service.OriginalInput(ctx['roles'][right],content=inputs[right].content)
        with self.assertRaisesRegex(RuntimeFault,'duplicate_original_reference'):service.prepare_consolidation(inputs,parent,ctx)
        inputs,parent,ctx,_=self.case();role='query-api.log';original=inputs[role];inputs[role]=mf.service.OriginalInput(original.receipt_facts,content=b'X'*len(original.content))
        with self.assertRaisesRegex(RuntimeFault,'measured_original_digest_mismatch'):self.assess(inputs,parent,ctx)

    def test_current_time_expiry_future_order_and_naive_time_are_not_capture_fallbacks(self):
        inputs,parent,ctx,_=self.case()
        with self.assertRaisesRegex(RuntimeFault,'staging_stale'):self.assess(inputs,parent,ctx,verified_at='2026-09-24T10:06:00Z')
        def late(raw,r,a,c):a['approved_at']='2026-09-16T10:05:55Z'
        inputs,parent,ctx,_=self.case(mutate=late)
        with self.assertRaisesRegex(RuntimeFault,'timestamp_order_invalid'):self.assess(inputs,parent,ctx)
        inputs,parent,ctx,_=self.case()
        with self.assertRaisesRegex(RuntimeFault,'timestamp_invalid'):self.assess(inputs,parent,ctx,verified_at='2026-09-16T10:06:00')

    def test_runtime_evidence_exact_30m_cutoff_does_not_promote_partial_control(self):
        inputs, parent, ctx, _ = self.case()
        # The synthetic deployment finishes at 10:05:50 UTC.
        for at, expected in [('2026-09-16T10:35:50Z', 'pass'), ('2026-09-16T10:35:50.000001Z', 'fail')]:
            with self.subTest(at=at):
                result = self.assess(inputs, parent, ctx, verified_at=at)
                row = next(item for item in result['control_assurance']['controls']
                           if item['control_id'] == 'DSCB-L1-REQ-016')
                present = next(item for item in row['evidence'] if item['status'] == 'present')
                self.assertEqual(expected, present['freshness']['result'])
                self.assertEqual('partial', row['coverage'])
                self.assertEqual('not_evaluated', row['freshness']['result'])
                self.assertFalse(result['blocking_authorized'])

    def test_prepared_budget_context_and_loaded_registry_drift_are_fail_closed(self):
        inputs,parent,ctx,_=self.case();binding=service.prepare_consolidation(inputs,parent,ctx)
        with self.assertRaisesRegex(RuntimeFault,'binding_changed'):
            service.assess_consolidation(inputs,parent,ctx,expected_binding=binding,verified_at=AT,small_byte_budget=128*1024**2)
        ctx['measured_source']['receipt_digest']='a'*128
        with self.assertRaisesRegex(RuntimeFault,'binding_changed'):
            service.assess_consolidation(inputs,parent,ctx,expected_binding=binding,verified_at=AT)
        inputs,parent,ctx,_=self.case()
        with patch.object(service,'EXPECTED_CHECKS',('unknown_check',)):
            with self.assertRaisesRegex(RuntimeFault,'helper_reload_required'):service.prepare_consolidation(inputs,parent,ctx)

    def test_recovery_dependency_binds_functions_defaults_and_readonly_registry(self):
        from lib.axiom_runtime import recovery
        scanner=service.measured.scanner;name='scripts/lib/axiom_runtime/recovery.py'
        self.assertIn(name,scanner.CODE_FILES);self.assertIn(name,service.measured.CODE_FILES)
        self.assertIn(name,service.CODE_FILES)
        raw=scanner._read(name)
        self.assertTrue(scanner._loaded_matches_source(recovery,raw))
        for old,new in ((b"'recovery_' + code",b"'recovery_changed_' + code"),
                        (b'def fail(code, status=409):',b'def fail(code, status=200):')):
            self.assertIn(old,raw)
            self.assertFalse(scanner._loaded_matches_source(recovery,raw.replace(old,new,1)))
        with patch.object(recovery,'READONLY_ALLOWLIST',recovery.READONLY_ALLOWLIST|{'apply_proposal'}):
            self.assertFalse(scanner._loaded_matches_source(recovery,raw))
        original=scanner._read
        def changed(path):
            value=original(path)
            return value+b'\n# synthetic dependency-drift marker\n' if path==name else value
        with patch.object(scanner,'_read',side_effect=changed):
            for owner in (scanner,service.measured,service):
                with self.subTest(owner=owner.__name__),self.assertRaisesRegex(RuntimeFault,'helper_reload_required'):
                    owner._source_binding(lambda:False)

    def test_compose_alias_allocations_and_metadata_limits_are_bounded(self):
        inputs,parent,ctx,raw=self.case();receipt=json.loads(raw['deployment-receipt.json'])
        alias=b'services: &nodes {query-api: {}, neo4j: {}}\ncopy: *nodes\n'
        receipt['deployment']['compose_sha256']=hashlib.sha256(alias).hexdigest()
        with self.assertRaises((ValueError,RuntimeFault)):
            service._compose_facts(alias,receipt)
        with self.assertRaises(RuntimeFault):
            service._compose_facts(b'X'*(service.MAX_COMPOSE_BYTES+1),receipt)

    def test_cancellation_schema_and_parent_binding_contradictions_are_enforced(self):
        inputs,parent,ctx,_=self.case()
        with self.assertRaises(JobCancelled):service.assess_consolidation(inputs,parent,ctx,verified_at=AT,cancelled=lambda:True)
        result=self.assess(inputs,parent,ctx);result['production_approval']=True
        with self.assertRaises(ValidationError):Draft202012Validator(service._schema()).validate(result)
        parent['technical_fake']=True
        with self.assertRaises(RuntimeFault):service.prepare_consolidation(inputs,parent,ctx)


if __name__=='__main__':unittest.main()
