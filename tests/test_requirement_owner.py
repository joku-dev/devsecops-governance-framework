"""SYNTHETIC owner keys; actual SSHSIG and authoring CLI, no real approvals."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from tests import test_requirement_lifecycle_operator as fixture_module
from scripts.lib import requirement_owner as service
from scripts.lib.requirement_lifecycle import record_decision


class RequirementOwnerTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture_module.RequirementLifecycleOperatorTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.args = ['decide','--case-id','RLC-SYNTHETIC','--proposal-id','RLC-SYNTHETIC-P0001',
            '--disposition','approve','--classification','change','--target','GRQ-000001',
            '--decided-by','SYNTHETIC-owner','--decision-role','governance-owner',
            '--rationale','SYNTHETIC signed owner decision','--authorized-derivation','policies']

    def refused(self, args):
        before=self.f.state()
        result=self.f.raw_call(args)
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertEqual(self.f.state(),before)
        return result

    def test_missing_bad_wrong_key_and_git_namespace_signatures_refuse(self):
        self.refused(self.args)
        args=self.f.signed_arguments(self.args)
        path=self.f.proofs/'current-plan.json'
        signature=self.f.proofs/'current-plan.json.sig'
        original=signature.read_bytes()
        signature.write_text('SYNTHETIC invalid signature')
        self.refused(args)
        signature.unlink()
        subprocess.run(['ssh-keygen','-Y','sign','-f',str(self.f.key),'-n','git',str(path)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.refused(args)
        signature.unlink()
        wrong=self.f.proofs/'SYNTHETIC-unauthorized-key'
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(wrong)],check=True)
        subprocess.run(['ssh-keygen','-Y','sign','-f',str(wrong),'-n',service.NAMESPACE,str(path)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.refused(args)
        signature.write_bytes(original)
        result=self.f.raw_call(args)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_signature_binds_request_source_analysis_target_reference_and_authority(self):
        args=self.f.signed_arguments(self.args)
        files=[self.f.source,self.f.case,self.f.catalog,self.f.decision,
               'model/requirements/owner-authorities/00000001.json']
        initial={n:(self.f.root/n).read_bytes() for n in files}
        alias='model/requirements/lifecycle-cases/RLC-ALIAS.json'
        for drift in ('request','source','analysis','target','reference','authority','case_alias'):
            with self.subTest(drift=drift):
                (self.f.root/alias).unlink(missing_ok=True)
                for n,raw in initial.items():(self.f.root/n).write_bytes(raw)
                current=list(args)
                if drift=='request':current[current.index('--rationale')+1]='SYNTHETIC altered after review'
                elif drift=='source':self.f.write(self.f.source,'SYNTHETIC unreviewed new bytes\n')
                elif drift=='reference':self.f.write(self.f.decision,'# SYNTHETIC different decision\n')
                elif drift=='analysis':
                    case=self.f.load(self.f.case);case['proposals'][0]['analysis']['confidence']=0.01
                    self.f.write(self.f.case,json.dumps(case))
                elif drift=='target':
                    catalog=self.f.load(self.f.catalog)
                    revision=deepcopy(catalog['requirements'][0]['revisions'][0])
                    revision.update(revision=2,statement='SYNTHETIC intervening active revision')
                    catalog['requirements'][0]['revisions'].append(revision)
                    catalog['requirements'][0]['active_revision']=2
                    self.f.save(self.f.catalog,catalog)
                elif drift=='authority':
                    n=files[-1];profile=json.loads((self.f.root/n).read_text())
                    profile['principals'][0]['identity_source']='SYNTHETIC changed authority version'
                    self.f.write(n,json.dumps(profile))
                else:
                    self.f.write(alias,initial[self.f.case].decode())
                    current[current.index('--case-id')+1]='RLC-ALIAS'
                self.refused(current)

    def test_declared_actor_and_group_grants_are_not_identity_proof(self):
        args=self.f.signed_arguments(self.args)
        forged=list(args);forged[forged.index('--decided-by')+1]='SYNTHETIC-impostor'
        self.refused(forged)
        path=self.f.root/'model/requirements/owner-authorities/00000001.json'
        profile=json.loads(path.read_text());profile['principals'][0]['groups']=['SYNTHETIC-other-source-owner']
        path.write_text(json.dumps(profile))
        self.refused(args)

    def test_cross_case_proposal_target_analysis_is_bound(self):
        source='docs/governance/requirements/native-sources/SYNTHETIC-target.md'
        self.f.write(source,'---\nid: NATIVE-REQ-TARGET\ntitle: SYNTHETIC target\n'
            'normative_strength: MUST\ndomain: devsecops\nowner: SYNTHETIC-owner\n'
            'decision_ref: '+self.f.decision+'\n---\n\nProtected branches MUST require review.\n')
        self.f.call('start-native','--case-id','RLC-TARGET','--source-path',source)
        args=list(self.args)
        args[args.index('--classification')+1]='duplicate'
        args[args.index('--target')+1]='RLC-TARGET-P0001'
        signed=self.f.signed_arguments(args)
        path=self.f.root/'model/requirements/lifecycle-cases/RLC-TARGET.json'
        target=json.loads(path.read_text());target['proposals'][0]['analysis']['confidence']=0.01
        path.write_text(json.dumps(target))
        self.refused(signed)

    def test_decision_signature_does_not_authorize_activation_or_completion(self):
        args=self.f.signed_arguments(self.args)
        result=self.f.raw_call(args);self.assertEqual(result.returncode,0,result.stderr)
        signature=args[-1]
        self.refused(['activate','--case-id','RLC-SYNTHETIC','--effective-from','2026-12-12',
                      '--commit','a'*40,'--owner','SYNTHETIC-owner','--owner-signature',signature])
        self.f.activate()
        self.refused(['complete-migration','--case-id','RLC-SYNTHETIC',
            '--catalog-release','requirement-catalog-v0.1.0','--effective-from','2026-12-12',
            '--decision-ref',self.f.decision,'--owner','SYNTHETIC-owner','--owner-signature',signature])

    def test_actual_signed_decision_activation_completion_and_receipt_verification(self):
        self.f.decide()
        self.refused(['prepare-activation','--case-id','RLC-SYNTHETIC','--effective-from','not-a-date',
                      '--commit','a'*40,'--owner','SYNTHETIC-owner'])
        self.f.activate()
        self.refused(['prepare-completion','--case-id','RLC-SYNTHETIC',
            '--catalog-release','requirement-catalog-v0.1.0','--effective-from','not-a-date',
            '--decision-ref',self.f.decision,'--owner','SYNTHETIC-owner'])
        self.f.call('complete-migration','--case-id','RLC-SYNTHETIC',
            '--catalog-release','requirement-catalog-v0.1.0','--effective-from','2026-12-12',
            '--decision-ref',self.f.decision)
        self.assertEqual(self.f.load(self.f.ledger)['sources'][0]['authority_mode'],'git_authoritative')
        receipts=list((self.f.root/service.RECEIPT_ROOT).glob('*.json'))
        self.assertEqual(len(receipts),3)
        for path in receipts:
            receipt=json.loads(path.read_text())
            self.assertEqual(self.f.root/service.verify_receipt(self.f.root,Path.read_bytes,receipt),path)
        before=self.f.state();self.f.call('generate-publication');self.assertEqual(self.f.state(),before)

    def test_legacy_pending_decision_gets_fresh_activation_approval_without_rewriting_history(self):
        case=self.f.load(self.f.case)
        record_decision(case,proposal_id='RLC-SYNTHETIC-P0001',disposition='approve',classification='change',
            target_requirement_id='GRQ-000001',decided_by='SYNTHETIC-legacy-declared-owner',
            decision_role='governance-owner',rationale='SYNTHETIC pre-upgrade decision',
            authorized_derivations=['policies'],runtime_enforcement='none',decision_ref=self.f.decision)
        original=deepcopy(case['proposals'][0]['decision'])
        self.f.write(self.f.case,json.dumps(case))
        self.f.activate()
        self.assertEqual(self.f.load(self.f.case)['proposals'][0]['decision'],original)
        receipt=json.loads(next((self.f.root/service.RECEIPT_ROOT).glob('*.json')).read_text())
        self.assertEqual(receipt['payload']['purpose'],'activate')
        self.assertEqual(receipt['payload']['principal_id'],'test-owner:SYNTHETIC')
        self.assertEqual(self.f.load(self.f.catalog)['requirements'][0]['active_revision'],2)

    def test_authority_rotation_preserves_history_but_invalidates_pending_approval(self):
        signed=self.f.signed_arguments(self.args)
        # Existing signed receipt belongs to the old authority; keep its version.
        policy=service.authority(self.f.root,Path.read_bytes)
        plan=json.loads((self.f.proofs/'current-plan.json').read_text())
        receipt=service.verify(policy,plan,(self.f.proofs/'current-plan.json.sig').read_bytes())
        profile=deepcopy(policy['profile']);profile['authority_id']='SYNTHETIC-OWNERS-2'
        self.f.write('model/requirements/owner-authorities/00000002.json',json.dumps(profile))
        self.f.write(service.AUTHORITY_CONFIG,json.dumps({'schema_version':1,
            'authority_ref':'model/requirements/owner-authorities/00000002.json'}))
        self.refused(signed)
        self.assertEqual(service.verify_receipt(self.f.root,Path.read_bytes,receipt),service.receipt_name(receipt))

    def test_tampered_receipt_refuses_and_duplicate_json_keys_are_rejected(self):
        self.f.decide()
        path=next((self.f.root/service.RECEIPT_ROOT).glob('*.json'))
        receipt=json.loads(path.read_text());receipt['payload']['request']['decision']['rationale']='SYNTHETIC tamper'
        with self.assertRaises(ValueError):service.verify_receipt(self.f.root,Path.read_bytes,receipt)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            service.strict_json(b'{"schema_version":1,"schema_version":1}')
        config=self.f.root/service.AUTHORITY_CONFIG
        data=json.loads(config.read_text());data['schema_version']=True;config.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'configuration'):
            service.authority(self.f.root,Path.read_bytes)

    def owner_record_errors(self, *, history=False):
        for name in ('requirement-owner-config.schema.json','requirement-owner-authority.schema.json',
                     'requirement-owner-approval.schema.json'):
            self.f.write('schemas/'+name,(fixture_module.ROOT/'schemas'/name).read_text())
        script='''
import json,sys
sys.path.insert(0,sys.argv[1])
import validate_requirement_lifecycle as v
errors=[]
if sys.argv[2]=='history':
 v.validate_immutable_history('HEAD',v.read(v.CATALOG),sorted(v.CASES.glob('*.json')),errors)
else:v.validate_owner_records(errors)
print(json.dumps(errors))
'''
        result=subprocess.run([sys.executable,'-B','-c',script,str(self.f.root/'scripts'),
                               'history' if history else 'current'],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)

    def test_repository_validator_verifies_receipt_schema_signature_and_content_name(self):
        self.f.decide();self.f.activate()
        self.assertEqual(self.owner_record_errors(),[])
        path=next((self.f.root/service.RECEIPT_ROOT).glob('*.json'))
        receipt=json.loads(path.read_text());receipt['payload']['request']['unrecognized']='SYNTHETIC tamper'
        path.write_text(json.dumps(receipt))
        before=self.f.state()
        errors=self.owner_record_errors()
        self.assertTrue(any('owner' in e.lower() for e in errors),errors)
        self.assertEqual(self.f.state(),before)

    def test_committed_authority_and_receipt_bytes_are_immutable_history(self):
        self.f.decide()
        env={**fixture_module.os.environ,'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'}
        def git(*args):
            subprocess.run(['git',*args],cwd=self.f.root,env=env,check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        git('-c','init.templateDir=','init','-q')
        git('add','model/requirements')
        git('-c','commit.gpgsign=false','-c','user.name=SYNTHETIC',
            '-c','user.email=synthetic@example.invalid','commit','-qm','SYNTHETIC history fixture')
        self.assertEqual(self.owner_record_errors(history=True),[])
        profile=self.f.root/'model/requirements/owner-authorities/00000001.json'
        profile.write_bytes(profile.read_bytes()+b'\n')
        receipt=next((self.f.root/service.RECEIPT_ROOT).glob('*.json'))
        receipt.write_bytes(receipt.read_bytes()+b'\n')
        errors=self.owner_record_errors(history=True)
        self.assertEqual(sum('immutable owner authority/receipt changed' in e for e in errors),2,errors)
