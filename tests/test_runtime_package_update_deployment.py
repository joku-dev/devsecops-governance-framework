"""Installer admission and disposable-host boundaries; no real host mutations."""
from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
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


if __name__=='__main__':unittest.main()
