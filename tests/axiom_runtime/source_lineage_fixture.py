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
 def evidence_bytes():
  import hashlib
  return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in app.evidence.root.rglob('*') if p.is_file()}
 operation=request['operation']
 if operation=='intake':
  queued=enqueue('intake_evidence',{'content_base64':base64.b64encode(json.dumps(request['bundle']).encode()).decode(),
    'metadata':{'origin':'SYNTHETIC signed-authoring/native join'}})
  result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
  assert result['id']==queued['id']
 elif operation=='source_import':
  queued=enqueue('intake_source',request['payload'])
  result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-source-join')
  assert result['id']==queued['id']
 elif operation in ('queue','assess'):
  result=enqueue('assess_evidence',{'evidence_id':request['evidence_id']})
  if operation=='assess':
   queued=result;before=evidence_bytes();result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
   assert result['id']==queued['id']
   assert evidence_bytes()==before, 'assessment worker wrote evidence custody'
 elif operation=='run':result=app.jobs.run_one(app.handlers,worker_id='SYNTHETIC-native-join')
 elif operation=='get':result=app.jobs.get(request['job_id'])
 elif operation=='lineage':
  from lib.axiom_runtime.source_lineage import validate_binding_retained
  parent=app.jobs.get(request['job_id'])
  result=validate_binding_retained(app.evidence,repository,parent['payload']['binding'])
 elif operation=='manifest':result=app.get_evidence(repository,request['evidence_id'])
 elif operation=='stable_prepare':
  payload={'evidence_id':request['evidence_id']}
  a=app.prepare_submission('assess_evidence',repository,payload,actor=actor,idempotency_key='SYNTHETIC-stable')
  def files():
   import hashlib
   return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in app.evidence.root.rglob('*') if p.is_file()}
  before=files();b=app.prepare_submission('assess_evidence',repository,payload,actor=actor,idempotency_key='SYNTHETIC-stable')
  assert a==b and files()==before
  result={'binding':b['binding'],'store_bytes_unchanged':True}
 elif operation=='snapshot_closure':
  from lib.axiom_runtime.source_lineage import validate_job
  result=app.jobs.get(request['job_id']);validate_job(app,result)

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
class NativeLineageFixture(unittest.TestCase):
    def setUp(self):
        # Composition, not inheritance/discovery of another suite. Its setup
        # imports a registered synthetic source, then really signs and executes
        # the distinct owner decision and activation actions.
        self.formal = formal_fixture.RequirementDerivationTests(methodName='runTest')
        self.formal.setUp()
        self.addCleanup(self.formal.doCleanups)
        self.f = self.formal.f
        # The authoring fixture isolates one policy. Native repository-model
        # jobs require the full model, even when only one item has signed lineage.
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

    def assert_signed_control(self, binding):
        lineage = binding['lineage']
        self.assertEqual(lineage['selected_items'], 46)
        self.assertEqual(lineage['mapped_items'], 1)
        self.assertEqual(lineage['completeness'], 'incomplete')
        manifest = self.native('manifest', evidence_id=lineage['manifest_reference'])['job']['metadata']['lineage']
        self.assertEqual(manifest['complete_items'], [CONTROL])
        # Preserve positive coverage of fully signed single-item lineage as
        # a separate, explicitly scoped selection over the same signed files.
        from lib.axiom_runtime import source_lineage
        single, _ = source_lineage.collect(self.f.root, manifest['repository_id'], 'devsecops',
                                           {self.formal.policy}, {CONTROL})
        self.assertEqual(single['completeness'], 'complete')
        self.assertEqual(single['edges'], manifest['edges'])

    def preserved_jobs(self):
        for job in self.history:
            self.assertEqual(self.native('get', job_id=job['id'])['job'], job)

    def refused(self, arguments, expected='pass'):
        before = self.f.state()
        result = self.f.raw_call(arguments)
        self.observations.append({'operation': 'formal_refusal', 'arguments': arguments,
                                  'exit': result.returncode, 'stderr': result.stderr})
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.f.state(), before)
        self.assess(expected)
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



    def apply_owner(self, arguments):
        result = self.f.raw_call(arguments)
        self.assertEqual(result.returncode, 0, result.stderr)




if __name__ == '__main__':
    unittest.main()
