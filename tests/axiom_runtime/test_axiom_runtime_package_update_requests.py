"""Actual public B submissions through a test-only internal capability.

This composition exercises Domain projection/staging and real durable handlers.
The Ops tests separately establish signed pair/gate/restore capability issuance
and durable replacement-intent reconciliation; this fixture does not fake them.
"""
from copy import deepcopy
import base64
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_axiom_runtime_retained_stage_reprepare as stage_fixture
from lib import package_update_work as work
from lib.axiom_runtime.contracts import RuntimeFault, digest
from lib.axiom_runtime.package_update_requests import VerifiedUpdateContext, prepare_replacement


class ProducerProofProjectionTests(unittest.TestCase):
    def test_update_contract_matches_the_proof_service(self):
        from lib.axiom_runtime import assurance_proofs as proofs
        self.assertEqual(work.PRODUCER_PROOF, proofs.PRODUCER)
        self.assertCountEqual(work.PRODUCER_CLAIMS, proofs.CLAIM_PROFILES)
        self.assertEqual(work.SERVER_FIELDS[proofs.KIND], proofs.PREPARED_FIELDS)
        for marker in proofs.CLAIM_PROFILES:
            payload = dict(profile=proofs.PRODUCER, subject_kind='vulnerability_scan_report',
                           run_facts_job_id='job_'+'1'*32, source_job_id='job_'+'2'*32,
                           attestation={'profile':'axiom-original-stream-v1','id':'3'*32},
                           subject={'profile':'axiom-evidence-v1','id':'4'*32},
                           input_binding='5'*128, domain_binding='6'*128, claim_profile=marker)
            job = dict(kind=proofs.KIND, id='job_'+'7'*32, repository_id='repo_'+'8'*128,
                       state='queued', payload=payload)
            projected = work.project_request(job)
            self.assertEqual(projected['public_request']['payload'], proofs._request(payload, prepared=True))
            self.assertEqual(proofs._request(projected['public_request']['payload']),
                             projected['public_request']['payload'])


class TestUpdateContext(VerifiedUpdateContext):
    """Explicit test capability; no package/admission proof is claimed."""
    def __init__(self,fixture,old,*,source_state=None):
        self.fixture=fixture;self.application=fixture.app;self.old=old
        self.source_state=source_state or old['state'];self._map={};self.requests=[]
        self.target={'update_id':'a'*32,'release_id':'b'*128};self.response_lost=False;self.authorizations=0
    @property
    def dependency_map(self):return deepcopy(self._map)
    def authorize_old_job(self,job_id,actor):
        self.authorizations+=1
        if job_id!=self.old['id'] or actor!=self.fixture.actor:raise RuntimeFault('test_update_actor_scope',403)
        row=self.application.jobs.get(job_id)
        self.application.authorize({**row,'actor':actor})
        value={**row,'_update_source_state':self.source_state,
               '_update_disposition':work.project_request({**row,'state':self.source_state})['disposition']}
        with self.application.jobs.store.transaction(write=False) as session:
            value['idempotency_key']=session.execute('SELECT idempotency_key FROM axiom_runtime_jobs WHERE id=?',(job_id,)).fetchone()['idempotency_key']
        return value
    def target_identity(self):return deepcopy(self.target)
    def submit_replacement(self,old_job_id,public_request,new_key,dependency_map):
        self.requests.append(deepcopy(public_request))
        self._map=deepcopy(dependency_map)
        prepared=self.application.prepare_submission(public_request['kind'],self.old['repository_id'],public_request['payload'],actor=self.fixture.actor,idempotency_key=new_key)
        done=self.application.jobs.submit(public_request['kind'],self.old['repository_id'],prepared,actor=self.fixture.actor,idempotency_key=new_key)
        if self.response_lost:
            self.response_lost=False;raise RuntimeFault('test_lost_replacement_response',503)
        return done


class PackageUpdateRequestFixture(stage_fixture.RetainedStageFixture):
    """Composition-only actual SQLite/grants/stage fixture for kernel tests."""
    def setUp(self):
        super().setUp();self.counter=0
    def queue(self,kind,payload,*,key=None,cancel=True):
        self.counter+=1;key=key or 'source-job-'+str(self.counter)
        prepared=self.app.prepare_submission(kind,self.repo,payload,actor=self.actor,idempotency_key=key)
        row=self.app.jobs.submit(kind,self.repo,prepared,actor=self.actor,idempotency_key=key)
        if cancel:self.app.jobs.cancel(row['id'],actor=self.actor)
        return row
    def context(self,old):return TestUpdateContext(self,old,source_state=old['state'])
    def replace(self,old,context=None,key='replacement-key',actor=None):
        return prepare_replacement(self.app,old['id'],actor or self.actor,key,update_context=context or self.context(old))
    def source_parent(self,statement,version):
        payload={'source_id':'TEST-ONLY-REQ','format':'markdown','version':version,
                 'content_base64':base64.b64encode(('# TEST-ONLY candidate\n\nREQ-TEST-001: '+statement+'\n').encode()).decode()}
        queued=self.queue('intake_source',payload,cancel=False)
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],queued['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        return done


class PackageUpdateRequestsTests(PackageUpdateRequestFixture):
    def test_old_queued_then_cancelled_input_reaches_real_fresh_handler_without_authority_copy(self):
        payload={'content_base64':base64.b64encode(b'actual new evidence').decode(),'metadata':{'authority':'declared_input'}}
        old=self.queue('intake_evidence',payload);before=self.app.jobs.get(old['id']);context=self.context(old)
        replacement=self.replace(old,context);done=self.app.jobs.run_one(self.app.handlers)
        self.assertNotEqual(replacement['id'],old['id']);self.assertEqual(done['id'],replacement['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        raw,receipt=self.app.evidence.get(self.repo,done['result']['id']);self.assertEqual(raw,b'actual new evidence')
        self.assertEqual(self.app.jobs.get(old['id']),before)
        self.assertEqual(context.requests,[{'kind':'intake_evidence','payload':payload}]);self.assertEqual(receipt['verification']['provenance'],'unverified')

    def test_real_source_parent_bindings_are_regenerated_not_forwarded(self):
        left=self.source_parent('The deployment must retain evidence.','v1')
        right=self.source_parent('The deployment must retain reviewed evidence.','v2')
        old=self.queue('compare_sources',{'old_source_job_id':left['id'],'new_source_job_id':right['id']});context=self.context(old)
        self.assertIn('source_bindings',old['payload'])
        fresh=self.replace(old,context)
        self.assertEqual(set(context.requests[0]['payload']),{'old_source_job_id','new_source_job_id'})
        self.assertIn('source_bindings',fresh['payload'])
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],fresh['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        self.assertEqual(self.app.jobs.get(old['id'])['payload'],old['payload'])

    def test_only_verified_capability_and_current_actor_can_prepare(self):
        old=self.queue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}})
        for context in ({'verified':True},object()):
            with self.assertRaisesRegex(RuntimeFault,'package_update_verified_context_required'):self.replace(old,context)
        with self.assertRaisesRegex(RuntimeFault,'test_update_actor_scope'):self.replace(old,self.context(old),actor='foreign-actor')
        self.config['oidc']['grants']['operator'].clear()
        with self.assertRaisesRegex(RuntimeFault,'operator_authority_revoked'):self.replace(old,self.context(old))

    def test_terminal_history_remains_history_and_unknown_or_running_never_replay(self):
        old=self.queue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},cancel=False)
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],old['id'])
        context=TestUpdateContext(self,done);summary=self.replace(done,context)
        self.assertEqual(summary['disposition'],'retained_history');self.assertEqual(context.requests,[])
        # Pure public disposition covers actual eight-state protocol. The runtime
        # does not fabricate outcome_unknown/running rows merely to test dispatch.
        for state in ('running','cancellation_requested','outcome_unknown'):
            synthetic={**old,'state':state};value=work.project_request(synthetic)
            self.assertIsNone(value['public_request'])
        old_cancel=self.app.jobs.get(self.queue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}})['id'])
        context=TestUpdateContext(self,old_cancel)
        self.assertEqual(self.replace(old_cancel,context)['disposition'],'retained_history');self.assertEqual(context.requests,[])

    def test_new_key_target_and_source_are_rechecked_before_submission(self):
        old=self.queue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},key='old-key');context=self.context(old)
        with self.assertRaisesRegex(RuntimeFault,'package_update_new_operation_key_required'):self.replace(old,context,key='old-key')
        identity=context.target_identity;calls=[]
        def changed():
            calls.append(True)
            value=identity()
            if len(calls)>1:value['release_id']='c'*128
            return value
        with patch.object(context,'target_identity',side_effect=changed):
            with self.assertRaisesRegex(RuntimeFault,'package_update_source_job_changed'):self.replace(old,context)
        self.assertEqual(context.requests,[])
        context=self.context(old);authorize=context.authorize_old_job
        def changed_payload(*args):
            value=authorize(*args)
            if context.authorizations>1:value['payload']['metadata']['unexpected']='changed'
            return value
        with patch.object(context,'authorize_old_job',side_effect=changed_payload):
            with self.assertRaisesRegex(RuntimeFault,'package_update_source_job_changed'):self.replace(old,context)
        self.assertEqual(context.requests,[])

    def test_real_stage_reprepare_reconciles_lost_response_and_retains_original_parent(self):
        facts=self.stage();old=self.queue('import_original',{'staged_facts':facts},key='old-key');context=self.context(old);context.response_lost=True
        with self.assertRaisesRegex(RuntimeFault,'test_lost_replacement_response'):self.replace(old,context)
        pending=self.app.originals.staged_inputs(self.repo,actor=self.actor,idempotency_key='replacement-key');self.assertEqual(len(pending),1)
        fresh=self.replace(old,context)
        self.assertEqual(fresh['payload']['staged_facts'],pending[0]);self.assertNotEqual(pending[0]['staged_id'],facts['staged_id'])
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],fresh['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        self.assertEqual(self.app.originals.staged_facts(self.repo,facts['staged_id']),facts)
        self.assertEqual(len([j for j in self.app.jobs.list_jobs(self.repo) if j['id']!=old['id']]),1)

    def test_stage_dependency_rebinding_cannot_claim_same_bytes_from_another_parent(self):
        first=self.stage();second=self.stage(key='second-key');old=self.queue('import_original',{'staged_facts':first},key='old-key');context=self.context(old)
        other=self.restage(second,new_idempotency_key='replacement-key')
        context._map['stage:'+first['staged_id']]={'kind':'stage','id':other['staged_facts']['staged_id'],**other}
        with self.assertRaisesRegex(RuntimeFault,'package_update_stage_mapping_invalid'):self.replace(old,context)
        self.assertEqual(context.requests,[])
        context._map['stage:'+first['staged_id']]['linkage'].update(
            source_stage_id=first['staged_id'],source_stage_digest=first['stage_digest'],source_content_digest=first['content_digest'])
        with self.assertRaisesRegex(RuntimeFault,'package_update_stage_mapping_invalid'):self.replace(old,context)
        self.assertEqual(context.requests,[])

    def test_explicit_parent_remapping_is_repo_scoped_and_only_succeeded(self):
        left=self.source_parent('Evidence must be retained.','v1');right=self.source_parent('Evidence must be reviewed.','v2')
        old=self.queue('compare_sources',{'old_source_job_id':left['id'],'new_source_job_id':right['id']});context=self.context(old)
        context._map['job:'+left['id']]={'kind':'job','id':old['id']}
        with self.assertRaisesRegex(RuntimeFault,'package_update_replacement_parent_invalid'):self.replace(old,context)
        other_repository={**self.repository,'native_id':'902','path':'other/repository'}
        other=self.app.jobs.register_repository(other_repository)['id']
        self.config['repositories'].append(other_repository)
        foreign=self.app.jobs.submit('intake_evidence',other,{'content_base64':'ZGF0YQ==','metadata':{}},actor=self.actor,idempotency_key='foreign')
        self.config['oidc']['grants']['operator'][other]=['operator']
        done=self.app.jobs.run_one(self.app.handlers);self.assertEqual(done['id'],foreign['id']);self.assertEqual(done['state'],'succeeded',done.get('error'))
        context._map['job:'+left['id']]={'kind':'job','id':done['id']}
        with self.assertRaisesRegex(RuntimeFault,'package_update_replacement_parent_invalid'):self.replace(old,context)
        self.assertEqual(context.requests,[])


# Actual signed-pair profile cases; no package/installer acceptance is inferred from definition.
# Existing eight capability-lens methods remain unchanged.
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
import hashlib
import os
import signal
import subprocess
import time
import test_axiom_runtime_package_updates as actual_pair


# Executed only by the actual installed A/B child. No external test-module imports.
_REAL_PROFILE_SUPPORT = r'''
from copy import deepcopy
import hashlib,time,stat
from urllib.parse import urlsplit,unquote
from lib.axiom_runtime.contracts import canonical_json,digest,principal_key
from lib.axiom_runtime.providers import ProviderRegistry,ProviderHTTPError
from lib.axiom_runtime import native_result_intake as native
from lib import native_manual_result as native_core

class ReadOnlyWire:
    def __init__(self):self.requests=[];self.writes=[]
    def request(self,method,url,*,headers,payload=None):
        self.requests.append({'method':method,'url':url})
        assert method=='GET','No provider write permitted in package-update profile tests'
        path=unquote(urlsplit(url).path);route='/repos/'+config['repositories'][0]['path']
        if path==route:return {'id':config['repositories'][0]['native_id'],'full_name':config['repositories'][0]['path'],'default_branch':'main'}
        if path==route+'/git/ref/heads/main':return {'ref':'refs/heads/main','object':{'type':'commit','sha':'a'*40}}
        if path.startswith(route+'/contents/'):raise ProviderHTTPError(404)
        raise AssertionError('Unexpected read-only fixture route: '+path)

app=create_runtime(config);wire=ReadOnlyWire();app.providers=ProviderRegistry(config['integrations'],wire)
_counter=0

def enqueue(kind,payload,tag,*,who=actor):
    global _counter
    _counter+=1;key='real-profile-'+tag+'-'+str(_counter)
    prepared=app.prepare_submission(kind,repo,payload,actor=who,idempotency_key=key)
    return app.jobs.submit(kind,repo,prepared,actor=who,idempotency_key=key)

def run(kind,payload,tag):
    queued=enqueue(kind,payload,tag);done=app.jobs.run_one(app.handlers,worker_id='actual-package-profile')
    assert done['id']==queued['id'] and done['state']=='succeeded',(done['state'],done.get('error'))
    return done

def make_report(tag):
    # Existing public fixture's declared-input recipe, using actual installed data.
    payload=json.loads((root/'policies/example-input.release-candidate.json').read_text())
    path=config['repositories'][0]['path'];revision='a'*40
    payload['target_repository']={'path':path,'commit':revision}
    payload.update(contract_version='1.0',required_platform_level='PRA-Level 1')
    payload['repository']['repository_id']=path;payload['pipeline']['commit_id']=revision
    payload.update(traceability={'requirements_linked':True,'testcases_linked':True,'reports_linked':True},
       source_control={'approved_vcs':True,'identifiable_authors':True,'review_records_present':True},
       static_analysis={'performed':True,'findings_reviewed':True},
       operations={'deployed_versions_recorded':True,'security_events_recorded':True},
       release_approval={'approved':True,'approver':'DECLARED-TEST-APPROVER','approved_artifact_only':True})
    value={'schema_version':1,'domain':'devsecops','profile':'released-l1','repository':config['repositories'][0],'revision':revision,'payload':payload}
    imported=run('intake_evidence',{'content_base64':base64.b64encode(canonical_json(value).encode()).decode(),'metadata':{'origin':'declared-test-only-update-profile'}},tag+'-input')
    parent=run('assess_evidence',{'evidence_id':imported['result']['id']},tag+'-assessment')
    assert parent['result']['evaluation']['summary']['total_controls']==16
    assert parent['result']['provenance']=='declared_input' and not parent['result']['governance_acceptance']
    report=run('prepare_proposal',{'evaluation_job_id':parent['id'],'export_profile':'governance-domain-native-report-v1'},tag+'-report')
    return parent,report

def current_review(job):
    from lib.axiom_runtime.bootstrap import configured_policy
    reviewer=configured_policy(config).principal({'sub':'reviewer'},config['oidc']['issuer'])
    assert reviewer.permits(repo,'reviewer') and reviewer.actor!=job['actor']
    return app.jobs.approve(job['id'],actor=reviewer.actor,plan_digest=job['plan_digest'])

def approval_cipher(job_id):
    with app.jobs.store.transaction(write=False) as session:
        row=session.execute('SELECT document FROM axiom_runtime_approvals WHERE job_id=?',(job_id,)).fetchone()
        return None if row is None else hashlib.sha512(row['document'].encode()).hexdigest()

def opaque_files():
    state=Path(config['state_root']);answer={}
    for folder in ('evidence','originals'):
        for path in sorted((state/folder).rglob('*')):
            if path.name in ('.quota.lock','.write.lock'):
                # Snapshot format intentionally omits only these empty private
                # lock files; every content/receipt/stage/reserve stays bound.
                info=path.lstat()
                assert stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1
                assert info.st_size==0 and info.st_mode&0o777==0o600
                continue
            if path.is_file():answer[path.relative_to(state).as_posix()]={'sha512':hashlib.sha512(path.read_bytes()).hexdigest(),'mode':path.stat().st_mode&0o777}
    return answer

def inspect_origin():
    from lib.axiom_runtime import packaging
    verified=packaging.verify_installed(root,packaging.load_trust_registry(data['trust_registry']))
    manifest=json.loads((root/'.axiom-package-manifest.json').read_bytes());files={v['path']:v for v in manifest['files']};origins={}
    for name,module in tuple(sys.modules.items()):
        if name=='lib' or name.startswith(('lib.','axiom_control_center.')):
            path=getattr(module,'__file__',None)
            if path:
                path=Path(path).resolve();assert path.is_relative_to(root);relative=path.relative_to(root).as_posix()
                assert hashlib.sha512(path.read_bytes()).hexdigest()==files[relative]['sha512'];origins[name]=relative
    assert wire.writes==[]
    return {'release_id':verified['release_id'],'product_origins':origins,'provider_writes':0}
'''


class ActualPackageUpdateDomainProfileTests(actual_pair.PackageUpdateFixture,unittest.TestCase):
    """Actual signed fixture pair. A Git metadata is synthetic, not old delivery authority.

    This class has no TestUpdateContext. Only installed product modules run in
    children. External provider wire is explicitly synthetic/read-only; OPA,
    jobs, approvals, encrypted records and B capture/restore are genuine.
    """
    def setUp(self):
        super().setUp()
        self.opa=Path(os.environ['AXIOM_RUNTIME_TEST_OPA']).resolve(strict=True)
        self.token=self.folder/'read-only-provider.token';self.token.write_text('PUBLIC-SYNTHETIC-READ-ONLY-TOKEN');self.token.chmod(0o600)
        self.config['opa']=str(self.opa)
        self.config['integrations']={self.repo:{'token_file':str(self.token),'candidate_prefix':'axiom-candidates/','target_branch':'main'}}
        self.write_config();self.target=deepcopy(self.config);self.target['state_root']=str(self.folder/'verification')
        self.target_path.write_text(json.dumps(self.target));self.target_path.chmod(0o600)
        self.child('a',"app=create_runtime(config)\ntry:answer=app.jobs.cancel(data['initial_job_id'],actor=actor)\nfinally:app.close()",initial_job_id=self.jobs['queued']['id'])

    def profile_child(self,which,code,*,historical=False,**extra):
        body=''.join('    '+line+'\n' for line in code.splitlines())
        if historical:
            # Genuine noninitializing historical reader; do not make a restored
            # target look like the bound live source deployment at bootstrap.
            support=_REAL_PROFILE_SUPPORT.replace(
                'app=create_runtime(config);wire=ReadOnlyWire();app.providers=ProviderRegistry(config[\'integrations\'],wire)',
                'wire=ReadOnlyWire()')
            script=support+'\nfrom lib.axiom_runtime.package_updates import _operator as historical_reader\nwith historical_reader(config,actor) as (app,_lease):\n'+body
        else:script=_REAL_PROFILE_SUPPORT+'\ntry:\n'+body+'finally:app.close()\n'
        return self.child(which,script,trust_registry=str(self.trust),**extra)

    def assert_original_files(self,before,after):
        missing=sorted(set(before)-set(after))
        changed=sorted(name for name in set(before)&set(after) if before[name]!=after[name])
        diagnostics={'test_id':self.id(),'before':before,'after':after,'missing':missing,'changed':changed,
                     'added':sorted(set(after)-set(before))}
        # Captured by the private runner even on success, before any assertion;
        # no guessed missing names or fixture-private state are substituted.
        print('PACKAGE_UPDATE_OPAQUE_INVENTORY '+json.dumps(diagnostics,sort_keys=True),flush=True)
        self.assertEqual(missing,[],json.dumps(diagnostics,sort_keys=True))
        self.assertEqual(changed,[],json.dumps(diagnostics,sort_keys=True))

    def seed_native(self):
        return self.profile_child('a',r'''
parent,report=make_report('native')
recorded=run('intake_native_result',{'profile':native_core.PROFILE,'report_job_id':report['id']},'recorded')
duplicate=run('intake_native_result',{'profile':native_core.PROFILE,'report_job_id':report['id']},'duplicate')
assert recorded['result']['outcome']=='recorded' and duplicate['result']['outcome']=='duplicate'
failed=enqueue('intake_native_result',{'profile':native_core.PROFILE,'report_job_id':report['id']},'failed-finished')
real=app.evidence.put_deterministic;config_path=Path(data['config_path']);config_before=config_path.read_bytes();finishes=[]
def revoke_after_finished(*args,**kwargs):
    value=real(*args,**kwargs)
    if kwargs['metadata'].get('phase')=='finished':
        finishes.append(value['receipt']);current=json.loads(config_before);current['oidc']['grants']['operator']={repo:['viewer']}
        config_path.write_text(json.dumps(current));config_path.chmod(0o600)
    return value
app.evidence.put_deterministic=revoke_after_finished
try:failed=app.jobs.run_one(app.handlers,worker_id='actual-finished-authority-loss')
finally:
    app.evidence.put_deterministic=real;config_path.write_bytes(config_before);config_path.chmod(0o600)
assert failed['state']=='failed' and failed['result'] is None and failed['error']=='operator_authority_revoked' and len(finishes)==1
pending=enqueue('intake_native_result',{'profile':native_core.PROFILE,'report_job_id':report['id']},'pending')
for job in (recorded,duplicate,failed,pending):assert native.validate_snapshot(app,job)
assert all(row['intake_job_id']!=failed['id'] for row in native.history(app,repo)['entries'])
answer={'recorded':recorded,'duplicate':duplicate,'failed_finished':failed,'pending':pending,'finished_metadata':finishes[0]['metadata'],'files':opaque_files(),'report':report,'parent':parent,'origin':inspect_origin()}
''')

    def test_old_approved_apply_is_retained_and_replacement_needs_new_independent_review(self):
        seeded=self.profile_child('a',r'''
parent,report=make_report('old-approved')
old=enqueue('apply_proposal',{'proposal_job_id':report['id']},'old-apply');old=current_review(old)
assert old['state']=='queued' and old['approval'] is not None
answer={'old':old,'parent':parent,'report':report,'approval_cipher':approval_cipher(old['id']),'events':app.jobs.events(old['id']),'origin':inspect_origin()}
''')
        self.admit_update()
        observed=self.profile_child('b',r'''
from lib.axiom_runtime.package_updates import operate
old=app.jobs.get(data['old_id']);assert app.jobs.run_one(app.handlers) is None
try:current_review(old)
except RuntimeFault as error:denied=error.code
else:raise AssertionError('Old approval was renewed')
new_report=run('prepare_proposal',{'evaluation_job_id':data['assessment_id'],'export_profile':'governance-domain-native-report-v1'},'B-report')
answer={'old':app.jobs.get(old['id']),'denied':denied,'approval_cipher':approval_cipher(old['id']),'new_report':new_report,'origin':inspect_origin()}
''',old_id=seeded['old']['id'],assessment_id=seeded['parent']['id'])
        self.assertEqual(observed['approval_cipher'],seeded['approval_cipher'])
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=seeded['old']['id'],idempotency_key='fresh-reviewed-apply',selection=[{'source_kind':'job','source_id':seeded['report']['id'],'target_id':observed['new_report']['id']}])
        inspected=self.profile_child('b',r'''
fresh=app.jobs.get(data['fresh_id']);assert fresh['state']=='awaiting_approval' and fresh['approval'] is None
assert app.jobs.run_one(app.handlers) is None
try:app.jobs.approve(fresh['id'],actor=actor,plan_digest=fresh['plan_digest'])
except RuntimeFault as error:assert error.code=='self_approval_forbidden'
else:raise AssertionError('Self-review accepted')
reviewed=current_review(fresh);assert reviewed['state']=='queued'
answer={'fresh':fresh,'reviewed':reviewed,'old':app.jobs.get(data['old_id']),'old_approval_cipher':approval_cipher(data['old_id']),'origin':inspect_origin()}
''',fresh_id=linked['new_job_id'],old_id=seeded['old']['id'])
        self.assertEqual(inspected['old_approval_cipher'],seeded['approval_cipher'])
        self.assertEqual(inspected['old']['payload'],seeded['old']['payload'])
        self.assertNotEqual(inspected['fresh']['plan_digest'],seeded['old']['plan_digest'])
        self.assertEqual(inspected['old']['state'],'cancelled')

    def test_actual_unknown_and_retained_running_claim_are_never_replayed(self):
        seeded=self.profile_child('a',r'''
unknown=enqueue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},'uncertain')
claimed,_=app.jobs._claim('actual-expired-cancelled',0.02);assert claimed['id']==unknown['id']
app.jobs.cancel(unknown['id'],actor=actor);time.sleep(0.05);app.jobs.recover();unknown=app.jobs.get(unknown['id']);assert unknown['state']=='outcome_unknown'
running=enqueue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},'retained-running')
claimed,_=app.jobs._claim('actual-retained-claim',300);assert claimed['id']==running['id'];running=app.jobs.get(running['id']);assert running['state']=='running'
answer={'unknown':unknown,'running':running,'events':{job['id']:app.jobs.events(job['id']) for job in (unknown,running)},'origin':inspect_origin()}
''')
        self.admit_update()
        seen=self.profile_child('b',r'''
from lib.axiom_runtime.package_updates import application_status
assert app.jobs.run_one(app.handlers) is None
app.jobs.recover()
rows={j:app.jobs.get(j) for j in data['ids']}
assert rows[data['ids'][0]]['state']=='outcome_unknown' and rows[data['ids'][1]]['state']=='running'
answer={'jobs':rows,'status':application_status(app,data['update_id'],actor=actor),'origin':inspect_origin()}
''',ids=[seeded['unknown']['id'],seeded['running']['id']],update_id=self.update_id)
        for name,disposition in (('unknown','held_unknown'),('running','refused')):
            old=seeded[name];self.assertEqual(seen['jobs'][old['id']]['payload'],old['payload'])
            row=next(row for row in seen['status']['work'] if row['job_id']==old['id']);self.assertEqual(row['disposition'],disposition)
        refused=self.profile_child('b',r'''
from lib.axiom_runtime.package_updates import application_reprepare
codes=[]
for identifier in data['ids']:
    try:application_reprepare(app,data['update_id'],identifier,'no-replay-'+identifier,actor=actor)
    except RuntimeFault as error:codes.append(error.code)
    else:raise AssertionError('Uncertain/running work replayed')
answer={'codes':codes,'origin':inspect_origin()}
''',ids=[seeded['unknown']['id'],seeded['running']['id']],update_id=self.update_id)
        self.assertEqual(len(refused['codes']),2)

    def test_live_A_worker_operating_lease_blocks_update_without_state_rewrite(self):
        seeded=self.profile_child('a',r'''
job=enqueue('intake_evidence',{'content_base64':'ZGF0YQ==','metadata':{}},'live-worker')
answer={'job':job,'origin':inspect_origin()}
''')
        ready=self.folder/'actual-worker-ready.json';release=self.folder/'actual-worker-release';input_file=self.folder/'actual-worker-input.json';log=self.folder/'actual-worker.log'
        input_file.write_text(json.dumps({'config_path':str(self.config_path),'actor':self.actor,'repo':self.repo,'trust_registry':str(self.trust)}));input_file.chmod(0o600)
        preface="""import sys,json,base64,os,time
from pathlib import Path
root=Path(sys.argv[1]).resolve(strict=True);sys.path[:0]=[str(root/'scripts'),str(root/'services/control-center-api')]
from lib.axiom_runtime.bootstrap import load_config,create_runtime
from lib.axiom_runtime.contracts import RuntimeFault
data=json.loads(Path(sys.argv[2]).read_bytes());config=load_config(data['config_path']);actor=data['actor'];repo=data['repo']
"""
        worker=preface+_REAL_PROFILE_SUPPORT+r'''
try:
    ready=Path(sys.argv[3]);release=Path(sys.argv[4]);original=app.handlers['intake_evidence']
    def paused_actual_handler(job,cancelled):
        ready.write_text(json.dumps({'pid':os.getpid(),'job_id':job['id'],'attempt':job['attempt']}));ready.chmod(0o600)
        deadline=time.monotonic()+30
        while not release.exists():
            if cancelled() or time.monotonic()>deadline:raise RuntimeFault('test_owned_live_worker_deadline')
            time.sleep(0.01)
        return original(job,cancelled)
    completed=app.jobs.run_one({**app.handlers,'intake_evidence':paused_actual_handler},worker_id='actual-live-A-worker')
    assert completed['state']=='succeeded';print(json.dumps({'completed':completed['id'],'origin':inspect_origin()}))
finally:app.close()
'''
        env={'PATH':str(Path(sys.executable).parent)+os.pathsep+os.defpath,'PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1','TMPDIR':str(self.folder)}
        process=None
        with log.open('wb') as output:
            log.chmod(0o600)
            process=subprocess.Popen([sys.executable,'-B','-c',worker,str(self.a_root),str(input_file),str(ready),str(release)],cwd=self.folder,env=env,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                deadline=time.monotonic()+15
                while not ready.exists():
                    self.assertIsNone(process.poll(),'actual A worker exited before ready')
                    self.assertLess(time.monotonic(),deadline);self.assertLessEqual(log.stat().st_size,1024**2);time.sleep(0.01)
                actual=json.loads(ready.read_bytes());self.assertEqual(actual['pid'],process.pid);self.assertEqual(actual['job_id'],seeded['job']['id'])
                refusal=self.child('b',r'''
from lib.axiom_runtime.package_updates import operate
from lib.axiom_runtime.backups import BackupError
try:operate(config,'plan',actor=actor,source_root=data['a'],target_root=data['b'],trust_registry=data['trust'],operation_key='refuse-live-A')
except BackupError as error:answer={'code':str(error)}
else:raise AssertionError('Live A lease was not excluded')
''',a=str(self.a_root),b=str(self.b_root),trust=str(self.trust))
                self.assertEqual(refusal['code'],'snapshot_runtime_active')
                state=self.child('a',r'''
app=create_runtime(config)
try:
    from lib.axiom_runtime import recovery
    with app.jobs.store.transaction(write=False) as session:
        record=recovery._repository_document(app.jobs,session,repo)
        assert recovery.anchor(record) is None
    job=app.jobs.get(data['job']);assert job['state']=='running';answer={'job':job}
finally:app.close()
''',job=seeded['job']['id'])
                self.assertEqual(state['job']['payload'],seeded['job']['payload'])
            finally:
                release.write_text('release actual handler\n');release.chmod(0o600)
                try:code=process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL);code=process.wait(timeout=10)
        self.assertEqual(code,0,log.read_text(errors='replace')[-4000:])

    def test_pending_native_and_failed_finished_custody_survive_real_B_capture_and_restore(self):
        seeded=self.seed_native();self.plan_update();self.capture_update();self.verify_update()
        verified=self.profile_child('b',r'''
for identifier in data['ids']:assert native.validate_snapshot(app,app.jobs.get(identifier))
answer={'jobs':{j:app.jobs.get(j) for j in data['ids']},'files':opaque_files(),'history':native.history(app,repo),'origin':inspect_origin()}
''',historical=True,config_path=str(self.target_path),ids=[seeded[k]['id'] for k in ('recorded','duplicate','failed_finished','pending')])
        self.assert_original_files(seeded['files'],verified['files'])
        self.operation('activate',update_id=self.update_id);self.operation('admit',update_id=self.update_id)
        linked=self.operation('reprepare',update_id=self.update_id,old_job_id=seeded['pending']['id'],idempotency_key='fresh-B-native')
        done=self.profile_child('b',r'''
completed=app.jobs.run_one(app.handlers);assert completed['id']==data['fresh_id'] and completed['state']=='succeeded'
assert completed['result']['outcome']=='duplicate' and completed['result']['record']==data['core_ref']
assert native.validate_snapshot(app,completed)
answer={'completed':completed,'old_failed':app.jobs.get(data['failed_id']),'history':native.history(app,repo),'origin':inspect_origin()}
''',fresh_id=linked['new_job_id'],core_ref=seeded['recorded']['result']['record'],failed_id=seeded['failed_finished']['id'])
        self.assertEqual(done['old_failed']['state'],'failed');self.assertIsNone(done['old_failed']['result'])
        self.assertFalse(done['completed']['result']['freshness_renewed'])

    def test_missing_owned_native_dependency_is_refused_by_real_restored_reader(self):
        seeded=self.seed_native();self.plan_update();self.capture_update();self.verify_update()
        selected={'core':seeded['recorded']['result']['record'],
            'started':seeded['recorded']['result']['attempts']['started'],
            'finished':seeded['recorded']['result']['attempts']['finished']}
        verified=self.profile_child('b',r'''
job=app.jobs.get(data['job_id']);assert native.validate_snapshot(app,job);refusals={}
for phase,reference in data['selected'].items():
    paths=list(app.evidence.root.rglob(reference['id']+'.receipt'));assert len(paths)==1;path=paths[0];saved=path.read_bytes()
    path.unlink()
    try:
        try:native.validate_snapshot(app,job)
        except RuntimeFault as error:
            assert error.code=='native_manual_stored_contract_invalid',error.code;refusals[phase]=error.code
        else:raise AssertionError('Missing owned '+phase+' accepted')
    finally:path.write_bytes(saved);path.chmod(0o600)
    assert native.validate_snapshot(app,job)
answer={'refusals':refusals,'files':opaque_files(),'origin':inspect_origin()}
''',historical=True,config_path=str(self.target_path),job_id=seeded['recorded']['id'],selected=selected)
        self.assertEqual(set(verified['refusals']),set(selected));self.assert_original_files(seeded['files'],verified['files'])

    def test_mechanical_authenticated_historical_conflict_has_conditional_full_custody(self):
        # Authorized Root mechanical seed, explicitly separate from genuine
        # unchanged-native recorded/duplicate business positives above.
        seeded=self.profile_child('a',r'''
parent,report=make_report('mechanical-historical-conflict')
_,_,incoming,_=native._graph(app,repo,report['id'])
earlier=deepcopy(incoming);earlier['source']['evaluation_digest']='0'*128;del earlier['source']['semantic_digest'];earlier['source']['semantic_digest']=digest(earlier)
native_core.validate_record(earlier)
old=app.evidence.put_deterministic(repo,purpose=native.RECORD_PURPOSE,key=earlier['processing_key'],content=native_core.encoded(earlier,native_core.CAPS['record']),metadata=native._metadata('recorded_manual_result',earlier['processing_key']))
completed=run('intake_native_result',{'profile':native_core.PROFILE,'report_job_id':report['id']},'mechanical-conflict')
assert completed['result']['outcome']=='conflict' and completed['result']['record']['id']==old['receipt']['id']
assert native.validate_snapshot(app,completed)
answer={'job':completed,'files':opaque_files(),'scope':'mechanical authenticated historical variant, not unchanged same-graph conflict','origin':inspect_origin()}
''')
        self.plan_update();self.capture_update();self.verify_update()
        seen=self.profile_child('b',r'''
job=app.jobs.get(data['job_id']);assert native.validate_snapshot(app,job)
reference=job['result']['conflict'];assert reference is not None
paths=list(app.evidence.root.rglob(reference['id']+'.receipt'));assert len(paths)==1;path=paths[0];saved=path.read_bytes();path.unlink()
try:
    try:native.validate_snapshot(app,job)
    except RuntimeFault as error:assert error.code=='native_manual_stored_contract_invalid',error.code
    else:raise AssertionError('Missing conditional conflict receipt accepted')
finally:path.write_bytes(saved);path.chmod(0o600)
assert native.validate_snapshot(app,job)
answer={'job':job,'files':opaque_files(),'origin':inspect_origin(),'missing_conflict_refused':True}
''',historical=True,config_path=str(self.target_path),job_id=seeded['job']['id'])
        self.assertEqual(seen['job']['result'],seeded['job']['result']);self.assert_original_files(seeded['files'],seen['files'])
