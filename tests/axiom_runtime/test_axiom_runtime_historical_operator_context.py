"""Real signed old2 operator restores and bounded closure-feature refusal.

All keys, grants and archives are synthetic and private. Old archives are built
by actual pinned pre-lineage source, not a current writer with a removed field.
These tests establish neither production authority nor whole-goal acceptance.
"""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'services/control-center-api'))
from lib.axiom_runtime import operator_backups
from lib.axiom_runtime.backups import BackupError

OLD_SOURCE = '6e7ab9603d8b7a11e7e02ec5286fee8ae4b0a662'
OLD_CAPTURE = r'''
import base64,hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2])
sys.path[:0]=[str(root/'scripts'),str(root/'tests/axiom_runtime')]
import test_axiom_runtime_snapshots as fixture
from lib.axiom_runtime import snapshots,streaming_snapshots as streams
from lib.axiom_runtime.store import SQLiteStore,SCHEMA_VERSION
from lib.axiom_runtime.jobs import RuntimeJobs
assert SCHEMA_VERSION==2
assert Path(snapshots.__file__).resolve().is_relative_to(root)
f=fixture.NativeSnapshotTests(methodName='runTest');f.setUp()
try:
 f.config['oidc']={'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks','grants':{}}
 f.config['streaming_snapshot']={'max_bytes':16*1024**2}
 f.config['originals']={'quota_bytes':16*1024**2,'max_original_bytes':8*1024**2,'deployment_id':'SYNTHETIC-old-operator','key_id':'runtime-key-1'}
 options={'deployment_id':'SYNTHETIC-old-operator','runtime_revision':'a'*40,'snapshot_id':'old2','signing_key_id':'backup-test'}
 capture={k:v for k,v in options.items() if k!='signing_key_id'}
 capture.update(encryption_key=f.backup_key,signer=f.signer,key_id='backup-test',private_key_path=f.private)
 contexts={}
 contexts['legacy-v2']=snapshots.snapshot_context(f.config,**options)
 (out/'legacy-v2.axs').write_bytes(snapshots.backup_runtime(f.config,**capture))
 from lib.axiom_runtime.originals import OriginalStore
 with OriginalStore(f.source/'originals',f.runtime_key,**f.config['originals']):pass
 contexts['stream-v1']=streams.snapshot_context(f.config,**options)
 streams.backup_runtime(f.config,out/'stream-v1.axs',**capture)
 store=SQLiteStore(f.source/'runtime.sqlite3',encryption_key=f.dbkey)
 try:
  queued=RuntimeJobs(store).submit('intake_evidence',f.repo_id,{'fixture':'pending preserved'},idempotency_key='SYNTHETIC-pending',actor='test-operator')
 finally:store.close()
 contexts['queue-v1']=streams.checkpoint_context(f.config,**options)
 streams.backup_checkpoint(f.config,out/'queue-v1.axs',**capture)
 assert all(c['schema_version']==2 and 'required_closure_profiles' not in c for c in contexts.values())
 (out/'public.pem').write_bytes(f.public.read_bytes());(out/'backup.key').write_bytes(f.backup_key)
 metadata={'config':f.config,'contexts':contexts,'job':f.original_job,'events':f.original_events,'queued':queued,'repository_id':f.repo_id,'evidence_id':f.evidence_id,
  'producer_revision':sys.argv[3],'producer_module_sha256':hashlib.sha256(Path(snapshots.__file__).read_bytes()).hexdigest()}
 (out/'private-fixture.json').write_text(json.dumps(metadata))
 for path in out.iterdir():path.chmod(0o600)
finally:f.doCleanups()
'''


def private_json(path, value):
    path.write_text(json.dumps(value)); path.chmod(0o600)
    return path


def trust_file(folder, public):
    return private_json(folder / 'trust.json', {'schema_version': 1, 'keys': [{
        'key_id': 'backup-test', 'public_key_path': str(public),
        'not_before': '2020-01-01T00:00:00Z', 'not_after': '2100-01-01T00:00:00Z',
        'public_key_sha512': hashlib.sha512(public.read_bytes()).hexdigest()}]})


def arguments(folder, profile, context, *, archive=None, context_file=True):
    context_path = private_json(folder / 'context.json', context) if context_file else None
    return SimpleNamespace(action='restore-runtime', snapshot_profile=profile,
        snapshot_file=str(archive or folder / (profile + '.axs')),
        backup_key_file=str(folder / 'backup.key'), backup_trust_registry=str(folder / 'trust.json'),
        backup_signing_key_id='backup-test', snapshot_context_file=str(context_path) if context_path else None,
        deployment_id=context['deployment_id'], runtime_revision=context['runtime_revision'],
        snapshot_id=context['snapshot_id'], source_config=None)


class HistoricalOperatorContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='axiom-SYNTHETIC-old-operator-')
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.folder = Path(cls.temporary.name); cls.old = cls.folder / 'old-source'
        subprocess.run(['git', 'clone', '--quiet', '--shared', '--no-checkout', str(ROOT), str(cls.old)], check=True, capture_output=True)
        subprocess.run(['git', '-C', str(cls.old), 'checkout', '--quiet', '--detach', OLD_SOURCE], check=True, capture_output=True)
        cls.inputs = cls.folder / 'inputs'; cls.inputs.mkdir(mode=0o700)
        run = subprocess.run([sys.executable, '-c', OLD_CAPTURE, str(cls.old), str(cls.inputs), OLD_SOURCE],
            capture_output=True, text=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        if run.returncode:
            raise AssertionError('Actual old-source capture failed: ' + run.stderr)
        cls.facts = json.loads((cls.inputs / 'private-fixture.json').read_text())
        trust_file(cls.inputs, cls.inputs / 'public.pem')

    def setUp(self):
        self.case = Path(tempfile.mkdtemp(prefix='case-', dir=self.folder))

    def target(self):
        return {**deepcopy(self.facts['config']), 'state_root': str(self.case / 'fresh')}

    def restore_cli(self, profile):
        config = self.target(); context = self.facts['contexts'][profile]
        context_file = private_json(self.case / 'context.json', context)
        config_file = private_json(self.case / 'config.json', config)
        command = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'restore-runtime',
            '--config', str(config_file), '--snapshot-profile', profile,
            '--snapshot-context-file', str(context_file), '--snapshot-file', str(self.inputs / (profile + '.axs')),
            '--backup-key-file', str(self.inputs / 'backup.key'), '--backup-trust-registry', str(self.inputs / 'trust.json'),
            '--backup-signing-key-id', 'backup-test', '--deployment-id', context['deployment_id'],
            '--runtime-revision', context['runtime_revision'], '--snapshot-id', context['snapshot_id']]
        run = subprocess.run(command, capture_output=True, text=True,
            env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout); self.assertTrue(result['restored']['restored'])
        from lib.axiom_runtime.recovery import ExistingStore
        from lib.axiom_runtime.snapshots import RuntimeLease
        from lib.axiom_runtime.jobs import RuntimeJobs
        from lib.axiom_runtime.evidence import EvidenceStore
        with RuntimeLease(config['state_root'], exclusive=True, database=config['database']) as lease:
            store = ExistingStore(config, lease, schema_version=2, writable=False)
            try:
                jobs = RuntimeJobs(store)
                actual = jobs.get(self.facts['job']['id'])
                events = jobs.events(self.facts['job']['id'])
                with store.transaction(write=False) as session:
                    self.assertEqual(session.execute('SELECT COUNT(*) AS count FROM axiom_runtime_sessions').fetchone()['count'], 0)
                if profile == 'queue-v1':
                    gate = {'state': 'blocked', 'reason': 'recovery_resume_required', 'checkpoint_id': context['snapshot_id']}
                    self.assertEqual(actual.pop('recovery'), gate)
                    pending = jobs.get(self.facts['queued']['id'])
                    self.assertEqual(pending.pop('recovery'), gate)
                    self.assertEqual(pending, self.facts['queued'])
                    self.assertEqual(events[:-1], self.facts['events'])
                    self.assertEqual(events[-1]['kind'], 'recovery_required')
                    self.assertTrue(result['restored']['recovery_required'])
                else:
                    self.assertEqual(events, self.facts['events'])
                self.assertEqual(actual, self.facts['job'])
            finally: store.close()
        with EvidenceStore(Path(config['state_root']) / 'evidence',
                base64.b64decode(config['evidence_key_base64']), create=False, writable=False) as evidence:
            self.assertEqual(evidence.get(self.facts['repository_id'], self.facts['evidence_id'])[0], b'ACTUAL-RESTORED-CONTENT')
        self.assertEqual(self.facts['producer_revision'], OLD_SOURCE)
        self.assertNotIn('required_closure_profiles', context)

    def test_real_old2_terminal_archive_restores_through_current_cli(self):
        self.restore_cli('legacy-v2')

    def test_real_old2_stream_archive_restores_through_current_cli(self):
        self.restore_cli('stream-v1')

    def test_real_old2_queue_archive_restores_pending_work_gated_through_current_cli(self):
        self.restore_cli('queue-v1')

    def test_unknown_operator_feature_refuses_each_profile_before_destination(self):
        for profile in ('legacy-v2', 'stream-v1', 'queue-v1'):
            with self.subTest(profile=profile):
                context = deepcopy(self.facts['contexts'][profile])
                context['required_closure_profiles'] = ['SYNTHETIC-unsupported-feature']
                args = arguments(self.inputs, profile, context)
                with self.assertRaisesRegex(BackupError, 'snapshot_operator_historical_context_invalid'):
                    operator_backups.operate(self.target(), args)
                self.assertFalse(Path(self.target()['state_root']).exists())

    def test_known_marker_is_preserved_and_cannot_relabel_an_old_signed_archive(self):
        from lib.axiom_runtime.snapshots import LINEAGE_CLOSURE_PROFILE
        for profile in ('legacy-v2', 'stream-v1', 'queue-v1'):
            with self.subTest(profile=profile):
                context = deepcopy(self.facts['contexts'][profile])
                context['required_closure_profiles'] = [LINEAGE_CLOSURE_PROFILE]
                args = arguments(self.inputs, profile, context)
                self.assertEqual(operator_backups._historical_context(self.target(), args), context)
                code = 'backup_context_mismatch' if profile == 'legacy-v2' else 'stream_snapshot_signer_or_context_mismatch'
                with self.assertRaisesRegex(BackupError, '^' + code + '$'):
                    operator_backups.operate(self.target(), args)
                self.assertFalse(Path(self.target()['state_root']).exists())


class CurrentLineageOperatorTests(unittest.TestCase):
    def test_signed_new_lineage_archive_cannot_downgrade_operator_context(self):
        import test_axiom_runtime_snapshots as fixture
        from test_axiom_runtime_source_lineage import reseal_stream_context
        from test_axiom_runtime_assessments import bundle, OPA
        from lib.axiom_runtime import snapshots, streaming_snapshots as streams
        from lib.axiom_runtime.backups import open_snapshot, seal_snapshot
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime.contracts import canonical_json, principal_key
        if not Path(OPA).is_file(): self.skipTest('Pinned OPA required for actual native lineage')
        f = fixture.NativeSnapshotTests(methodName='runTest'); f.setUp(); self.addCleanup(f.doCleanups)
        f.config['opa'] = str(OPA)
        f.config['streaming_snapshot'] = {'max_bytes': 16 * 1024**2}
        f.config['oidc'] = {'issuer': 'https://identity.example', 'audience': 'axiom',
            'jwks_url': 'https://identity.example/jwks', 'grants': {'operator': {f.repo_id: ['operator', 'viewer']}}}
        with create_runtime(f.config) as app:
            actor = principal_key(f.config['oidc']['issuer'], 'operator')
            value = bundle(); value['repository'] = deepcopy(f.repository)
            value['payload']['target_repository']['path'] = f.repository['path']
            value['payload']['repository']['repository_id'] = f.repository['path']
            receipt = app.evidence.put(f.repo_id, canonical_json(value).encode(), {'origin': 'SYNTHETIC operator lineage'})
            prepared = app.prepare_submission('assess_evidence', f.repo_id, {'evidence_id': receipt['id']}, actor=actor)
            queued = app.jobs.submit('assess_evidence', f.repo_id, prepared, actor=actor, idempotency_key='SYNTHETIC-operator-lineage')
            result = app.jobs.run_one(app.handlers)
            self.assertEqual(result['id'], queued['id']); self.assertEqual(result['state'], 'succeeded', result['error'])
            self.assertEqual(result['payload']['binding']['version'], 2)
        (f.folder / 'backup.key').write_bytes(f.backup_key); (f.folder / 'backup.key').chmod(0o600)
        trust_file(f.folder, f.public)
        options = {'deployment_id': f.context['deployment_id'], 'runtime_revision': f.context['runtime_revision'],
            'snapshot_id': f.context['snapshot_id'], 'encryption_key': f.backup_key, 'signer': f.signer,
            'key_id': 'backup-test', 'private_key_path': f.private}
        for profile in ('legacy-v2', 'stream-v1'):
            with self.subTest(profile=profile):
                archive = f.folder / (profile + '.axs'); downgraded = f.folder / (profile + '-downgraded.axs')
                if profile == 'legacy-v2':
                    context = f.context; raw = f.seal(); archive.write_bytes(raw); archive.chmod(0o600)
                    plaintext = open_snapshot(raw, context, encryption_key=f.backup_key, verifier=f.signer)
                    old = {k: v for k, v in context.items() if k != 'required_closure_profiles'}
                    signed = seal_snapshot(plaintext, old, encryption_key=f.backup_key,
                        signer=f.signer, key_id='backup-test', private_key_path=f.private)
                    self.assertEqual(open_snapshot(signed, old, encryption_key=f.backup_key, verifier=f.signer), plaintext)
                    downgraded.write_bytes(signed); downgraded.chmod(0o600)
                else:
                    from lib.axiom_runtime.originals import OriginalStore
                    f.config['originals'] = {'quota_bytes': 16 * 1024**2, 'max_original_bytes': 8 * 1024**2,
                        'deployment_id': 'SYNTHETIC-current-operator', 'key_id': 'runtime-key-1'}
                    with OriginalStore(f.source / 'originals', f.runtime_key, **f.config['originals']): pass
                    context = streams.snapshot_context(f.config, **{k: options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')}, signing_key_id='backup-test')
                    streams.backup_runtime(f.config, archive, **options)
                    old = {k: v for k, v in context.items() if k != 'required_closure_profiles'}
                    reseal_stream_context(archive, downgraded, context, old, options)
                args = arguments(f.folder, profile, context, archive=archive, context_file=False)
                target = {**deepcopy(f.config), 'state_root': str(f.folder / (profile + '-good'))}
                self.assertTrue(operator_backups.operate(target, args)['restored']['restored'])
                args.snapshot_file = str(downgraded)
                rejected = {**deepcopy(f.config), 'state_root': str(f.folder / (profile + '-refused'))}
                code = 'backup_context_mismatch' if profile == 'legacy-v2' else 'stream_snapshot_signer_or_context_mismatch'
                with self.assertRaisesRegex(BackupError, '^' + code + '$'):
                    operator_backups.operate(rejected, args)
                self.assertFalse(Path(rejected['state_root']).exists())
