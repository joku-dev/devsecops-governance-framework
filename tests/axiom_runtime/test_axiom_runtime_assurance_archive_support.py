"""SYNTHETIC genuine Ed25519 archive joins: pure port, not receiver qualification.

The fixture reads an in-memory ZIP to construct expected facts; this is not the
runtime's authenticated archive/receipt/SQL witness/current-reader adapter.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_axiom_runtime_producer_context as fixture
from lib.axiom_runtime import assurance_archive_support as port
from lib.axiom_runtime import producer_context as producer
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled


def sha(value): return hashlib.sha256(value).hexdigest()
def identifier(service, member): return service.replace('-', '_') + '_' + member.replace('.', '_').replace('-', '_')
def opaque(value): return 'axiom-original-stream-v1:' + sha(value.encode())[:32]


class ArchiveSupportTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.ProducerContextTests(); self.f.setUp()
        self.bodies = {}
        for service in port.SERVICES:
            for name in (*port._SUPPORT, *port._PRIMARY_ROLES):
                self.bodies['image-' + service + '/' + name] = ('SYNTHETIC:' + service + ':' + name).encode()
        self.archive = self.zip_bytes(self.bodies)
        context = replace(self.f.context, artifact_sha256=sha(self.archive))
        self.ac = port.ArchiveContext(**{f.name: (context.artifact_sha256 if f.name == 'archive_sha256'
            else getattr(context, f.name)) for f in port.fields(port.ArchiveContext)})
        self.proofs = {}
        for service in port.SERVICES:
            for name, kind in port._PRIMARY_ROLES.items():
                role = 'image-' + service + '/' + name
                subject = producer.SubjectBinding(kind, identifier(service, name), sha(self.bodies[role]), service)
                c = replace(context, subjects=(subject,), assertion_role=producer.ROLE_MEMBERS[kind][0],
                            subject_reference=opaque(role))
                record = self.f.verify(self.f.signed(self.f.envelope(c)), c)
                self.assertTrue(record.admissible)
                policy = producer.evaluate_current_policy(record, authority=self.f.authority(), evaluated_at=fixture.VERIFIED)
                self.proofs[role] = port.PrimaryProof(role, 'job_' + sha(role.encode())[:32],
                    'proof_' + sha(role.encode()), record, policy)

    @staticmethod
    def zip_bytes(bodies):
        target = io.BytesIO()
        with zipfile.ZipFile(target, 'w') as archive:
            for name, body in sorted(bodies.items()):
                archive.writestr(zipfile.ZipInfo(name, (2026, 12, 13, 0, 0, 0)), body)
        return target.getvalue()

    def member(self, name='subject.json', service='ha-sync'):
        role = 'image-' + service + '/' + name
        return port.MemberFacts(role, name, identifier(service, name), sha(self.bodies[role]),
            opaque(role), opaque('SYNTHETIC-whole-ZIP'), self.ac, 'e' * 128)

    def primaries(self, member=None):
        member = member or self.member()
        return tuple(self.proofs[r] for r in port.required_primary_roles(member.role))

    def bind(self, member=None, proofs=None, **kw):
        member = member or self.member()
        return port.bind_member(member, primaries=self.primaries(member) if proofs is None else proofs, **kw)

    def assertResults(self, result, signature, issuer, subject):
        self.assertEqual([(c.id, c.result, c.reason_code) for c in result.checks],
            [(k, v, port.REASON) for k, v in zip(port.CHECK_IDS, (signature, issuer, subject))])

    def with_record(self, proof, *, raw=None, authority=True, context=None):
        c = context or proof.record.context
        record = self.f.verify(raw or self.f.signed(self.f.envelope(c)), c, authority)
        policy = producer.evaluate_current_policy(record, authority=self.f.authority(), evaluated_at=fixture.VERIFIED)
        return replace(proof, record=record, current_policy=policy)

    def test_all_thirty_actual_zip_members_three_or_two_required_primaries(self):
        with zipfile.ZipFile(io.BytesIO(self.archive)) as archive:
            for service in port.SERVICES:
                for name in port._SUPPORT:
                    member = self.member(name, service)
                    self.assertEqual(member.member_sha256, sha(archive.read(member.role)))
                    result = self.bind(member)
                    self.assertResults(result, 'pass', 'pass', 'pass')
                    self.assertEqual(len(result.proofs), 2 if name in ('vulnerabilities.execution.json', 'sbom.execution.json') else 3)
                    self.assertEqual(result.missing_primary_roles, ())
                    self.assertEqual(result.member.archive_context.source_revision, 'a' * 40)
                    self.assertEqual(result.member.archive_context.tested_revision, 'b' * 40)
                    for p in result.proofs:
                        self.assertEqual(p.record, self.proofs[p.role].record)
                        self.assertEqual(len(p.record.checks), 10)
                        self.assertEqual(len(p.current_policy.checks), 6)

    def test_distinct_legacy_semantic_and_raw_group_subject_namespaces_and_all_proofs_and(self):
        from lib.axiom_runtime import assurance_join_mapping as mapping
        import yaml
        support = self.bind(); member = support.member
        model = yaml.safe_load((ROOT/'model/evidence/evidence-trust-model.yaml').read_bytes())
        checks = tuple(mapping.BoundCheck(k,'pass',(member.original_reference,),'independent_base_check') for k in mapping.CHECK_IDS)
        role = mapping.ResolvedRole(member.role,'evaluated_artifact',member.member_sha256,member.original_reference,
            checks,'document_only',raw_v1_subject_id=member.subject_id)
        proof_id = 'proof_'+'d'*64
        legacy = mapping.ResolvedProof(proof_id,member.original_reference,'evaluated_artifact',member.member_sha256,
            tuple(mapping.BoundCheck(k,'pass',(proof_id,),'recorded_legacy_check') for k in mapping.LEGACY_IDS))
        replay = mapping.ResolvedReplay(mapping.BoundCheck('replay_key_unique','pass',('hist_own',),'joined_replay'),True,'hist_own')
        def compose(r=role,p=legacy,attached=support):
            return mapping.compose_role(r,proofs=(p,),replay=replay,model=model,supporting=attached)
        output = compose()
        self.assertEqual(len(output.recorded_checks),6+10*len(support.proofs))
        self.assertEqual(len(output.current_checks),6*len(support.proofs))
        self.assertEqual({c.id:c.result for c in output.checks}['attestation_issuer_trusted'],'not_evaluated')
        self.assertNotEqual(output.effective_level,'attested')
        self.assertEqual(role.subject_id,'evaluated_artifact'); self.assertEqual(role.raw_v1_subject_id,member.subject_id)
        self.assertNotEqual(role.subject_id,role.raw_v1_subject_id)
        for changed in (replace(legacy,subject_id=member.subject_id),replace(legacy,subject_sha256='0'*64),
                replace(legacy,subject_reference='axiom-original-stream-v1:'+'0'*32)):
            with self.assertRaises(RuntimeFault):compose(p=changed)
        for changed in (replace(role,raw_v1_subject_id='other'),replace(role,role='image-ha-sync/other.json'),
                replace(role,subject_sha256='0'*64),replace(role,original_reference='axiom-original-stream-v1:'+'0'*32)):
            with self.assertRaises(RuntimeFault):compose(r=changed)
        with self.assertRaisesRegex(RuntimeFault,'raw_v1_subject_without_support'):compose(attached=None)
        bad = replace(legacy,recorded_checks=tuple(replace(c,result='fail') if c.id=='attestation_signature_valid' else c for c in legacy.recorded_checks))
        self.assertEqual({c.id:c.result for c in compose(p=bad).checks}['attestation_signature_valid'],'fail')

    def test_missing_primaries_and_missing_current_resource_remain_unknown(self):
        self.assertResults(self.bind(proofs=()), 'not_evaluated', 'not_evaluated', 'not_evaluated')
        ps = self.primaries()
        self.assertResults(self.bind(proofs=ps[:1]), 'not_evaluated', 'not_evaluated', 'not_evaluated')
        self.assertResults(self.bind(proofs=(replace(ps[0], current_policy=None), *ps[1:])), 'pass', 'not_evaluated', 'pass')
        unknown = self.with_record(ps[0], authority=None)
        self.assertResults(self.bind(proofs=(unknown, *ps[1:])), 'not_evaluated', 'fail', 'pass')
        # A current policy with no resource is unknown for authority, but its explicit
        # same-key/record checks may still fail; never silently upgrade the chain.
        policy = producer.evaluate_current_policy(ps[0].record, authority=None, evaluated_at=fixture.VERIFIED)
        self.assertResults(self.bind(proofs=(replace(ps[0], current_policy=policy), *ps[1:])), 'pass', 'fail', 'pass')

    def test_current_revocation_and_same_label_replaced_key_preserve_recorded_result(self):
        ps = self.primaries(); before = producer.to_dict(ps[0].record)
        revoked = deepcopy(self.f.resource); revoked['roots'][0]['status'] = 'revoked'
        replacement = fixture.ProducerContextTests(); replacement.setUp()
        for resource in (revoked, replacement.resource):
            policy = producer.evaluate_current_policy(ps[0].record, authority=self.f.authority(resource), evaluated_at=fixture.VERIFIED)
            self.assertFalse(policy.eligible)
            self.assertResults(self.bind(proofs=(replace(ps[0], current_policy=policy), *ps[1:])), 'pass', 'fail', 'pass')
            self.assertEqual(producer.to_dict(ps[0].record), before)

    def test_real_bad_signature_dominates_missing_and_unknown_without_selecting_good_proof(self):
        ps = self.primaries(); c = ps[0].record.context
        signed = json.loads(self.f.signed(self.f.envelope(c)))
        signed['signature'] = 'A' * 86 + '=='
        bad = self.with_record(ps[0], raw=json.dumps(signed).encode())
        self.assertResults(self.bind(proofs=(bad,)), 'fail', 'fail', 'not_evaluated')
        self.assertResults(self.bind(proofs=(bad, *ps[1:])), 'fail', 'fail', 'pass')
        self.assertEqual(bad.record.checks[0].result, 'fail')

    def test_recorded_subject_context_job_and_tested_checks_are_not_inferred_from_matching_metadata(self):
        ps = self.primaries(); c = ps[0].record.context
        mutations = [('ci', 'run_id', '999'), ('ci', 'job_id', '999'),
                     ('tested_checkout', 'commit', 'f' * 40), ('artifact', 'sha256', 'f' * 64)]
        for group, key, value in mutations:
            envelope = self.f.envelope(c); envelope['statement'][group][key] = value
            bad = self.with_record(ps[0], raw=self.f.signed(envelope))
            result = self.bind(proofs=(bad, *ps[1:]))
            self.assertResults(result, 'pass', 'fail', 'fail')

    def test_actual_supporting_member_tamper_changes_archive_identity(self):
        member = self.member(); changed = dict(self.bodies)
        changed[member.role] += b' SYNTHETIC tamper'
        actual = self.zip_bytes(changed)
        self.assertNotEqual(sha(actual), sha(self.archive))
        for role in port.required_primary_roles(member.role): self.assertEqual(changed[role], self.bodies[role])
        actual_member = replace(member, member_sha256=sha(changed[member.role]),
                               archive_context=replace(self.ac, archive_sha256=sha(actual)))
        with self.assertRaises(RuntimeFault): self.bind(actual_member)
        # Unsigned modification of the signed archive digest also fails crypto.
        p = self.primaries()[0]; envelope = json.loads(self.f.signed(self.f.envelope(p.record.context)))
        envelope['statement']['artifact']['sha256'] = sha(actual)
        bad = self.with_record(p, raw=json.dumps(envelope).encode())
        self.assertEqual(bad.record.checks[0].result, 'fail')

    def test_every_archive_field_is_exact_not_casefolded_or_source_tested_aliased(self):
        member = self.member()
        for field in port.fields(port.ArchiveContext):
            value = getattr(self.ac, field.name)
            changed = 3 if field.name == 'run_attempt' else ('f' * len(value) if field.name in
                ('source_revision', 'tested_revision', 'archive_sha256') else
                'git_commit' if field.name == 'checkout_kind' else 'SYNTHETIC-foreign')
            with self.subTest(field=field.name), self.assertRaises(RuntimeFault):
                self.bind(replace(member, archive_context=replace(self.ac, **{field.name: changed})))
        with self.assertRaises(RuntimeFault):
            self.bind(replace(member, archive_context=replace(self.ac, tested_revision=self.ac.source_revision)))

    def test_wrong_service_primary_role_subject_and_extra_duplicate_proofs_refuse(self):
        ps = self.primaries(); foreign = self.primaries(self.member(service='neo4j'))[0]
        variants = ((foreign, *ps[1:]), (replace(ps[0], role=ps[1].role), *ps[1:]),
                    (ps[0], ps[0]), (*ps, ps[0]),
                    (replace(ps[0], proof_id=ps[1].proof_id), *ps[1:]),
                    (replace(ps[0], job_id='101'), *ps[1:]))
        for proofs in variants:
            with self.assertRaises(RuntimeFault): self.bind(proofs=proofs)
        # A correctly signed generic (non-service) primary cannot cover this service.
        kind = port._PRIMARY_ROLES[ps[0].role.split('/')[-1]]
        c = replace(ps[0].record.context, subjects=(producer.SubjectBinding(kind, kind, 'a'*64),))
        with self.assertRaises(RuntimeFault): self.bind(proofs=(self.with_record(ps[0], context=c), *ps[1:]))

    def test_finite_support_catalog_and_member_identity_refs_custody_refuse(self):
        for role in ('image-ha-sync/image.tar', 'image-ha-sync/vulnerabilities.json',
                     'image-other/subject.json', 'source/subject.json', 'staging/subject.json', '../subject.json'):
            with self.assertRaises(RuntimeFault): port.required_primary_roles(role)
        member = self.member()
        for changes in ({'member_name':'image.tar'}, {'subject_id':'foreign'}, {'member_sha256':'x'*64},
                        {'custody_binding_sha512':'0'*127}, {'original_reference':'https://foreign/repo'},
                        {'archive_reference':'../archive'}, {'archive_reference':member.original_reference}):
            with self.assertRaises(RuntimeFault): self.bind(replace(member, **changes))

    def test_strict_roundtrip_and_nested_record_policy_derived_fields_tamper(self):
        original = self.bind(); raw = port.to_dict(original)
        self.assertEqual(port.support_from_dict(raw), original)
        mutations = [lambda x:x.update(trusted=True), lambda x:x.update(record_digest='a'*128),
            lambda x:x['checks'][0].update(result='fail'), lambda x:x['member'].update(member_sha256='f'*64),
            lambda x:x['required_primary_roles'].pop(), lambda x:x['missing_primary_roles'].append('invented'),
            lambda x:x['proofs'].reverse(), lambda x:x['proofs'][0]['record'].update(admissible=False),
            lambda x:x['proofs'][0]['record']['context'].update(unknown=True),
            lambda x:x['proofs'][0]['current_policy'].update(original_record_digest='e'*128),
            lambda x:x['proofs'][0]['current_policy']['checks'][0].update(result='fail')]
        for change in mutations:
            value = deepcopy(raw); change(value)
            with self.assertRaises(RuntimeFault): port.support_from_dict(value)
        raw['proofs'][0]['record']['context']['subjects'][0]['sha256']='f'*64
        self.assertEqual(port.to_dict(original), port.to_dict(self.bind()))

    def test_current_policy_resealed_cross_record_or_inconsistent_eligibility_refuses(self):
        ps = self.primaries(); policy = ps[0].current_policy
        for altered in (replace(policy, original_record_digest=ps[1].record.record_digest),
                        replace(policy, eligible=False)):
            sealed = producer._seal(altered)
            with self.assertRaises(RuntimeFault): self.bind(proofs=(replace(ps[0], current_policy=sealed), *ps[1:]))

    def test_size_depth_nonfinite_safe_integer_bool_and_shape_preflight(self):
        raw = port.to_dict(self.bind())
        bads = [None, [], {**raw, 'unknown':float('nan')}, {**raw, 'unknown':float('inf')},
                {**raw, 'unknown':1<<53}, {**raw, 'unknown':'a'*(port.MAX_BYTES+1)}]
        deep = {}; cur = deep
        for _ in range(34): cur['next']={}; cur=cur['next']
        bads.append({**raw, 'unknown':deep})
        cycle=[]; cycle.append(cycle); bads.append({**raw,'unknown':cycle})
        for value in bads:
            with self.assertRaises(RuntimeFault): port.support_from_dict(value)
        for attempt in (True, 0, 1<<53):
            with self.assertRaises(RuntimeFault): self.bind(replace(self.member(), archive_context=replace(self.ac,run_attempt=attempt)))
        for value in ([*self.primaries()], None, True):
            with self.assertRaises(RuntimeFault): port.bind_member(self.member(), primaries=value)
        # Exact byte ceiling is inclusive; one byte beyond is a typed refusal.
        overhead=len(port._canonical({'x':''}))
        self.assertEqual(len(port._canonical({'x':'a'*(port.MAX_BYTES-overhead)})),port.MAX_BYTES)
        with self.assertRaises(RuntimeFault): port._canonical({'x':'a'*(port.MAX_BYTES-overhead+1)})

    def test_frozen_detached_concurrent_queries_and_no_io_or_current_evaluation(self):
        result = self.bind(); expected=port.to_dict(result)
        with self.assertRaises(FrozenInstanceError): result.member.subject_id='foreign'
        with self.assertRaises(FrozenInstanceError): result.proofs[0].record.admissible=False
        with patch.object(Path,'read_bytes',side_effect=AssertionError('unexpected IO')), \
             patch.object(producer,'verify',side_effect=AssertionError('unexpected crypto')), \
             patch.object(producer,'evaluate_current_policy',side_effect=AssertionError('unexpected current policy')):
            with ThreadPoolExecutor(max_workers=8) as pool:
                rows=list(pool.map(lambda _:port.to_dict(port.support_from_dict(expected)),range(32)))
            self.assertTrue(all(row==expected for row in rows))
            self.assertEqual(port.to_dict(self.bind()), expected)
        rows[0]['member']['subject_id']='foreign'
        self.assertEqual(port.to_dict(result), expected)

    def test_mutable_dataclass_field_substitution_is_not_an_immutable_record(self):
        result = self.bind(); ps = self.primaries()
        for name in ('required_primary_roles', 'proofs', 'missing_primary_roles', 'checks'):
            with self.assertRaises(RuntimeFault):
                port.to_dict(replace(result, **{name:list(getattr(result,name))}))
        variants = (replace(ps[0].record, checks=list(ps[0].record.checks)),
            replace(ps[0].record, context=replace(ps[0].record.context,
                subjects=list(ps[0].record.context.subjects))),
            replace(ps[0].record, context=replace(ps[0].record.context,
                observed_job_ids=list(ps[0].record.context.observed_job_ids))))
        for record in variants:
            with self.assertRaises(RuntimeFault): self.bind(proofs=(replace(ps[0],record=record),*ps[1:]))
        # Aggregate tree admission precedes semantic pruning, including unknown fields.
        with self.assertRaises(RuntimeFault):
            port.support_from_dict({**port.to_dict(result),'unknown':[None]*port.MAX_NODES})

    def test_cancellation_before_during_and_after_chain_has_typed_confirmed_cleanup(self):
        for stop in (1, 2, 4, 5):
            calls=0
            def cancel():
                nonlocal calls
                calls+=1
                return calls==stop
            with self.assertRaises(JobCancelled) as caught: self.bind(check=cancel)
            self.assertTrue(caught.exception.cleanup_confirmed)
        with self.assertRaises(RuntimeFault): self.bind(check=True)


if __name__ == '__main__': unittest.main()
