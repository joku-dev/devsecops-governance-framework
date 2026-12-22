"""Installer admission and disposable-host boundaries; no real host mutations."""
from copy import deepcopy
import ast
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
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


class SafeOwnServiceJournalReasons(unittest.TestCase):
    prefix='axiom-v21-update-1234abcd'
    def message(self,code):return update.STARTUP_REASON_PREFIX+code+']'
    def row(self,message,unit=None,**extra):
        return json.dumps({'_SYSTEMD_UNIT':unit or self.prefix+'-api.service','MESSAGE':message,**extra}).encode()+b'\n'
    def parse(self,raw):return update.safe_journal_reasons(raw,self.prefix+'-api.service')
    def inspect(self,*,data=None,timeout=False,kill_race=False,returncode=0,unreapable=False):
        # Synthetic process/pipe/selector facts only; never executes journalctl.
        clock=[100.0];processes=[];commands=[];current=[None]
        class Selector:
            def __enter__(self):self.key=None;return self
            def __exit__(self,*args):pass
            def register(self,file,events):self.key=SimpleNamespace(fd=42,fileobj=file)
            def unregister(self,file):self.key=None
            def get_map(self):return {}if self.key is None else {42:self.key}
            def select(self,timeout):return [(self.key,1)]
        class Process:
            def __init__(self,body):
                self.body=body;self.offset=0;self.killed=False;self.waits=[];self.returncode=None
                self.stdout=SimpleNamespace(closed=False)
                self.stdout.close=lambda:setattr(self.stdout,'closed',True)
            def poll(self):return self.returncode
            def wait(self,timeout=None):
                self.waits.append(timeout)
                if unreapable:raise update.subprocess.TimeoutExpired('private inspector',timeout)
                self.returncode=-9 if self.killed else returncode;return self.returncode
            def kill(self):
                self.killed=True
                if kill_race:raise ProcessLookupError('PRIVATE_ERROR_NOT_EXPORTED')
        def popen(command,**kwargs):
            commands.append(command)
            self.assertIs(kwargs['stdout'],update.subprocess.PIPE);self.assertIs(kwargs['stderr'],update.subprocess.DEVNULL)
            unit=command[2].removeprefix('--unit=')
            body=data if data is not None else self.row(self.message('runtime_os_error_13'),unit=unit)
            process=Process(body);processes.append(process);current[0]=process
            if timeout:clock[0]+=6
            return process
        def read(fd,count):
            self.assertEqual(fd,42);self.assertLessEqual(count,8192)
            process=current[0];chunk=process.body[process.offset:process.offset+count];process.offset+=len(chunk);return chunk
        stdout=io.StringIO();stderr=io.StringIO()
        with patch.object(update.subprocess,'Popen',side_effect=popen),patch.object(update.selectors,'DefaultSelector',Selector),\
             patch.object(update.os,'read',side_effect=read),patch.object(update.time,'monotonic',side_effect=lambda:clock[0]),\
             patch.object(update.Path,'open',side_effect=AssertionError('Raw journal disk write/read forbidden')),\
             contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
            result=update.own_unit_public_reasons(self.prefix,since_usec=123456789)
        self.assertEqual(stdout.getvalue(),'');self.assertEqual(stderr.getvalue(),'')
        return result,commands,processes

    def test_public_startup_literals_match_current_cli_and_parse_exactly(self):
        tree=ast.parse((ROOT/'scripts/axiom_runtime.py').read_text())
        assignment=next(n for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(v,ast.Name)and v.id=='PUBLIC_FAILURE_REASONS'for v in n.targets))
        self.assertEqual(update.PUBLIC_STARTUP_REASONS,frozenset(ast.literal_eval(assignment.value.args[0])))
        self.assertEqual(len(update.PUBLIC_STARTUP_REASONS),27)
        codes=sorted(update.PUBLIC_STARTUP_REASONS)+['runtime_configuration_or_operation_failed','runtime_os_error_0','runtime_os_error_4095']
        result=self.parse(b''.join(self.row(self.message(code))for code in codes))
        self.assertEqual(result['reason_codes'],sorted(codes));self.assertEqual(result['matched_messages'],30)
        self.assertFalse(result['truncated'])

    def test_wrong_units_private_messages_and_nonstring_fields_are_never_exported(self):
        secret='PRIVATE_TOKEN_DSN_PATH_ENV_KEY'
        valid=self.message('runtime_os_error_13')
        rows=[self.row(valid,unit='other.service'),self.row(valid,unit=[self.prefix+'-api.service']),
            self.row([valid]),self.row(secret),self.row('prefix '+valid),self.row(valid+' '+secret),self.row(valid+'\n'+secret),
            json.dumps({'MESSAGE':valid,'secret':secret}).encode()+b'\n']
        for raw in rows:
            with self.subTest(raw_shape=len(raw)):
                value=self.parse(raw);self.assertEqual(value['reason_codes'],[]);self.assertNotIn(secret,json.dumps(value))
        result=self.parse(self.row(valid,SECRET_ENV=secret,ExecStart=secret,DSN=secret))
        self.assertEqual(result['reason_codes'],['runtime_os_error_13']);self.assertNotIn(secret,json.dumps(result))

    def test_errno_range_spelling_unknown_and_embedded_codes_are_refused(self):
        for code in ('runtime_os_error_4096','runtime_os_error_-1','runtime_os_error_01','runtime_os_error_+1',
                     'runtime_os_error_0000','runtime_os_error_1.0','runtime_os_error_999999999','runtime_os_error_13/path',
                     'unknown_private_reason','provider_credential_unavailable'):
            with self.subTest(code=code):self.assertEqual(self.parse(self.row(self.message(code)))['reason_codes'],[])
        self.assertEqual(self.parse(self.row('RuntimeFault: runtime_os_error_13'))['reason_codes'],[])

    def test_journal_json_byte_line_count_depth_and_duplicate_bounds(self):
        self.assertTrue(self.parse(b'X'*(update.JOURNAL_BYTES+1))['truncated'])
        self.assertTrue(self.parse(self.row(self.message('runtime_os_error_1'))*65)['truncated'])
        self.assertTrue(self.parse(self.row(self.message('runtime_os_error_1'),extra='X'*8192))['truncated'])
        unit=json.dumps(self.prefix+'-api.service');msg=json.dumps(self.message('runtime_os_error_1'))
        raws=[b'{bad}',b'\xff\xfe',b'['*2000+b'0'+b']'*2000,
              ('{"_SYSTEMD_UNIT":'+unit+',"_SYSTEMD_UNIT":'+unit+',"MESSAGE":'+msg+'}').encode(),
              ('{"_SYSTEMD_UNIT":'+unit+',"MESSAGE":'+msg+',"MESSAGE":'+msg+'}').encode()]
        for raw in raws:
            with self.subTest(length=len(raw)):self.assertEqual(self.parse(raw)['reason_codes'],[])
        self.assertEqual(self.parse(b'')['matched_messages'],0)

    def test_inspector_uses_only_exact_own_units_boot_play_start_and_fields(self):
        result,commands,processes=self.inspect()
        self.assertEqual(set(result),{'api','worker'})
        for kind,command in zip(('api','worker'),commands):
            self.assertEqual(command,['/usr/bin/journalctl','--boot=0','--unit='+self.prefix+'-'+kind+'.service',
                '--since=@123.456789','--output=json','--output-fields=_SYSTEMD_UNIT,MESSAGE','--lines=64','--no-pager','--quiet'])
            self.assertEqual(result[kind]['reason_codes'],['runtime_os_error_13'])
            self.assertTrue(result[kind]['inspection_child_reaped']);self.assertEqual(result[kind]['inspection'],'completed')
        self.assertTrue(all(p.stdout.closed and p.waits for p in processes))
        with patch.object(update.subprocess,'Popen',side_effect=AssertionError('Foreign-unit process forbidden')):
            with self.assertRaises(ValueError):update.own_unit_public_reasons('foreign.service',since_usec=1)
            for since in (True,-1,'1',2**63):
                with self.assertRaises(ValueError):update.own_unit_public_reasons(self.prefix,since_usec=since)
            with self.assertRaises(ValueError):update.safe_journal_reasons(b'',self.prefix+'-api.service-other')

    def test_output_cap_and_timeout_kill_and_reap_only_their_inspectors(self):
        for kwargs in ({'data':b'X'*(update.JOURNAL_BYTES+1)},{'timeout':True}):
            with self.subTest(bound=next(iter(kwargs))):
                result,commands,processes=self.inspect(**kwargs)
                self.assertEqual(len(commands),2)
                self.assertTrue(all(p.killed and p.waits and p.stdout.closed for p in processes))
                self.assertTrue(all(v['inspection_child_reaped']and v['inspection']=='unavailable'and not v['reason_codes']for v in result.values()))
                if 'data'in kwargs:self.assertTrue(all(v['truncated']for v in result.values()))
                self.assertTrue(all(0<timeout<=5 for p in processes for timeout in p.waits))

    def test_nonzero_inspector_cleanup_race_and_unreaped_failure_stay_explicit(self):
        result,_,_=self.inspect(returncode=1)
        self.assertTrue(all(v['exit_code']==1 and v['inspection']=='unavailable'and not v['reason_codes']for v in result.values()))
        result,_,processes=self.inspect(timeout=True,kill_race=True)
        self.assertTrue(all(v['inspection_child_reaped']and not v['reason_codes']for v in result.values()))
        self.assertNotIn('PRIVATE_ERROR_NOT_EXPORTED',json.dumps(result))
        self.assertTrue(all(p.killed and p.waits for p in processes))
        result,_,_=self.inspect(timeout=True,unreapable=True)
        self.assertTrue(all(v['inspection']=='cleanup_pending'and not v['inspection_child_reaped']and not v['reason_codes']for v in result.values()))


class FailedAConstructorDiagnosticProposalTests(unittest.TestCase):
    """Pure definitions: no product ROOT substitution or native service execution."""
    def failure(self,folder,body=None):
        path=folder/'public-failure.py';body=body or b"def fail():\n    private='PRIVATE_ARGUMENT_LOCAL'\n    raise PermissionError(13,private,'/PRIVATE_CONFIG_DSN_KEY')\nfail()\n"
        path.write_bytes(body);path.chmod(0o644)
        files={path.name:{'path':path.name,'size':len(body),'mode':0o644,'sha512':__import__('hashlib').sha512(body).hexdigest()}}
        try:exec(compile(body,str(path),'exec'),{'__file__':str(path)})
        except Exception as error:return error,path,files
        raise AssertionError('Synthetic pure failure fixture did not fail')
    def result(self,release):
        return {'profile':update.CONSTRUCTOR_PROFILE,'release_id':release,'outcome':'constructors_passed',
            'failure':None,'close_failure':None,'origins_verified':True,'state_may_have_changed':True}

    def test_public_failure_projection_never_formats_arguments_locals_or_absolute_paths(self):
        with tempfile.TemporaryDirectory()as tmp:
            folder=Path(tmp);error,path,files=self.failure(folder)
            result=update._constructor_failure(error,'load_config',folder,files,lambda e:'runtime_os_error_'+str(e.errno))
            self.assertEqual(result['public_code'],'runtime_os_error_13');self.assertEqual(result['errno'],13)
            early=update._constructor_failure(error,'entrypoint_read',folder,files)
            self.assertEqual((early['public_code'],early['errno']),('runtime_os_error_13',13))
            self.assertEqual(result['exception_type'],'PermissionError');self.assertTrue(result['frames'])
            self.assertTrue(all(v['file']=='public-failure.py'and type(v['line'])is int for v in result['frames']))
            for private in ('PRIVATE_ARGUMENT_LOCAL','PRIVATE_CONFIG_DSN_KEY',str(folder)):
                self.assertNotIn(private,json.dumps(result))
            unknown=update._constructor_failure(error,'load_config',folder,files,lambda e:'PRIVATE_CODE_NOT_PUBLIC')
            self.assertEqual(unknown['public_code'],'runtime_configuration_or_operation_failed');self.assertIsNone(unknown['errno'])

    def test_frame_body_mode_symlink_origin_and_walk_bounds_are_fail_closed(self):
        for variant in ('body','mode','symlink'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory()as tmp:
                folder=Path(tmp);error,path,files=self.failure(folder)
                if variant=='body':path.write_bytes(b'changed\n')
                elif variant=='mode':path.chmod(0o600)
                else:
                    moved=folder/'moved.py';path.rename(moved);path.symlink_to(moved)
                projected=update._constructor_frames(error,folder,files)
                self.assertEqual(projected['frames'],[]);self.assertTrue(projected['frames_omitted'])
        root=Path('/public-mechanical-root');node=None
        for _ in range(65):
            frame=SimpleNamespace(f_code=SimpleNamespace(co_filename='/PRIVATE_OUTSIDE_SOURCE.py'),f_globals={})
            node=SimpleNamespace(tb_frame=frame,tb_lineno=1,tb_next=node)
        projected=update._constructor_frames(SimpleNamespace(__traceback__=node),root,{})
        self.assertTrue(projected['frames_truncated']);self.assertEqual(projected['frames'],[])
        self.assertNotIn('PRIVATE_OUTSIDE_SOURCE',json.dumps(projected))

    def test_safe_result_rejects_private_extensions_wrong_origin_or_forged_code(self):
        release='a'*128;files={'public.py':{}};value=self.result(release)
        self.assertEqual(update._validate_constructor_result(value,release,files),value)
        failure={'stage':'load_config','exception_type':'ValueError','public_code':'runtime_configuration_incomplete','errno':None,
                 'frames':[{'file':'public.py','line':1}],'frames_truncated':False,'frames_omitted':True}
        value.update(outcome='constructor_failed',failure=failure)
        self.assertEqual(update._validate_constructor_result(value,release,files),value)
        for path,wrong in [(('unexpected',),'PRIVATE_RAW'),(('failure','public_code'),'PRIVATE_RAW'),
                           (('failure','exception_type'),'PRIVATE_TYPE'),(('failure','errno'),13),
                           (('failure','frames'),[{'file':'/PRIVATE_PATH','line':1}]),
                           (('failure','frames'),[{'file':'public.py','line':True}])]:
            with self.subTest(field=path):
                changed=deepcopy(value);at=changed
                for key in path[:-1]:at=at[key]
                at[path[-1]]=wrong
                with self.assertRaises((ValueError,TypeError)):update._validate_constructor_result(changed,release,files)
        changed=self.result(release);changed['failure']=failure
        with self.assertRaises(ValueError):update._validate_constructor_result(changed,release,files)

    def test_fixed_mode_dispatch_precedes_any_fixture_import(self):
        actual_import=__import__
        def importing(name,*args,**kwargs):
            if name.startswith('test_'):raise AssertionError('Fixture import before fixed diagnostic')
            return actual_import(name,*args,**kwargs)
        with tempfile.TemporaryDirectory()as tmp,patch.object(update,'constructor_diagnostic',return_value=0)as probe,\
             patch('builtins.__import__',side_effect=importing):
            self.assertEqual(update.scenario(['diagnostic',tmp,'a'*128,'@safe-json']),0)
            probe.assert_called_once_with(Path(tmp).resolve(),'a'*128)
            with self.assertRaises(ValueError):update.scenario(['diagnostic',tmp,'a'*128,'/unapproved-output'])

    def test_only_exact_own_transient_context_and_two_fixed_commands_are_possible(self):
        prefix='axiom-v21-update-1234abcd';release='a'*128
        command=update._constructor_command('probe',prefix,release)
        self.assertEqual(command[:5],['/usr/bin/systemd-run','--quiet','--wait','--pipe','--collect'])
        for item in ('--unit='+prefix+'-diag.service','--property=User='+prefix,'--property=Group='+prefix,
            '--property=WorkingDirectory=/opt/'+prefix+'/current','--property=LoadCredential=runtime.json:/etc/'+prefix+'/runtime.json',
            '--property=ProtectSystem=strict','--property=PrivateTmp=true','--property=ProtectHome=true',
            '--property=NoNewPrivileges=true','--property=ReadWritePaths=/var/lib/'+prefix,
            '--property=RuntimeMaxSec=30','--property=Restart=no'):
            self.assertIn(item,command)
        self.assertEqual(command[-7:],['/opt/'+prefix+'/current-env/bin/python','/opt/'+prefix+'/operator/constructor-diagnostic.py',
            '_scenario','diagnostic','/opt/'+prefix+'/releases/'+release,release,'@safe-json'])
        self.assertEqual(update._constructor_command('observe',prefix,release)[0],'/usr/bin/systemctl')
        for action,p,rev in [('curl',prefix,release),('probe','other.service',release),('probe',prefix,'../private')]:
            with self.assertRaises(ValueError):update._constructor_command(action,p,rev)

    def test_probe_timeout_and_output_cap_cleanup_only_its_created_launcher_group(self):
        for expired,body in ((True,b''),(False,b'X'*32769)):
            with self.subTest(expired=expired):
                clock=[0.0];killed=[];processes=[]
                class Selector:
                    def __enter__(self):self.key=None;return self
                    def __exit__(self,*args):pass
                    def register(self,file,events):self.key=SimpleNamespace(fd=42,fileobj=file)
                    def get_map(self):return {}if self.key is None else {42:self.key}
                    def unregister(self,file):self.key=None
                    def select(self,timeout):return [(self.key,1)]
                class Process:
                    pid=43210
                    def __init__(self):
                        self.offset=0;self.waited=False;self.stdout=SimpleNamespace(closed=False)
                        self.stdout.close=lambda:setattr(self.stdout,'closed',True)
                    def poll(self):return 0  # Leader may already have exited; unsuccessful capture must still kill ownedPGID.
                    def wait(self,timeout=None):self.waited=True;return 0
                def popen(command,**kwargs):
                    self.assertTrue(kwargs['start_new_session']);self.assertIs(kwargs['stderr'],update.subprocess.DEVNULL)
                    value=Process();processes.append(value)
                    if expired:clock[0]=2.0
                    return value
                def read(fd,count):
                    p=processes[-1];chunk=body[p.offset:p.offset+count];p.offset+=len(chunk);return chunk
                with patch.object(update.subprocess,'Popen',side_effect=popen),patch.object(update.selectors,'DefaultSelector',Selector),\
                     patch.object(update.time,'monotonic',side_effect=lambda:clock[0]),patch.object(update.os,'read',side_effect=read),\
                     patch.object(update.os,'killpg',side_effect=lambda pid,sig:killed.append((pid,sig))):
                    with self.assertRaises(ValueError):update._capture_constructor_unit('probe','axiom-v21-update-1234abcd','a'*128,env={},deadline=1)
                self.assertEqual(killed,[(43210,9)]);self.assertTrue(processes[0].waited and processes[0].stdout.closed)

    def test_constructor_success_is_only_a_supplement_to_an_immutable_genuine_failure(self):
        check={'exit_code':2,'log':'original-private-log-reference','sha256':'b'*64,'failure_diagnostics':{'first':'liveness'}}
        original=deepcopy(check);diagnostic={'inspection':'completed','qualification_remains_failed':True,'constructor':self.result('a'*128)}
        update._record_failed_A_diagnostic(check,diagnostic)
        self.assertEqual({k:v for k,v in check.items()if k!='constructor_diagnostic'},original)
        self.assertEqual(check['exit_code'],2)
        for changed in ({'exit_code':0},{'exit_code':True}):
            with self.assertRaises(ValueError):update._record_failed_A_diagnostic(changed,diagnostic)
        with self.assertRaises(ValueError):update._record_failed_A_diagnostic(original,{'qualification_remains_failed':False})


class ConstructorTransientContext(unittest.TestCase):
    """Pure context/argv checks; service credentials, UID, cgroup and manifest IO are mocks."""
    prefix = 'axiom-v21-update-1234abcd'
    release = 'a' * 128

    def invoke_context(self, *, config_value=None, credential_directory=None, actual_uid=12345, cgroup=None):
        credential = '/run/credentials/' + self.prefix + '-diag.service'
        selected = config_value if config_value is not None else credential + '/runtime.json'
        environment = {'CREDENTIALS_DIRECTORY': credential if credential_directory is None else credential_directory,
                       'AXIOM_RUNTIME_CONFIG': selected}
        group = cgroup if cgroup is not None else ('0::/system.slice/' + self.prefix + '-diag.service\n').encode()
        def opening(path, *args, **kwargs):
            self.assertEqual(path, Path('/proc/self/cgroup'))
            self.assertEqual(args, ('rb',))
            return io.BytesIO(group)
        captured = io.StringIO()
        with patch.dict(os.environ, environment, clear=True), \
             patch.object(update.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=12345, pw_gid=12346)), \
             patch.object(update.os, 'geteuid', return_value=actual_uid), \
             patch.object(update.os, 'getegid', return_value=12346), \
             patch.object(update.Path, 'open', opening), \
             patch.object(update, '_read_constructor_manifest', side_effect=PermissionError(13, 'PRIVATE_CONTEXT_SECRET')) as manifest, \
             contextlib.redirect_stdout(captured):
            result = update.scenario(['diagnostic', '/opt/' + self.prefix + '/releases/' + self.release,
                                      self.release, '@safe-json'])
        self.assertEqual(result, 0)
        value = json.loads(captured.getvalue())
        self.assertNotIn('PRIVATE_CONTEXT_SECRET', captured.getvalue())
        self.assertNotIn(credential, captured.getvalue())
        self.assertFalse(value['origins_verified'])
        self.assertFalse(value['state_may_have_changed'])
        return value, manifest.call_count

    def test_literal_transient_environment_refuses_and_fixed_own_path_passes_existing_context(self):
        old, calls = self.invoke_context(config_value='%d/runtime.json')
        self.assertEqual(old['failure']['stage'], 'context_config_environment')
        self.assertEqual(calls, 0)
        command = update._constructor_command('probe', self.prefix, self.release)
        assignment = next(v for v in command if v.startswith('--property=Environment='))
        config = assignment.removeprefix('--property=Environment=').split()[0].split('=', 1)[1]
        self.assertEqual(config, '/run/credentials/' + self.prefix + '-diag.service/runtime.json')
        self.assertNotIn('%d', assignment); self.assertNotIn('${', assignment)
        self.assertIn('--property=LoadCredential=runtime.json:/etc/' + self.prefix + '/runtime.json', command)
        fixed, calls = self.invoke_context(config_value=config)
        # A controlled manifest refusal proves earlier strict context gates passed;
        # no actual manifest/product constructor or systemd process is invoked.
        self.assertEqual(fixed['failure']['stage'], 'context_public_manifest')
        self.assertEqual(calls, 1)
        original = {'exit_code': 2, 'sha256': 'b' * 64, 'log': 'original-failed-log'}
        saved = deepcopy(original)
        update._record_failed_A_diagnostic(saved, {'qualification_remains_failed': True, 'constructor': fixed})
        self.assertEqual({k:v for k,v in saved.items() if k != 'constructor_diagnostic'}, original)

    def test_context_substages_identify_fixed_rejections_without_exposing_values(self):
        cases = [({'credential_directory': '/PRIVATE_WRONG_CREDENTIAL_ROOT'}, 'context_credential_directory'),
                 ({'actual_uid': 12347}, 'context_identity'),
                 ({'config_value': '/PRIVATE_WRONG_CONFIG'}, 'context_config_environment'),
                 ({'cgroup': b'0::/PRIVATE_FOREIGN_UNIT\n'}, 'context_cgroup'),
                 ({}, 'context_public_manifest')]
        for kwargs, expected in cases:
            with self.subTest(stage=expected):
                value, calls = self.invoke_context(**kwargs)
                self.assertEqual(value['failure']['stage'], expected)
                self.assertEqual(calls, int(expected == 'context_public_manifest'))
                self.assertNotIn('PRIVATE_', json.dumps(value))
                update._validate_constructor_result(value, self.release, {})
                altered = deepcopy(value); altered['failure']['stage'] = 'PRIVATE_UNBOUNDED_CONTEXT'
                with self.assertRaises(ValueError):
                    update._validate_constructor_result(altered, self.release, {})
                altered = deepcopy(value); altered['failure']['raw_context'] = 'PRIVATE_UNBOUNDED_CONTEXT'
                with self.assertRaises(ValueError):
                    update._validate_constructor_result(altered, self.release, {})


class PublicInstalledCodeTraversal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.play = yaml.safe_load((ROOT / 'infra/ansible/runtime.yml').read_bytes())[0]
        cls.tasks = {v['name']:v for v in nodes(cls.play['tasks']) if 'name' in v}

    def fixture(self, folder):
        import hashlib
        candidate = folder / 'candidate'; candidate.mkdir(mode=0o700)
        files = []
        for name, body, mode in [('scripts/axiom_runtime.py', b'# public entrypoint\n', 0o755),
                                 ('services/control-center-api/public.py', b'# public dependency\n', 0o644)]:
            path = candidate / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body); path.chmod(mode)
            files.append({'path': name, 'size': len(body), 'mode': mode, 'sha512': hashlib.sha512(body).hexdigest()})
        manifest = json.dumps({'files': files}, sort_keys=True).encode()
        (candidate / '.axiom-package-manifest.json').write_bytes(manifest)
        (candidate / '.axiom-package-signature.json').write_bytes(b'{"synthetic-unit-fixture":true}')
        for name in ('.axiom-package-manifest.json', '.axiom-package-signature.json'):
            (candidate / name).chmod(0o644)
        private = folder / 'private'; private.mkdir(mode=0o700)
        for name in ('runtime.json', 'state.db', 'test.key', 'provider.token'):
            path = private / name; path.write_bytes(b'PRIVATE_UNIT_FIXTURE'); path.chmod(0o600)
        return candidate, hashlib.sha512(manifest).hexdigest(), private

    def file_facts(self, root):
        import hashlib
        return {p.relative_to(root).as_posix(): (hashlib.sha512(p.read_bytes()).hexdigest(),
                p.stat().st_mode & 0o777, p.stat().st_uid, p.stat().st_nlink)
                for p in root.rglob('*') if p.is_file()}

    def run_projection(self, candidate, release):
        script = self.tasks['Check target files against the controller-authenticated manifest']['ansible.builtin.command']['argv'][3]
        with patch.object(sys, 'argv', ['public-code-verification', str(candidate), release, 'fresh']):
            exec(compile(script, 'runtime.yml:public-directory-projection', 'exec'), {})

    def test_authenticated_candidate_parents_are_traversable_without_changing_file_hashes_or_modes(self):
        old_mask = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                candidate, release, private = self.fixture(Path(tmp))
                before = self.file_facts(candidate); private_before = self.file_facts(private)
                self.assertEqual((candidate / 'scripts').stat().st_mode & 0o777, 0o700)
                self.run_projection(candidate, release)
                for path in [candidate] + [p for p in candidate.rglob('*') if p.is_dir()]:
                    self.assertEqual(path.stat().st_mode & 0o777, 0o755)
                self.assertEqual(self.file_facts(candidate), before)
                self.assertEqual(self.file_facts(private), private_before)
                self.assertEqual(private.stat().st_mode & 0o777, 0o700)
                # The exact deployment is become:true/root; this synthetic pure
                # fixture is owned by the real current test UID, not a forged UID.
                self.assertTrue(self.play['become'])
        finally:
            os.umask(old_mask)

    def test_public_directory_projection_refuses_symlink_hardlink_foreign_owner_and_untracked_private_file(self):
        for variant in ('root_link', 'parent_link', 'hardlink', 'foreign_owner', 'body', 'mode', 'unknown_private'):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp); candidate, release, private = self.fixture(folder)
                selected = candidate
                if variant == 'root_link':
                    selected = folder / 'candidate-link'; selected.symlink_to(candidate, target_is_directory=True)
                elif variant == 'parent_link':
                    parent = candidate / 'scripts'; outside = folder / 'outside-public'; parent.rename(outside); parent.symlink_to(outside, target_is_directory=True)
                elif variant == 'hardlink':
                    os.link(candidate / 'scripts/axiom_runtime.py', folder / 'extra-public-alias')
                elif variant == 'body':
                    (candidate / 'scripts/axiom_runtime.py').write_bytes(b'changed-public-body')
                elif variant == 'mode':
                    (candidate / 'scripts/axiom_runtime.py').chmod(0o600)
                elif variant == 'unknown_private':
                    extra = candidate / 'unknown-secret'; extra.write_bytes(b'PRIVATE_UNIT_FIXTURE'); extra.chmod(0o600)
                before = self.file_facts(candidate); private_before = self.file_facts(private)
                modes = {str(p):p.lstat().st_mode for p in [candidate] + list(candidate.rglob('*'))}
                if variant == 'foreign_owner':
                    # Only the owner expectation is mocked; all actual private
                    # files/links and the actual Role script remain genuine.
                    with patch.object(os, 'geteuid', return_value=os.getuid() + 1), self.assertRaises(AssertionError):
                        self.run_projection(selected, release)
                else:
                    with self.assertRaises(AssertionError):
                        self.run_projection(selected, release)
                self.assertEqual(self.file_facts(candidate), before)
                self.assertEqual(self.file_facts(private), private_before)
                self.assertEqual({str(p):p.lstat().st_mode for p in [candidate] + list(candidate.rglob('*'))}, modes)
        stat_task = self.tasks['Inspect the public installation base without following links']['ansible.builtin.stat']
        self.assertIs(stat_task['follow'], False)
        expressions = self.tasks['Preserve linked private or foreign-owned installation bases']['ansible.builtin.assert']['that']
        def admitted(**fields):
            import re
            data = SimpleNamespace(stat=SimpleNamespace(**fields))
            # Evaluate the actual Role boolean expressions. These synthetic
            # records supply every used field; only unused default filters are
            # stripped, so Jinja/Ansible is not a new pure-test dependency.
            return all(eval(re.sub(r"\s*\|\s*default\((?:false|-1|'')\)", '', expression),
                            {'__builtins__': {}}, {'axiom_v2_base_identity': data}) for expression in expressions)
        self.assertTrue(admitted(exists=False))
        valid = {'exists':True, 'isdir':True, 'islnk':False, 'uid':0, 'mode':'0755'}
        self.assertTrue(admitted(**valid))
        for field, value in [('islnk',True), ('uid',1), ('mode','0700'), ('isdir',False)]:
            changed = {**valid, field:value}; self.assertFalse(admitted(**changed))
        loop_when = self.tasks['Create separate code, environments, configuration and state directories']['when']
        for exists, expected in ((True,False), (False,True)):
            self.assertEqual(eval(loop_when, {'__builtins__':{}}, {'item':SimpleNamespace(path='/opt/own'),
                'axiom_v2_base':'/opt/own', 'axiom_v2_base_identity':SimpleNamespace(stat=SimpleNamespace(exists=exists))}), expected)

    def test_public_environment_creation_umask_preserves_private_parent_and_standard_python_links(self):
        pip = self.tasks['Install hash-locked dependencies outside the immutable code tree']['ansible.builtin.pip']
        self.assertEqual(pip['umask'], '0022')
        self.assertEqual(pip['virtualenv_command'], '/usr/bin/python3 -m venv')
        self.assertIn('--require-hashes', pip['extra_args'])
        old_mask = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp); private = folder / 'private'; private.mkdir(mode=0o700)
                key = private / 'test.key'; key.write_bytes(b'PRIVATE_UNIT_FIXTURE'); key.chmod(0o600)
                private_before = self.file_facts(private); environment = folder / 'public-environment'
                script = 'import os,sys,venv;os.umask(int(sys.argv[1],8));venv.EnvBuilder(with_pip=False,symlinks=True).create(sys.argv[2])'
                process = update.subprocess.Popen([sys.executable, '-I', '-c', script, pip['umask'], str(environment)],
                    stdin=update.subprocess.DEVNULL, stdout=update.subprocess.DEVNULL, stderr=update.subprocess.PIPE,
                    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}, start_new_session=True)
                try:
                    _, errors = process.communicate(timeout=30)
                except BaseException:
                    try:os.killpg(process.pid,9)
                    except ProcessLookupError:pass
                    process.wait(timeout=5)
                    raise
                finally:
                    if process.stderr is not None:process.stderr.close()
                self.assertEqual(process.returncode,0, errors.decode(errors='replace')[:1024])
                print(json.dumps({'pure_public_venv_child_pid':process.pid,'exit_code':process.returncode,'direct_child_waited':True,
                                  'pip_or_network_or_host_service':False}), flush=True)
                site = environment / 'lib' / ('python' + str(sys.version_info.major) + '.' + str(sys.version_info.minor)) / 'site-packages'
                for directory in (environment, environment/'bin', environment/'lib', site):
                    self.assertEqual(directory.stat().st_mode & 0o777, 0o755)
                self.assertEqual((environment/'pyvenv.cfg').stat().st_mode & 0o777,0o644)
                self.assertEqual((environment/'bin/python').resolve(), Path(sys._base_executable).resolve())
                self.assertEqual(self.file_facts(private),private_before)
                self.assertEqual(private.stat().st_mode & 0o777,0o700)
                self.assertEqual(os.umask(0o077),0o077)  # module mask did not replace parent private mask
        finally:
            os.umask(old_mask)


class ControllerServiceConfigurationSplit(unittest.TestCase):
    def controller(self, folder, *, body=None):
        value = {'state_root': str(folder/'state'), 'database': {'driver':'postgresql'},
                 'web_root': None, 'private_fixture': 'PRIVATE_CONFIG_SECRET'}
        raw = json.dumps(value, sort_keys=True).encode() if body is None else body
        path = folder / 'runtime.json'; path.write_bytes(raw); path.chmod(0o600)
        return path, raw, value

    def identity(self, path):
        value = path.lstat()
        return (value.st_dev,value.st_ino,value.st_size,value.st_mode,value.st_uid,value.st_gid,value.st_mtime_ns,value.st_ctime_ns)

    def test_controller_mode_guard_and_exact_private_service_copy_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); controller, raw, value = self.controller(folder)
            play = yaml.safe_load((ROOT/'infra/ansible/runtime.yml').read_bytes())[0]
            task = next(item for item in play['pre_tasks'] if item.get('name') == 'Check deployment-specific private configuration on the controller')
            script = task['ansible.builtin.command']['argv'][3]
            def validate():
                with patch.object(sys,'argv',['controller-preflight',str(controller),value['state_root']]):
                    exec(compile(script,'runtime.yml:private-controller-configuration','exec'),{})
            validate()
            # POSIX ACL mask group bits are modelled by0640; no actual ACL or
            # privileged user action is performed by this pure regression.
            controller.chmod(0o640)
            with self.assertRaises(AssertionError):validate()
            controller.chmod(0o600); before = self.identity(controller)
            service = folder/'runtime.service.json'
            proof = update.private_service_configuration_copy(controller,service,os.getuid(),os.getgid())
            self.assertEqual(controller.read_bytes(),raw); self.assertEqual(self.identity(controller),before)
            self.assertEqual(service.read_bytes(),raw); self.assertNotEqual(service.stat().st_ino,controller.stat().st_ino)
            self.assertEqual((service.stat().st_uid,service.stat().st_gid,service.stat().st_mode & 0o777,service.stat().st_nlink),
                             (os.getuid(),os.getgid(),0o600,1))
            self.assertEqual(proof,{'controller_private_unchanged':True,'service_copy_exact_bytes':True,
                                    'service_copy_private':True,'owner_is_service':True})
            self.assertNotIn('PRIVATE_CONFIG_SECRET',json.dumps(proof)); validate()
        tree = ast.parse((ROOT/'tests/integration/run_package_update.py').read_bytes())
        main = next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name == 'main')
        variables = next(node.value for node in ast.walk(main) if isinstance(node,ast.Assign)
                         and any(isinstance(v,ast.Name) and v.id == 'variables' for v in node.targets))
        role_config = next(item for key,item in zip(variables.keys,variables.values) if isinstance(key,ast.Constant) and key.value == 'axiom_v2_runtime_config')
        self.assertEqual(ast.dump(role_config,include_attributes=False),ast.dump(ast.parse('str(config)',mode='eval').body,include_attributes=False))
        child = next(node for node in main.body if isinstance(node,ast.FunctionDef) and node.name == 'child')
        command = next(node.value for node in child.body if isinstance(node,ast.Assign) and any(isinstance(v,ast.Name) and v.id == 'command' for v in node.targets))
        self.assertIsInstance(command.elts[-2],ast.Name); self.assertEqual(command.elts[-2].id,'service_config')
        operator = next(node for node in main.body if isinstance(node,ast.FunctionDef) and node.name == 'update')
        argv = next(node.args[0] for node in ast.walk(operator) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id == 'run')
        index = next(i for i,node in enumerate(argv.elts) if isinstance(node,ast.Constant) and node.value == '--config')
        self.assertEqual(argv.elts[index+1].id,'service_config')
        self.assertFalse(any(isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id == 'readonly_acl'
                             and isinstance(node.args[0],ast.Name) and node.args[0].id == 'config' for node in ast.walk(main)))

    def test_private_service_copy_refuses_links_existing_destinations_and_nonprivate_inputs_without_leakage(self):
        cases = ('source_link','source_hardlink','nonprivate','oversize','destination_exists','destination_link',
                 'same_path','parent_link','parent_writable','foreign_owner','chown_failure','replaced_destination')
        for variant in cases:
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp); controller, raw, _ = self.controller(folder)
                source = controller; destination = folder/'runtime.service.json'; retained = None
                if variant == 'source_link':
                    source = folder/'source-link'; source.symlink_to(controller)
                elif variant == 'source_hardlink':
                    os.link(controller,folder/'source-alias')
                elif variant == 'nonprivate':controller.chmod(0o640)
                elif variant == 'oversize':controller.write_bytes(b'P'*(1024**2+1))
                elif variant == 'destination_exists':
                    destination.write_bytes(b'PRIVATE_EXISTING'); destination.chmod(0o600); retained=destination
                elif variant == 'destination_link':
                    retained=folder/'existing';retained.write_bytes(b'PRIVATE_EXISTING');destination.symlink_to(retained)
                elif variant == 'same_path':destination=controller;retained=controller
                elif variant == 'parent_link':
                    actual=folder/'actual-parent';actual.mkdir(mode=0o700);parent=folder/'linked-parent';parent.symlink_to(actual,target_is_directory=True);destination=parent/'runtime.service.json'
                elif variant == 'parent_writable':
                    parent=folder/'writable-parent';parent.mkdir();parent.chmod(0o770);destination=parent/'runtime.service.json'
                before=self.identity(controller);before_raw=controller.read_bytes()
                retained_before=retained.read_bytes() if retained is not None else None
                with contextlib.ExitStack() as stack:
                    if variant == 'foreign_owner':stack.enter_context(patch.object(update.os,'geteuid',return_value=os.getuid()+1))
                    if variant == 'chown_failure':stack.enter_context(patch.object(update.os,'fchown',side_effect=PermissionError(13,'PRIVATE_CHOWN_SECRET')))
                    if variant == 'replaced_destination':
                        def replace(fd,uid,gid):
                            destination.unlink();destination.write_bytes(b'PRIVATE_UNKNOWN_REPLACEMENT');destination.chmod(0o600)
                            raise PermissionError(13,'PRIVATE_CHOWN_SECRET')
                        stack.enter_context(patch.object(update.os,'fchown',side_effect=replace))
                    with self.assertRaises(ValueError) as error:
                        update.private_service_configuration_copy(source,destination,os.getuid(),os.getgid())
                self.assertIn(str(error.exception),('private_service_configuration_required','private_service_configuration_copy_failed'))
                self.assertNotIn('PRIVATE_',str(error.exception))
                self.assertEqual(controller.read_bytes(),before_raw);self.assertEqual(self.identity(controller),before)
                if retained is not None:self.assertEqual(retained.read_bytes(),retained_before)
                if variant == 'replaced_destination':self.assertEqual(destination.read_bytes(),b'PRIVATE_UNKNOWN_REPLACEMENT')
                elif variant not in ('destination_exists','destination_link','same_path'):
                    self.assertFalse(destination.exists())



class CheckpointSignerAndCaptureDiagnostics(unittest.TestCase):
    def test_fresh_checkpoint_signer_custody_satisfies_unchanged_private_key_reader(self):
        import stat
        tree = ast.parse((ROOT/'scripts/lib/axiom_runtime/crypto.py').read_bytes())
        selected = [ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0)]
        selected += [node for node in tree.body if
                     (isinstance(node,(ast.ClassDef,ast.FunctionDef)) and node.name in ('CryptoError','_key_bytes')) or
                     (isinstance(node,ast.Assign) and any(isinstance(v,ast.Name) and v.id == 'MAX_KEY_BYTES' for v in node.targets))]
        namespace = {'os':os,'stat':stat,'Path':Path}
        exec(compile(ast.fix_missing_locations(ast.Module(body=selected,type_ignores=[])),
                     'crypto.py:unchanged-private-reader','exec'),namespace)
        reader, error = namespace['_key_bytes'], namespace['CryptoError']
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); source = folder/'checkpoint.controller.private.pem'
            raw = b'SYNTHETIC-PRIVATE-BYTES-NOT-A-CRYPTOGRAPHIC-KEY'; source.write_bytes(raw); source.chmod(0o640)
            with self.assertRaisesRegex(error,'^crypto_private_key_permissions$'):reader(source,private=True)
            source.chmod(0o600)
            # Wrong-reader ownership is modelled; no privileged/cross-UID action.
            with patch.object(os,'geteuid',return_value=os.getuid()+1):
                with self.assertRaisesRegex(error,'^crypto_private_key_permissions$'):reader(source,private=True)
            identity = lambda value:(value.st_dev,value.st_ino,value.st_size,value.st_mode,value.st_uid,value.st_gid,value.st_mtime_ns,value.st_ctime_ns)
            before = identity(source.lstat()); target = folder/'checkpoint.private.pem'
            proof = update.private_service_configuration_copy(source,target,os.getuid(),os.getgid())
            self.assertTrue(all(proof.values())); self.assertEqual(identity(source.lstat()),before)
            self.assertEqual(source.read_bytes(),raw); self.assertEqual(reader(target,private=True),raw)
            self.assertNotEqual(source.stat().st_ino,target.stat().st_ino)
            self.assertEqual((target.stat().st_uid,target.stat().st_gid,stat.S_IMODE(target.stat().st_mode),target.stat().st_nlink),
                             (os.getuid(),os.getgid(),0o600,1))
        main = next(node for node in ast.parse((ROOT/'tests/integration/run_package_update.py').read_bytes()).body
                    if isinstance(node,ast.FunctionDef) and node.name == 'main')
        text = ast.unparse(main)
        self.assertIn("controller_private = work / 'checkpoint.controller.private.pem'",text)
        self.assertIn("private = work / 'checkpoint.private.pem'",text)
        self.assertIn('key = MLDSA65PrivateKey.generate()',text)
        self.assertIn('controller_private.write_bytes(key.private_bytes(',text)
        custody = [node for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
                   and node.func.id == 'private_service_configuration_copy' and isinstance(node.args[0],ast.Name)
                   and node.args[0].id == 'controller_private']
        self.assertEqual(len(custody),1)
        self.assertEqual([ast.unparse(arg) for arg in custody[0].args],
                         ['controller_private','private','service_user.pw_uid','service_user.pw_gid'])
        self.assertIn("'private_key_path': str(private)",text)
        self.assertIn("'key_id': 'update-checkpoint-TEST'",text)
        self.assertIn('key.public_key().public_bytes(',text)
        self.assertFalse(any(isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id == 'readonly_acl'
                             and isinstance(node.args[0],ast.Name) and node.args[0].id in ('private','controller_private')
                             for node in ast.walk(main)))

    def test_capture_failure_projection_uses_existing_public_enum_and_preserves_failed_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            log = folder/'capture.log'
            log.touch(mode=0o600, exist_ok=False)
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)
            marker = 'SYNTHETIC_unlisted_argument_' + folder.name
            line = lambda code: ('AXIOM package update failed. [reason='+code+']\n').encode()
            known = ['runtime_configuration_incomplete','runtime_configuration_or_operation_failed','runtime_os_error_13']
            raw = b''.join(line(code) for code in known) + (update.STARTUP_REASON_PREFIX+'runtime_os_error_0]\n').encode()
            log.write_bytes(raw)
            result = update.capture_cli_failure_codes(log)
            self.assertEqual(result,{'inspection':'completed','reason_codes':sorted(known+['runtime_os_error_0']),
                                     'matched_messages':4,'truncated':False})
            invalid = [line('package_update_private_secret'),line('runtime_os_error_4096'),line('runtime_os_error_01'),
                       b'prefix '+line(known[0]),line(known[0]).rstrip()+b' '+marker.encode()+b'\n',
                       b'\xff'+line(known[0]),b'X'*1025+b'\n',marker.encode()+b'\n']
            log.write_bytes(b''.join(invalid)); result = update.capture_cli_failure_codes(log)
            self.assertEqual(result['reason_codes'],[]); self.assertEqual(result['matched_messages'],0)
            self.assertNotIn(marker,json.dumps(result)); self.assertNotIn('package_update_private_secret',json.dumps(result))
            log.write_bytes(b''.join(line(code) for code in sorted(update.PUBLIC_STARTUP_REASONS)))
            result = update.capture_cli_failure_codes(log)
            self.assertEqual(len(result['reason_codes']),8); self.assertEqual(result['matched_messages'],27)
            log.write_bytes(line(known[0])+b'private\n'*64)
            result = update.capture_cli_failure_codes(log)
            self.assertTrue(result['truncated']); self.assertEqual(result['reason_codes'],[])
            log.write_bytes(b'X'*70000+b'\n'+line(known[0])); result = update.capture_cli_failure_codes(log)
            self.assertTrue(result['truncated']); self.assertEqual(result['reason_codes'],[known[0]])
            link = folder/'link'; link.symlink_to(log)
            self.assertEqual(update.capture_cli_failure_codes(link)['inspection'],'unavailable')
            alias = folder/'alias'; os.link(log,alias)
            self.assertEqual(update.capture_cli_failure_codes(log)['inspection'],'unavailable'); alias.unlink()
            self.assertEqual(update.capture_cli_failure_codes(folder/'missing')['inspection'],'unavailable')
            log.write_bytes(line(known[0])+marker.encode()+b'\n')
            main = next(node for node in ast.parse((ROOT/'tests/integration/run_package_update.py').read_bytes()).body
                        if isinstance(node,ast.FunctionDef) and node.name == 'main')
            function = next(node for node in main.body if isinstance(node,ast.FunctionDef) and node.name == 'update')
            retained = {'exit_code':2,'log':'private-log-reference','sha256':'a'*64}
            record = {'checks':{'capture':dict(retained)}}; saves=[]; calls=[]
            def run(argv,label,**kwargs):
                calls.append((argv,label,kwargs))
                if label != 'capture':
                    self.assertIs(kwargs['success'],True); raise ValueError(label+'_failed')
                self.assertIsNone(kwargs['success']); return SimpleNamespace(returncode=2),log
            namespace = {'work':folder,'private_json':update.private_json,'readonly_acl':lambda *_:None,
                         'run':run,'prefix':'synthetic-service','base':folder,'summaries':{'B':{'release_id':'b'*128}},
                         'service_config':folder/'runtime.service.json','env':{},'record':record,'save':lambda:saves.append(True),
                         'capture_cli_failure_codes':update.capture_cli_failure_codes,'require':update.require,'json':json}
            exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),
                         'run_package_update.py:unchanged-nested-update','exec'),namespace)
            with self.assertRaisesRegex(ValueError,'^capture_failed$'):
                namespace['update']('capture',{'private_key_path':'SYNTHETIC_PRIVATE_PATH'},'capture')
            self.assertEqual({key:record['checks']['capture'][key] for key in retained},retained)
            self.assertEqual(record['checks']['capture']['public_cli_failure']['reason_codes'],[known[0]])
            self.assertNotIn(marker,json.dumps(record)); self.assertEqual(len(saves),1)
            with self.assertRaisesRegex(ValueError,'^plan_failed$'):namespace['update']('plan',{},'plan')
            self.assertEqual(len(saves),1); self.assertEqual(len(calls),2)
            # This extracts the actual closure but mocks commands/ACLs; no host,
            # private-key cryptography, signing or native capture is invoked.


class ReplacementObservationTests(unittest.TestCase):
    old = 'job_' + 'a' * 32
    fresh = 'job_' + 'b' * 32

    def job(self, state):
        return dict(id=self.fresh, repository_id='repo', kind='intake_native_result', state=state)

    def test_only_the_linked_new_job_is_accepted(self):
        link = dict(update_id='update', old_job_id=self.old, new_job_id=self.fresh)
        self.assertEqual(update.replacement_id(link, 'update', self.old), self.fresh)
        for change in (dict(update_id='other'), dict(old_job_id=self.fresh), dict(new_job_id=self.old),
                       dict(new_job_id='bad'), dict(new_job_id=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                update.replacement_id({**link, **change}, 'update', self.old)
        for args in (['seed', self.fresh], ['diagnostic', self.fresh], ['inspect', 'unknown'],
                     ['inspect', self.fresh, self.old]):
            with self.assertRaises(ValueError):
                update.scenario([args[0], 'installed', 'config', 'output', *args[1:]])

    def test_terminal_state_ends_polling_but_only_final_success_passes(self):
        before = {'immutable_jobs':{self.old:{}}}
        for state in ('succeeded', 'failed', 'cancelled', 'outcome_unknown'):
            reads = []
            def lookup(identifier):
                reads.append(identifier)
                return self.job(('queued', 'running', state)[len(reads)-1])
            with self.subTest(state=state), patch.object(update.time, 'sleep') as sleep:
                update.wait_for_replacement(SimpleNamespace(get=lookup), 'repo', self.fresh)
                self.assertEqual(reads, [self.fresh] * 3)
                self.assertEqual(sleep.call_count, 2)
                current = {'immutable_jobs':{self.old:{}, self.fresh:self.job(state)},
                           'job_states':{self.fresh:state}}
                if state == 'succeeded':
                    self.assertEqual(update.require_replacement(before, current, self.fresh), {self.fresh})
                else:
                    with self.assertRaisesRegex(ValueError, 'fresh_B_work_not_completed'):
                        update.require_replacement(before, current, self.fresh)

    def test_bounded_wait_and_invalid_identity_or_snapshot(self):
        reads = []
        def lookup(identifier):
            reads.append(identifier)
            return self.job('running')
        with patch.object(update.time, 'sleep') as sleep:
            update.wait_for_replacement(SimpleNamespace(get=lookup), 'repo', self.fresh)
            self.assertEqual(len(reads), 90)
            self.assertEqual(sleep.call_count, 89)
        for change in (dict(id=self.old), dict(repository_id='other'), dict(kind='other'), dict(state='invalid')):
            job = {**self.job('succeeded'), **change}
            with self.assertRaises(ValueError):
                update.wait_for_replacement(SimpleNamespace(get=lambda _: job), 'repo', self.fresh)
        before = {'immutable_jobs':{self.old:{}}}
        for extra, state in (({}, 'succeeded'), ({self.fresh:self.job('running')}, 'running'),
                             ({self.fresh:{'kind':'other'}}, 'succeeded'),
                             ({self.fresh:self.job('succeeded'), 'extra':{}}, 'succeeded')):
            current = {'immutable_jobs':{self.old:{}, **extra}, 'job_states':{self.fresh:state}}
            with self.assertRaises(ValueError):
                update.require_replacement(before, current, self.fresh)


class PackageUpdateFailureSummaryDiagnostics(unittest.TestCase):
    SECRET = 'SYNTHETIC-PRIVATE-CANARY-postgresql://private/token'

    def snapshots(self, state='failed', reason='native_manual_joined_deadline_exceeded'):
        old, new = 'job_'+'0'*32, 'job_'+'1'*32
        before = {'immutable_jobs': {old: {'id':old, 'kind':'apply_proposal', 'attempt':0,
            'actor':self.SECRET, 'payload':{'private':self.SECRET}, 'result':None}},
            'events':{old:[{'sequence':1, 'kind':'submitted', 'data':{'private':self.SECRET}}]},
            'storage_files':{'evidence/'+self.SECRET:'a'*64}, 'job_states':{old:'outcome_unknown'}}
        current = deepcopy(before)
        current['immutable_jobs'][new] = {'id':new, 'kind':'intake_native_result', 'attempt':1,
            'actor':self.SECRET, 'payload':self.SECRET, 'result':self.SECRET}
        current['job_states'][new] = state
        current['events'][new] = [{'sequence':1, 'kind':'started', 'data':{'private':self.SECRET}},
            {'sequence':2, 'kind':state, 'actor':self.SECRET, 'data':{'error':reason, 'private':self.SECRET}}]
        return before, current, {'unknown':old}, old, new

    def test_require_marks_the_same_value_error_and_foreign_errors_stay_unknown(self):
        for code in update.HARNESS_ASSERTION_CODES:
            with self.subTest(code=code), self.assertRaises(ValueError) as caught:
                update.require(False, code)
            self.assertIs(type(caught.exception), ValueError)
            self.assertEqual(caught.exception.args, (code,))
            self.assertEqual(update.harness_assertion_code(caught.exception), code)
            self.assertIsNone(update.harness_assertion_code(ValueError(code)))
        with self.assertRaises(ValueError) as caught: update.require(False, self.SECRET)
        self.assertIsNone(update.harness_assertion_code(caught.exception))
        foreign = ValueError(self.SECRET); foreign._qualification_assertion_code = self.SECRET
        self.assertIsNone(update.harness_assertion_code(foreign))
        self.assertIsNone(update.require(True, 'fresh_B_work_not_completed'))

    def test_states_and_only_the_matching_terminal_event_reason_are_projected(self):
        for state in ('queued','running','succeeded','failed','outcome_unknown'):
            with self.subTest(state=state):
                before,current,seeded,_,new = self.snapshots(state=state)
                value = update.b_work_observation(before,current,seeded); row = value['new_jobs'][0]
                self.assertEqual((row['id'],row['kind'],row['state']), (new,'intake_native_result',state))
                self.assertEqual((row['last_event_kind'],row['last_event_sequence']), (state,2))
                expected = 'native_manual_joined_deadline_exceeded' if state in ('failed','outcome_unknown') else None
                self.assertEqual(row['worker_reason'], expected)
                self.assertEqual(value['new_jobs_all_succeeded'], state=='succeeded')
        before,current,seeded,_,new = self.snapshots(reason=self.SECRET)
        self.assertEqual(update.b_work_observation(before,current,seeded)['new_jobs'][0]['worker_reason'], 'other')
        current['events'][new][-1]['kind'] = 'started'
        self.assertIsNone(update.b_work_observation(before,current,seeded)['new_jobs'][0]['worker_reason'])
        current['events'][new][-1].update(kind=self.SECRET,sequence=True)
        row = update.b_work_observation(before,current,seeded)['new_jobs'][0]
        self.assertEqual(row['last_event_kind'],'other'); self.assertIsNone(row['last_event_sequence'])
        self.assertIsNone(row['worker_reason']); self.assertNotIn(self.SECRET,json.dumps(row))

    def test_projection_is_bounded_and_never_exports_private_fields(self):
        before,current,seeded,_,new = self.snapshots(reason=self.SECRET)
        template = deepcopy(current['immutable_jobs'][new]); events = deepcopy(current['events'][new])
        for number in range(2,13):
            identifier = 'job_'+format(number,'032x')
            current['immutable_jobs'][identifier] = {**template,'id':identifier,'kind':self.SECRET}
            current['job_states'][identifier] = self.SECRET
            current['events'][identifier] = deepcopy(events)
        value = update.b_work_observation(before,current,seeded)
        self.assertEqual(value['new_job_count'], 12)
        self.assertEqual(len(value['new_jobs']), update.B_JOB_LIMIT)
        self.assertTrue(value['new_jobs_truncated'])
        encoded = json.dumps(value)
        self.assertLess(len(encoded.encode()),4096); self.assertNotIn(self.SECRET,encoded)
        self.assertTrue(all(set(row)=={'id','kind','state','worker_reason','last_event_kind','last_event_sequence'}
                            for row in value['new_jobs']))

    def test_retention_breaks_keep_the_original_assertions_and_finite_codes(self):
        before,current,seeded,old,_ = self.snapshots()
        cases = (
            ('immutable_jobs_preserved','old_job_immutable_fields_changed',
             lambda value: value['immutable_jobs'][old].update(attempt=1)),
            ('event_prefix_preserved','old_event_prefix_changed',
             lambda value: value['events'][old].clear()),
            ('storage_preserved','retained_storage_bytes_changed',
             lambda value: value['storage_files'].clear()),
        )
        for field,code,change in cases:
            with self.subTest(code=code):
                changed = deepcopy(current); change(changed)
                self.assertFalse(update.b_work_observation(before,changed,seeded)[field])
                with self.assertRaises(ValueError) as caught:
                    update.compare_retained(before,changed,compare_history=False)
                self.assertEqual(update.harness_assertion_code(caught.exception),code)
        current['job_states'][old] = 'succeeded'
        self.assertFalse(update.b_work_observation(before,current,seeded)['unknown_preserved'])
        with self.assertRaises(ValueError) as caught:
            update.require(current['job_states'][old]=='outcome_unknown','unknown_replayed_after_admit')
        self.assertEqual(update.harness_assertion_code(caught.exception),'unknown_replayed_after_admit')

    def test_empty_new_and_missing_observations_are_not_invented(self):
        before,current,seeded,_,new = self.snapshots()
        del current['immutable_jobs'][new]
        value = update.b_work_observation(before,current,seeded)
        self.assertEqual(value['new_job_count'],0); self.assertEqual(value['new_jobs'],[])
        self.assertFalse(value['new_jobs_all_succeeded'])
        with self.assertRaises(ValueError) as caught:
            update.require(value['new_jobs_all_succeeded'],'fresh_B_work_not_completed')
        self.assertEqual(update.harness_assertion_code(caught.exception),'fresh_B_work_not_completed')
        before,current,seeded,_,new = self.snapshots()
        del current['events']; del current['storage_files']; del current['job_states'][new]
        value = update.b_work_observation(before,current,{})
        self.assertIsNone(value['new_jobs'][0]['state']); self.assertIsNone(value['new_jobs'][0]['worker_reason'])
        self.assertIsNone(value['new_jobs_all_succeeded']); self.assertIsNone(value['event_prefix_preserved'])
        self.assertIsNone(value['storage_preserved']); self.assertIsNone(value['unknown_preserved'])
        self.assertEqual(update.b_work_observation(None,None,None)['inspection'],'unavailable')
        current['immutable_jobs'][self.SECRET] = current['immutable_jobs'].pop(new)
        value = update.b_work_observation(before,current,seeded)
        self.assertEqual(value['inspection'],'unavailable'); self.assertNotIn(self.SECRET,json.dumps(value))

    def test_broken_diagnostic_cannot_replace_the_actual_require_failure(self):
        before,current,seeded,_,_ = self.snapshots()
        record = {'checks':{'B-poll-89':{'exit_code':0,'timed_out':False}}}; original = deepcopy(record['checks'])
        with patch.object(update,'b_work_observation',side_effect=RuntimeError(self.SECRET)):
            with self.assertRaises(ValueError) as caught:
                update.record_b_work_observation(record,before,current,seeded)
                update.require(False,'fresh_B_work_not_completed')
        self.assertEqual(update.harness_assertion_code(caught.exception),'fresh_B_work_not_completed')
        self.assertEqual(record['checks'],original)
        self.assertEqual(record['B_work_observation'],{'inspection':'unavailable'})
        self.assertNotIn(self.SECRET,json.dumps(record))

    def test_entrypoint_remains_generic_for_marked_and_foreign_value_errors(self):
        def marked(*args): update.require(False,'fresh_B_work_not_completed')
        for failure in (marked, ValueError(self.SECRET)):
            stream = io.StringIO()
            with patch.object(update,'main',side_effect=failure), contextlib.redirect_stderr(stream):
                self.assertEqual(update.entrypoint([]),1)
            self.assertIn('[reason=qualification_failed]',stream.getvalue())
            self.assertNotIn(self.SECRET,stream.getvalue())
            self.assertNotIn('fresh_B_work_not_completed',stream.getvalue())


class NativeInspectionProcessDiagnostics(unittest.TestCase):
    def test_phase_and_stack_projection_never_exports_private_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'own.log'
            path.touch(mode=0o600, exist_ok=False)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            marker = 'SYNTHETIC_unlisted_argument_' + path.parent.name
            path.write_text(update.INSPECT_PHASE_PREFIX+'history_domain_begin 123\n'+marker+'\n'+
                '  File "'+marker+'", line 42 in history\n')
            value = update.inspect_phase_from_log(path)
            self.assertEqual(value['last_phase'],'history_domain_begin')
            self.assertEqual(value['stack_functions'],['history'])
            self.assertNotIn(marker,json.dumps(value))
            link = Path(temporary)/'link'; link.symlink_to(path)
            self.assertEqual(update.inspect_phase_from_log(link)['inspection'],'unavailable')
            bad={'server_version':170007,'python_version':'3.13.18','driver_version':'3.3.9',
                 'settings_probe':{'lock_timeout':'0','statement_timeout':'0'},'backends':[], 'dsn':marker}
            path.write_text(update.INSPECT_PG_PREFIX+json.dumps(bad)+'\n')
            self.assertIsNone(update.inspect_phase_from_log(path)['pg_observation'])
            self.assertNotIn(marker,json.dumps(update.inspect_phase_from_log(path)))
            path.write_bytes(b'X'*70000+b'\n'+(update.INSPECT_PHASE_PREFIX+'close_begin 456\n').encode())
            value=update.inspect_phase_from_log(path)
            self.assertTrue(value['truncated']); self.assertIsNone(value['log_sha256'])
            self.assertEqual(value['last_phase'],'close_begin')

    def test_broken_diagnostic_stream_and_close_do_not_replace_primary_failure(self):
        class Broken(io.StringIO):
            def write(self, text): raise BrokenPipeError('PRIVATE_IO_FAILURE')
        calls=[];app=SimpleNamespace(close=lambda:calls.append('closed'))
        with contextlib.redirect_stdout(Broken()):
            update.close_inspect_runtime(app,'inspect',None)
        self.assertEqual(calls,['closed'])
        original=RuntimeError('PRIVATE_ORIGINAL')
        def bad_close(): calls.append('failed_close'); raise OSError('PRIVATE_CLOSE')
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError) as caught:
            try: raise original
            finally: update.close_inspect_runtime(SimpleNamespace(close=bad_close),'inspect',None)
        self.assertIs(caught.exception,original);self.assertEqual(calls[-1],'failed_close')
        with self.assertRaisesRegex(ValueError,'invalid_inspect_phase_marker'):
            update.inspect_phase_marker('inspect','PRIVATE_NOT_A_PHASE')

    def test_actual_child_timeout_is_terminal_durable_reaped_and_redacted(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);record={'checks':{}};saved=[]
            def save():saved.append(deepcopy(record))
            child="import time; print('PRIVATE_ARGUMENT_DSN',flush=True); print("+repr(update.INSPECT_PHASE_PREFIX+"history_domain_begin 123")+",flush=True); time.sleep(30)"
            with self.assertRaises(subprocess.TimeoutExpired):
                update.run_qualification_command([sys.executable,'-B','-c',child],'bounded-inspect',
                    work=folder,record=record,save=save,timeout=.3)
            self.assertEqual(saved[0]['checks']['bounded-inspect']['status'],'started')
            row=record['checks']['bounded-inspect']
            self.assertEqual(row['status'],'timed_out');self.assertTrue(row['timed_out'])
            self.assertIsNone(row['exit_code']);self.assertTrue(row['process_cleanup']['direct_child_waited'])
            self.assertTrue(row['process_cleanup']['group_termination_requested'])
            self.assertTrue(row['process_cleanup']['group_absent_observed'])
            self.assertEqual(record['status'],'failed')
            self.assertEqual(row['safe_inspect_observation']['last_phase'],'history_domain_begin')
            self.assertNotIn('PRIVATE_ARGUMENT_DSN',json.dumps(record))
            self.assertGreaterEqual(len(saved),2)
            self.assertEqual(saved[-1],record)
            private=folder/'bounded-inspect.exception.private.log'
            self.assertIn('PRIVATE_ARGUMENT_DSN',private.read_text())
            self.assertEqual(private.stat().st_mode & 0o777,0o600)
            self.assertEqual(row['private_exception_sha256'],update.digest(private))
            safe=io.StringIO()
            with patch.object(update,'main',side_effect=subprocess.TimeoutExpired(['PRIVATE_ARGUMENT_DSN'],1800)), contextlib.redirect_stderr(safe):
                self.assertEqual(update.entrypoint([]),1)
            self.assertNotIn('PRIVATE_ARGUMENT_DSN',safe.getvalue())
            self.assertIn('[reason=qualification_failed]',safe.getvalue())
            # Keep the original CLI status required by the A unknown-gate check.
            actual=subprocess.run([sys.executable,'-B',str(ROOT/'tests/integration/run_package_update.py'),
                '_scenario','PRIVATE_ARGUMENT_DSN'],capture_output=True,text=True,timeout=5)
            self.assertEqual(actual.returncode,1)
            self.assertEqual(actual.stderr,'AXIOM native qualification failed. [reason=qualification_failed]\n')
            self.assertNotIn('PRIVATE_ARGUMENT_DSN',actual.stdout+actual.stderr)

    def test_actual_cli_preserves_only_the_typed_public_A_gate_reason(self):
        import subprocess
        # SYNTHETIC process fixture: a genuine RuntimeFault, never a provider call.
        script = """
import sys
sys.path.insert(0, 'scripts')
from lib.axiom_runtime.contracts import RuntimeFault
from tests.integration import run_package_update as update
kind = sys.argv[1]
if kind == 'expected':
    error = RuntimeFault('recovery_anchor_integrity_failed')
    error.args = ('PRIVATE_ARGUMENT_DSN',)
elif kind == 'text':
    error = ValueError('recovery_anchor_integrity_failed PRIVATE_ARGUMENT_DSN')
else:
    error = RuntimeFault('recovery_anchor_integrity_failed PRIVATE_ARGUMENT_DSN')
def fail(argv):
    raise error
update.main = fail
raise SystemExit(update.entrypoint([]))
"""
        for kind in ('expected', 'text', 'unknown'):
            with self.subTest(kind=kind):
                result = subprocess.run([sys.executable, '-B', '-c', script, kind], cwd=ROOT,
                    capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 1)
                reason = 'recovery_anchor_integrity_failed' if kind == 'expected' else 'qualification_failed'
                self.assertEqual(result.stderr, 'AXIOM native qualification failed. [reason=' + reason + ']\n')
                self.assertEqual(result.stdout, '')
                self.assertNotIn('PRIVATE_ARGUMENT_DSN', result.stderr)

    def test_actual_nonzero_and_spawn_failure_and_failed_persistence_remain_visible(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);record={'checks':{}};saved=[]
            result,_=update.run_qualification_command([sys.executable,'-B','-c','raise SystemExit(7)'],
                'nonzero',work=folder,record=record,save=lambda:saved.append(True),success=False)
            self.assertEqual(result.returncode,7);self.assertEqual(record['checks']['nonzero']['exit_code'],7)
            with self.assertRaises(FileNotFoundError):
                update.run_qualification_command(['/SYNTHETIC/not-a-command'],'missing',work=folder,
                    record=record,save=lambda:None)
            self.assertEqual(record['checks']['missing']['status'],'aborted')
            self.assertFalse(record['checks']['missing']['process_started'])
            count=[]
            def failing_save():
                count.append(True)
                if len(count)>1:raise OSError('PRIVATE_SAVE_FAILURE')
            with self.assertRaises(subprocess.TimeoutExpired):
                update.run_qualification_command([sys.executable,'-B','-c','import time; time.sleep(30)'],
                    'save-fails',work=folder,record=record,save=failing_save,timeout=.2)
            self.assertEqual(record['checks']['save-fails']['status'],'timed_out')
            self.assertTrue(record['checks']['save-fails']['process_cleanup']['direct_child_waited'])
            with patch.object(update,'inspect_phase_from_log',side_effect=RuntimeError('PRIVATE_DIAG_FAILURE')):
                with self.assertRaises(subprocess.TimeoutExpired):
                    update.run_qualification_command([sys.executable,'-B','-c','import time; time.sleep(30)'],
                        'diag-fails',work=folder,record=record,save=lambda:None,timeout=.1)
            self.assertTrue(record['checks']['diag-fails']['diagnostic_unavailable'])
            self.assertTrue(record['checks']['diag-fails']['process_cleanup']['direct_child_waited'])
            markers=update.INSPECT_PHASE_PREFIX+'history_domain_begin 100\n'+update.INSPECT_PHASE_PREFIX+'history_domain_complete 200\n'
            update.run_qualification_command([sys.executable,'-B','-c','print('+repr(markers)+')'],
                'B-retained-before-admit',work=folder,record=record,save=lambda:None)
            observed=record['checks']['B-retained-before-admit']['safe_inspect_observation']
            self.assertEqual(observed['last_phase'],'history_domain_complete')
            self.assertEqual(observed['unfinished_phases'],[])
            self.assertEqual(observed['phase_observations'][-1]['duration_seconds'],1e-7)


if __name__=='__main__':unittest.main()


class ExplicitStateSchemaTransitionHarness(unittest.TestCase):
    def test_explicit_transition_uses_preview_then_blocked_migration_and_ordinary_keeps_plan(self):
        pair={'source':{'release_id':'a'*128},'target':{'release_id':'b'*128}}
        preview={'profile':'axiom-native-state-schema-transition-v1','from_schema':2,'to_schema':3,
            'state_mutated':False,'work_admitted':False,'preview_digest':'c'*128,'old_rows_digest':'d'*128,'old_state_digest':'e'*128,'pair':pair}
        migrated={'profile':'axiom-runtime-package-update-v1','schema_version':3,'phase':'blocked','admitted':False,'work_admitted':False,'pair':pair,'update_id':'f'*32}
        calls=[]
        def cli(action,fields,label):
            calls.append((action,deepcopy(fields),label))
            return deepcopy(preview if action=='schema-preview' else migrated)
        fields={'source_root':'A','target_root':'B','trust_registry':'external-pins','operation_key':'explicit'}
        result,receipt=update.prepare_controlled_update(cli,fields,state_schema_transition='2-to-3',expected_pair=pair)
        self.assertEqual(result,migrated);self.assertEqual(receipt['preview_digest'],preview['preview_digest']);self.assertFalse(receipt['work_admitted'])
        self.assertEqual(calls,[('schema-preview',fields,'schema-preview'),('migrate-schema',{**fields,'preview_digest':preview['preview_digest']},'schema-migration')])
        calls.clear();result,receipt=update.prepare_controlled_update(cli,fields)
        self.assertEqual(calls,[('plan',fields,'plan')]);self.assertIsNone(receipt)
        workflow=yaml.safe_load((ROOT/'.github/workflows/vm-installation.yml').read_text())
        command=next(row['run'] for row in workflow['jobs']['native-package-update']['steps'] if 'tests/integration/run_package_update.py' in row.get('run',''))
        self.assertIn('--state-schema-transition=2-to-4',command)
        self.assertIn('actual-fresh-PG-restore',(ROOT/'tests/integration/run_package_update.py').read_text())

    def test_current4_transition_binds_explicit_target_and_old_controller(self):
        pair={'source':{'release_id':'a'*128},'target':{'release_id':'b'*128}}
        for source in (2,3):
            with self.subTest(source=source):
                preview={'profile':'axiom-native-history-schema-transition-v1','from_schema':source,'to_schema':4,
                    'source_controller_schema':source,'target_controller_schema':4,
                    'state_mutated':False,'work_admitted':False,'preview_digest':'c'*128,'old_rows_digest':'d'*128,'old_state_digest':'e'*128,'pair':pair}
                migrated={'profile':'axiom-runtime-package-update-v1','schema_version':4,'phase':'blocked','admitted':False,'work_admitted':False,'pair':pair,'update_id':'f'*32}
                calls=[]
                def cli(action,fields,label):
                    calls.append((action,deepcopy(fields),label))
                    return deepcopy(preview if action=='schema-preview' else migrated)
                fields={'source_root':'A','target_root':'B','trust_registry':'external-pins','operation_key':'explicit'}
                result,receipt=update.prepare_controlled_update(cli,fields,state_schema_transition=str(source)+'-to-4',expected_pair=pair)
                self.assertEqual(result,migrated);self.assertEqual(receipt['from_schema'],source);self.assertEqual(receipt['to_schema'],4)
                self.assertEqual(calls,[('schema-preview',{**fields,'target_schema':4},'schema-preview'),('migrate-schema',{**fields,'target_schema':4,'preview_digest':preview['preview_digest']},'schema-migration')])
                for field,value in (('profile','axiom-native-state-schema-transition-v1'),('source_controller_schema',True),('source_controller_schema',5),('target_controller_schema',3),('to_schema',3)):
                    broken={**preview,field:value};seen=[]
                    with self.subTest(field=field),self.assertRaises(ValueError):
                        update.prepare_controlled_update(lambda action,*args:(seen.append(action) or broken),fields,state_schema_transition=str(source)+'-to-4',expected_pair=pair)
                    self.assertEqual(seen,['schema-preview'])

    def test_invalid_preview_or_admitted_migration_cannot_be_substituted(self):
        pair={'source':{'release_id':'a'*128},'target':{'release_id':'b'*128}}
        preview={'profile':'axiom-native-state-schema-transition-v1','from_schema':2,'to_schema':3,'state_mutated':False,'work_admitted':False,
            'preview_digest':'c'*128,'old_rows_digest':'d'*128,'old_state_digest':'e'*128,'pair':pair}
        for field,value in (('preview_digest','bad'),('from_schema',True),('work_admitted',True),('state_mutated',True),('pair',{})):
            broken={**preview,field:value};calls=[]
            with self.subTest(field=field),self.assertRaises(ValueError):
                update.prepare_controlled_update(lambda action,*args:(calls.append(action) or broken),{},state_schema_transition='2-to-3',expected_pair=pair)
            self.assertEqual(calls,['schema-preview'])
        def cli(action,*args):
            return preview if action=='schema-preview' else {'profile':'axiom-runtime-package-update-v1','schema_version':3,'phase':'admitted','admitted':True,'work_admitted':True,'pair':pair}
        with self.assertRaisesRegex(ValueError,'schema_successor_not_gated'):
            update.prepare_controlled_update(cli,{},state_schema_transition='2-to-3',expected_pair=pair)

    def test_exact_typed_old_reader_refusal_retains_schema2_and_schema3_meanings(self):
        old='AXIOM native qualification failed. [reason=recovery_anchor_integrity_failed]'
        new='AXIOM native qualification failed. [reason=snapshot_database_layout_mismatch]'
        self.assertTrue(update.expected_old_reader_refusal(old));self.assertFalse(update.expected_old_reader_refusal(new))
        self.assertTrue(update.expected_old_reader_refusal(new,state_schema_transition='2-to-3'))
        self.assertFalse(update.expected_old_reader_refusal(old,state_schema_transition='2-to-3'))
        self.assertFalse(update.expected_old_reader_refusal('PRIVATE '+new,state_schema_transition='2-to-3'))
        import subprocess
        script="""import sys
sys.path.insert(0,'scripts')
from lib.axiom_runtime.backups import BackupError
from tests.integration import run_package_update as update
def fail(argv):raise BackupError(sys.argv[1])
update.main=fail
raise SystemExit(update.entrypoint([]))
"""
        for reason in ('snapshot_database_layout_mismatch','snapshot_database_layout_mismatch PRIVATE_ARGUMENT_DSN'):
            result=subprocess.run([sys.executable,'-B','-c',script,reason],cwd=ROOT,capture_output=True,text=True,timeout=5)
            expected='snapshot_database_layout_mismatch' if reason=='snapshot_database_layout_mismatch' else 'qualification_failed'
            self.assertEqual(result.returncode,1);self.assertEqual(result.stderr,'AXIOM native qualification failed. [reason='+expected+']\n')
            self.assertNotIn('PRIVATE_ARGUMENT_DSN',result.stdout+result.stderr)
