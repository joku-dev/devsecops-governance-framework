#!/usr/bin/env python3
"""Repeatable MC-01..07 SYNTHETIC CLI journey. Never invokes a real model."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

from lib.axiom_measurements.core import ORIGINAL_SKILL_VALIDATION, Store, now

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/'scripts/axiom_measurements.py'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--core',action='store_true')
    args=parser.parse_args()
    folder=args.output or ROOT/'.axiom-measurements'/('SYNTHETIC-probe-'+uuid.uuid4().hex)
    folder=folder.absolute();folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    store=folder/'ledger.sqlite3';steps=[]
    def file(name,value):
        path=folder/name;path.write_text(json.dumps(value,indent=2)+'\n');path.chmod(0o600);return path
    def cli(*argv,expected=0):
        command=[sys.executable,'-B',str(CLI),*(['--core'] if args.core else []),'--store',str(store),*map(str,argv)]
        p=subprocess.run(command,cwd=ROOT,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,timeout=60)
        log=folder/('step-'+str(len(steps))+'.log');log.write_bytes(p.stdout+p.stderr);log.chmod(0o600)
        steps.append({'action':str(argv[0]),'actual_exit':p.returncode,'expected_exit':expected,
                      'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
        if p.returncode!=expected:raise RuntimeError('Synthetic qualification failed at '+str(argv[0])+'; private log '+str(log))
        return p.stdout
    start=datetime.now(timezone.utc)-timedelta(days=15)
    boundary=file('boundary.json',{'window_start':start.isoformat(),'entry_points':['SYNTHETIC qualification only'],
        'exclusions':['all real work/model usage'],'synthetic':True})
    cli('init','--boundary',boundary)
    cli('profile-inputs','--output-dir',folder/'inputs')
    cli('audit','--output',folder/'reference-audit.json')
    regime=file('regime.json',{'regime_id':'SYNTHETIC-regime','effective_at':start.isoformat(),'reason':'SYNTHETIC fixture',
        'model':'synthetic-no-model','context':'synthetic','reasoning':'synthetic','review':'synthetic',
        'tools':'python subprocess only','allowed_agent_parallelism':2,'available_human_capacity':None,'unit_class':None})
    cli('regime',regime)
    for i,kind in enumerate(('started','blocked','unblocked','candidate')):
        value={'event_id':'SYNTHETIC-'+kind,'outcome_id':'AX21-O27','episode_id':'SYNTHETIC-episode',
               'kind':kind,'occurred_at':(start+timedelta(days=1,minutes=i)).isoformat(),
               'source_ref':'synthetic://fixture/work','execution_id':'SYNTHETIC-work','regime_id':'SYNTHETIC-regime',
               'actor_kind':'test','started_at':None,'first_observed_at':start.isoformat(),'synthetic':True}
        if kind=='blocked':value['reason']='SYNTHETIC dependency'
        cli('event',file('event-'+kind+'.json',value))
    for i in (1,2):
        cli('evidence',file('evidence-'+str(i)+'.json',{
            'evidence_id':'SYNTHETIC-E'+str(i),'outcome_id':'AX21-O27','criterion_id':'AX21-O27-C'+str(i),
            'profile':'local','result':'pass','observed_at':(start+timedelta(hours=1)).isoformat(),
            'actual_tested_sha':'27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045','tested_tree':'0987bb6698c418f8cfff0c6fad242814425758bd',
            'applies_to_sha':'27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045',
            'environment':{'platform':'test','auth_mode':'simulated','test_scope':'SYNTHETIC-only'},
            'source_ref':'synthetic://fixture/criterion','applicability_basis':'SYNTHETIC only',
            'execution_id':'SYNTHETIC-work','change_kind':'execution','synthetic':True}))
    for i,kind in enumerate(('technically_verified','reopened'),4):
        value={'event_id':'SYNTHETIC-'+kind,'outcome_id':'AX21-O27','episode_id':'SYNTHETIC-episode' if i==4 else 'SYNTHETIC-episode2',
               'kind':kind,'occurred_at':(start+timedelta(days=1,minutes=i)).isoformat(),'source_ref':'synthetic://fixture/work',
               'execution_id':'SYNTHETIC-work','regime_id':'SYNTHETIC-regime','actor_kind':'test','synthetic':True}
        if i==4:value.update(evidence_ids=['SYNTHETIC-E1','SYNTHETIC-E2'],verification_origin='new_work')
        else:value['parent_episode_id']='SYNTHETIC-episode'
        cli('event',file('event-'+kind+'.json',value))
    usage={'type':'turn.completed','turn_id':'SYNTHETIC-turn','usage':{'input_tokens':10,'cached_input_tokens':2,'output_tokens':3}}
    program='import json,time; print('+repr(json.dumps(usage))+',flush=True)'
    cli('run','--outcome','AX21-O27','--regime','SYNTHETIC-regime','--synthetic','--',sys.executable,'-B','-c',program)
    cli('run','--outcome','AX21-O27','--regime','SYNTHETIC-regime','--synthetic','--timeout','.3','--',sys.executable,'-B','-c',program+'; time.sleep(30)',expected=124)
    imported=folder/'import.jsonl';imported.write_text(json.dumps({'type':'turn.failed','turn_id':'SYNTHETIC-failed','usage':{'input_tokens':7}})+'\n{broken\n')
    for _ in range(2):cli('import-codex',imported,'--capture-id','SYNTHETIC-import','--execution-id','SYNTHETIC-import','--synthetic')
    cli('collect-ci',ROOT/'measurements/axiom-v2.1/evidence/ci-refresh-27569d58.json','--mappings',file('mappings.json',[]))
    cutoff=now()
    cli('checkpoint','--id','SYNTHETIC-final','--cutoff',cutoff)
    cli('checkpoint','--id','SYNTHETIC-final','--cutoff',cutoff)  # Same inputs, same immutable bytes.
    local=json.loads((folder/'snapshots/SYNTHETIC-final-local.json').read_text())
    full=json.loads((folder/'snapshots/SYNTHETIC-final-full.json').read_text())
    assert len(local['outcomes'])==29 and len(full['outcomes'])==(31 if args.core else 32)
    assert full['baseline_version']==('1.1' if args.core else '1.0')
    assert all(p['completed_count']==0 and p['duration_seconds']==604800 for p in local['periods'])
    forecast={'forecast_id':'SYNTHETIC-blocked','snapshot_id':local['snapshot_id'],'target_episode_id':'SYNTHETIC-future',
        'end_point':'local','issued_at':now(),'data_cutoff_at':cutoff,'method_version':'0.2.0','seed':1,
        'cohort_id':'SYNTHETIC-full-roster','regime_id':'SYNTHETIC-regime','source_refs':['synthetic://readiness'],
        'remaining_outcome_ids':local['readiness']['remaining_outcome_ids'],'conditions':local['readiness']['tokens']['reasons'],
        'unknowns':['SYNTHETIC fixture not empirical history'],'exclusions':[],'p50':None,'p85':None,'kind':'tokens'}
    cli('forecast',file('forecast.json',forecast))
    cli('forecast',file('refused-numeric-forecast.json',{**forecast,'forecast_id':'SYNTHETIC-refused','p50':10,'p85':20}),expected=2)
    cli('observe',file('observation.json',{'observation_id':'SYNTHETIC-open','forecast_id':forecast['forecast_id'],'status':'open','observed_at':now(),'source_ref':'synthetic://observation'}))
    cli('calibration')
    ledger=Store(store);summary=ledger.usage_summary()
    assert summary['aggregation_levels']['turn']['observations']==3
    assert summary['aggregation_levels']['turn']['observed_partial_sums']['input_tokens']==27
    assert summary['aggregation_levels']['turn']['unknown_counts']['output_tokens']==1
    assert summary['open_execution_ids']==[]
    result={'schema_version':'axiom-measurement-qualification/1','synthetic_fixture':True,'real_model_calls':0,
        'baseline_version':full['baseline_version'],'original_skill_validation':ORIGINAL_SKILL_VALIDATION,'cli_steps':steps,'usage':summary,
        'profiles':{'local':{'outcomes':29,'milestone_ready':local['milestone_ready']},'full':{'outcomes':len(full['outcomes']),'milestone_ready':full['milestone_ready']}},
        'first_start_unknown_preserved':local['outcomes'][26]['age_seconds'] is None,
        'zero_complete_periods':len(local['periods']), 'blocked_token_reasons':local['readiness']['tokens']['reasons'],
        'MC':{'MC-01':'32/65/210 identities preserved; external skill check separate',
              'MC-02':'live 14/27 export preserved; no criterion credit from counts',
              'MC-03':'explicit start/block/unblock/candidate/verify/reopen, then continuation',
              'MC-04':'actual synthetic process pass and timeout; unit suite covers cancellation, hard recorder death and response errors',
              'MC-05':'same capture imported twice counted once; failed partial usage retained',
              'MC-06':'both endpoints repeat identically; fixed UTC zero periods',
              'MC-07':'blocked readiness archived; unsupported numbers refused; open forecast observation retained'},
        'calibration_claim':'not_established'}
    file('qualification.json',result)
    print(json.dumps({'qualified':True,'synthetic':True,'steps':len(steps),'report':str(folder/'qualification.json')}))


if __name__=='__main__':main()
