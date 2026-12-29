"""SYN source/owner/policy journey through HTTP routes, CLI workers and restore.

HTTP requests use the real ASGI API with explicitly synthetic signed JWTs and
the configured repository grants in an ASGI adapter process, without a network
listener or a new HTTPS qualification claim. Each queued operation is executed by a real
separate ``axiom_runtime.py worker --once`` process. Product imports come from
the existing fixture's private authoring source, without ROOT or handler patches.
This establishes no real source approval, enterprise IdP or production authority.
"""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from source_lineage_fixture import NativeLineageFixture, OPA, CONTROL, FINDING, input_fixture


# Keep the API/restore composition in a separate process as well: the production
# modules must resolve their own authoring root, not the test checkout's root.
PORT = r'''
from copy import deepcopy
import hashlib,json,sys
from pathlib import Path
root,config_path,qualifier_root=map(Path,sys.argv[1:4])
root=root.resolve()
sys.path[:0]=[str(root/'scripts'),str(root/'services/control-center-api'),
             str(root/'services/control-center-api/tests')]
request_data=json.loads(sys.argv[4]);config=json.loads(config_path.read_bytes())
from lib.axiom_runtime.bootstrap import create_runtime

def origins():
 result={}
 for name,module in tuple(sys.modules.items()):
  if (name=='lib' or name.startswith(('lib.','axiom_control_center'))) and getattr(module,'__file__',None):
   path=Path(module.__file__).resolve()
   assert path.is_relative_to(root),(name,str(path))
   result[name]=path.relative_to(root).as_posix()
 return result

def signed_fresh_restore(source_config,target_config,folder):
 # Reuse the existing fresh SYN signing-material factory; importing a test
 # helper does not select product modules from the checkout (origins checks).
 sys.path.append(str(qualifier_root/'tests/axiom_runtime'))
 from test_axiom_runtime_domain_report_snapshots import snapshot_options
 from lib.axiom_runtime import snapshots
 label='SYNTHETIC-source-bridge-operating'
 material=snapshot_options(folder,{'originals':{'deployment_id':label}},name=label)
 fields={k:material[k] for k in ('deployment_id','runtime_revision','snapshot_id')}
 context=snapshots.snapshot_context(source_config,**fields,signing_key_id=material['key_id'])
 archive=snapshots.backup_runtime(source_config,**material)
 path=folder/'SYNTHETIC-source-bridge.axs';path.write_bytes(archive);path.chmod(0o600)
 assert not Path(target_config['state_root']).exists()
 restored=snapshots.restore_runtime(target_config,archive,expected_context=context,
     encryption_key=material['encryption_key'],verifier=material['signer'])
 return {'context':context,'archive_sha256':hashlib.sha256(archive).hexdigest(),
         'restore':restored,'fresh_destination':True}

if request_data['operation']=='restore':
 target=json.loads(Path(request_data['target_config']).read_bytes())
 value=signed_fresh_restore(config,target,config_path.parent)
else:
 from fastapi import FastAPI
 from axiom_control_center.runtime_api import RuntimeRequestBoundary,create_runtime_api
 from axiom_control_center.runtime_auth import AccessPolicy,JwtAccessVerifier
 from test_runtime_api import SigningFixture,request
 with create_runtime(config) as application:
  signing=SigningFixture();oidc=config['oidc']
  verifier=JwtAccessVerifier(issuer=oidc['issuer'],audience=oidc['audience'],
      jwks_url=oidc['jwks_url'],policy=AccessPolicy(oidc['grants']),jwks_loader=signing.jwks)
  api=FastAPI();api.include_router(create_runtime_api(application.jobs,verifier,application=application))
  api.add_middleware(RuntimeRequestBoundary)
  subject=request_data.get('subject')
  token=signing.token(subject=subject,issuer=oidc['issuer'],audience=oidc['audience']) if subject else None
  response=request(api,request_data['path'],method=request_data.get('method','GET'),
      token=token,body=request_data.get('body'),headers=request_data.get('headers'))
  value={'status':response.status_code,'body':response.json()}
print(json.dumps({'response':value,'production_import_origins':origins()}))
'''


@unittest.skipUnless(OPA.is_file() and shutil.which('ssh-keygen'), 'Pinned OPA and SSHSIG required')
class SourceBridgeOperatingTests(unittest.TestCase):
    def setUp(self):
        # Existing fixture performs the genuine synthetic owner decision and
        # activation and supplies the same initial input/policy as GCR246.
        self.fixture = NativeLineageFixture(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f
        self.configure_runtime(json.loads(self.fixture.config.read_bytes()))
        self.trace = []
        self.addCleanup(self.retain_trace)
        self.sequence = 0

    def configure_runtime(self, config):
        """Use explicit caller-owned source configuration, also for PG composition.

        This method provisions no databases and copies no existing state. The
        journey admits its own assessment input through the selected runtime.
        """
        self.config = deepcopy(config)
        from lib.axiom_runtime.contracts import repository_identity
        self.repository = repository_identity(self.config['repositories'][0])[0]
        foreign = {'provider': 'github', 'instance': 'https://github.com',
                   'native_id': 'SYNTHETIC-foreign', 'path': 'SYNTHETIC/foreign'}
        self.foreign_repository = repository_identity(foreign)[0]
        if self.foreign_repository not in {repository_identity(row)[0] for row in self.config['repositories']}:
            self.config['repositories'].append(foreign)
        self.config['oidc']['grants'].update({
            'reader': {self.repository: ['viewer']},
            'foreign': {self.foreign_repository: ['viewer', 'operator']},
        })
        self.fixture.config.write_text(json.dumps(self.config))
        self.fixture.config.chmod(0o600)

    def retain_trace(self):
        destination = os.environ.get('AXIOM_SOURCE_BRIDGE_OPERATING_EVIDENCE_DIR')
        if not destination:
            return
        target = Path(destination).resolve()
        self.assertFalse(target.is_relative_to(ROOT.resolve()), 'Keep private traces outside checkout')
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = target / (self._testMethodName + '.json')
        output.write_text(json.dumps({'synthetic': True, 'test': self.id(),
            'test_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'observations': self.trace, 'human_acceptance': False}, indent=2) + '\n')
        output.chmod(0o600)

    def port(self, request_data, *, config=None):
        result = subprocess.run([sys.executable, '-B', '-c', PORT, str(self.f.root),
            str(config or self.fixture.config), str(ROOT), json.dumps(request_data)],
            cwd=self.f.proofs, env=self.fixture.env, capture_output=True, text=True, timeout=60)
        self.trace.append({'operation': request_data['operation'],
            'path': request_data.get('path'), 'subject': request_data.get('subject'),
            'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        observed = json.loads(result.stdout)
        self.assertTrue(observed['production_import_origins'])
        return observed['response']

    def api(self, path, *, subject='reader', method='GET', body=None, headers=None, config=None):
        return self.port({'operation': 'api', 'path': path, 'subject': subject,
            'method': method, 'body': body, 'headers': headers}, config=config)

    def read_result(self, job_id, *, config=None):
        response = self.api('/jobs/' + job_id + '/result', config=config)
        self.assertEqual(response['status'], 200, response)
        self.assertEqual(response['body']['job_id'], job_id)
        self.assertEqual(response['body']['repository_id'], self.repository)
        self.assertEqual(response['body']['state'], 'succeeded')
        return response['body']

    def execute(self, kind, payload):
        self.sequence += 1
        response = self.api('/jobs', subject='operator', method='POST',
            body={'kind': kind, 'repository_id': self.repository, 'payload': payload},
            headers={'Idempotency-Key': 'SYNTHETIC-source-bridge-' + str(self.sequence)})
        self.assertEqual(response['status'], 202, response)
        job_id = response['body']['job']['id']
        self.assertEqual(response['body']['job']['state'], 'queued')
        command = [sys.executable, '-B', str(self.f.root / 'scripts/axiom_runtime.py'),
                   'worker', '--config', str(self.fixture.config), '--once']
        result = subprocess.run(command, cwd=self.f.proofs, env=self.fixture.env,
                                capture_output=True, text=True, timeout=60)
        self.trace.append({'operation': 'separate_cli_worker', 'command': command,
            'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return self.read_result(job_id)

    def evidence(self, reference, *, config=None):
        response = self.api('/repositories/' + self.repository + '/evidence/' + reference, config=config)
        self.assertEqual(response['status'], 200, response)
        return response['body']['evidence']

    def assert_access_boundaries(self, job_id, evidence_id, *, config=None):
        paths = ('/jobs/' + job_id + '/result',
                 '/repositories/' + self.repository + '/evidence/' + evidence_id)
        for path in paths:
            for subject, expected in ((None, 401), ('foreign', 404)):
                with self.subTest(path=path, subject=subject, restored=config is not None):
                    response = self.api(path, subject=subject, config=config)
                    self.assertEqual(response['status'], expected, response)
                    self.assertNotIn(evidence_id, json.dumps(response['body']))
        # Even a real viewer of a different configured repository cannot borrow
        # this repository's evidence selector.
        response = self.api('/repositories/' + self.foreign_repository + '/evidence/' + evidence_id,
                            subject='foreign', config=config)
        # A missing receipt inside an accessible repository currently uses the
        # generic redacted unavailable contract. This is separate from the
        # foreign-repository ACL above, which must hide the repository with404.
        self.assertEqual(response['status'], 503, response)
        self.assertEqual(response['body'], {'detail': {'code': 'runtime_operation_unavailable'}})
        self.assertNotIn(evidence_id, json.dumps(response['body']))

    def source_bridge_journey(self):
        """Return the observed graph; backend selection is caller configuration."""
        value = input_fixture.bundle()
        value['payload']['repository']['reviewer_count'] = 1
        input_record = self.execute('intake_evidence', {
            'content_base64': base64.b64encode(json.dumps(value).encode()).decode(),
            'metadata': {'origin': 'SYNTHETIC source-bridge HTTP operating journey'}})
        evidence_id = input_record['result']['id']
        original = self.execute('assess_evidence', {'evidence_id': evidence_id})
        before, = [row for row in original['result']['evaluation']['controls'] if row['control_id'] == CONTROL]
        self.assertEqual(before['status'], 'pass')
        raw = (b'[DSCB-L1-REQ-003] Branch protection MUST retain:\n'
               b'- two reviewers\n- an immutable receipt\n')
        source_id = 'SYNTHETIC-STRUCTURAL-001'
        source_path = 'docs/governance/source-documents/SYNTHETIC-structural.md'
        imported = self.execute('intake_source', {'source_id': source_id, 'format': 'markdown',
            'source_path': source_path, 'version': '1', 'content_base64': base64.b64encode(raw).decode()})
        source = imported['result']['source']
        self.assertEqual(source['adapter_id'], 'documents-v2')
        self.assertEqual(source['source_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(imported['result']['authority'], 'candidate')
        self.assertFalse(imported['result']['derivation_authorized'])
        parsed = source['parsed']
        self.assertEqual(parsed['requirements'][0]['locator'], 'line:1')
        self.assertEqual(parsed['requirements'][0]['statement'],
                         'Branch protection MUST retain:\n- two reviewers\n- an immutable receipt')
        source_receipt = self.evidence(imported['result']['original_evidence_id'])
        self.assertEqual(source_receipt['content_digest'], imported['result']['original_content_digest'])
        self.assertEqual(source_receipt['metadata']['import_job_id'], imported['job_id'])
        self.assertEqual(source_receipt['metadata']['source_version'], '1')

        # Separate synthetic reviewed register input. API candidate intake has
        # no promotion, source-owner or policy-derivation authority.
        self.f.write(source_path, raw.decode())
        register = self.f.load(self.f.register)
        register['documents'].append({'id': source_id, 'status': 'approved', 'source_path': source_path,
            'owner': 'SYNTHETIC-owner', 'version': '1', 'governance_domains': ['devsecops']})
        self.f.save(self.f.register, register)
        identity = 'RLC-SYNTHETIC-STRUCTURAL'
        self.f.call('import-source', '--case-id', identity, '--source-id', source_id,
                    '--source-adapter', 'documents-v2')
        case_name = 'model/requirements/lifecycle-cases/' + identity + '.json'
        case = self.f.load(case_name)
        from lib.axiom_runtime.crypto import canonical_bytes
        self.assertEqual(case['source']['source_sha256'], source['source_sha256'])
        self.assertEqual(case['source']['extraction']['parsed_sha256'],
                         hashlib.sha256(canonical_bytes(parsed)).hexdigest())
        self.assertEqual(case['proposals'][0]['statement'], parsed['requirements'][0]['statement'])
        self.f.call('decide', '--case-id', identity, '--proposal-id', identity + '-P0001',
            '--disposition', 'approve', '--classification', 'change', '--target', 'GRQ-000001',
            '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
            '--rationale', 'SYNTHETIC owner reviews every structural clause', '--authorized-derivation', 'policies')
        self.f.call(*self.fixture.activation(identity))
        self.fixture.apply(self.fixture.formal.signed(
            self.fixture.formal.packet('OPA-SYNTHETIC-STRUCTURAL', ref='GRQ-000001@rev3')))

        changed = self.execute('assess_evidence', {'evidence_id': evidence_id})
        evaluation = changed['result']['evaluation']
        after, = [row for row in evaluation['controls'] if row['control_id'] == CONTROL]
        self.assertEqual(after['status'], 'fail')
        self.assertTrue(any(row['message'] == FINDING for row in evaluation['findings']))
        self.assertEqual(evaluation['requested_enforcement'], 'report-only')
        self.assertFalse(changed['result']['governance_acceptance'])
        self.assertFalse(changed['result']['blocking_authorized'])
        before_binding, after_binding = (row['result']['evaluation']['binding'] for row in (original, changed))
        self.assertEqual(before_binding['input_digest'], after_binding['input_digest'])
        self.assertNotEqual(before_binding['source_digest'], after_binding['source_digest'])
        self.assertEqual(after_binding['lineage']['completeness'], 'incomplete')
        reference = after_binding['lineage']['manifest_reference']
        manifest_receipt = self.evidence(reference)
        manifest = manifest_receipt['metadata']['lineage']
        self.assertEqual(manifest['repository_id'], self.repository)
        self.assertEqual(manifest['complete_items'], [CONTROL])
        self.assertEqual(len(manifest['selected_ids']), 46)
        edge = next(row for row in manifest['edges'] if row['item_id'] == CONTROL)
        self.assertEqual(edge['requirement_ref'], 'GRQ-000001@rev3')
        origin = edge['origins'][0]
        self.assertEqual({key: origin[key] for key in ('case_id', 'source_id', 'source_version',
            'source_sha256', 'version_basis')}, {'case_id': identity, 'source_id': source_id,
            'source_version': '1', 'source_sha256': source['source_sha256'], 'version_basis': 'signed_admission'})
        documents = {row['path']: row for row in manifest['documents']}
        self.assertEqual(documents[source_path]['sha256'], source['source_sha256'])
        self.assertIn(case_name, documents)
        self.assertTrue(any(path.startswith('model/requirements/owner-approvals/') for path in documents))
        self.assertTrue(any(path.startswith('model/requirements/derivation-approvals/') for path in documents))
        self.assertIn(self.fixture.formal.policy, documents)
        # Every retained body is navigable through the same authenticated port.
        bodies = {path: self.evidence(row['id']) for path, row in documents.items()}
        self.assertEqual(self.read_result(original['job_id']), original)
        self.assert_access_boundaries(changed['job_id'], reference)
        return {'input_record': input_record, 'original': original, 'imported': imported,
            'changed': changed, 'manifest_reference': reference, 'source_receipt': source_receipt,
            'manifest_receipt': manifest_receipt, 'documents': documents, 'bodies': bodies}

    def restore_graph(self, graph, target):
        """Fresh restore/readback using an explicit caller-owned target config."""
        target_path = self.f.proofs / 'SYNTHETIC-restored-config.json'
        target_path.write_text(json.dumps(target)); target_path.chmod(0o600)
        restored = self.port({'operation': 'restore', 'target_config': str(target_path)})
        self.assertTrue(restored['fresh_destination'])
        self.assertIn('axiom-native-source-lineage-v1', restored['context']['required_closure_profiles'])
        self.assertIn('axiom-native-source-block-import-v2', restored['context']['required_closure_profiles'])
        for recorded in (graph[name] for name in ('input_record', 'original', 'imported', 'changed')):
            self.assertEqual(self.read_result(recorded['job_id'], config=target_path), recorded)
        self.assertEqual(self.evidence(graph['imported']['result']['original_evidence_id'], config=target_path),
                         graph['source_receipt'])
        self.assertEqual(self.evidence(graph['manifest_reference'], config=target_path), graph['manifest_receipt'])
        for path, row in graph['documents'].items():
            self.assertEqual(self.evidence(row['id'], config=target_path), graph['bodies'][path])
        self.assert_access_boundaries(graph['changed']['job_id'], graph['manifest_reference'], config=target_path)
        return restored

    def test_source_owner_policy_worker_findings_and_original_graph_are_readable_after_fresh_restore(self):
        graph = self.source_bridge_journey()
        target = deepcopy(self.config)
        target['state_root'] = str(self.f.proofs / 'fresh-SYNTHETIC-restored-state')
        self.restore_graph(graph, target)


if __name__ == '__main__':
    unittest.main()
