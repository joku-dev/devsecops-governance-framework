"""SYNTHETIC approved-source workspace; actual CLI processes and pinned OPA.

No live source is adopted. Actor/role strings are declared operator metadata,
not an authenticated owner identity or a release decision.
"""
from copy import deepcopy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class RequirementLifecycleOperatorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-SYNTHETIC-source-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in ('scripts/manage_requirement_lifecycle.py', 'scripts/control_evaluation.py',
                     'scripts/validate_requirement_lifecycle.py', 'scripts/lib/requirement_lifecycle.py',
                     'scripts/lib/explicit_requirements.py', 'scripts/lib/source_document_text.py',
                     'scripts/lib/requirement_publication.py', 'scripts/lib/requirement_owner.py',
                     'scripts/lib/requirement_artifacts.py', 'scripts/lib/requirement_derivation.py'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.catalog = 'model/requirements/governance-requirement-catalog.yaml'
        self.ledger = 'model/requirements/requirement-authority-ledger.yaml'
        self.register = 'model/documents/source-document-register.yaml'
        self.source = 'docs/governance/source-documents/SYNTHETIC-policy.md'
        self.decision = 'docs/governance/change-requests/GCR-SYNTHETIC-owner.md'
        self.case = 'model/requirements/lifecycle-cases/RLC-SYNTHETIC.json'
        self.write(self.source, '[DSCB-L1-REQ-003] Protected branches MUST require two reviewers.\n')
        self.write(self.decision, '# SYNTHETIC fixture owner decision; no live authority\n')
        self.write('schemas/requirement-owner-approval.schema.json',
                   (ROOT/'schemas/requirement-owner-approval.schema.json').read_text())
        proofs = tempfile.TemporaryDirectory(prefix='axiom-SYNTHETIC-owner-key-')
        self.addCleanup(proofs.cleanup)
        self.proofs = Path(proofs.name)
        self.key = self.proofs/'SYNTHETIC-key'
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(self.key)],check=True)
        public = (self.proofs/'SYNTHETIC-key.pub').read_text().split()
        key_value = ' '.join(public[:2])
        import base64
        fingerprint = 'SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(public[1])).digest()).decode().rstrip('=')
        self.write('config/requirement-owner-authority.json',json.dumps({'schema_version':1,
            'authority_ref':'model/requirements/owner-authorities/00000001.json'}))
        self.write('model/requirements/owner-authorities/00000001.json',json.dumps({'schema_version':1,
            'authority_id':'SYNTHETIC-OWNERS-1','repository_id':'SYNTHETIC/workspace','assignment_ref':self.decision,
            'principals':[{'subject_id':'test-owner:SYNTHETIC','login':'SYNTHETIC-owner',
                'groups':['SYNTHETIC-owner'],'public_key':key_value,'fingerprint':fingerprint,
                'identity_source':'SYNTHETIC fixture key, not a real account'}]}))
        self.write('docs/governance/change-requests/GCR-2026-143-hybrid-requirement-lifecycle.md',
                   '# SYNTHETIC existing process reference\n')
        self.save(self.catalog, {'schema_version':'1.0.0', 'catalog_id':'GOVERNANCE-REQUIREMENT-CATALOG',
            'version':'0.1.0', 'next_sequence':2, 'requirements':[{'id':'GRQ-000001','active_revision':1,
            'revisions':[{'revision':1,'status':'effective','title':'SYNTHETIC branch requirement',
            'statement':'Protected branches MUST require review.','normative_strength':'MUST',
            'domain':'devsecops','owner':'SYNTHETIC-owner','approved_at':'2026-12-01T00:00:00Z',
            'effective_from':'2026-12-01','effective_until':None,'source_refs':['DSCB-L1-REQ-003'],
            'relationships':[],'decision_ref':self.decision,'authorized_derivations':['policies'],
            'runtime_enforcement':'none'}]}]})
        self.save(self.ledger, {'schema_version':'1.0.0','sources':[]})
        self.save(self.register, {'schema_version':'1.0.0','documents':[{'id':'SYNTHETIC-REQ-001',
            'status':'approved','source_path':self.source,'owner':'SYNTHETIC-owner',
            'version':'2','governance_domains':['devsecops']}]})
        self.call('import-source','--case-id','RLC-SYNTHETIC','--source-id','SYNTHETIC-REQ-001')

    def write(self, name, text):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def save(self, name, value):
        self.write(name, yaml.safe_dump(value, sort_keys=False))

    def load(self, name):
        return yaml.safe_load((self.root / name).read_text())

    def state(self):
        return {p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*') if p.is_file()}

    def raw_call(self, args):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE':'1', 'PYTHONNOUSERSITE':'1'}
        env.pop('PYTHONPATH', None)
        return subprocess.run([sys.executable,'-B',str(self.root/'scripts/manage_requirement_lifecycle.py'),
            *args], cwd=self.root, env=env, capture_output=True, text=True, timeout=20)

    def signed_arguments(self, args):
        args = list(args)
        actions={'decide':'prepare-decision','activate':'prepare-activation','complete-migration':'prepare-completion'}
        if args[0] not in actions or '--owner-signature' in args:
            return args
        if args[0]!='decide' and '--owner' not in args:
            args+=['--owner','SYNTHETIC-owner']
        preview = self.raw_call([actions[args[0]],*args[1:]])
        path=self.proofs/'current-plan.json'
        signature=self.proofs/'current-plan.json.sig'
        signature.unlink(missing_ok=True)
        if preview.returncode==0:
            path.write_text(preview.stdout)
            subprocess.run(['ssh-keygen','-Y','sign','-f',str(self.key),'-n','axiom-requirement-owner-v1',str(path)],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        else:
            signature.write_text('SYNTHETIC invalid proof; command must refuse its preflight')
        return [*args,'--owner-signature',str(signature)]

    def call(self, *args, expected=0):
        result = self.raw_call(self.signed_arguments(args))
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def decide(self, **kwargs):
        return self.call('decide','--case-id','RLC-SYNTHETIC','--proposal-id','RLC-SYNTHETIC-P0001',
            '--disposition','approve','--classification','change','--target','GRQ-000001',
            '--decided-by','SYNTHETIC-owner','--decision-role','governance-owner',
            '--rationale','SYNTHETIC controlled derivation','--decision-ref',self.decision,
            '--authorized-derivation','policies',**kwargs)

    def activate(self, **kwargs):
        return self.call('activate','--case-id','RLC-SYNTHETIC','--effective-from','2026-12-12',
            '--commit','a'*40,**kwargs)

    def test_fresh_export_reads_preserve_signed_file_set_without_bytecode_flag(self):
        (self.root / '.local').rename(self.proofs / 'saved-state')
        before = self.state()
        env = dict(os.environ)
        for key in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPATH', 'PYTHONPYCACHEPREFIX'):
            env.pop(key, None)
        queue = ['next-decision', '--case-id', 'RLC-SYNTHETIC']
        preview = ['prepare-decision', '--case-id', 'RLC-SYNTHETIC',
                   '--proposal-id', 'RLC-SYNTHETIC-P0001', '--disposition', 'approve',
                   '--classification', 'change', '--target', 'GRQ-000001',
                   '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
                   '--rationale', 'SYNTHETIC preview', '--decision-ref', self.decision]
        for args in (['report'], queue, [*queue, '--queue-json'], preview):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, '-I', 'scripts/manage_requirement_lifecycle.py', *args],
                                        cwd=self.root, env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.strip())
                self.assertEqual(before, self.state())
                self.assertFalse((self.root / '.local').exists())

    def test_reader_shares_lock_and_withholds_output_on_writer_or_journal(self):
        state = self.root / '.local/requirement-lifecycle'
        args = ('next-decision', '--case-id', 'RLC-SYNTHETIC', '--queue-json')
        with (state / 'lock').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            self.assertTrue(json.loads(self.call(*args).stdout)['decision_support_only'])
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.call(*args, expected=1).stdout, '')
        (state / 'publication.json').write_text('{}')
        result = self.call('report', expected=1)
        self.assertIn('recover-publication', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_report_discards_buffer_if_first_writer_appears(self):
        (self.root / '.local').rename(self.proofs / 'saved-state')
        code = """
import sys
sys.path.insert(0, 'scripts')
import manage_requirement_lifecycle as cli
original = cli.report
def report(args):
    original(args)
    with cli.Publication(cli.ROOT):
        pass
cli.report = report
sys.exit(cli.main())
"""
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code, 'report'],
                                cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn('state appeared', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_review_queue_distinguishes_legacy_locators_without_reclassifying_them(self):
        case = self.load(self.case)
        explicit = case['proposals'][0]
        legacy = {**deepcopy(explicit), 'proposal_id': 'RLC-SYNTHETIC-P0002',
                  'source_requirement_id': 'SYNTHETIC-SRC-001-REQ-001',
                  'statement': '0.2 | Updated requirements and review history'}
        legacy['analysis']['suggested_classification'] = 'new'
        legacy['analysis']['confidence'] = 1.0
        case['proposals'].insert(0, legacy)
        self.write(self.case, json.dumps(case))
        before = self.state()
        args = ('next-decision', '--case-id', 'RLC-SYNTHETIC')
        text = self.call(*args).stdout
        self.assertIn('Source review required', text)
        self.assertIn(legacy['proposal_id'], text)
        self.assertNotIn('new', text)
        self.assertNotIn('1.0000', text)
        queue = json.loads(self.call(*args, '--queue-json').stdout)
        self.assertTrue(queue['decision_support_only'])
        self.assertEqual(queue['source'], case['source'])
        self.assertEqual(queue['declaration_count'], 1)
        self.assertEqual(queue['source_version'], '2')
        self.assertEqual(queue['register_status'], 'approved')
        old, current = queue['open_proposals']
        self.assertEqual(old['source_basis'], 'legacy_locator')
        self.assertNotIn('stored_analysis', old)
        self.assertEqual(current['source_basis'], 'documents-v1')
        self.assertEqual(current['locator'], 'line:1')
        self.assertEqual(current['stored_analysis'], explicit['analysis'])
        self.assertEqual(before, self.state())

    def test_review_queue_withholds_analysis_for_changed_missing_and_ambiguous_declarations(self):
        args = ('next-decision', '--case-id', 'RLC-SYNTHETIC', '--queue-json')
        case = self.load(self.case)
        original = case['proposals'][0]
        for field, value, reason in (
                ('statement', 'Changed statement', 'declaration_mismatch'),
                ('title', 'Changed title', 'declaration_mismatch'),
                ('domain', 'architecture', 'domain_mismatch'),
                ('normative_strength', 'SHOULD', 'declaration_mismatch'),
                ('source_requirement_id', 'DSCB-L1-REQ-099', 'no_declaration')):
            with self.subTest(field=field):
                case['proposals'] = [{**original, field: value}]
                self.write(self.case, json.dumps(case))
                row, = json.loads(self.call(*args).stdout)['open_proposals']
                self.assertEqual(row['source_basis'], reason)
                self.assertNotIn('stored_analysis', row)
        case['proposals'] = [original, {**original, 'proposal_id': 'RLC-SYNTHETIC-P0002'}]
        self.write(self.case, json.dumps(case))
        rows = json.loads(self.call(*args).stdout)['open_proposals']
        self.assertEqual([r['source_basis'] for r in rows], ['ambiguous_identifier'] * 2)
        self.assertFalse(any('stored_analysis' in r for r in rows))

    def test_review_queue_does_not_select_one_of_two_source_declarations(self):
        path = self.root / self.source
        path.write_bytes(path.read_bytes() * 2)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        ledger = self.load(self.ledger)
        ledger['sources'][0]['document_sha256'] = digest
        self.save(self.ledger, ledger)
        case = self.load(self.case)
        case['source']['source_sha256'] = digest
        self.write(self.case, json.dumps(case))
        before = self.state()
        args = ('next-decision', '--case-id', 'RLC-SYNTHETIC', '--queue-json')
        queue = json.loads(self.call(*args).stdout)
        self.assertEqual(queue['declaration_count'], 2)
        row, = queue['open_proposals']
        self.assertEqual(row['source_basis'], 'ambiguous_identifier')
        self.assertNotIn('stored_analysis', row)
        self.assertEqual(self.state(), before)

    def test_review_queue_rechecks_admission_and_excludes_decided_rows(self):
        args = ('next-decision', '--case-id', 'RLC-SYNTHETIC')
        self.assertIn('Stored suggestion:', self.call(*args).stdout)
        original = (self.root / self.source).read_bytes()
        self.write(self.source, 'Changed after import')
        self.assertEqual(self.call(*args, '--queue-json', expected=1).stdout, '')
        (self.root / self.source).write_bytes(original)
        register = self.load(self.register)
        register['documents'][0]['status'] = 'candidate'
        self.save(self.register, register)
        self.assertEqual(self.call(*args, expected=1).stdout, '')
        register['documents'][0]['status'] = 'approved'
        self.save(self.register, register)
        self.decide()
        before = self.state()
        self.assertEqual(json.loads(self.call(*args, '--queue-json').stdout)['open_proposals'], [])
        self.assertIn('no open decisions', self.call(*args).stdout)
        self.assertEqual(self.state(), before)

    def test_source_hash_approval_owner_version_and_ledger_drift_refuse_before_writes(self):
        initial = {n:(self.root/n).read_bytes() for n in (self.source,self.register,self.ledger)}
        for stage in ('decide','activate'):
            if stage == 'activate': self.decide()
            for drift in ('bytes','candidate','owner','version','ledger','ambiguous'):
                with self.subTest(stage=stage,drift=drift):
                    for n,raw in initial.items(): (self.root/n).write_bytes(raw)
                    if drift == 'bytes': self.write(self.source,'Changed source after intake\n')
                    elif drift == 'ledger': self.save(self.ledger,{'sources':[]})
                    else:
                        value = self.load(self.register)
                        if drift == 'candidate': value['documents'][0]['status'] = 'candidate'
                        elif drift == 'owner': value['documents'][0]['owner'] = 'SYNTHETIC-other'
                        elif drift == 'version': value['documents'][0]['version'] = '3'
                        else: value['documents'].append(deepcopy(value['documents'][0]))
                        self.save(self.register,value)
                    before = self.state()
                    (self.decide if stage == 'decide' else self.activate)(expected=1)
                    self.assertEqual(self.state(),before)
            for n,raw in initial.items(): (self.root/n).write_bytes(raw)

    def test_missing_decision_and_stale_target_cannot_activate(self):
        before = self.state()
        self.activate(expected=1)
        self.assertEqual(self.state(),before)
        self.decide()
        self.assertEqual(self.load(self.case)['proposals'][0]['decision']['target_requirement_revision'],1)
        catalog = self.load(self.catalog)
        newer = deepcopy(catalog['requirements'][0]['revisions'][0])
        newer.update(revision=2,statement='SYNTHETIC intervening approved revision')
        catalog['requirements'][0]['revisions'].append(newer)
        catalog['requirements'][0]['active_revision'] = 2
        self.save(self.catalog,catalog)
        before = self.state()
        self.activate(expected=1)
        self.assertEqual(self.state(),before)

    def test_decision_reference_and_source_symlink_and_case_traversal_are_refused(self):
        target = self.root/self.source
        data = target.read_bytes()
        target.unlink()
        outside = self.root/'outside.md'; outside.write_bytes(data)
        target.symlink_to(outside)
        before = self.state()
        self.decide(expected=1)
        self.assertEqual(self.state(),before)
        target.unlink(); target.write_bytes(data)
        (self.root/self.decision).unlink()
        before = self.state()
        self.decide(expected=1)
        self.assertEqual(self.state(),before)
        self.call('activate','--case-id','../RLC-SYNTHETIC','--effective-from','2026-12-12',
            '--commit','a'*40,expected=1)
        self.assertEqual(self.state(),before)

    def test_native_source_positive_path_and_changed_source_refusal(self):
        source = 'docs/governance/requirements/native-sources/SYNTHETIC.md'
        self.write(source,'---\nid: NATIVE-REQ-SYNTHETIC\ntitle: SYNTHETIC native\n'
            'normative_strength: MUST\ndomain: devsecops\nowner: SYNTHETIC-owner\n'
            'decision_ref: '+self.decision+'\n---\n\nSYNTHETIC native obligation.\n')
        self.call('start-native','--case-id','RLC-NATIVE','--source-path',source)
        queue = json.loads(self.call('next-decision', '--case-id', 'RLC-NATIVE', '--queue-json').stdout)
        self.assertEqual(queue['open_proposals'][0]['source_basis'], 'native_git')
        arguments = ('decide','--case-id','RLC-NATIVE','--proposal-id','RLC-NATIVE-P0001',
            '--disposition','approve','--classification','new','--decided-by','SYNTHETIC-owner',
            '--decision-role','governance-owner','--rationale','SYNTHETIC fixture')
        original = (self.root/source).read_bytes()
        self.write(source,(self.root/source).read_text()+'Changed after native intake.\n')
        before = self.state()
        self.call(*arguments,expected=1)
        self.assertEqual(self.state(),before)
        (self.root/source).write_bytes(original)
        ledger_before = (self.root/self.ledger).read_bytes()
        self.call(*arguments)
        self.call('activate','--case-id','RLC-NATIVE','--effective-from','2026-12-12','--commit','a'*40)
        self.assertEqual((self.root/self.ledger).read_bytes(),ledger_before)
        self.assertEqual(self.load('model/requirements/lifecycle-cases/RLC-NATIVE.json')['status'],'activated')

    def test_refused_migration_completion_does_not_refresh_ledger_on_disk(self):
        self.decide(); self.activate()
        ledger = self.load(self.ledger)
        ledger['sources'][0]['coverage'].update(decided=0,effective=0,unresolved=1)
        self.save(self.ledger,ledger)
        before = self.state()
        self.call('complete-migration','--case-id','RLC-SYNTHETIC','--catalog-release','wrong',
            '--effective-from','2026-12-12','--decision-ref',self.decision,expected=1)
        self.assertEqual(self.state(),before)

    def test_late_publication_refusal_keeps_case_catalog_and_ledger_unchanged(self):
        self.decide()
        self.write('docs/governance/requirements/GRQ-000001/v0002.md',
                   'SYNTHETIC conflicting immutable revision bytes\n')
        before = self.state()
        self.activate(expected=1)
        self.assertEqual(self.state(), before)

    def test_reanalysis_preserves_activated_decision_analysis_and_updates_pending_case(self):
        self.decide(); self.activate()
        frozen = (self.root / self.case).read_bytes()
        source = 'docs/governance/requirements/native-sources/SYNTHETIC-pending.md'
        self.write(source, '---\nid: NATIVE-REQ-PENDING\ntitle: SYNTHETIC pending\n'
            'normative_strength: MUST\ndomain: devsecops\nowner: SYNTHETIC-owner\n'
            'decision_ref: '+self.decision+'\n---\n\nProtected branches MUST require review.\n')
        self.call('start-native','--case-id','RLC-PENDING','--source-path',source)
        pending = 'model/requirements/lifecycle-cases/RLC-PENDING.json'
        before = self.load(pending)['proposals'][0]['analysis']
        catalog = self.load(self.catalog)
        revision = deepcopy(catalog['requirements'][0]['revisions'][-1])
        revision.update(revision=3,statement='SYNTHETIC unrelated database encryption mandate.')
        catalog['requirements'][0]['revisions'].append(revision)
        catalog['requirements'][0]['active_revision'] = 3
        self.save(self.catalog,catalog)
        self.call('reanalyze-all')
        self.assertEqual((self.root/self.case).read_bytes(),frozen)
        self.assertNotEqual(self.load(pending)['proposals'][0]['analysis'],before)

    def test_reanalysis_preserves_decisions_in_mixed_case_and_refuses_source_drift(self):
        # Rebuild an entirely synthetic intake with two actual source declarations.
        (self.root/self.case).unlink()
        self.save(self.ledger,{'schema_version':'1.0.0','sources':[]})
        self.write(self.source,'[DSCB-L1-REQ-003] Protected branches MUST require two reviewers.\n'
                   '[DSCB-L1-REQ-004] Administrators MUST document branch exemptions.\n')
        self.call('import-source','--case-id','RLC-SYNTHETIC','--source-id','SYNTHETIC-REQ-001')
        self.decide()
        case = self.load(self.case)
        frozen = deepcopy(case['proposals'][0])
        pending_analysis = case['proposals'][1]['analysis']
        catalog = self.load(self.catalog)
        revision = deepcopy(catalog['requirements'][0]['revisions'][0])
        revision.update(revision=2,statement='SYNTHETIC unrelated database encryption mandate.')
        catalog['requirements'][0]['revisions'].append(revision)
        catalog['requirements'][0]['active_revision'] = 2
        self.save(self.catalog,catalog)
        self.call('reanalyze-all')
        after = self.load(self.case)
        self.assertEqual(after['proposals'][0],frozen)
        self.assertNotEqual(after['proposals'][1]['analysis'],pending_analysis)
        self.write(self.source,'SYNTHETIC changed after intake\n')
        before = self.state()
        self.call('reanalyze-all',expected=1)
        self.assertEqual(self.state(),before)

    def test_reanalysis_keeps_rejected_history_even_after_source_is_no_longer_current(self):
        self.call('decide','--case-id','RLC-SYNTHETIC','--proposal-id','RLC-SYNTHETIC-P0001',
            '--disposition','reject','--classification','new','--decided-by','SYNTHETIC-owner',
            '--decision-role','governance-owner','--rationale','SYNTHETIC rejection')
        frozen = (self.root/self.case).read_bytes()
        catalog = self.load(self.catalog)
        catalog.update(requirements=[],next_sequence=1)
        self.save(self.catalog,catalog)
        register = self.load(self.register)
        register['documents'][0]['status'] = 'candidate'
        self.save(self.register,register)
        self.write(self.source,'SYNTHETIC later unapproved source version\n')
        before = self.state()
        result = self.call('reanalyze-all')
        self.assertIn('Reanalyzed 0 undecided proposals; preserved 1 decided proposals',result.stdout)
        self.assertEqual((self.root/self.case).read_bytes(),frozen)
        self.assertEqual(self.state(),before)

    def test_real_activation_kill_requires_explicit_recovery_before_reexecution(self):
        self.decide()
        before = self.state()
        script = '''
import os,signal,sys,json
sys.path.insert(0,sys.argv[1])
import manage_requirement_lifecycle as cli
original=cli.Publication._replace
count=0
def interrupted(self,path,image):
 global count
 original(self,path,image);count+=1
 if count==3:os.kill(os.getpid(),signal.SIGKILL)
cli.Publication._replace=interrupted
sys.argv=['manage_requirement_lifecycle.py',*json.loads(sys.argv[2])]
raise SystemExit(cli.main())
'''
        arguments=self.signed_arguments(['activate','--case-id','RLC-SYNTHETIC',
            '--effective-from','2026-12-12','--commit','a'*40])
        child = subprocess.run([sys.executable,'-B','-c',script,str(self.root/'scripts'),json.dumps(arguments)],
                               capture_output=True,timeout=20)
        import signal
        self.assertEqual(child.returncode,-signal.SIGKILL,child.stderr)
        interrupted = self.state()
        self.activate(expected=1)
        self.assertEqual(self.state(), interrupted)
        result = subprocess.run([sys.executable,'-B',str(self.root/'scripts/validate_requirement_lifecycle.py')],
                                capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,1,result.stderr)
        self.assertIn('publication incomplete',result.stderr)
        self.call('recover-publication')
        self.assertEqual(self.state(), before)
        self.activate()
        self.assertEqual(self.load(self.catalog)['requirements'][0]['active_revision'], 2)

    @unittest.skipUnless(shutil.which('opa'), 'pinned OPA required for actual policy-effect fixture')
    def test_declared_owner_operator_to_confirmed_policy_and_actual_changed_assessment(self):
        shutil.copytree(ROOT/'policies/opa', self.root/'policies/opa')
        control = next(x for x in yaml.safe_load((ROOT/'model/controls/dscb-l1.yaml').read_text())['requirements']
                       if x['id']=='DSCB-L1-REQ-003')
        self.save('model/controls/dscb-l1.yaml',{'level':'L1','requirements':[control]})
        self.write('input.json',json.dumps({'repository':{'protected_branch':True,
            'direct_push_allowed':False,'review_required':True,'reviewer_count':1}}))
        driver = """
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path('scripts').resolve()))
import control_evaluation as service
assert service.ROOT==Path.cwd()
controls=service.load_controls()
result=service.evaluate_single_control(controls[0],{'required_platform_level':'PRA-Level 1'},
    service.evaluate_policies(Path('input.json').resolve()))
print(json.dumps(result))
"""
        def assess():
            result = subprocess.run([sys.executable,'-B','-c',driver],cwd=self.root,
                env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            return json.loads(result.stdout)
        self.assertEqual(assess()['status'],'pass')
        policy = self.root/'policies/opa/branch_protection.rego'
        old_mapping = {'id':'RTA-000001','requirement_ref':'GRQ-000001@rev1',
            'source_requirement_refs':['DSCB-L1-REQ-003'],'artifact':{'type':'policies',
            'path':'policies/opa/branch_protection.rego','artifact_id':'DSCB-L1-REQ-003',
            'sha256':hashlib.sha256(policy.read_bytes()).hexdigest()},'relationship':'enforces',
            'decision':{'kind':'adoption','status':'effective','decided_by':'SYNTHETIC-owner',
            'decision_role':'governance-owner','decided_at':'2026-12-12T00:00:00Z',
            'decision_ref':self.decision,'equivalence':'equivalent',
            'equivalence_evidence':['synthetic://separate-confirmation']},'enforcement':'none'}
        artifact_register = 'model/requirements/requirement-to-artifact-register.yaml'
        self.save(artifact_register, {'entries':[old_mapping]})
        original = deepcopy(self.load(self.catalog)['requirements'][0]['revisions'][0])
        self.decide(); self.activate()
        catalog = self.load(self.catalog)
        self.assertEqual(catalog['requirements'][0]['active_revision'],2)
        self.assertEqual(catalog['requirements'][0]['revisions'][0],original)
        policy.write_text(policy.read_text()+'''\n# SYNTHETIC separately confirmed derivation in this fixture only.
deny contains "SYNTHETIC: two reviewers required" if {
  input.repository.protected_branch == true
  input.repository.reviewer_count < 2
}
''')
        mapping = deepcopy(old_mapping)
        mapping.update(id='RTA-000002',requirement_ref='GRQ-000001@rev2',supersedes=[old_mapping['id']])
        mapping['artifact']['sha256'] = hashlib.sha256(policy.read_bytes()).hexdigest()
        mapping['decision']['kind'] = 'derivation'
        self.save(artifact_register,{'entries':[old_mapping,mapping]})
        self.assertEqual(self.load(artifact_register)['entries'][0],old_mapping)
        validation = """
import sys
sys.path.insert(0,'scripts')
import validate_requirement_lifecycle as v
errors=[]
v.validate_artifact_register(v.read(v.ARTIFACT_REGISTER),v.read(v.CATALOG),v.read(v.LEDGER),None,errors)
assert not errors,errors
"""
        checked = subprocess.run([sys.executable,'-B','-c',validation],cwd=self.root,
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=20)
        self.assertEqual(checked.returncode,0,checked.stderr)
        result = assess()
        self.assertEqual(result['status'],'fail')
        self.assertEqual(result['control_id'],'DSCB-L1-REQ-003')
        self.assertEqual(result['decision_basis'],['branch_protection'])


# Only disposable deployment qualification opts into independent processes.
if __name__ != "__main__":
    from tests.disposable_cases import load_tests
