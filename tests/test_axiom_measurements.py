"""SYNTHETIC measurement qualification; no real provider or product acceptance."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from scripts.lib.axiom_measurements.core import Store, canonical, digest, now, source_context, validate_baseline
from scripts.lib.axiom_measurements.capture import Capture, run_process
from scripts.lib.axiom_measurements.usage import Normalizer

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT/'measurements/axiom-v2.1/baseline/AXIOM_V2_1_Messbaseline_v1_0_2026-12-12.json'
SHA = '27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045'
TREE = '0987bb6698c418f8cfff0c6fad242814425758bd'


class MeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_text())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-measurement-SYNTHETIC-')
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.store = Store(self.folder/'ledger.sqlite3')
        self.start = datetime.now(timezone.utc) - timedelta(days=15)
        self.store.initialize(self.baseline, {'window_start':self.start.isoformat(), 'synthetic':True,
            'entry_points':['SYNTHETIC tests only'], 'exclusions':['all real project usage']})

    def context(self, name='capture'):
        return {'capture_id':name, 'execution_id':name, 'overhead_reason':'SYNTHETIC_shared_review',
                'started_at':now(), 'synthetic':True}

    def usage(self, name='c', unit='t', **counters):
        return Normalizer(self.context(name)).accept(json.dumps({'type':'turn.completed','turn_id':unit,
            'usage':{'input_tokens':10,'cached_input_tokens':2,'output_tokens':3,**counters}}))

    def receipt(self, c=1, **change):
        return {'evidence_id':'SYNTHETIC-E'+str(c), 'outcome_id':'AX21-O01', 'criterion_id':'AX21-O01-C'+str(c),
                'profile':'local','result':'pass','observed_at':(self.start+timedelta(days=1)).isoformat(),
                'actual_tested_sha':SHA,'tested_tree':TREE,'applies_to_sha':SHA,
                'environment':{'platform':'test','auth_mode':'simulated','test_scope':'controlled'},
                'source_ref':'synthetic://fixture/criterion-'+str(c),'applicability_basis':'SYNTHETIC exact source',
                'execution_id':'SYNTHETIC-execution','change_kind':'execution','synthetic':True,**change}

    def event(self, kind, i=0, **change):
        return {'event_id':'SYNTHETIC-event-'+str(i),'outcome_id':'AX21-O01','episode_id':'SYNTHETIC-episode',
                'kind':kind,'occurred_at':(self.start+timedelta(days=2,minutes=i)).isoformat(),
                'source_ref':'synthetic://fixture/work','execution_id':'SYNTHETIC-execution','regime_id':'SYNTHETIC-regime',
                'actor_kind':'test','started_at':None,'first_observed_at':self.start.isoformat(),
                'profile':'local','synthetic':True,**({'verification_origin':'new_work'} if kind=='technically_verified' else {}),**change}

    def test_cli_reports_its_own_validation_scope_without_rewriting_history(self):
        """SYNTHETIC checkpoint; external skill presence is not recorder evidence."""
        baseline_before = BASELINE.read_bytes()
        installation_path = ROOT / 'measurements/axiom-v2.1/installation.json'
        installation_before = installation_path.read_bytes()

        def cli(*args):
            completed = subprocess.run(
                [sys.executable, str(ROOT / 'scripts/axiom_measurements.py'),
                 '--store', str(self.store.path), *args],
                cwd=ROOT, capture_output=True, text=True, check=True)
            return json.loads(completed.stdout)

        inputs = self.folder / 'inputs'
        result = cli('profile-inputs', '--output-dir', str(inputs))
        self.assertEqual(result['original_skill_validation'], 'not_run_by_project_recorder')
        for profile in ('local', 'full'):
            data = json.loads((inputs / (profile + '.json')).read_text())
            self.assertEqual(data['original_skill_validation'], 'not_run_by_project_recorder')
            self.assertEqual(data['baseline_id'], self.baseline['baseline_id'])
            self.assertEqual(len(data['original_outcome_ids']), 32)
        result = cli('checkpoint', '--id', 'SYNTHETIC-recorder-scope',
                     '--cutoff', now())
        self.assertEqual(result['original_skill_validation'], 'not_run_by_project_recorder')
        self.assertEqual(set(result['snapshots']), {'local', 'full'})
        for path in result['snapshots'].values():
            self.assertTrue(Path(path).is_file())
        probe = self.folder / 'SYNTHETIC-probe'
        subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/qualify_axiom_measurements.py'),
                        '--output', str(probe)], cwd=ROOT, capture_output=True,
                       text=True, check=True, timeout=120)
        qualification = json.loads((probe / 'qualification.json').read_text())
        self.assertEqual(qualification['original_skill_validation'], 'not_run_by_project_recorder')
        self.assertTrue(qualification['synthetic_fixture'])
        self.assertEqual(qualification['real_model_calls'], 0)
        self.assertIn(124, [step['actual_exit'] for step in qualification['cli_steps']])
        self.assertEqual(BASELINE.read_bytes(), baseline_before)
        self.assertEqual(installation_path.read_bytes(), installation_before)

    def test_baseline_ids_profiles_inventory_and_frozen_weights(self):
        validate_baseline(self.baseline)
        self.assertEqual(len(self.baseline['outcomes']),32)
        changed = deepcopy(self.baseline); changed['outcomes'][0]['weight']=2
        with self.assertRaises(ValueError):validate_baseline(changed)
        changed = deepcopy(self.baseline); changed['criterion_assessments']['AX21-O01-C1']['evidence_ids']=['orphan']
        with self.assertRaises(ValueError):validate_baseline(changed)
        changed = deepcopy(self.baseline); changed['outcomes'][0]['title']='different scope'
        with self.assertRaises(ValueError):self.store.initialize(changed, {})

    def test_local_reverification_orders_nullable_attempts_by_observation(self):
        older = (self.start + timedelta(days=1)).isoformat()
        newer = (self.start + timedelta(days=2)).isoformat()
        self.store.evidence(self.receipt(run_id=None, run_attempt=None, observed_at=older))
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-new', run_id=None, run_attempt=None,
                                         observed_at=newer, result='fail'))
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-late', observed_at=older))
        view = self.store.evidence_current('local', {'dirty': False, 'revision': SHA}, now())
        self.assertEqual(view['AX21-O01-C1']['evidence_id'], 'SYNTHETIC-new')
        self.assertEqual(len(self.store.records('evidence')), 3)

    def test_unnumbered_observation_cannot_override_known_attempt_of_same_run(self):
        self.store.evidence(self.receipt(run_id=10, run_attempt=None))
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-numbered', run_id=10,
                                         run_attempt=2, result='fail'))
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-late', run_id=10,
                                         run_attempt=None, observed_at=now()))
        view = self.store.evidence_current('local', {'dirty': False, 'revision': SHA}, now())
        self.assertEqual(view['AX21-O01-C1']['evidence_id'], 'SYNTHETIC-numbered')

    def test_evidence_latest_attempt_retains_fail_skip_and_rejects_profile_promotion(self):
        first=self.receipt(run_id=10,run_attempt=1,job_id=100)
        self.store.evidence(first)
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-rerun',run_id=10,run_attempt=2,job_id=101,result='fail'))
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-old-discovered',run_id=10,run_attempt=1,job_id=100,change_kind='newly_found_evidence'))
        view=self.store.evidence_current('local', {'dirty':False,'revision':SHA}, now())
        self.assertEqual(view['AX21-O01-C1']['result'],'fail')
        self.assertEqual(len(self.store.records('evidence')),3)
        with self.assertRaises(ValueError):self.store.evidence(self.receipt(criterion_id='orphan'))
        with self.assertRaises(ValueError):self.store.evidence(self.receipt(outcome_id='AX21-O32',criterion_id='AX21-O32-C1',profile='full'))
        with self.assertRaises(ValueError):self.store.evidence(self.receipt(outcome_id='AX21-O23',criterion_id='AX21-O23-C1',environment={'platform':'linux','auth_mode':'simulated','test_scope':'container'}))

    def test_live_ci_export_counts_are_distinct_from_criterion_credit(self):
        export=json.loads((ROOT/'measurements/axiom-v2.1/evidence/ci-refresh-27569d58.json').read_text())
        result=self.store.collect_ci(export,[])
        self.assertEqual(result['run_count'],14);self.assertEqual(result['check_count'],27)
        self.assertEqual(result['workflow_runs'],{'success':13,'failure':1})
        self.assertEqual(result['checks'],{'success':24,'failure':2,'skipped':1})
        self.assertEqual(self.store.records('evidence'),[])

        self.assertEqual(export['head_tree'],export['tested_merge_tree'])

    def clean_source(self):
        """Private SYNTHETIC Git fixture; never changes the project branch."""
        source=self.folder/'SYNTHETIC-source';source.mkdir()
        def git(*args):
            subprocess.run(['git','-c','commit.gpgsign=false','-c','core.hooksPath=/dev/null',
                '-c','user.name=SYNTHETIC measurement fixture','-c','user.email=synthetic@example.invalid',*args],
                cwd=source,env={**os.environ,'GIT_CONFIG_GLOBAL':'/dev/null','GIT_CONFIG_NOSYSTEM':'1'},
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        git('init','-q')
        (source/'fixture.txt').write_text('SYNTHETIC scenario, not project acceptance\n')
        git('add','fixture.txt');git('commit','-qm','SYNTHETIC fixture')
        return source,git

    def native_receipts(self, source):
        # Model real-execution metadata in a separate SYNTHETIC unit store.
        context=source_context(source)
        environment={'platform':'macos','auth_mode':'test','test_scope':'isolated_native_package',
            'installation_type':'native','fixture_usage':{'identity':True,'provider':True,'input_data':True,'signing_key':True},
            'not_exported':'SYNTHETIC extra metadata'}
        for c in (1,2):
            self.store.evidence(self.receipt(c,evidence_id='SYNTHETIC-real-scenario-'+str(c),
                outcome_id='AX21-O23',criterion_id='AX21-O23-C'+str(c),synthetic=False,
                actual_tested_sha=context['revision'],tested_tree=context['tree'],applies_to_sha=context['revision'],
                run_id=123,run_attempt=2,job_id=456,artifact_digest='SYNTHETIC-artifact',
                environment=environment))
        return context

    def test_real_execution_with_fixture_data_is_distinct_from_measurement_probe(self):
        source,_=self.clean_source();context=self.native_receipts(source)
        report=self.store.snapshot(source,'local',now(),'SYNTHETIC-real-scenario')
        self.assertEqual(report['current_verified_outcomes'],1)
        self.assertFalse(report['milestone_ready'])
        criterion=report['criterion_evidence']['AX21-O23-C1']
        self.assertFalse(criterion['synthetic_measurement'])
        self.assertTrue(criterion['environment']['fixture_usage']['identity'])
        self.assertNotIn('not_exported',criterion['environment'])
        self.assertEqual((criterion['run_id'],criterion['run_attempt'],criterion['job_id']), (123,2,456))
        self.assertEqual(criterion['artifact_digest'],'SYNTHETIC-artifact')
        probe=self.receipt(evidence_id='SYNTHETIC-measurement-probe',outcome_id='AX21-O23',
            criterion_id='AX21-O23-C1',observed_at=now(),actual_tested_sha=context['revision'],
            tested_tree=context['tree'],applies_to_sha=context['revision'],environment=criterion['environment'])
        self.store.evidence(probe)
        after=self.store.snapshot(source,'local',now(),'SYNTHETIC-probe-selected')
        self.assertEqual(after['current_verified_outcomes'],0)
        self.assertTrue(after['criterion_evidence']['AX21-O23-C1']['synthetic_measurement'])
        self.assertEqual(len(self.store.records('evidence')),3)

    def test_fixture_dimensions_cannot_promote_real_authority_profiles(self):
        for outcome,criterion,fixtures in [
                ('AX21-O30','AX21-O30-C1',{'provider':True}),
                ('AX21-O31','AX21-O31-C1',{'provider':True}),
                ('AX21-O32','AX21-O32-C1',{'identity':True}),
                ('AX21-O19','AX21-O19-C3-FULL',{'consent':True}),
                ('AX21-O19','AX21-O19-C3-FULL',{'provider':True}),
                ('H01','H01-C1',{'identity':True}),('H01','H01-C1',{'consent':True})]:
            with self.subTest(outcome=outcome,fixtures=fixtures):
                reason=('human acceptance' if outcome=='H01' else 'controlled adapter'
                        if outcome in ('AX21-O30','AX21-O31') else 'test IdP' if outcome=='AX21-O32' else 'full lifecycle')
                with self.assertRaisesRegex(ValueError,reason):
                    self.store.evidence(self.receipt(outcome_id=outcome,criterion_id=criterion,
                        profile='full',synthetic=False,environment={'platform':'test','auth_mode':'real',
                        'test_scope':'human_acceptance' if outcome=='H01' else 'real_target',
                        'authority':'human' if outcome=='H01' else 'real','fixture_usage':fixtures}))
        self.assertEqual(self.store.records('evidence'),[])

        # A controlled local identity does not by itself turn a declared real
        # provider exercise into a measurement self-test; O32 remains separate.
        self.store.evidence(self.receipt(evidence_id='SYNTHETIC-real-provider-scenario',
            outcome_id='AX21-O30',criterion_id='AX21-O30-C1',profile='full',synthetic=False,
            environment={'platform':'test','auth_mode':'test','test_scope':'real_target',
                'fixture_usage':{'provider':False,'identity':True,'input_data':True}}))
        self.assertEqual(len(self.store.records('evidence')),1)

    def test_fixture_metadata_requires_known_booleans_and_preserves_unknown(self):
        for fixtures in ('yes',[],{'identity':'true'},{'identity':1},{'unknown_dimension':False}):
            with self.subTest(fixtures=fixtures):
                with self.assertRaisesRegex(ValueError,'fixture_usage'):
                    self.store.evidence(self.receipt(environment={'platform':'test','auth_mode':'test',
                        'test_scope':'controlled','fixture_usage':fixtures}))
        self.store.evidence(self.receipt())
        source,_=self.clean_source()
        report=self.store.snapshot(source,'local',now(),'SYNTHETIC-unknown-fixtures')
        criterion=report['criterion_evidence']['AX21-O01-C1']
        self.assertIsNone(criterion['environment']['fixture_usage'])
        self.assertFalse(criterion['applicable_now'])

    def test_fixture_receipts_preserve_dirty_and_changed_source_guards(self):
        source,git=self.clean_source();self.native_receipts(source)
        self.assertEqual(self.store.snapshot(source,'local',now(),'SYNTHETIC-clean')['current_verified_outcomes'],1)
        (source/'local-wip.txt').write_text('SYNTHETIC unverified change')
        dirty=self.store.snapshot(source,'local',now(),'SYNTHETIC-dirty')
        self.assertEqual(dirty['current_verified_outcomes'],0)
        self.assertFalse(dirty['criterion_evidence']['AX21-O23-C1']['applicable_now'])
        git('add','local-wip.txt');git('commit','-qm','SYNTHETIC new source')
        changed=self.store.snapshot(source,'local',now(),'SYNTHETIC-new-revision')
        self.assertFalse(changed['source']['dirty'])
        self.assertEqual(changed['current_verified_outcomes'],0)
        self.assertFalse(changed['criterion_evidence']['AX21-O23-C1']['applicable_now'])

    def test_work_block_resume_verify_reopen_unknown_age_and_strong_evidence(self):
        for i,k in enumerate(['started','blocked','unblocked','candidate']):
            self.store.work(self.event(k,i,reason='SYNTHETIC dependency' if k=='blocked' else None))
        with self.assertRaises(ValueError):self.store.work(self.event('technically_verified',4,evidence_ids=[]))
        for c in (1,2):self.store.evidence(self.receipt(c))
        self.store.work(self.event('technically_verified',4,evidence_ids=['SYNTHETIC-E1','SYNTHETIC-E2']))
        self.store.work(self.event('reopened',5,episode_id='SYNTHETIC-episode2',parent_episode_id='SYNTHETIC-episode'))
        report=self.store.snapshot(ROOT,'local',now(),'SYNTHETIC-local')
        self.assertIsNone(report['outcomes'][0]['age_seconds'])
        self.assertEqual(report['outcomes'][0]['episode_id'],'SYNTHETIC-episode2')
        self.assertFalse(report['outcomes'][0]['fully_current_verified'])
        self.assertFalse(report['milestone_ready'])
        self.assertEqual(len(self.store.records('work')),6)
        self.assertTrue(report['periods'][0]['zero_period_included'])

    def test_usage_partial_failed_cancelled_duplicate_conflict_and_no_subsets_added(self):
        row=self.usage();self.assertTrue(self.store.usage(row));self.assertFalse(self.store.usage(row))
        changed={**row,'outcome_id':'AX21-O01','overhead_reason':None}
        with self.assertRaises(ValueError):self.store.usage(changed)
        second=Normalizer(self.context('failed')).accept(json.dumps({'type':'turn.failed','usage':{'input_tokens':7}}))
        self.store.usage(second)
        third=Normalizer(self.context('cancelled')).accept('{"type":"turn.cancelled"}')
        self.store.usage(third)
        report=self.store.usage_summary();s=report['aggregation_levels']['turn']
        self.assertEqual(s['observed_partial_sums']['input_tokens'],17)
        self.assertEqual(s['observed_partial_sums']['output_tokens'],3)
        self.assertEqual(s['unknown_counts']['output_tokens'],2)
        self.assertIsNone(report['full_project_total'])
        self.assertEqual(report['synthetic_observations'],3)
        leaf={**row,'observation_id':'leaf','aggregation_level':'leaf'}
        with self.assertRaises(ValueError):self.store.usage(leaf)
        child={**self.usage('child'),'parent_execution_id':row['execution_id']}
        with self.assertRaises(ValueError):self.store.usage(child)

    def test_single_allocation_of_shared_review_preserves_original_record(self):
        row=self.usage();self.store.usage(row)
        a={'allocation_id':'SYNTHETIC-allocation','observation_id':row['observation_id'],'outcome_id':'AX21-O01',
           'criterion_id':'AX21-O01-C1','profile':'local','method':'single_owner_v1','source_ref':'synthetic://reviewed-allocation','occurred_at':now()}
        self.store.allocate(a);self.assertFalse(self.store.allocate(a))
        with self.assertRaises(ValueError):self.store.allocate({**a,'allocation_id':'second','outcome_id':'AX21-O02','criterion_id':'AX21-O02-C1'})
        self.assertIsNone(self.store.records('usage')[0]['outcome_id'])
        self.assertEqual(self.store.usage_summary()['observation_counts_by_allocation'],{'AX21-O01':1})

    def test_concurrent_append_transactions_and_unknown_launch_inventory(self):
        errors=[]
        def append(i):
            try:self.store.usage(self.usage('SYNTHETIC-'+str(i)))
            except BaseException as e:errors.append(type(e).__name__)
        threads=[threading.Thread(target=append,args=(i,)) for i in range(12)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(errors,[]);self.assertEqual(len(self.store.records('usage')),12)
        self.store.put('launch','lost',{'execution_id':'lost','started_at':now()})
        self.assertEqual(self.store.usage_summary()['open_execution_ids'],['lost'])
        self.assertEqual(self.store.usage_summary()['executions_without_usage'],['lost'])

    def test_cli_preflight_leaves_no_phantom_launch_and_profiles_continue_separately(self):
        self.store.regime(json.loads((ROOT/'measurements/axiom-v2.1/regime-template.json').read_text()))
        self.store.work(self.event('blocked',reason='SYNTHETIC local dependency'))
        command=[sys.executable,'-B',str(ROOT/'scripts/axiom_measurements.py'),'--store',str(self.store.path),
                 'run','--outcome','AX21-O01','--regime','AX21-local-initial','--synthetic']
        refused=subprocess.run(command+['--',sys.executable,'-B','-c','pass'],capture_output=True,text=True)
        self.assertEqual(refused.returncode,2,refused.stderr)
        self.assertEqual(self.store.records('launch'),[])
        permitted=subprocess.run(command+['--profile','full','--',sys.executable,'-B','-c','pass'],capture_output=True,text=True)
        self.assertEqual(permitted.returncode,0,permitted.stderr)
        self.assertEqual(len(self.store.records('launch')),1)
        self.assertEqual(self.store.records('work')[-1]['profile'],'full')

    def test_real_process_success_nonzero_timeout_and_cancellation_preserve_received_usage(self):
        payload=json.dumps({'type':'turn.completed','turn_id':'SYNTHETIC-turn','usage':{'input_tokens':11,'cached_input_tokens':3,'output_tokens':4}})
        for mode in ('success','nonzero','timeout','cancel'):
            with self.subTest(mode=mode):
                folder=self.folder/mode;folder.mkdir()
                cancel=folder/'cancel'
                program='import time,sys; print('+repr(payload)+',flush=True); '+('sys.exit(9)' if mode=='nonzero' else ('time.sleep(30)' if mode in ('timeout','cancel') else 'pass'))
                if mode=='cancel':
                    def request():
                        storepath=folder/'usage.sqlite3'
                        until=time.monotonic()+5
                        while time.monotonic()<until:
                            if storepath.exists():
                                try:
                                    if Store(storepath).records('usage'):break
                                except Exception:pass
                            time.sleep(.02)
                        cancel.touch()
                    t=threading.Thread(target=request);t.start()
                capture,result=run_process([sys.executable,'-B','-c',program],folder,self.context(mode),.5 if mode=='timeout' else 5,cancel_file=cancel)
                if mode=='cancel':t.join()
                capture.finish(code=result['exit_code'],timed_out=result['timed_out'],cancelled=result['cancelled'],process_started=result['process_started'])
                self.assertEqual(capture.summary()['aggregation_levels']['turn']['observed_partial_sums']['input_tokens'],11)
                self.assertEqual(result['timed_out'],mode=='timeout');self.assertEqual(result['cancelled'],mode=='cancel')
                self.assertEqual(capture.store.records('terminal')[0]['process_started'],True)

    def test_spawn_failure_and_text_privacy(self):
        capture,result=run_process(['/SYNTHETIC/command-does-not-exist'],self.folder,self.context('spawn'),1)
        capture.finish(code=result['exit_code'],process_started=result['process_started'],error_type=result['error_type'])
        self.assertFalse(result['process_started']);self.assertIsNone(result['exit_code'])
        with self.assertRaises(ValueError):Capture(self.folder,{**self.context(),'prompt':'SECRET-MUST-NOT-BE-STORED'})
        c=Capture(self.folder/'safe',self.context('safe'))
        c.accept(json.dumps({'type':'turn.completed','usage':{'input_tokens':2},'prompt':'SECRET-MUST-NOT-BE-STORED','reasoning':'SECRET-MUST-NOT-BE-STORED'}))
        self.assertNotIn('SECRET-MUST-NOT-BE-STORED',canonical(c.store.records('usage')))

    def test_timeout_also_bounds_a_child_that_never_reads_large_stdin(self):
        folder=self.folder/'stdin';folder.mkdir()
        c,r=run_process([sys.executable,'-B','-c','import time; time.sleep(30)'],folder,self.context('stdin'),.2,prompt='SYNTHETIC-private-input'*100000)
        self.assertTrue(r['timed_out'])
        self.assertTrue(r['process_started'])

    def test_actual_sigint_cancellation_preserves_received_usage(self):
        folder=self.folder/'sigint';folder.mkdir()
        program='''import json,sys
from pathlib import Path
from scripts.lib.axiom_measurements.capture import run_process
folder=Path(sys.argv[1])
payload=json.dumps({'type':'turn.completed','turn_id':'SYNTHETIC-signal','usage':{'input_tokens':23,'output_tokens':5}})
child='import time; print('+repr(payload)+',flush=True); time.sleep(30)'
c,r=run_process([sys.executable,'-B','-c',child],folder,{'capture_id':'SYNTHETIC-sigint','execution_id':'SYNTHETIC-sigint','overhead_reason':'test','synthetic':True},10)
c.finish(code=r['exit_code'],cancelled=r['cancelled'],process_started=r['process_started'])
print(json.dumps(r),flush=True)
'''
        p=subprocess.Popen([sys.executable,'-B','-c',program,str(folder)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                if (folder/'usage.sqlite3').exists() and Store(folder/'usage.sqlite3').records('usage'):break
                time.sleep(.02)
            else:self.fail('synthetic usage acknowledgement not received')
            p.send_signal(signal.SIGINT)
            stdout,stderr=p.communicate(timeout=5)
            self.assertEqual(p.returncode,0,stderr)
            self.assertTrue(json.loads(stdout)['cancelled'])
            self.assertEqual(Store(folder/'usage.sqlite3').records('usage')[0]['counters']['input_tokens'],23)
            self.assertEqual(Store(folder/'usage.sqlite3').records('terminal')[0]['process_status'],'cancelled')
        finally:
            if p.poll() is None:p.kill();p.wait()
            p.stdout.close();p.stderr.close()

    def test_hard_recorder_crash_keeps_acknowledged_usage_and_open_roster(self):
        folder=self.folder/'crash';folder.mkdir()
        code='''import json,sys,time
from pathlib import Path
from scripts.lib.axiom_measurements.capture import Capture
c=Capture(Path(sys.argv[1]),{'capture_id':'SYNTHETIC-crash','execution_id':'SYNTHETIC-crash','overhead_reason':'test','synthetic':True})
c.accept(json.dumps({'type':'turn.completed','turn_id':'ack','usage':{'input_tokens':19,'output_tokens':2}}))
print('ACK',flush=True)
time.sleep(30)
'''
        p=subprocess.Popen([sys.executable,'-B','-c',code,str(folder)],cwd=ROOT,stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(),'ACK')
            p.kill();p.wait(timeout=5)
            store=Store(folder/'usage.sqlite3')
            self.assertEqual(store.records('usage')[0]['counters']['input_tokens'],19)
            self.assertEqual(store.usage_summary()['open_execution_ids'],['SYNTHETIC-crash'])
        finally:
            if p.poll() is None:p.kill();p.wait()
            p.stdout.close()

    def test_snapshot_repeat_zero_period_regime_change_and_forecast_model_boundaries(self):
        regime={'regime_id':'SYNTHETIC-regime','effective_at':self.start.isoformat(),'reason':'fixture','model':'unknown',
                'context':'unknown','reasoning':'unknown','review':'fixture','tools':'fixture','allowed_agent_parallelism':2,
                'available_human_capacity':None,'unit_class':None}
        self.store.regime(regime)
        self.store.regime({**regime,'regime_id':'SYNTHETIC-regime2','effective_at':(self.start+timedelta(days=10)).isoformat(),'reason':'model change'})
        cutoff=now();report=self.store.snapshot(ROOT,'local',cutoff,'SYNTHETIC-repeat')
        self.assertEqual(report,self.store.snapshot(ROOT,'local',cutoff,'SYNTHETIC-repeat'))
        full=self.store.snapshot(ROOT,'full',cutoff,'SYNTHETIC-full')
        self.assertEqual(len(report['outcomes']),29);self.assertEqual(len(full['outcomes']),32)
        self.assertEqual([r['duration_seconds'] for r in report['periods']],[604800,604800])
        self.assertEqual([r['completed_count'] for r in report['periods']],[0,0])
        self.assertEqual(len(report['periods'][1]['regime_ids']),2)
        self.assertIn('v0.2_already_started_or_evidenced_remaining_work',report['readiness']['tokens']['reasons'])
        self.assertIsNone(report['readiness']['numeric_forecast'])
        value={'forecast_id':'SYNTHETIC-f','snapshot_id':report['snapshot_id'],'target_episode_id':'SYNTHETIC-target',
               'end_point':'local','issued_at':now(),'data_cutoff_at':cutoff,'method_version':'0.2.0',
               'seed':123,'cohort_id':'SYNTHETIC-complete-start-cohort','regime_id':'SYNTHETIC-regime',
               'source_refs':['synthetic://readiness'],'remaining_outcome_ids':report['readiness']['remaining_outcome_ids'],
               'conditions':report['readiness']['tokens']['reasons'],'unknowns':['history'],'exclusions':[],
               'p50':None,'p85':None,'kind':'tokens'}
        self.store.forecast(value)
        with self.assertRaises(ValueError):self.store.forecast({**value,'forecast_id':'SYNTHETIC-bad','p50':10,'p85':20})
        with self.assertRaises(ValueError):self.store.forecast({**value,'forecast_id':'SYNTHETIC-cherry-pick','remaining_outcome_ids':[]})
        self.store.observe_forecast({'observation_id':'SYNTHETIC-open','forecast_id':value['forecast_id'],'status':'open','observed_at':now(),'source_ref':'synthetic://observation'})
        self.store.observe_forecast({'observation_id':'SYNTHETIC-change','forecast_id':value['forecast_id'],'status':'scope_changed','observed_at':now(),'source_ref':'synthetic://scope'})
        self.assertEqual(self.store.calibration()['observations_retained'],2)
        self.assertEqual(self.store.calibration()['calibration_claim'],'not_established')

    def test_future_forecast_archive_is_prospective_immutable_and_retains_late_open_scope_cases(self):
        # SYNTHETIC future qualified model, not an actual AXIOM numerical forecast.
        cutoff=(self.start-timedelta(days=1)).isoformat()
        snap={'snapshot_id':'SYNTHETIC-future-model','end_point':'local','cutoff_at':cutoff,
              'baseline_digest':'SYNTHETIC-scope','baseline_version':'SYNTHETIC-2',
              'readiness':{'calendar':{'ready':True},'remaining_outcome_ids':['AX21-O27']}}
        self.store.put('snapshot',snap['snapshot_id'],snap)
        issued=(self.start+timedelta(days=1)).isoformat()
        value={'forecast_id':'SYNTHETIC-numeric','snapshot_id':snap['snapshot_id'],'target_episode_id':'SYNTHETIC-future-target',
               'end_point':'local','issued_at':issued,'data_cutoff_at':cutoff,'method_version':'SYNTHETIC-future-model',
               'seed':123,'cohort_id':'SYNTHETIC-all-starts','regime_id':'SYNTHETIC-future-regime',
               'source_refs':['synthetic://future-model-review'],'remaining_outcome_ids':['AX21-O27'],
               'conditions':['SYNTHETIC qualified future model only'],'unknowns':[],'exclusions':[],
               'p50':1,'p85':2,'kind':'calendar'}
        self.store.forecast(value);self.assertFalse(self.store.forecast(value))
        with self.assertRaises(ValueError):self.store.forecast({**value,'p85':4})
        for key in ('open','scope_changed'):
            self.store.forecast({**value,'forecast_id':'SYNTHETIC-'+key,'target_episode_id':'SYNTHETIC-'+key})
            self.store.observe_forecast({'observation_id':key,'forecast_id':'SYNTHETIC-'+key,'status':key,'observed_at':now(),'source_ref':'synthetic://observation'})
        self.store.observe_forecast({'observation_id':'late','forecast_id':value['forecast_id'],'status':'completed',
            'observed_at':now(),'completed_at':(self.start+timedelta(days=8)).isoformat(),'source_ref':'synthetic://completion'})
        report=self.store.calibration();group=next(iter(report['groups'].values()))
        self.assertEqual(group,{'issued':3,'completed':1,'open':1,'scope_changed':1,'late':1})
        self.assertEqual(report['calibration_claim'],'not_established')


if __name__ == '__main__':
    unittest.main()
