"""Installer admission and disposable-host boundaries; no real host mutations."""
from copy import deepcopy
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_package_update_qualification', ROOT / 'tests/integration/run_package_update.py')
update = importlib.util.module_from_spec(spec); spec.loader.exec_module(update)


def nodes(items):
    for item in items:
        yield item
        for key in ('block','rescue','always'): yield from nodes(item.get(key, []))


class PackageUpdateDeployment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.play = yaml.safe_load((ROOT/'infra/ansible/runtime.yml').read_text())[0]
        cls.tasks = list(nodes(cls.play['pre_tasks'] + cls.play.get('tasks', [])))
        cls.by_name = {v['name']:v for v in cls.tasks if 'name' in v}
        cls.validator = cls.play['vars']['axiom_v2_update_proof_check']

    def proof(self):
        return {'profile':'axiom-runtime-package-update-v1','update_id':'a'*32,'phase':'restore_verified',
            'pair':{'source':{'release_id':'b'*128},'target':{'release_id':'c'*128}},
            's0_digest':'d'*128,'s1_digest':'e'*128,
            'checkpoint':{'content_digest':'f'*128,'context_digest':'1'*128,'size_bytes':4096},
            'restore':{'checkpoint_digest':'f'*128,'s1_digest':'e'*128,'closure_digest':'2'*128},
            'rollback_allowed':False,'admitted':False}

    def validate(self, value, phases='restore_verified,activated,admitted'):
        # Execute the actual pure checker embedded in the Ansible command.
        stdin=io.TextIOWrapper(io.BytesIO(json.dumps(value).encode()));stdout=io.StringIO()
        with patch.object(sys,'argv',['proof','a'*32,'b'*128,'c'*128,phases]), patch.object(sys,'stdin',stdin), contextlib.redirect_stdout(stdout):
            exec(compile(self.validator,'runtime.yml:update_proof_check','exec'),{})
        return json.loads(stdout.getvalue())

    def test_exact_kernel_pair_and_real_restore_commitments_are_required(self):
        self.assertEqual(self.validate(self.proof())['phase'],'restore_verified')
        for path,value in [(('profile',),'unknown'),(('update_id',),'z'*32),
            (('pair','source','release_id'),'9'*128),(('pair','target','release_id'),'8'*128),
            (('restore','checkpoint_digest'),'7'*128),(('restore','s1_digest'),'6'*128),
            (('restore','closure_digest'),'bad'),(('checkpoint','size_bytes'),True),
            (('checkpoint','size_bytes'),0),(('phase',),'blocked'),(('rollback_allowed',),True),
            (('admitted',),1),(('s0_digest',),'invalid')]:
            with self.subTest(path=path):
                d=self.proof();selected=d
                for key in path[:-1]:selected=selected[key]
                selected[path[-1]]=value
                with self.assertRaises(ValueError):self.validate(d)

    def test_backup_declarations_or_liveness_cannot_replace_update_evidence(self):
        for value in ({'database_compatibility_confirmed':True,'database_backup_verified':True},
                      {'status':'ok'}, {'profile':'axiom-runtime-package-update-v1','phase':'restore_verified'}):
            with self.subTest(value=value), self.assertRaises(ValueError):self.validate(value)
        d=self.proof();d['restore']=None
        with self.assertRaises(ValueError):self.validate(d)

    def test_actual_activation_is_after_switch_and_before_any_service_start(self):
        block=self.by_name['Activate candidate and recover compatible prior services on failure']['block']
        names=[v['name']for v in block]
        ordered=['Stop existing services before switching paired code and environment',
            'Read genuine staged B update and fresh restore facts',
            'Select verified code and Python environment atomically per link',
            'Record actual B activation after switching and before starting services',
            'Verify the actual activation marker before service start',
            'Start or restart services when release or configuration changed']
        self.assertEqual(sorted(names.index(v)for v in ordered),[names.index(v)for v in ordered])
        argv=self.by_name[ordered[3]]['ansible.builtin.command']['argv']
        self.assertIn('{{ axiom_v2_base }}/current-env/bin/python',argv)
        self.assertIn('{{ axiom_v2_base }}/current/scripts/axiom_runtime.py',argv)
        self.assertIn('package-update-activate',argv)
        self.assertTrue(all('package-update-admit'not in v.get('ansible.builtin.command',{}).get('argv',[])for v in self.tasks))
        d=self.proof()
        with self.assertRaises(ValueError):self.validate(d,'activated,admitted')
        d['phase']='activated';self.assertEqual(self.validate(d,'activated,admitted')['phase'],'activated')

    def test_rescue_keeps_state_and_services_stopped_without_schema_only_rollback(self):
        rescue=self.by_name['Activate candidate and recover compatible prior services on failure']['rescue']
        self.assertEqual(rescue[0]['ansible.builtin.systemd_service']['state'],'stopped')
        self.assertIn('ansible.builtin.fail',rescue[-1])
        for task in nodes(rescue):
            self.assertNotIn(task.get('ansible.builtin.systemd_service',{}).get('state'),('started','restarted'))
            self.assertNotIn('ansible.builtin.copy',task)
        text=json.dumps(rescue)
        self.assertNotIn('os.replace',text)
        self.assertNotIn('restore-runtime',text)

    def test_transient_operator_credentials_are_not_runtime_writable_or_retained_state(self):
        directory=self.by_name['Allocate private controller credentials outside retained runtime state']['ansible.builtin.tempfile']
        self.assertEqual(directory['path'],'/run')
        for name in ['Supply a private current configuration to the exclusive controller','Supply only the opaque update ID to the controller request']:
            value=self.by_name[name]['ansible.builtin.copy'];self.assertEqual(value['owner'],'root');self.assertEqual(value['mode'],'0600')
        acl=self.by_name['Grant read only credentials without runtime ownership or write access']['ansible.builtin.command']['argv']
        self.assertIn('u:{{ axiom_v2_user }}:r--',acl)
        cleanup=self.by_name['Remove only this invocation transient controller credentials']['ansible.builtin.file']
        self.assertEqual(cleanup,{'path':'{{ axiom_v2_update_credentials.path }}','state':'absent'})

    def facts(self):
        return {'system':'Linux','euid':0,'github_actions':'true','repository':'joku-dev/devsecops-governance-framework',
            'pid1':'systemd','ubuntu':True,'machine_id':'machine1','requested_machine_id':'machine1',
            'marker_regular':True,'marker_uid':0,'marker_mode':0o600,'marker_nlink':1,
            'run_id':'123','marker':{'purpose':'axiom-package-update-disposable-v1','machine_id':'machine1','run_id':'123','repository':'joku-dev/devsecops-governance-framework'},'existing_installations':[]}

    def test_disposable_marker_and_empty_host_are_both_mandatory(self):
        update.validate_disposable_facts(self.facts())
        for key,value in [('system','Darwin'),('euid',501),('github_actions','false'),('pid1','launchd'),
            ('requested_machine_id','foreign'),('marker_uid',1000),('marker_mode',0o644),('marker_nlink',2),
            ('marker',{}),('existing_installations',['/opt/axiom-v2']),('run_id','')]:
            with self.subTest(key=key):
                d=self.facts();d[key]=value
                with self.assertRaises(ValueError):update.validate_disposable_facts(d)

    def test_host_refusal_precedes_any_child_or_installer_process(self):
        argv=['--disposable-machine-id','no','--ansible-playbook','/unused','--runtime-python','/unused',
            '--source-archive','/unused','--source-archive-sha512','a'*128,'--target-archive','/unused',
            '--target-archive-sha512','b'*128,'--target-revision','c'*40,'--trust-registry','/unused',
            '--opa','/unused','--output','/unused-output']
        with patch.object(update,'collect_disposable_facts',side_effect=ValueError('not disposable')), \
             patch.object(update.subprocess,'run',side_effect=AssertionError('process before guard')) as run:
            with self.assertRaisesRegex(ValueError,'not disposable'):update.main(argv)
        run.assert_not_called()

    def test_retained_job_event_prefix_and_storage_loss_cannot_hide_behind_new_work(self):
        before={'immutable_jobs':{'old':{'payload':{'original':True},'result':None}},'events':{'old':[{'kind':'queued'}]},
            'storage_files':{'evidence/core':'hash'},'history':{'profile':{'entries':[1]}}}
        after=deepcopy(before);after['immutable_jobs']['new']={'payload':{'fresh':True}};after['events']['old'].append({'kind':'cancelled'})
        update.compare_retained(before,after)
        for key in ('immutable_jobs','events','storage_files','history'):
            with self.subTest(key=key):
                tampered=deepcopy(after);tampered[key]={}
                with self.assertRaises((ValueError,KeyError)):update.compare_retained(before,tampered)


class SafeInstallationFailureDiagnostics(unittest.TestCase):
    def failure(self, task='Check actual API liveness', **fields):
        value={'rc':1,'changed':False,**fields}
        return ('TASK ['+task+'] ********************************\nfatal: [localhost]: FAILED! => '+json.dumps(value)+'\n').encode()

    def test_exact_role_tasks_and_first_cause_survive_rescue_failure(self):
        allowed=update.role_task_names()
        self.assertIn('Gathering Facts',allowed)
        self.assertIn('Check actual API liveness',allowed)
        raw=self.failure(stderr='RuntimeFault: provider_credential_unavailable')
        raw+=self.failure('Refuse implicit rollback of gated retained state',rc=2)
        result=update.safe_ansible_failure(raw,allowed)
        self.assertEqual(result['first_failure'],{'task':'Check actual API liveness','outcome':'failed','rc':1,
            'censored':False,'runtime_fault_codes':['provider_credential_unavailable']})
        self.assertEqual(result['last_failure']['task'],'Refuse implicit rollback of gated retained state')
        self.assertEqual(result['last_failure']['rc'],2)

    def test_loop_failure_item_does_not_escape_and_inspection_cleanup_race_does_not_mask_it(self):
        secret='PRIVATE_ITEM_NOT_EXPORTED'
        raw=('TASK [Start or restart services when release or configuration changed] ***\nfailed: [localhost] (item='+secret+') => {"rc":2}\n').encode()
        projected=update.safe_ansible_failure(raw,update.role_task_names())
        self.assertEqual(projected['last_failure']['rc'],2)
        self.assertEqual(projected['last_failure']['outcome'],'failed')
        self.assertNotIn(secret,json.dumps(projected))
        class Process:
            def __init__(self):
                read,write=os.pipe();os.close(write);self.stdout=os.fdopen(read,'rb')
            def poll(self):return None
            def wait(self,timeout=None):return 0
            def kill(self):raise ProcessLookupError('private cleanup race')
        with patch.object(update.subprocess,'Popen',side_effect=lambda *a,**k:Process()):
            result=update.own_unit_status('axiom-v21-update-1234abcd')
        self.assertTrue(all(v['inspection']=='completed'for v in result.values()))
        self.assertNotIn('private cleanup race',json.dumps(result))

    def test_secrets_unknown_tasks_codes_and_no_log_text_never_leave_projection(self):
        secret='PRIVATE_TOKEN_DSN_KEY_DO_NOT_EXPORT'
        raw=self.failure(secret,rc=True,stdout=secret,msg=secret,stderr='RuntimeFault: '+secret)
        result=update.safe_ansible_failure(raw,update.role_task_names())
        self.assertIsNone(result['last_failure']['task']);self.assertIsNone(result['last_failure']['rc'])
        self.assertNotIn(secret,json.dumps(result))
        for fields in ({'censored':secret},{'_ansible_no_log':True}):
            value=update.safe_ansible_failure(self.failure(stderr='RuntimeFault: provider_credential_unavailable',**fields),update.role_task_names())
            self.assertTrue(value['last_failure']['censored']);self.assertEqual(value['last_failure']['runtime_fault_codes'],[])
            self.assertNotIn(secret,json.dumps(value))
        for rc in ('2',2.0,2**40):
            self.assertIsNone(update.safe_ansible_failure(self.failure(rc=rc),update.role_task_names())['last_failure']['rc'])
        line='AXIOM package update failed. [reason=package_update_admission_required]'
        good=update.safe_ansible_failure(self.failure(stderr=line),update.role_task_names())
        self.assertEqual(good['last_failure']['runtime_fault_codes'],['package_update_admission_required'])
        bad=update.safe_ansible_failure(self.failure(stderr='prefix '+line,msg=line),update.role_task_names())
        self.assertEqual(bad['last_failure']['runtime_fault_codes'],[])

    def test_tail_bounds_malformed_results_and_unknown_task_reset(self):
        raw=b'X'*(update.DIAGNOSTIC_LOG_BYTES+100)+b'\n'+self.failure()
        bounded=update.safe_ansible_failure(raw,update.role_task_names())
        self.assertTrue(bounded['log_tail_truncated']);self.assertLess(len(json.dumps(bounded)),2048)
        with tempfile.TemporaryDirectory()as folder:
            path=Path(folder)/'private.log';path.write_bytes(raw)
            self.assertEqual(update.failure_from_log(path,update.role_task_names()),bounded)
        malformed=update.safe_ansible_failure(b'TASK [Gathering Facts] ***\nfatal: [localhost]: UNREACHABLE! => {not-json',update.role_task_names())
        self.assertEqual(malformed['last_failure']['outcome'],'unreachable');self.assertIsNone(malformed['last_failure']['rc'])
        raw=b'TASK [Gathering Facts] ***\nTASK ['+b'Z'*300+b'] ***\nfatal: [localhost]: FAILED! => {}'
        self.assertIsNone(update.safe_ansible_failure(raw,update.role_task_names())['last_failure']['task'])

    def test_systemctl_projection_rejects_private_unknown_duplicate_and_oversize_values(self):
        raw=b'ActiveState=failed\nSubState=failed\nResult=exit-code\nExecMainCode=1\nExecMainStatus=2\nLoadState=loaded\n'
        parsed=update.safe_unit_status(raw)
        self.assertEqual(parsed,{'ActiveState':'failed','SubState':'failed','Result':'exit-code','ExecMainCode':1,'ExecMainStatus':2,'LoadState':'loaded'})
        secret='PRIVATE_ENV_EXECSTART_STATUS_TEXT'
        result=update.safe_unit_status(raw+('Environment='+secret+'\nExecStart='+secret+'\nStatusText='+secret+'\nActiveState='+secret+'\n').encode())
        self.assertIsNone(result['ActiveState']);self.assertNotIn(secret,json.dumps(result))
        self.assertTrue(all(v is None for v in update.safe_unit_status(b'X'*4097).values()))
        self.assertIsNone(update.safe_unit_status(b'ExecMainStatus=999\n')['ExecMainStatus'])

    def test_own_unit_inspection_is_exact_read_only_and_output_capped(self):
        class Process:
            def __init__(self,data):
                read,write=os.pipe();os.write(write,data);os.close(write);self.stdout=os.fdopen(read,'rb');self.killed=False
            def poll(self):return 0
            def wait(self,timeout=None):return 0
            def kill(self):self.killed=True
        commands=[];processes=[]
        def popen(command,**kwargs):
            commands.append(command);self.assertIs(kwargs['stderr'],update.subprocess.DEVNULL)
            p=Process(b'ActiveState=failed\nExecMainStatus=2\n');processes.append(p);return p
        with patch.object(update.subprocess,'Popen',side_effect=popen):
            result=update.own_unit_status('axiom-v21-update-1234abcd')
        self.assertEqual(set(result),{'api','worker'});self.assertTrue(all(v['inspection']=='completed'for v in result.values()))
        for kind,command in zip(('api','worker'),commands):
            self.assertEqual(command[:4],['/usr/bin/systemctl','show','axiom-v21-update-1234abcd-'+kind+'.service','--no-pager'])
            self.assertEqual(command[4:],['--property='+v for v in update.SYSTEMCTL_FIELDS])
        with patch.object(update.subprocess,'Popen',side_effect=AssertionError('foreign unit inspection')):
            with self.assertRaises(ValueError):update.own_unit_status('other-service')
        overflow=[]
        def oversized(*args,**kwargs):
            p=Process(b'X'*4097);overflow.append(p);return p
        with patch.object(update.subprocess,'Popen',side_effect=oversized):
            result=update.own_unit_status('axiom-v21-update-1234abcd')
        self.assertTrue(all(v['inspection']=='unavailable'for v in result.values()))
        self.assertTrue(all(p.stdout.closed for p in overflow))

    def test_synthetic_disk_token_uses_exact_ordinary_private_file_boundary(self):
        spec=importlib.util.spec_from_file_location('actual_private_credentials',ROOT/'scripts/lib/private_credentials.py')
        credentials=importlib.util.module_from_spec(spec);spec.loader.exec_module(credentials)
        with tempfile.TemporaryDirectory()as folder:
            path=Path(folder)/'synthetic-token';path.write_bytes(b'SYNTHETIC-CI-TOKEN');path.chmod(0o640)
            with self.assertRaises(ValueError):credentials.check_private_file(path)
            update.own_synthetic_token(path,os.geteuid(),os.getegid());credentials.check_private_file(path)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            other=Path(folder)/'other';other.write_bytes(b'PRIVATE-NOT-SYNTHETIC');other.chmod(0o600)
            with self.assertRaises(ValueError):update.own_synthetic_token(other,os.geteuid(),os.getegid())
            linked=Path(folder)/'linked';linked.symlink_to(path)
            with self.assertRaises(OSError):update.own_synthetic_token(linked,os.geteuid(),os.getegid())


if __name__=='__main__':unittest.main()
