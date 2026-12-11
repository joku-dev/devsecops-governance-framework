"""Real controlled authoring fixtures and unchanged V1 DCR, not adopted sources.

Synthetic registered status is test routing data. A real Git fixture is created
and committed as its own authoring repository; installed packages are never made
into fake worktrees or assigned their package revision as reviewed_commit.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import yaml

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lib.axiom_runtime import source_case_context as context
from lib.source_case_support import SourceCaseError


def write_authoring_root(root,*,status='candidate',duplicate=False):
    """Real bounded data root, reusable by Root's actual API/graph tests."""
    root=Path(root);raw=b'# Synthetic source\n\n[DSCB-L1-REQ-001] Keep evidence.\n'
    source=root/'docs/governance/source-documents/ACTUAL-SRC-001.md';source.parent.mkdir(parents=True);source.write_bytes(raw)
    register={'schema_version':'1.0.0','documents':[{'id':'REGISTERED-REQ-001','title':'Synthetic registered source','status':status,
        'version':'v1','owner':'synthetic-owner-routing','governance_domains':['devsecops'],'source_path':str(source.relative_to(root))}]}
    if duplicate:register['documents'].append({**deepcopy(register['documents'][0]),'id':'OTHER-REQ-001'})
    folder=root/'model/documents';folder.mkdir(parents=True);(folder/'source-document-register.yaml').write_text(yaml.safe_dump(register))
    folder=root/'model/requirements';folder.mkdir(parents=True);(folder/'governance-requirement-catalog.yaml').write_text(yaml.safe_dump({'requirements':[{'id':'GRQ-000001','active_revision':1,'revisions':[{'revision':1,'status':'effective','statement':'Keep evidence.'}]}]}))
    (root/'schemas').mkdir()
    for name in context.DCR_SCHEMAS:shutil.copyfile(ROOT/name,root/name)
    return raw,register


def descriptors(raw,version='v1'):
    return [{'side':side,'source_id':'UNRELATED-NATIVE-LABEL','version':version,
        'sha256':hashlib.sha256(raw if side=='after' else b'old unrelated original').hexdigest()} for side in ('before','after')]


class SourceCaseContextTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='axiom-real-authoring-');self.addCleanup(temporary.cleanup);self.root=Path(temporary.name)
        self.raw,self.register=write_authoring_root(self.root)

    def load(self,**kwargs):return context.GovernanceContextPort(self.root).load(descriptors(self.raw,**kwargs))

    def test_real_no_git_dcr_all10_rules_and_byte_id_mapping_keep_candidate_separate(self):
        observed=self.load();self.assertEqual(observed.registrations[0]['state'],'unknown')
        match=observed.registrations[1];self.assertEqual(match['state'],'matched');self.assertEqual(match['matches'][0]['registered_source_id'],'REGISTERED-REQ-001')
        self.assertFalse(match['formal_grq_import_eligible']);self.assertFalse(match['owner_decision_verified'])
        self.assertEqual(observed.dcr['execution'],'performed');rules={r['rule_id']:r for r in observed.dcr['report']['rules']}
        self.assertEqual(len(rules),10);self.assertEqual(rules['DCR-009']['status'],'fail');self.assertIsNone(observed.dcr['report']['reviewed_commit'])
        self.assertEqual(observed.dcr['report']['semantic_review'],'not_run')
        self.assertNotIn(str(self.root),json.dumps(observed.binding));self.assertNotIn('synthetic-owner-routing',json.dumps(observed.binding))
        observed.assert_unchanged()

    def test_actual_clean_authoring_git_then_dirty_context_never_uses_package_revision(self):
        def git(*args):return subprocess.check_output(['git',*args],cwd=self.root,stderr=subprocess.DEVNULL)
        git('init','-q');git('add','.');git('-c','commit.gpgsign=false','-c','user.name=Synthetic Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Synthetic authoring fixture')
        observed=self.load();self.assertEqual(observed.binding['git']['reviewed_commit'],git('rev-parse','HEAD').decode().strip())
        self.assertEqual(next(r for r in observed.dcr['report']['rules'] if r['rule_id']=='DCR-009')['status'],'pass')
        git('-c','commit.gpgsign=false','-c','user.name=Synthetic Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','Actual Git-only context change')
        with self.assertRaisesRegex(SourceCaseError,'context_changed'):observed.assert_unchanged()
        (self.root/'untracked-note').write_text('Explicit dirty authoring root')
        current=self.load();self.assertIsNone(current.binding['git']['reviewed_commit']);self.assertEqual(next(r for r in current.dcr['report']['rules'] if r['rule_id']=='DCR-009')['status'],'fail')

    def test_approved_bytes_null_version_and_explicit_version_mismatch_do_not_borrow_claims(self):
        p=self.root/context.REGISTER;self.register['documents'][0]['status']='approved';p.write_text(yaml.safe_dump(self.register))
        observed=self.load(version=None);self.assertEqual(observed.registrations[1]['version_state'],'unspecified');self.assertTrue(observed.registrations[1]['formal_grq_import_eligible']);self.assertFalse(observed.registrations[1]['owner_decision_verified'])
        mismatch=self.load(version='v2');self.assertEqual(mismatch.registrations[1]['state'],'version_mismatch');self.assertFalse(mismatch.registrations[1]['formal_grq_import_eligible']);self.assertIsNone(mismatch.dcr['report'])

    def test_same_declared_id_two_versions_and_ambiguous_register_bytes_are_not_renamed(self):
        sources=descriptors(self.raw);sources[0]['sha256']=sources[1]['sha256'];sources[0]['version']='old-version'
        value=context.GovernanceContextPort(self.root).load(sources);self.assertEqual([r['side'] for r in value.registrations],['before','after']);self.assertEqual(value.registrations[0]['state'],'version_mismatch');self.assertEqual(value.dcr['selected_ids'],['REGISTERED-REQ-001'])
        self.register['documents'].append({**deepcopy(self.register['documents'][0]),'id':'OTHER-REQ-001'});(self.root/context.REGISTER).write_text(yaml.safe_dump(self.register))
        value=self.load();self.assertEqual(value.registrations[1]['state'],'ambiguous');self.assertEqual(value.dcr['execution'],'not_run');self.assertIsNone(value.dcr['report']);self.assertEqual(len(value.registrations[1]['matches']),2)

    def test_context_drift_alias_duplicate_yaml_and_model_symlink_fail_closed(self):
        observed=self.load();p=self.root/context.CATALOG;p.write_text(p.read_text()+'\n# changed')
        with self.assertRaisesRegex(SourceCaseError,'context_changed'):observed.assert_unchanged()
        for raw in ('documents: &a [*a]','documents: []\ndocuments: []'):
            (self.root/context.REGISTER).write_text(raw)
            with self.assertRaises(SourceCaseError):self.load()
        (self.root/context.REGISTER).write_text(yaml.safe_dump(self.register));p.unlink();p.symlink_to(ROOT/context.CATALOG)
        with self.assertRaises(SourceCaseError):self.load()

    def test_register_and_source_file_caps_fail_before_v1_reads(self):
        p=self.root/context.REGISTER
        with p.open('wb') as stream:stream.truncate(context.REGISTER_LIMIT+1)
        with patch.object(context,'_dcr',side_effect=AssertionError('V1 accessed before preflight')):
            with self.assertRaises(SourceCaseError) as caught:self.load()
        self.assertEqual(caught.exception.status,413)
        p.write_text(yaml.safe_dump(self.register));source=self.root/self.register['documents'][0]['source_path']
        with source.open('wb') as stream:stream.truncate(context.SOURCE_LIMIT+1)
        with patch.object(context,'_dcr',side_effect=AssertionError('V1 accessed before preflight')):
            with self.assertRaises(SourceCaseError) as caught:self.load()
        self.assertEqual(caught.exception.status,413)

    def test_missing_git_tool_is_not_an_invented_dcr_report_and_lease_failure_is_preserved(self):
        with patch.object(context.shutil,'which',return_value=None):
            observed=self.load();self.assertEqual(observed.dcr['reason'],'git_tool_unavailable');self.assertIsNone(observed.dcr['report'])
        with self.assertRaisesRegex(SourceCaseError,'lease_expired'):
            context.GovernanceContextPort(self.root).load(descriptors(self.raw),check=lambda:(_ for _ in ()).throw(SourceCaseError('lease_expired',503)))

    def test_same_registered_path_repeated_read_cannot_replace_first_observation(self):
        self.register['documents'].append({**deepcopy(self.register['documents'][0]),'id':'OTHER-REQ-001'})
        (self.root/context.REGISTER).write_text(yaml.safe_dump(self.register))
        source=self.root/self.register['documents'][0]['source_path'];changed=False
        def check():
            nonlocal changed
            frame=sys._getframe(2)
            # Schedule a real filesystem replacement after the first actual
            # inventory read, without replacing the reader or V1 functions.
            if frame.f_code is context.GovernanceContextPort._load.__code__ and len(frame.f_locals.get('inventory',[]))==1 and not changed:
                source.write_bytes(self.raw.replace(b'Keep evidence.',b'Changed actual registered bytes.'));changed=True
        with self.assertRaisesRegex(SourceCaseError,'source_case_context_changed'):
            context.GovernanceContextPort(self.root).load(descriptors(self.raw),check=check)
        self.assertTrue(changed)

    def test_child_closed_pipes_timeout_kills_its_process_group(self):
        import time
        pidfile=self.root/'child-pid.json';escaped=self.root/'orphan-completed'
        child="import time;from pathlib import Path;time.sleep(.8);Path("+repr(str(escaped))+").write_text('unexpected orphan')"
        code="import os,subprocess,sys,time,json;from pathlib import Path;p=subprocess.Popen([sys.executable,'-c',"+repr(child)+"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);Path("+repr(str(pidfile))+").write_text(json.dumps({'parent':os.getpid(),'child':p.pid}));os.close(1);os.close(2);time.sleep(60)"
        real_popen=subprocess.Popen;real_clock=time.monotonic;first=True;processes=[]
        def clock():
            nonlocal first
            if first:first=False;return real_clock()
            return real_clock()+29.6
        def spawn(*args,**kwargs):
            process=real_popen([sys.executable,'-c',code],**kwargs);processes.append(process);return process
        try:
            with patch.object(context.subprocess,'Popen',side_effect=spawn),patch.object(context.time,'monotonic',side_effect=clock):
                with self.assertRaisesRegex(SourceCaseError,'dcr_execution_failed'):
                    context._dcr(self.root,[],None)
            self.assertTrue(pidfile.exists());self.assertIsNotNone(processes[0].poll())
            time.sleep(.9);self.assertFalse(escaped.exists())
        finally:
            for process in processes:
                try:os.killpg(process.pid,9)
                except ProcessLookupError:pass

    def test_model_root_python_shadows_never_replace_installed_dcr_or_startup_code(self):
        package=self.root/'lib/axiom_runtime';package.mkdir(parents=True)
        for path in (package/'__init__.py',package.parent/'__init__.py'):path.write_text('')
        markers=[]
        for index,path in enumerate((package/'source_case_context.py',self.root/'json.py',self.root/'sitecustomize.py')):
            marker=self.root/('unexpected-shadow-'+str(index));markers.append(marker)
            path.write_text("from pathlib import Path;Path("+repr(str(marker))+").write_text('unexpected data-root code');raise RuntimeError('Model-data-root executed')\n")
        observed=self.load()
        self.assertEqual(observed.dcr['execution'],'performed');self.assertEqual(len(observed.dcr['report']['rules']),10)
        self.assertIsNone(observed.dcr['report']['reviewed_commit'])
        self.assertFalse(any(marker.exists() for marker in markers))
