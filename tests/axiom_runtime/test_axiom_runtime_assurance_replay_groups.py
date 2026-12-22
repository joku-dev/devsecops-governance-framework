"""Actual shared aggregate normalizer and separate-domain storage semantics.

Storage fixtures below qualify the finite classifier/SQL port, not the mandatory
receiving child validator or producer-authority bridge. The actual family case
uses real originals/facts/workers and preserves every raw35-subject group.
"""
from copy import deepcopy
import hashlib
import json
import unittest
import test_axiom_runtime_assurance_history as storage
import test_axiom_runtime_measured_jobs as fixture
from lib.axiom_runtime import assurance_history as history, assurance_replay_groups as groups
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json


class ActualAggregateGroups(unittest.TestCase):
    def test_actual105_originals_preserve_two_shared35_groups_and60_individual_edges(self):
        case=fixture.MeasuredJobsTests(methodName='runTest');case.setUp()
        try:
            request=case.captured(full=True)
            job=case.run_job('assess_measured',request)
            from lib.axiom_runtime import measured_jobs as measured, provider_fact_jobs
            _,context,_=measured._load(case.app,case.repo,request,lambda:False)
            _,_,observed,_=measured._fact_parent(case.app,case.repo,request['run_facts_job_id'],provider_fact_jobs.CI_KIND,lambda:False,read=True)
            base=job['result']['assessment']
            captured,members,originals,gaps=groups.groups_for_result(job,base,context['roles'],provider_original=observed)
            self.assertEqual(len(captured),2)
            self.assertEqual(sorted(len(c['trust']['capture']['subjects']) for c in captured.values()),[35,35])
            all_members=set().union(*(set(row) for row in members.values()));self.assertEqual(len(all_members),45)
            self.assertEqual(len(set.intersection(*(set(row) for row in members.values()))),25)
            self.assertEqual(tuple(json.loads(raw)['trust'] for raw in originals),tuple(c['trust'] for c in captured.values()))
            self.assertFalse(any(c['reserve_eligible'] for c in captured.values()))
            extra={role:value for role,value in context['roles'].items() if role not in all_members}
            self.assertEqual(len(extra),60)
            self.assertIn('runtime/runtime-tests.execution.json',extra)
            self.assertIn('source/ruff.execution.json',extra)
            claim,descriptor=groups.composite(job,extra,revision=case.app.jobs.get(request['source_job_id'])['result']['source_facts']['commit'])
            history._claim(claim)
            self.assertFalse(claim['reserve_eligible']);self.assertEqual(claim['domain'],'native_composite_inputs')
            body=json.loads(descriptor);self.assertEqual(len(body['members']),60)
            self.assertEqual(body['native_job']['id'],job['id'])
            self.assertEqual(claim['trust']['capture']['source']['artifact_digest'],hashlib.sha256(descriptor).hexdigest())
            scm=next(row for row in body['members'] if row['role']=='repository/quality/traceability.json')
            self.assertEqual(scm['acquisition']['origin'],'scm_source_acquisition')
            self.assertNotIn('ci',scm['acquisition'])
            self.assertGreater(len({row['acquisition'].get('artifact',{}).get('name') for row in body['members']}),2)
            altered=deepcopy(context['roles']);changed=next(iter(all_members));altered[changed]['sha256']='f'*64
            with self.assertRaisesRegex(RuntimeFault,'group_subject_original_mismatch'):
                groups.groups_for_result(job,base,altered,provider_original=observed)
        finally:case.doCleanups()


class FiniteGroupStorage(unittest.TestCase):
    setUp=storage.SQLiteAssuranceHistoryTests.setUp
    application=storage.SQLiteAssuranceHistoryTests.application
    submit=storage.SQLiteAssuranceHistoryTests.submit
    publish=storage.SQLiteAssuranceHistoryTests.publish

    def candidate(self,**changes):
        claim=storage.claim(**changes)
        claim.update(profile=groups.CI_PROFILE,category='ci_v1_aggregate',replay_protocol=groups.PROTOCOL)
        claim['group_reference']=groups.reference(claim['category'],claim['domain'],claim['trust'])
        return history._claim(claim)

    def test_authenticated_scope_port_keeps_opaque_and_old_gaps_global(self):
        candidate=self.candidate()
        reference=groups.reference('native_composite_inputs','native_composite_inputs',candidate['trust'])
        scoped=groups.scoped_gap('native_composite_inputs',reference,'no_supported_v1_execution_group')
        payload=storage.capture_payload();payload['gaps']=[scoped];payload['replay_context_complete']=False
        item,result=self.publish(payload);self.assertEqual(result['state'],'succeeded')
        decision=history.assess_replay(candidate,history.read_view(self.app),item['id'])
        self.assertEqual(decision['check']['result'],'pass');self.assertEqual(decision['coverage_gaps'],[])
        self.assertEqual(decision['reservation_policy'],groups.RESERVATION)
        for gap in ('opaque_legacy25',{'profile':'unknown-scope','reason':'opaque'},groups.scoped_gap('ci_v1_aggregate',candidate['group_reference'],'independent_member_ci_context_unavailable')):
            self.assertTrue(groups.gap_applies(gap,candidate))
        with self.assertRaisesRegex(RuntimeFault,'gap_scope_invalid'):
            groups.gap_applies({**scoped,'reason':'skip_missing_proof'},candidate)
        unknown=self.candidate();unknown['gaps']=['opaque_legacy25'];unknown['context_status']='incomplete';unknown['reserve_eligible']=False
        self.assertEqual(history.assess_replay(unknown,history.read_view(self.app),item['id'])['check']['result'],'not_evaluated')

    def test_known_conflict_dominates_unknown_and_exact_raw_idempotence_survives(self):
        prior=self.candidate(status='verified');payload=storage.capture_payload([prior]);payload['gaps']=['opaque_legacy25'];payload['replay_context_complete']=False
        item,result=self.publish(payload);self.assertEqual(result['state'],'succeeded')
        duplicate=history.assess_replay(prior,history.read_view(self.app),item['id'])
        self.assertEqual(duplicate['v1_check']['result'],'pass')
        self.assertIn('intake is idempotent',duplicate['v1_check']['reason'])
        self.assertEqual(duplicate['check']['result'],'not_evaluated')
        conflict=history.assess_replay(self.candidate(subject='f'*64),history.read_view(self.app),item['id'])
        self.assertEqual(conflict['check']['result'],'fail');self.assertTrue(conflict['coverage_gaps'])

    def test_composite_never_reserves_or_enters_ci_priors(self):
        job={'id':'job_'+'1'*32,'kind':'assess_measured','repository_id':self.repo,'attempt':1}
        facts={'source/tests.execution.json':{'reference':{'profile':'axiom-original-stream-v1','id':'2'*32},'sha256':'b'*64,'custody':{'origin':'SYN-port-only'}}}
        composite,_=groups.composite(job,facts,revision='a'*40)
        item,result=self.publish(storage.capture_payload([composite]));self.assertEqual(result['state'],'succeeded')
        ci=self.candidate();decision=history.assess_replay(ci,history.read_view(self.app),item['id'])
        self.assertEqual(decision['check']['result'],'pass');self.assertIsNone(decision['first_reference'])
        self.assertEqual(history.assess_replay(composite,history.read_view(self.app),item['id'])['reservation_eligible'],False)
        with self.assertRaisesRegex(RuntimeFault,'group_claim_invalid'):
            history._claim({**composite,'reserve_eligible':True,'context_status':'verified'})
        with self.assertRaisesRegex(RuntimeFault,'group_claim_invalid'):
            history._claim({**ci,'group_reference':'grp_'+'0'*64})

    def test_archive_prefix_is_preserved_in_raw_context_not_normalized(self):
        prior=self.candidate(artifact='sha256:'+'c'*64)
        item,result=self.publish(storage.capture_payload([prior]));self.assertEqual(result['state'],'succeeded')
        decision=history.assess_replay(prior,history.read_view(self.app),item['id'])
        self.assertEqual(decision['v1_check']['result'],'pass')
        self.assertEqual(history.replay_context(prior['trust'])['artifact_digest'],'sha256:'+'c'*64)
