"""SYNTHETIC signed authoring to real queued native OPA evaluation.

Only temporary source/authority/key/state fixtures are changed. Production
modules are imported from their copied source, without ROOT or reader patches.
The only fault injection is the existing writer replacement SIGKILL seam.
This establishes no real source decision, IdP authority or overall acceptance.
"""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tests import test_requirement_derivation as formal_fixture
import test_axiom_runtime_assessments as input_fixture

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))
CONTROL = 'DSCB-L1-REQ-003'
FINDING = 'SYNTHETIC: two reviewers required'

# Each invocation starts a real runtime over the SAME private SQLite/evidence
# state, importing production modules only from the isolated authoring source.
NATIVE = r'''
import base64,json,sys,uuid
from pathlib import Path
root=Path(sys.argv[1]).resolve();sys.path.insert(0,str(root/'scripts'))
sys.path.insert(0,str(root/'services/control-center-api'))
from lib.axiom_runtime import assessments
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault,principal_key,repository_identity
assert assessments.ROOT == root, (assessments.ROOT,root)
assert Path(assessments.__file__).resolve().is_relative_to(root)
config=json.loads(Path(sys.argv[2]).read_text());request=json.loads(sys.argv[3])
app=create_runtime(config)
try:
 repository=repository_identity(config['repositories'][0])[0]
 actor=principal_key('https://identity.example','operator')
 def enqueue(kind,payload):
  key='SYNTHETIC-join-'+uuid.uuid4().hex
  prepared=app.prepare_submission(kind,repository,payload,actor=actor,idempotency_key=key)
  return app.jobs.submit(kind,repository,prepared,actor=actor,idempotency_key=key)
 operation=request['operation']
 if operation=='intake':
  queued=enqueue('intake_evidence',{'content_base64':base64.b64encode(json.dumps(request['bundle']).encode()).decode(),
    'metadata':{'origin':'SYNTHETIC signed-authoring/native join'}})
  result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
  assert result['id']==queued['id']
 elif operation in ('queue','assess'):
  result=enqueue('assess_evidence',{'evidence_id':request['evidence_id']})
  if operation=='assess':
   queued=result;result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
   assert result['id']==queued['id']
 elif operation=='run':result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
 elif operation=='get':result=app.jobs.get(request['job_id'])
 else:raise AssertionError(operation)
 print(json.dumps({'job':result}))
except RuntimeFault as error:
 print(json.dumps({'fault':error.code}))
finally:app.close()
'''

CRASH = r'''
import json,os,signal,sys
sys.path.insert(0,sys.argv[1])
from lib.requirement_publication import Publication
original=Publication._replace
counter=0
seam=sys.argv[3]
def interrupted(self,path,image):
 global counter
 original(self,path,image);counter+=1
 if (seam=='first' and counter==1) or (seam=='policy' and '/policies/opa/' in str(path)):
  os.kill(os.getpid(),signal.SIGKILL)
Publication._replace=interrupted
import manage_requirement_lifecycle as cli
arguments=json.loads(sys.argv[2]);sys.argv=['manage_requirement_lifecycle.py',*arguments]
raise SystemExit(cli.main())
'''


@unittest.skipUnless(OPA.is_file() and shutil.which('ssh-keygen'), 'Pinned OPA and SSHSIG required')
class NativeRequirementDerivationTests(unittest.TestCase):
    def setUp(self):
        # Composition, not inheritance/discovery of another suite. Its setup
        # imports a registered synthetic source, then really signs and executes
        # the distinct owner decision and activation actions.
        self.formal = formal_fixture.RequirementDerivationTests(methodName='runTest')
        self.formal.setUp()
        self.addCleanup(self.formal.doCleanups)
        self.f = self.formal.f
        # The signed derivation targets one control. The native worker still
        # requires the complete repository inventory and its coverage roster.
        shutil.copytree(ROOT / 'model/controls', self.f.root / 'model/controls', dirs_exist_ok=True)
        self.observations = []
        self.addCleanup(self.capture_observations)
        shutil.copytree(ROOT / 'scripts', self.f.root / 'scripts', dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'services', self.f.root / 'services', dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', 'node_modules'))
        shutil.copy2(ROOT / 'requirements-validation.lock', self.f.root / 'requirements-validation.lock')
        shutil.copy2(ROOT / 'config/portable-runtime-compatibility.json',
                     self.f.root / 'config/portable-runtime-compatibility.json')
        self.env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONNOUSERSITE': '1',
                    'PATH': str(OPA.parent) + os.pathsep + os.environ.get('PATH', '')}
        self.env.pop('PYTHONPATH', None)
        self.config = self.f.proofs / 'SYNTHETIC-native-config.json'
        repository = deepcopy(input_fixture.REPOSITORY)
        from lib.axiom_runtime.contracts import repository_identity
        repository_id = repository_identity(repository)[0]
        # Same synthetic deployment and key persist across independently started
        # workers; real user configuration/signing agents are never consulted.
        config = {'state_root': str(self.f.proofs / 'runtime'), 'database': {'driver': 'sqlite'},
                  'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
                  'repositories': [repository], 'opa': str(OPA),
                  'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom-runtime',
                           'jwks_url': 'https://identity.example/jwks',
                           'grants': {'operator': {repository_id: ['viewer', 'operator']}}}}
        self.config.write_text(json.dumps(config)); self.config.chmod(0o600)
        value = input_fixture.bundle()
        value['payload']['repository']['reviewer_count'] = 1
        original = self.native('intake', bundle=value)['job']
        self.assertEqual(original['state'], 'succeeded', original)
        self.evidence_id = original['result']['id']
        self.history = [original]
        self.assertEqual(self.f.load(self.f.catalog)['requirements'][0]['active_revision'], 2)
        receipts = [json.loads(p.read_text()) for p in
                    (self.f.root / 'model/requirements/owner-approvals').glob('*.json')]
        self.assertEqual({r['payload']['purpose'] for r in receipts}, {'decide', 'activate'})

    def native(self, operation, **kwargs):
        result = subprocess.run([sys.executable, '-B', '-c', NATIVE, str(self.f.root),
                                 str(self.config), json.dumps({'operation': operation, **kwargs})],
                                cwd=self.f.root, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        observed = json.loads(result.stdout)
        self.observations.append({'operation': operation, 'result': observed})
        return observed

    def capture_observations(self):
        """Optional private qualification trace; never retain synthetic keys."""
        destination = os.environ.get('AXIOM_REQUIREMENT_JOIN_EVIDENCE_DIR')
        if not destination:
            return
        target = Path(destination).resolve()
        self.assertFalse(target.is_relative_to(ROOT.resolve()), 'Keep qualification traces outside checkout')
        target.mkdir(parents=True, exist_ok=True, mode=0o700)
        names = [self.f.catalog, self.f.case, self.formal.artifacts, self.formal.policy]
        for folder in ('owner-approvals', 'derivation-approvals', 'owner-authorities', 'lifecycle-cases'):
            names.extend(p.relative_to(self.f.root).as_posix() for p in
                         (self.f.root / 'model/requirements' / folder).glob('*.json'))
        files = {name: {'sha256': hashlib.sha256((self.f.root / name).read_bytes()).hexdigest(),
                        'text': (self.f.root / name).read_text()} for name in sorted(set(names))
                 if (self.f.root / name).is_file()}
        path = target / (self._testMethodName + '.json')
        path.write_text(json.dumps({'synthetic': True, 'test': self.id(),
                                   'test_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                   'observations': self.observations, 'final_formal_files': files}, indent=2) + '\n')
        path.chmod(0o600)

    def assess(self, expected):
        result = self.native('assess', evidence_id=self.evidence_id)
        self.assertNotIn('fault', result, result)
        job = result['job']; self.assertEqual(job['state'], 'succeeded', job)
        evaluation = job['result']['evaluation']
        self.assertEqual(evaluation['summary']['total_controls'], 46)
        self.assertEqual(len(evaluation['controls']), 46)
        selected, = [row for row in evaluation['controls'] if row['control_id'] == CONTROL]
        self.assertEqual(selected['status'], expected)
        self.assertEqual(evaluation['execution'], 'complete')
        self.assertEqual(evaluation['requested_enforcement'], 'report-only')
        self.assertFalse(evaluation['governance_acceptance'])
        self.assertFalse(job['result']['governance_acceptance'])
        self.assertFalse(job['result']['blocking_authorized'])
        self.assertEqual(job['result']['evidence_trust'], 'unverified')
        self.assertEqual(evaluation['opa']['version'], '1.18.2')
        self.assertEqual(any(row.get('message') == FINDING for row in evaluation['findings']), expected == 'fail')
        self.history.append(job)
        return job

    def preserved_jobs(self):
        for job in self.history:
            self.assertEqual(self.native('get', job_id=job['id'])['job'], job)

    def refused(self, arguments, expected='pass', *, lineage_fault=None):
        before = self.f.state()
        result = self.f.raw_call(arguments)
        self.observations.append({'operation': 'formal_refusal', 'arguments': arguments,
                                  'exit': result.returncode, 'stderr': result.stderr})
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.f.state(), before)
        if lineage_fault is None:
            self.assess(expected)
        else:
            # An in-place change to a recorded authority also makes today's
            # source ancestry invalid. Retained jobs remain independently
            # readable; preparation must not overlook that corruption.
            self.assertEqual(self.native('assess', evidence_id=self.evidence_id),
                             {'fault': lineage_fault})
            self.preserved_jobs()
        return result

    def apply(self, arguments):
        result = self.f.raw_call(arguments)
        self.observations.append({'operation': 'signed_derivation', 'arguments': arguments,
                                  'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.formal.validate()

    def new_case(self, identity='JOIN'):
        path = 'docs/governance/requirements/native-sources/SYNTHETIC-' + identity + '.md'
        self.f.write(path, '---\nid: NATIVE-REQ-' + identity + '\ntitle: SYNTHETIC native join\n'
                     'normative_strength: MUST\ndomain: devsecops\nowner: SYNTHETIC-owner\n'
                     'decision_ref: ' + self.f.decision + '\n---\n\nProtected branches MUST require review.\n')
        case = 'RLC-' + identity
        self.f.call('start-native', '--case-id', case, '--source-path', path)
        return ['decide', '--case-id', case, '--proposal-id', case + '-P0001',
                '--disposition', 'approve', '--classification', 'change', '--target', 'GRQ-000001',
                '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
                '--rationale', 'SYNTHETIC exact corrective decision', '--authorized-derivation', 'policies']

    def activation(self, case):
        return ['activate', '--case-id', case, '--effective-from', '2026-12-12',
                '--commit', 'b' * 40, '--owner', 'SYNTHETIC-owner']

    def test_signed_formal_to_native_effect_stale_job_and_corrective_history(self):
        initial = self.assess('pass')
        old_revisions = deepcopy(self.f.load(self.f.catalog)['requirements'][0]['revisions'])
        old_receipts = {str(p.relative_to(self.f.root)): p.read_bytes() for p in
                        (self.f.root / 'model/requirements/owner-approvals').glob('*.json')}
        stale = self.native('queue', evidence_id=self.evidence_id)['job']
        arguments = self.formal.signed(self.formal.packet())
        self.apply(arguments)
        refused = self.native('run')['job']
        self.assertEqual(refused['id'], stale['id'])
        self.assertEqual(refused['state'], 'failed')
        self.assertEqual(refused['error'], 'assessment_binding_changed')
        self.assertIsNone(refused.get('result'))
        self.history.append(refused)
        changed = self.assess('fail')
        self.assertNotEqual(initial['result']['evaluation']['binding']['source_digest'],
                            changed['result']['evaluation']['binding']['source_digest'])
        entries = deepcopy(self.f.load(self.formal.artifacts)['entries'])
        self.assertEqual(entries[0], self.formal.old)
        self.assertEqual(entries[1]['supersedes'], ['RTA-000001'])
        self.refused(arguments, expected='fail')
        decision = self.new_case('ROLLBACK')
        self.f.call(*decision)
        self.f.call(*self.activation('RLC-ROLLBACK'))
        rollback = self.formal.packet('OPA-SYNTHETIC-ROLLBACK', policy=self.formal.original_policy,
                                      ref='GRQ-000001@rev3')
        self.apply(self.formal.signed(rollback))
        corrected = self.assess('pass')
        self.assertNotEqual(changed['result']['evaluation']['binding']['source_digest'],
                            corrected['result']['evaluation']['binding']['source_digest'])
        self.assertEqual(initial['result']['evaluation']['binding']['source_digest'],
                         corrected['result']['evaluation']['binding']['source_digest'])
        current = self.f.load(self.f.catalog)['requirements'][0]
        self.assertEqual(current['active_revision'], 3)
        self.assertEqual(current['revisions'][:2], old_revisions)
        mappings = self.f.load(self.formal.artifacts)['entries']
        self.assertEqual(mappings[:2], entries)
        self.assertEqual(mappings[2]['supersedes'], ['RTA-000002'])
        for name, raw in old_receipts.items(): self.assertEqual((self.f.root / name).read_bytes(), raw)
        self.assertEqual(len(list((self.f.root / 'model/requirements/derivation-approvals').glob('*.json'))), 2)
        self.preserved_jobs()

    def test_unauthorized_owner_decisions_and_wrong_purpose_leave_native_effect(self):
        self.assess('pass')
        decision = self.new_case('NEGATIVE')
        self.refused(decision)
        arguments = self.f.signed_arguments(decision)
        signature = Path(arguments[-1]); original = signature.read_bytes()
        plan = self.f.proofs / 'current-plan.json'
        wrong_key = self.f.proofs / 'SYNTHETIC-wrong-key'
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(wrong_key)], check=True)
        for key, namespace in ((wrong_key, 'axiom-requirement-owner-v1'), (self.f.key, 'git')):
            with self.subTest(key=key.name, namespace=namespace):
                signature.unlink()
                subprocess.run(['ssh-keygen', '-Y', 'sign', '-f', str(key), '-n', namespace, str(plan)],
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.refused(arguments)
        signature.write_bytes(original)
        forged = list(arguments); forged[forged.index('--decided-by') + 1] = 'SYNTHETIC-other'
        self.refused(forged)
        authority_path = self.f.root / 'model/requirements/owner-authorities/00000001.json'
        authority_raw = authority_path.read_bytes(); authority = json.loads(authority_raw)
        authority['principals'][0]['groups'] = ['SYNTHETIC-unrelated-group']
        authority_path.write_text(json.dumps(authority))
        self.refused(arguments, lineage_fault='assessment_lineage_invalid')
        authority_path.write_bytes(authority_raw)
        self.assess('pass')
        self.apply_owner(arguments)
        self.refused([*self.activation('RLC-NEGATIVE'), '--owner-signature', str(signature)])
        self.preserved_jobs()

    def apply_owner(self, arguments):
        result = self.f.raw_call(arguments)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_stale_conflicting_incomplete_and_revoked_derivation_preserve_native_effect(self):
        # Connect a real synthetic source case before the older formal-only
        # fixture creates its immutable second requirement projection.
        self.new_case('OTHER')
        self.formal.add_other_owner(source_ref='NATIVE-REQ-OTHER')
        manifest = self.formal.packet()
        data = json.loads((self.f.root / manifest).read_text())
        other = deepcopy(data['mappings'][0]); other['requirement_ref'] = 'GRQ-000002@rev1'
        data['mappings'].append(other); self.f.write(manifest, json.dumps(data))
        arguments = self.formal.signed(manifest)
        self.assess('pass')
        self.refused(arguments[:-2])
        signature = Path(arguments[-1].split('=', 1)[1]); raw = signature.read_bytes()
        signature.write_bytes((self.f.proofs / 'current-plan.json.sig').read_bytes())
        self.refused(arguments); signature.write_bytes(raw)
        for name in (manifest, data['mappings'][0]['candidate_path'], self.f.source, self.f.catalog):
            with self.subTest(stale=name):
                path = self.f.root / name; raw = path.read_bytes(); path.write_bytes(raw + b'\n')
                try:
                    self.refused(arguments, lineage_fault=(
                        'assessment_lineage_source_changed' if name == self.f.source else None))
                finally:
                    path.write_bytes(raw)
        self.assess('pass')
        conflict = deepcopy(data)
        conflict['mappings'][1]['candidate_path'] = str(Path(manifest).parent / 'candidates/conflict.rego')
        self.f.write(conflict['mappings'][1]['candidate_path'], self.formal.original_policy.decode())
        raw = (self.f.root / manifest).read_bytes(); self.f.write(manifest, json.dumps(conflict))
        self.refused(['prepare-policy-derivation', *self.formal.arguments(manifest), '--group', 'SYNTHETIC-owner'])
        (self.f.root / manifest).write_bytes(raw)
        # A new valid authority version REALLY removes the original principal.
        # Keep the second principal so refusal is not merely empty-schema failure.
        config_name = 'config/requirement-owner-authority.json'
        old_config = (self.f.root / config_name).read_bytes()
        authority = self.f.load('model/requirements/owner-authorities/00000002.json')
        authority['authority_id'] = 'SYNTHETIC-REVOKED-3'
        authority['principals'] = [p for p in authority['principals'] if p['login'] != 'SYNTHETIC-owner']
        self.assertEqual([p['login'] for p in authority['principals']], ['SYNTHETIC-other'])
        self.f.write('model/requirements/owner-authorities/00000003.json', json.dumps(authority))
        self.f.write(config_name, json.dumps({'schema_version': 1,
                     'authority_ref': 'model/requirements/owner-authorities/00000003.json'}))
        result = self.refused(arguments)
        self.assertIn('owner', result.stderr.lower())
        (self.f.root / config_name).write_bytes(old_config)
        # Retained new authority history changes the exact bundle inputs even
        # after selecting the original authority again: approve a fresh bundle.
        self.apply(self.formal.signed(manifest))
        self.assess('fail')
        self.preserved_jobs()

    def test_real_signed_writer_kills_native_refusal_explicit_recovery_and_retry(self):
        self.assess('pass')
        arguments = self.formal.signed(self.formal.packet())
        for seam in ('first', 'policy'):
            with self.subTest(seam=seam):
                queued = self.native('queue', evidence_id=self.evidence_id)['job']
                before = self.f.state()
                child = subprocess.run([sys.executable, '-B', '-c', CRASH, str(self.f.root / 'scripts'),
                                        json.dumps(arguments), seam], cwd=self.f.root, env=self.env,
                                       capture_output=True, timeout=60)
                self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
                interrupted = self.f.state()
                self.assertNotEqual(interrupted, before)
                journal = self.f.root / '.local/requirement-lifecycle/publication.json'
                self.assertEqual(json.loads(journal.read_text())['state'], 'prepared')
                self.observations.append({'operation': 'writer_crash', 'seam': seam,
                                          'exit': child.returncode, 'before': before,
                                          'interrupted': interrupted,
                                          'journal': json.loads(journal.read_text())})
                result = self.native('queue', evidence_id=self.evidence_id)
                self.assertEqual(result, {'fault': 'assessment_authoring_incomplete'})
                worker = self.native('run')['job']
                self.assertEqual(worker['id'], queued['id'])
                self.assertEqual(worker['state'], 'failed')
                self.assertEqual(worker['error'], 'assessment_authoring_incomplete')
                self.assertIsNone(worker.get('result'))
                self.history.append(worker)
                self.assertEqual(self.f.state(), interrupted, 'Native readers must never repair authoring state')
                self.f.call('recover-publication')
                self.assertEqual(self.f.state(), before)
                self.observations.append({'operation': 'explicit_recovery', 'seam': seam,
                                          'restored_exact_before_state': True})
                self.assess('pass')
        self.apply(arguments)
        self.assess('fail')
        self.preserved_jobs()


if __name__ == '__main__':
    unittest.main()
