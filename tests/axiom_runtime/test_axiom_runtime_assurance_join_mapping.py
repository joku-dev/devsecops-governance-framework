"""SYNTHETIC pure mapping contract; real producer signatures/resources, no production authority.

This executes mapping only. Private loader custody, SQL witnesses, native family
connections, authentic resources and installed qualification remain separate.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
from pathlib import Path
import sys
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(Path(__file__).resolve().parent)]
from lib.axiom_runtime import assurance_join_mapping as mapping
from lib.axiom_runtime import producer_context as producer
from lib.axiom_runtime.contracts import RuntimeFault
import test_axiom_runtime_producer_context as _producer_fixture_module


class AssuranceJoinMappingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = _producer_fixture_module.ProducerContextTests(methodName='runTest'); self.fixture.setUp()
        self.model = yaml.safe_load((ROOT/'model/evidence/evidence-trust-model.yaml').read_text())
        self.record = self.fixture.verify()
        self.policy = producer.evaluate_current_policy(self.record, authority=self.fixture.authority(),
                                                       evaluated_at='2026-12-13T10:01:00Z')
        self.role = self.make_role()
        self.proof = self.make_proof()
        self.history = 'axiom-native-assurance-history-v1:hist_'+'1'*64
        self.replay = mapping.ResolvedReplay(mapping.BoundCheck('replay_key_unique','pass',
                                              (self.history,),'complete_history'),True,self.history)

    def make_role(self, record=None, *, name='scan/vulnerabilities.json', subject_role=None, statuses=None):
        record = record or self.record; c=record.context; s=c.subjects[0]
        results={k:('not_evaluated' if k in ('commit_matches_run','artifact_belongs_to_run','replay_key_unique',
                    *mapping.CHECK_IDS[9:]) else 'pass') for k in mapping.CHECK_IDS}
        results.update(statuses or {})
        checks=tuple(mapping.BoundCheck(k,results[k],(c.subject_reference,),'synthetic_base_check') for k in mapping.CHECK_IDS)
        return mapping.ResolvedRole(name,s.subject_id,s.sha256,c.subject_reference,checks,
                                    subject_role or s.role,c.context_reference)

    def make_proof(self, record=None, policy=True, *, tag='a'):
        record=record or self.record
        if policy is True:
            policy=producer.evaluate_current_policy(record,authority=self.fixture.authority(),evaluated_at='2026-12-13T10:01:00Z')
        return mapping.ResolvedProof('proof_'+tag*64,record.context.subject_reference,
            record.context.subjects[0].subject_id,record.context.subjects[0].sha256,
            tuple(mapping.BoundCheck(c.id,c.result,('proof_'+tag*64,),'synthetic_recorded_check') for c in record.checks),record,policy)

    def compose(self, role=None, proofs=None, replay=None, model=None):
        return mapping.compose_role(role or self.role,proofs=(self.proof,) if proofs is None else proofs,
                    replay=replay or self.replay,model=self.model if model is None else model)

    def results(self, row):return {c.id:c.result for c in row.checks}

    def test_real_signature_exact_context_and_current_resource_all_actual_v1_prerequisites(self):
        self.assertTrue(self.record.admissible);self.assertTrue(self.policy.eligible)
        row=self.compose();self.assertEqual(row.effective_level,'attested')
        self.assertEqual(set(self.results(row).values()),{'pass'})
        self.assertEqual(len(row.recorded_checks),10);self.assertEqual(len(row.current_checks),6)
        self.assertEqual(row.proof_metadata[0].tested_revision_basis,'provider_observed')
        self.assertFalse(row.proof_metadata[0].signing_time_authenticated)
        self.assertEqual(row.proof_metadata[0].record_digest,self.record.record_digest)
        self.assertNotEqual(self.record.context.source_revision,self.record.context.tested_revision)

    def test_missing_proof_cannot_inherit_issuer_or_signed_context_from_flags(self):
        row=self.compose(proofs=())
        self.assertEqual(row.effective_level,'integrity_verified')
        for k in mapping.CHECK_IDS[9:]:self.assertEqual(self.results(row)[k],'not_evaluated')
        # Even private base passes cannot turn missing joined attestation into verified proof.
        base=replace(self.role,base_checks=tuple(replace(c,result='pass') for c in self.role.base_checks))
        self.assertEqual(self.results(self.compose(base,proofs=()))['attestation_issuer_trusted'],'not_evaluated')

    def test_base_fail_is_never_hidden_and_nonjoin_unknown_not_upgraded(self):
        for k in mapping.CHECK_IDS:
            with self.subTest(check=k):
                role=replace(self.role,base_checks=tuple(replace(c,result='fail') if c.id==k else c for c in self.role.base_checks))
                self.assertEqual(self.results(self.compose(role))[k],'fail')
        for k in ('producer_run_resolved','baseline_ref_resolved','freshness_evaluated','custody_recorded'):
            role=replace(self.role,base_checks=tuple(replace(c,result='not_evaluated') if c.id==k else c for c in self.role.base_checks))
            self.assertEqual(self.results(self.compose(role))[k],'not_evaluated')
            self.assertEqual(self.compose(role).effective_level,'integrity_verified')

    def test_current_revocation_and_key_replacement_downgrade_without_rewriting_history(self):
        original=producer.to_dict(self.record)
        for mode in ('revoked','replacement','missing','future'):
            resource=deepcopy(self.fixture.resource)
            if mode=='revoked':resource['roots'][0]['status']='revoked'
            if mode=='replacement':
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
                resource['roots'][0]['public_key_pem']=Ed25519PrivateKey.generate().public_key().public_bytes(
                    serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
            if mode=='future':resource['roots'][0]['valid_from']='2027-01-01T00:00:00Z'
            policy=producer.evaluate_current_policy(self.record,authority=None if mode=='missing' else self.fixture.authority(resource),
                                                     evaluated_at='2026-12-13T10:01:00Z')
            row=self.compose(proofs=(replace(self.proof,current_policy=policy),))
            self.assertEqual(row.effective_level,'provenance_verified')
            self.assertEqual(self.results(row)['attestation_issuer_trusted'],'fail')
            self.assertTrue(any(c.result!='pass' for c in row.current_checks))
            self.assertTrue(all(c.result=='pass' for c in row.recorded_checks))
        self.assertEqual(producer.to_dict(self.record),original)

    def test_missing_authority_and_missing_current_policy_remain_visible_unknowns(self):
        unknown=self.fixture.verify(authority=None)
        row=self.compose(self.make_role(unknown),proofs=(self.make_proof(unknown,policy=None),))
        self.assertEqual(row.effective_level,'integrity_verified')
        self.assertIn('not_evaluated',{c.result for c in row.recorded_checks})
        self.assertEqual(self.results(row)['attestation_issuer_trusted'],'not_evaluated')
        self.assertEqual(self.compose(proofs=(replace(self.proof,current_policy=None),)).effective_level,'provenance_verified')

    def test_wrong_original_digest_subject_context_role_and_mutated_record_refuse(self):
        candidates=[replace(self.proof,subject_reference='axiom-original-stream-v1:'+'0'*32),
                    replace(self.proof,subject_sha256='0'*64),replace(self.proof,subject_id='other'),
                    replace(self.proof,producer_record=replace(self.record,record_digest='0'*128)),
                    replace(self.proof,recorded_checks=tuple(replace(c,result='fail') if c.id=='signature_valid' else c for c in self.proof.recorded_checks)),
                    replace(self.proof,current_policy=replace(self.policy,original_record_digest='0'*128)),
                    replace(self.proof,current_policy=replace(self.policy,eligible=False))]
        for proof in candidates:
            with self.subTest(proof=proof.proof_id):
                with self.assertRaises(RuntimeFault):self.compose(proofs=(proof,))
        for role in (replace(self.role,subject_role='sbom_document'),replace(self.role,subject_role='document_only'),
                     replace(self.role,context_reference=None),replace(self.role,context_reference='axiom-evidence-v1:'+'0'*32)):
            with self.assertRaises(RuntimeFault):self.compose(role)

    def test_partial_history_never_becomes_pass_and_conflict_is_never_hidden(self):
        partial=replace(self.replay,coverage_complete=False)
        row=self.compose(replay=partial)
        self.assertEqual(self.results(row)['replay_key_unique'],'not_evaluated')
        self.assertEqual(row.effective_level,'integrity_verified')
        bad=replace(partial,check=replace(partial.check,result='fail'))
        self.assertEqual(self.results(self.compose(replay=bad))['replay_key_unique'],'fail')
        # Physical duplicate/new flags are not accepted as replay status.
        with self.assertRaises(RuntimeFault):self.compose(replay=replace(self.replay,check=replace(self.replay.check,result='new')))

    def test_all_matching_proofs_and_no_passing_proof_selection(self):
        resource=deepcopy(self.fixture.resource);resource['roots'][0]['status']='revoked'
        bad=producer.evaluate_current_policy(self.record,authority=self.fixture.authority(resource),evaluated_at='2026-12-13T10:01:00Z')
        second=replace(self.proof,proof_id='proof_'+'b'*64,current_policy=bad,
                       recorded_checks=tuple(replace(c,evidence_refs=('proof_'+'b'*64,)) for c in self.proof.recorded_checks))
        row=self.compose(proofs=(self.proof,second))
        self.assertEqual(row.effective_level,'provenance_verified');self.assertEqual(len(row.current_checks),12)
        self.assertEqual(self.results(row)['attestation_issuer_trusted'],'fail')
        with self.assertRaises(RuntimeFault):self.compose(proofs=(self.proof,self.proof))

    def test_signed_scoped_assertion_basis_never_relabelled_provider_observation(self):
        context=replace(self.fixture.context,provider_tested_revision=None,artifact_job_id=None)
        record=self.fixture.verify(context=context)
        row=self.compose(self.make_role(record),proofs=(self.make_proof(record),))
        self.assertEqual(row.effective_level,'attested')
        self.assertEqual(row.proof_metadata[0].tested_revision_basis,'signed_scoped_assertion')
        self.assertEqual(row.proof_metadata[0].artifact_job_association,'signed_scoped_assertion')

    def test_scoped_only_provenance_requires_current_issuer_but_observed_base_is_independent(self):
        context = replace(self.fixture.context, provider_tested_revision=None, artifact_job_id=None)
        record = self.fixture.verify(context=context)
        original = producer.to_dict(record)
        resource = deepcopy(self.fixture.resource); resource['roots'][0]['status'] = 'revoked'
        for authority in (None, self.fixture.authority(resource)):
            policy = producer.evaluate_current_policy(record, authority=authority, evaluated_at='2026-12-13T10:01:00Z')
            proof = self.make_proof(record, policy=policy)
            row = self.compose(self.make_role(record), proofs=(proof,))
            self.assertEqual(self.results(row)['commit_matches_run'], 'not_evaluated')
            self.assertEqual(self.results(row)['artifact_belongs_to_run'], 'not_evaluated')
            self.assertEqual(row.effective_level, 'integrity_verified')
            self.assertTrue(all(c.result == 'pass' for c in row.recorded_checks))
            self.assertTrue(any(c.result != 'pass' for c in row.current_checks))
            observed = self.make_role(record, statuses={'commit_matches_run': 'pass', 'artifact_belongs_to_run': 'pass'})
            independent = self.compose(observed, proofs=(proof,))
            self.assertEqual(self.results(independent)['commit_matches_run'], 'pass')
            self.assertEqual(self.results(independent)['artifact_belongs_to_run'], 'pass')
            self.assertEqual(independent.effective_level, 'provenance_verified')
        # Re-evaluating current action policy never rewrites the recorded proof.
        self.assertEqual(producer.to_dict(record), original)
        missing = self.compose(self.make_role(record), proofs=(self.make_proof(record, policy=None),))
        self.assertEqual(missing.effective_level, 'integrity_verified')

    def test_pilot_root_and_document_byte_signature_never_transfer_execution_or_production_issuer(self):
        # These are explicit synthetic post-verification legacy facts, not root authority.
        legacy=mapping.ResolvedProof('proof_'+'c'*64,self.role.original_reference,self.role.subject_id,self.role.subject_sha256,
            tuple(mapping.BoundCheck(k,'pass',('proof_'+'c'*64,),'synthetic_legacy_fact') for k in mapping.LEGACY_IDS))
        role=replace(self.role,subject_role='document_only',context_reference=None,
            base_checks=tuple(replace(c,result='pass') if c.id in ('commit_matches_run','artifact_belongs_to_run') else c for c in self.role.base_checks))
        row=self.compose(role,proofs=(legacy,))
        self.assertEqual(row.effective_level,'provenance_verified')
        self.assertEqual(self.results(row)['attestation_issuer_trusted'],'not_evaluated')
        self.assertEqual(row.proof_metadata[0].tested_revision_basis,'not_evaluated')
        with self.assertRaises(RuntimeFault):self.compose(role,proofs=(self.proof,))

    def test_five_images_and_extra_dependency_all_contribute_without_transfer(self):
        rows=[]
        for i,service in enumerate(producer.SERVICES):
            identifier=service.replace('-','_')+'_image_tar'
            context=replace(self.fixture.context,assertion_role='build_execution',
                subjects=(producer.SubjectBinding('evaluated_artifact',identifier,hashlib.sha256(self.fixture.subject).hexdigest(),service),),
                subject_reference='axiom-original-stream-v1:'+str(i+1)*32)
            record=self.fixture.verify(self.fixture.signed(self.fixture.envelope(context)),context=context)
            role=self.make_role(record,name='image/'+service)
            rows.append(self.compose(role,proofs=(self.make_proof(record,tag=str(i+1)),)))
        evidence=mapping.compose_evidence(tuple(rows),required_roles=tuple(r.role for r in rows),model=self.model)
        self.assertEqual(evidence.effective_level,'attested')
        dependency=self.compose(replace(self.role,role='dependency/report.json',subject_role='document_only'),proofs=())
        mixed=mapping.compose_evidence((*rows,dependency),required_roles=(*(r.role for r in rows),dependency.role),model=self.model)
        self.assertEqual(mixed.effective_level,'integrity_verified')
        self.assertEqual(len(mixed.roles),6)
        for candidates,required in [(tuple(rows[:-1]),tuple(r.role for r in rows)),
                ((*rows,rows[0]),tuple(r.role for r in rows)+('extra',)),(tuple(rows),tuple(r.role for r in rows[:-1])+('foreign',))]:
            with self.assertRaises(RuntimeFault):mapping.compose_evidence(candidates,required_roles=required,model=self.model)

    def test_same_bytes_different_original_receipt_and_role_are_not_aliased(self):
        other=replace(self.role,role='staging/approval.json',original_reference='axiom-original-stream-v1:'+'9'*32,
            base_checks=tuple(replace(c,evidence_refs=('axiom-original-stream-v1:'+'9'*32,)) for c in self.role.base_checks))
        with self.assertRaises(RuntimeFault):self.compose(other)

    def test_model_prerequisites_exact_and_malformed_checks_never_silently_drop(self):
        for modify in ('weaker','order','duplicate','rank','nan','depth'):
            model=deepcopy(self.model)
            if modify=='weaker':model['trust_levels'][3]['required_checks']=[]
            if modify=='order':model['verification_checks'].reverse()
            if modify=='duplicate':model['verification_checks'][1]=model['verification_checks'][0]
            if modify=='rank':model['trust_levels'][1]['rank']=True
            if modify=='nan':model['bad']=float('nan')
            if modify=='depth':
                value=[]
                for _ in range(34):value=[value]
                model['bad']=value
            with self.assertRaises(RuntimeFault):self.compose(model=model)
        for checks in (self.role.base_checks[:-1],(*self.role.base_checks,self.role.base_checks[0]),
                       tuple(replace(c,result='unknown') if c.id=='content_digest_verified' else c for c in self.role.base_checks),
                       tuple(replace(c,evidence_refs=('https://foreign.example/actor',)) if c.id=='content_digest_verified' else c for c in self.role.base_checks)):
            with self.assertRaises(RuntimeFault):self.compose(replace(self.role,base_checks=checks))

    def test_public_projection_detached_immutable_no_foreign_kernel_or_authority_details(self):
        role=self.compose();evidence=mapping.compose_evidence((role,),required_roles=(role.role,),model=self.model)
        public=mapping.to_dict(evidence);encoded=json.dumps(public)
        for forbidden in ('public_key_pem','related_replay_keys','repository_path','SYNTHETIC/producer',
                          'workflow_id','binding_sha512','authority_resource_sha512','signed_issued_at'):
            self.assertNotIn(forbidden,encoded)
        public['roles'][0]['checks'][0]['result']='fail'
        self.assertEqual(role.checks[0].result,'pass')
        with self.assertRaises(FrozenInstanceError):role.effective_level='unverified'
        with self.assertRaises(RuntimeFault):mapping.compose_evidence((replace(role,effective_level='unverified'),),required_roles=(role.role,),model=self.model)
        partial=self.compose(replay=replace(self.replay,coverage_complete=False))
        replay=next(c for c in mapping.to_dict(partial)['checks'] if c['id']=='replay_key_unique')
        self.assertEqual(replay['evidence_refs'],[])

    def test_genuine_foreign_context_bad_signature_and_scope_remain_failed_diagnostics(self):
        for kind in ('foreign_context','bad_signature','foreign_scope'):
            envelope=self.fixture.envelope(); authority=self.fixture.authority()
            if kind=='foreign_context': envelope['statement']['ci']['run_id']='999'
            raw=self.fixture.signed(envelope)
            if kind=='bad_signature':
                value=json.loads(raw);value['signature']='A'*86+'=='
                raw=json.dumps(value).encode()
            if kind=='foreign_scope':
                resource=deepcopy(self.fixture.resource)
                resource['roots'][0]['scopes'][0]['repository_path']='SYNTHETIC/foreign'
                authority=self.fixture.authority(resource)
            record=producer.verify(raw,context=self.fixture.context,authority=authority,evaluated_at='2026-12-13T10:01:00Z')
            self.assertFalse(record.admissible)
            policy=producer.evaluate_current_policy(record,authority=authority,evaluated_at='2026-12-13T10:01:00Z')
            row=self.compose(self.make_role(record),proofs=(self.make_proof(record,policy=policy),))
            self.assertEqual(row.effective_level,'integrity_verified')
            self.assertIn('fail',{c.result for c in row.recorded_checks})
            self.assertEqual(self.results(row)['attestation_issuer_trusted'],'fail')

    def test_projection_refuses_forged_nested_fields_and_preserves_owned_context_reference(self):
        row=self.compose()
        bad_values=[replace(row,recorded_checks=(mapping.BoundCheck('foreign','pass',('https://foreign/actor',),'foreign'),)),
                    replace(row,current_checks=(mapping.BoundCheck(self.proof.proof_id+':authority_known','pass',(), 'partial'),)),
                    replace(row,proof_metadata=(replace(row.proof_metadata[0],tested_revision_basis='provider_assumed'),)),
                    replace(row,proof_ids=(['not_hashable'],)),
                    replace(row,checks=tuple(replace(c,evidence_refs=('foreign_opaque_ref',)) if c.id=='content_digest_verified' else c for c in row.checks))]
        for bad in bad_values:
            with self.assertRaises(RuntimeFault):mapping.to_dict(bad)
        context_checks=tuple(replace(c,evidence_refs=(self.role.context_reference,)) for c in self.role.base_checks)
        context_row=self.compose(replace(self.role,base_checks=context_checks))
        evidence=mapping.compose_evidence((context_row,),required_roles=(context_row.role,),model=self.model)
        self.assertIn(self.role.context_reference,mapping.to_dict(evidence)['references'])
        with self.assertRaises(RuntimeFault):mapping.to_dict(replace(evidence,references=('foreign_opaque_ref',)))
        with self.assertRaises(RuntimeFault):self.compose(replace(self.role,base_checks=tuple(replace(c,evidence_refs=(['bad'],)) if c.id=='content_digest_verified' else c for c in self.role.base_checks)))

    def test_current_policy_resealed_structural_nonsense_does_not_count_as_authority(self):
        # Recomputable digests alone are not authorization. Private typed input
        # must still satisfy finite record consistency before loader authority.
        from dataclasses import asdict
        for candidate in (replace(self.policy,evaluated_at='not-a-time'),
                          replace(self.policy,evaluated_at='2026-12-13T10:01:00'),
                          replace(self.policy,authority_reference=None,authority_resource_sha512=None),
                          replace(self.policy,evaluated_at='2026-12-13T09:00:00Z')):
            raw=asdict(candidate);raw.pop('record_digest')
            digest=hashlib.sha512(json.dumps(raw,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
            with self.assertRaises(RuntimeFault):self.compose(proofs=(replace(self.proof,current_policy=replace(candidate,record_digest=digest)),))

    def test_concurrent_pure_composition_is_deterministic_and_does_not_mutate_inputs(self):
        before=deepcopy(self.model);record=producer.to_dict(self.record)
        with ThreadPoolExecutor(max_workers=8) as pool:
            values=list(pool.map(lambda _:mapping.to_dict(self.compose()),range(32)))
        self.assertTrue(all(v==values[0] for v in values))
        self.assertEqual(self.model,before);self.assertEqual(producer.to_dict(self.record),record)
