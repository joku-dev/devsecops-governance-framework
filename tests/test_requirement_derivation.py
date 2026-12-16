"""SYNTHETIC keys/source/policy fixtures, actual CLI, SSHSIG, OPA and recovery.

No real normative owner signatures or approvals are created by these tests.
"""
from copy import deepcopy
import hashlib
import base64
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import unittest

import yaml
from tests import test_requirement_lifecycle_operator as fixture


@unittest.skipUnless(shutil.which('opa'), 'pinned OPA required for actual derivation effect')
class RequirementDerivationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.RequirementLifecycleOperatorTests(); self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        for path in (fixture.ROOT/'schemas').glob('*.json'):
            self.f.write('schemas/'+path.name,path.read_text())
        shutil.copytree(fixture.ROOT/'policies/opa',self.f.root/'policies/opa')
        control = next(r for r in yaml.safe_load((fixture.ROOT/'model/controls/dscb-l1.yaml').read_text())['requirements']
                       if r['id']=='DSCB-L1-REQ-003')
        self.f.save('model/controls/dscb-l1.yaml',{'level':'L1','requirements':[control]})
        self.policy = 'policies/opa/branch_protection.rego'
        self.original_policy = (self.f.root/self.policy).read_bytes()
        self.artifacts = 'model/requirements/requirement-to-artifact-register.yaml'
        legacy = 'docs/governance/change-requests/GCR-SYNTHETIC-legacy.md'
        self.f.write(legacy,'# SYNTHETIC historical adoption\n')
        self.old = {'id':'RTA-000001','requirement_ref':'GRQ-000001@rev1',
            'source_requirement_refs':['DSCB-L1-REQ-003'],'artifact':{'type':'policies',
            'path':self.policy,'artifact_id':'DSCB-L1-REQ-003',
            'sha256':hashlib.sha256(self.original_policy).hexdigest()},'relationship':'enforces',
            'decision':{'kind':'adoption','status':'effective','decided_by':'SYNTHETIC-owner',
            'decision_role':'governance-owner','decided_at':'2026-12-01T00:00:00Z',
            'decision_ref':legacy,'equivalence':'equivalent',
            'equivalence_evidence':['synthetic://legacy-fixture']},'enforcement':'none'}
        self.f.save(self.artifacts,{'schema_version':'1.0.0','register_id':'REQUIREMENT-TO-ARTIFACT-REGISTER',
            'version':'0.0.1','entries':[self.old]})
        self.owners = {'SYNTHETIC-owner':'SYNTHETIC-owner'}
        self.keys = {'SYNTHETIC-owner':self.f.key}
        self.f.decide(); self.f.activate()
        self.f.write('input.json',json.dumps({'repository':{'protected_branch':True,
            'direct_push_allowed':False,'review_required':True,'reviewer_count':1}}))

    def packet(self, identity='OPA-SYNTHETIC-001', policy=None, ref='GRQ-000001@rev2'):
        base='docs/governance/review-packets/'+identity
        candidate=base+'/candidates/branch.rego'
        body = self.original_policy + b'''\n# SYNTHETIC owner-reviewed two-reviewer requirement.
deny contains "SYNTHETIC: two reviewers required" if {
  input.repository.protected_branch == true
  input.repository.reviewer_count < 2
}
'''
        self.f.write(candidate,(body if policy is None else policy).decode())
        evidence=base+'/expected.json'
        self.f.write(evidence,json.dumps({'synthetic':True,'kind':'expected_result_not_observation'}))
        decision='docs/governance/change-requests/GCR-SYNTHETIC-'+identity+'.md'
        self.f.write(decision,'# SYNTHETIC concrete derivation; not a live approval\n')
        manifest={'schema_version':1,'review_id':identity,'decided_at':'2026-12-12T00:00:00Z',
            'scope':'SYNTHETIC exact policy effect fixture','decision_ref':decision,'evidence_paths':[evidence],
            'mappings':[{'requirement_ref':ref,'control_id':'DSCB-L1-REQ-003','policy_path':self.policy,
            'candidate_path':candidate,'basis':'SYNTHETIC owner equivalence assertion; actual effect checked by suite',
            'limitations':['SYNTHETIC fixture, not a real approval']}]}
        name=base+'/manifest.json'; self.f.write(name,json.dumps(manifest)); return name

    def arguments(self, manifest):
        return ['--manifest',manifest,*[v for group,actor in sorted(self.owners.items()) for v in ('--owner',group+'='+actor)]]

    def signed(self, manifest):
        args=self.arguments(manifest); signatures=[]
        for group in sorted(self.owners):
            result=self.f.raw_call(['prepare-policy-derivation',*args,'--group',group])
            self.assertEqual(result.returncode,0,result.stderr)
            path=self.f.proofs/(group+'-derivation.json'); path.write_text(result.stdout)
            sig=path.with_suffix('.json.sig'); sig.unlink(missing_ok=True)
            subprocess.run(['ssh-keygen','-Y','sign','-f',str(self.keys[group]),'-n',
                'axiom-requirement-derivation-v1',str(path)],check=True,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            signatures+=['--owner-signature',group+'='+str(sig)]
        return ['derive-policies',*args,*signatures]

    def refused(self,args):
        before=self.f.state(); result=self.f.raw_call(args)
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertEqual(self.f.state(),before)
        return result

    def assess(self):
        driver='''
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path('scripts').resolve()))
import control_evaluation as service
control=service.load_controls()[0]
result=service.evaluate_single_control(control,{'required_platform_level':'PRA-Level 1'},
    service.evaluate_policies(Path('input.json').resolve()))
print(json.dumps(result))
'''
        return subprocess.run([sys.executable,'-B','-c',driver],cwd=self.f.root,
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=20)

    def validate(self, expected=0):
        result=subprocess.run([sys.executable,'-B',str(self.f.root/'scripts/validate_requirement_lifecycle.py')],
            cwd=self.f.root,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,expected,result.stderr)
        return result

    def add_other_owner(self, *, source_ref='SYNTHETIC-OTHER-REQ-001'):
        group='SYNTHETIC-other'; key=self.f.proofs/'SYNTHETIC-other-key'
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],check=True)
        public=' '.join(key.with_suffix('.pub').read_text().split()[:2])
        profile=self.f.load('model/requirements/owner-authorities/00000001.json')
        profile['authority_id']='SYNTHETIC-OWNERS-2'
        profile['principals'].append({'subject_id':'test-owner:OTHER','login':group,'groups':[group],
            'public_key':public,'fingerprint':'SHA256:'+base64.b64encode(hashlib.sha256(
                base64.b64decode(public.split()[1])).digest()).decode().rstrip('='),
            'identity_source':'SYNTHETIC second fixture key'})
        self.f.write('model/requirements/owner-authorities/00000002.json',json.dumps(profile))
        self.f.write('config/requirement-owner-authority.json',json.dumps({'schema_version':1,
            'authority_ref':'model/requirements/owner-authorities/00000002.json'}))
        catalog=self.f.load(self.f.catalog)
        revision=deepcopy(catalog['requirements'][0]['revisions'][-1])
        revision.update(revision=1,owner=group,source_refs=[source_ref])
        catalog['requirements'].append({'id':'GRQ-000002','active_revision':1,'revisions':[revision]})
        catalog['next_sequence']=3; self.f.save(self.f.catalog,catalog)
        register=self.f.load(self.artifacts); other=deepcopy(self.old)
        other.update(id='RTA-000002',requirement_ref='GRQ-000002@rev1',source_requirement_refs=revision['source_refs'])
        register['entries'].append(other); self.f.save(self.artifacts,register)
        self.f.call('generate-publication')
        self.owners[group]=group; self.keys[group]=key

    def test_every_affected_group_needs_its_own_exact_signature_and_grant(self):
        self.add_other_owner(); manifest=self.packet()
        data=json.loads((self.f.root/manifest).read_text()); other=deepcopy(data['mappings'][0])
        other['requirement_ref']='GRQ-000002@rev1'; data['mappings'].append(other)
        self.f.write(manifest,json.dumps(data)); args=self.signed(manifest)
        self.refused(args[:-2])
        first=args[args.index('--owner-signature')+1]
        second=args[-1]; duplicate=list(args); duplicate[-1]=second.split('=',1)[0]+'='+first.split('=',1)[1]
        self.refused(duplicate)
        forged=list(args); index=forged.index('SYNTHETIC-other=SYNTHETIC-other')
        forged[index]='SYNTHETIC-other=SYNTHETIC-owner'; self.refused(forged)
        result=self.f.raw_call(args); self.assertEqual(result.returncode,0,result.stderr)
        self.validate()
        receipts=list((self.f.root/'model/requirements/derivation-approvals').glob('*.json'))
        self.assertEqual(len(receipts),2)
        plans=[json.loads(p.read_text())['payload'] for p in receipts]
        self.assertEqual(len({p['bundle_id'] for p in plans}),1)
        self.assertEqual({p['owner_group'] for p in plans},set(self.owners))

    def test_omitted_affected_mapping_and_uncontrolled_target_or_candidate_refuse(self):
        self.add_other_owner(); manifest=self.packet()
        self.refused(['prepare-policy-derivation',*self.arguments(manifest),'--group','SYNTHETIC-owner'])
        # A separate single-owner fixture is enough to isolate each path boundary.
        data=json.loads((self.f.root/manifest).read_text()); original=deepcopy(data)
        for field,value in [('policy_path','releases/l1/current.rego'),
                            ('policy_path','policies/opa/../outside.rego'),
                            ('policy_path','policies/opa//branch_protection.rego'),
                            ('candidate_path',self.policy)]:
            data=deepcopy(original); data['mappings'][0][field]=value
            self.f.write(manifest,json.dumps(data))
            self.refused(['prepare-policy-derivation',*self.arguments(manifest),'--group','SYNTHETIC-owner'])

    def test_complete_bundle_can_change_two_policies_for_one_canonical_revision(self):
        manifest=self.packet(); data=json.loads((self.f.root/manifest).read_text())
        other=deepcopy(data['mappings'][0]); other['policy_path']='policies/opa/SYNTHETIC_extra.rego'
        other['candidate_path']=str(Path(manifest).parent/'candidates/extra.rego')
        self.f.write(other['candidate_path'],'package synthetic.extra\nimport rego.v1\nready := true\n')
        data['mappings'].append(other); self.f.write(manifest,json.dumps(data))
        result=self.f.raw_call(self.signed(manifest)); self.assertEqual(result.returncode,0,result.stderr)
        self.validate()
        review=json.loads((self.f.root/str(Path(manifest).parent/'review.json')).read_text())
        self.assertEqual(review['summary']['effective_register_entries'],2)
        self.assertEqual(review['decision']['approved'],['GRQ-000001@rev2'])

    def test_partial_or_tampered_receipts_fail_readonly_repository_validation(self):
        manifest=self.packet(); result=self.f.raw_call(self.signed(manifest))
        self.assertEqual(result.returncode,0,result.stderr); self.validate()
        path=next((self.f.root/'model/requirements/derivation-approvals').glob('*.json'))
        raw=path.read_bytes(); path.unlink(); before=self.f.state()
        result=self.validate(expected=1)
        self.assertIn('lacks complete exact signed derivation authorization',result.stderr)
        self.assertEqual(self.f.state(),before)
        path.write_bytes(raw); receipt=json.loads(raw); receipt['payload']['bundle']['manifest']['scope']='SYNTHETIC tamper'
        path.write_text(json.dumps(receipt)); before=self.f.state(); self.validate(expected=1)
        self.assertEqual(self.f.state(),before)

    def test_invalid_syntax_and_symlink_candidate_cannot_be_prepared(self):
        refused=self.refused(['prepare-policy-derivation',*self.arguments(self.f.case),'--group','SYNTHETIC-owner'])
        self.assertIn('canonical OPA review-packet manifest',refused.stderr)
        manifest=self.packet(policy=b'this is not valid Rego\n')
        self.refused(['prepare-policy-derivation',*self.arguments(manifest),'--group','SYNTHETIC-owner'])
        data=json.loads((self.f.root/manifest).read_text()); p=self.f.root/data['mappings'][0]['candidate_path']
        p.unlink(); p.symlink_to(self.f.root/self.policy)
        self.refused(['prepare-policy-derivation',*self.arguments(manifest),'--group','SYNTHETIC-owner'])

    def test_assessment_is_readonly_and_refuses_a_live_authoring_writer(self):
        before=self.f.state(); assessed=self.assess(); self.assertEqual(assessed.returncode,0,assessed.stderr)
        self.assertEqual(self.f.state(),before)
        sys.path.insert(0,str(fixture.ROOT/'scripts'))
        from lib.requirement_publication import Publication
        with Publication(self.f.root):
            assessed=self.assess(); self.assertNotEqual(assessed.returncode,0)
            self.assertIn('policy authoring writer is active',assessed.stderr)
        self.assertEqual(self.f.state(),before)

    def test_authority_rotation_invalidates_pending_but_preserves_executed_receipts(self):
        first=self.packet(); result=self.f.raw_call(self.signed(first))
        self.assertEqual(result.returncode,0,result.stderr)
        second=self.packet('OPA-SYNTHETIC-ROTATED'); pending=self.signed(second)
        profile=self.f.load('model/requirements/owner-authorities/00000001.json')
        profile['authority_id']='SYNTHETIC-ROTATED-2'
        self.f.write('model/requirements/owner-authorities/00000002.json',json.dumps(profile))
        self.f.write('config/requirement-owner-authority.json',json.dumps({'schema_version':1,
            'authority_ref':'model/requirements/owner-authorities/00000002.json'}))
        self.refused(pending)
        self.validate()
        result=self.f.raw_call(self.signed(second)); self.assertEqual(result.returncode,0,result.stderr)
        self.validate()

    def test_signed_source_to_policy_effect_and_new_revision_corrective_rollback(self):
        self.assertEqual(json.loads(self.assess().stdout)['status'],'pass')
        old_revision=deepcopy(self.f.load(self.f.catalog)['requirements'][0]['revisions'][0])
        manifest=self.packet(); args=self.signed(manifest)
        result=self.f.raw_call(args); self.assertEqual(result.returncode,0,result.stderr)
        self.validate()
        self.assertEqual(json.loads(self.assess().stdout)['status'],'fail')
        entries=self.f.load(self.artifacts)['entries']
        self.assertEqual(entries[0],self.old); self.assertEqual(entries[1]['supersedes'],['RTA-000001'])
        self.assertEqual(self.f.load(self.f.catalog)['requirements'][0]['revisions'][0],old_revision)
        self.refused(args)
        native='docs/governance/requirements/native-sources/SYNTHETIC-rollback.md'
        self.f.write(native,'---\nid: NATIVE-REQ-ROLLBACK\ntitle: SYNTHETIC corrective rollback\n'
            'normative_strength: MUST\ndomain: devsecops\nowner: SYNTHETIC-owner\n'
            'decision_ref: '+self.f.decision+'\n---\n\nProtected branches MUST require review.\n')
        self.f.call('start-native','--case-id','RLC-ROLLBACK','--source-path',native)
        self.f.call('decide','--case-id','RLC-ROLLBACK','--proposal-id','RLC-ROLLBACK-P0001',
            '--disposition','approve','--classification','change','--target','GRQ-000001',
            '--decided-by','SYNTHETIC-owner','--decision-role','governance-owner',
            '--rationale','SYNTHETIC explicit corrective decision','--authorized-derivation','policies')
        self.f.call('activate','--case-id','RLC-ROLLBACK','--effective-from','2026-12-12','--commit','b'*40)
        rollback=self.packet('OPA-SYNTHETIC-ROLLBACK',policy=self.original_policy,ref='GRQ-000001@rev3')
        result=self.f.raw_call(self.signed(rollback)); self.assertEqual(result.returncode,0,result.stderr)
        self.validate()
        self.assertEqual(json.loads(self.assess().stdout)['status'],'pass')
        current=self.f.load(self.artifacts)['entries']; self.assertEqual(current[:2],entries)
        self.assertEqual(current[2]['supersedes'],['RTA-000002'])
        self.assertEqual(len(list((self.f.root/'model/requirements/derivation-approvals').glob('*.json'))),2)

    def test_missing_wrong_namespace_and_changed_inputs_refuse_without_publication(self):
        manifest=self.packet(); args=self.signed(manifest)
        self.refused(['derive-policies',*self.arguments(manifest)])
        signature=Path(args[-1].split('=',1)[1]); original=signature.read_bytes()
        signature.write_bytes((self.f.proofs/'current-plan.json.sig').read_bytes())
        self.refused(args); signature.write_bytes(original)
        data=json.loads((self.f.root/manifest).read_text())
        paths=[manifest,data['mappings'][0]['candidate_path'],data['evidence_paths'][0],
               self.f.source,self.f.catalog,data['decision_ref'],self.artifacts]
        before={p:(self.f.root/p).read_bytes() for p in paths}
        for path in paths:
            with self.subTest(path=path):
                for p,raw in before.items():(self.f.root/p).write_bytes(raw)
                (self.f.root/path).write_bytes(before[path]+b'\n')
                self.refused(args)

    def test_pending_publication_blocks_assessment_and_two_real_kills_recover(self):
        manifest=self.packet(); args=self.signed(manifest); before=self.f.state()
        driver='''
import json,os,signal,sys
sys.path.insert(0,sys.argv[1])
from lib.requirement_publication import Publication
old=Publication._replace
counter=0
seam=sys.argv[3]
def crash(self,path,image):
 global counter
 old(self,path,image);counter+=1
 if (seam=='first' and counter==1) or (seam=='policy' and '/policies/opa/' in str(path)):
  os.kill(os.getpid(),signal.SIGKILL)
Publication._replace=crash
import manage_requirement_lifecycle as cli
arguments=json.loads(sys.argv[2]);sys.argv=['manage_requirement_lifecycle.py',*arguments]
raise SystemExit(cli.main())
'''
        for seam in ('first','policy'):
            child=subprocess.run([sys.executable,'-B','-c',driver,str(self.f.root/'scripts'),json.dumps(args),seam],
                cwd=self.f.root,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,timeout=30)
            self.assertEqual(child.returncode,-signal.SIGKILL,child.stderr)
            self.validate(expected=1)
            assessed=self.assess(); self.assertNotEqual(assessed.returncode,0)
            self.assertIn('publication incomplete',assessed.stderr)
            self.f.call('recover-publication'); self.assertEqual(self.f.state(),before)
        result=self.f.raw_call(args); self.assertEqual(result.returncode,0,result.stderr)
        self.validate(); self.assertEqual(json.loads(self.assess().stdout)['status'],'fail')


# Only disposable deployment qualification opts into independent processes.
if __name__ != "__main__":
    from tests.disposable_cases import load_tests


if __name__ == '__main__':
    unittest.main()
