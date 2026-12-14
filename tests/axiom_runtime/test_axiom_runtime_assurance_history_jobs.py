"""Real signed source + native corpus + mandatory historical child receiver.

All keys, source commits and runtime state are disposable SYNTHETIC fixtures.
These tests qualify history capture, never governance or operational authority.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'services/control-center-api')]
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity, principal_key
from lib.axiom_runtime import assurance_history as history, assurance_history_jobs as jobs


class NativeHistoryCaptureTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-native-history-job-'); self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name); self.source = self.folder / 'source'; self.source.mkdir()
        key = Ed25519PrivateKey.generate(); self.private = self.folder / 'signing-key'
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption())); self.private.chmod(0o600)
        self.allowed = self.folder / 'allowed-signers'; self.allowed.write_bytes(b'SYNTHETIC ' + key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH) + b'\n'); self.allowed.chmod(0o600)
        self.git('init', '-q'); (self.source / 'README.md').write_text('SYNTHETIC empty declared history, signed finite tree\n')
        self.revision = self.commit()
        repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app'}
        self.repo = repository_identity(repository)[0]; self.actor = principal_key('https://identity.example', 'operator')
        self.config = {'state_root': str(self.folder / 'runtime'), 'database': {'driver': 'sqlite'}, 'repositories': [repository],
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo: ['operator', 'viewer']}}},
            'originals': {'deployment_id': 'history-job-fixture', 'key_id': 'history-job-fixture', 'quota_bytes': 512 * 1024**2, 'max_original_bytes': 64 * 1024**2},
            'assurance_history': {'sources': [{'source_id': 'SYNTHETIC-legacy', 'revision': self.revision, 'kind': 'git',
                'root': str(self.source), 'allowed_signers_file': str(self.allowed)}]}}
        self.app = create_runtime(self.config); self.addCleanup(self.app.close); self.counter = 0

    def git(self, *args):
        result = subprocess.run(['git', '-C', str(self.source), *args], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode().strip()

    def commit(self, *, signed=True):
        self.git('add', '.')
        self.git('-c', 'user.name=SYNTHETIC', '-c', 'user.email=SYNTHETIC@example.invalid', '-c', 'gpg.format=ssh',
            '-c', 'user.signingkey=' + str(self.private), 'commit', '-q', *(['-S'] if signed else []), '-m', 'SYNTHETIC retained source')
        return self.git('rev-parse', 'HEAD')

    def run_capture(self, expected='succeeded', *, lease_seconds=30):
        self.counter += 1
        payload = {'source_id': 'SYNTHETIC-legacy', 'revision': self.config['assurance_history']['sources'][0]['revision']}
        prepared = self.app.prepare_submission(jobs.KIND, self.repo, payload, actor=self.actor)
        submitted = self.app.jobs.submit(jobs.KIND, self.repo, prepared, actor=self.actor, idempotency_key='capture-' + str(self.counter))
        def execute(job, cancelled):
            try: return self.app.execute(job, cancelled)
            except BaseException:
                import traceback
                traceback.print_exc(); raise
        result = self.app.jobs.run_one({jobs.KIND: execute}, lease_seconds=lease_seconds)
        self.assertEqual(result['id'], submitted['id']); self.assertEqual(result['state'], expected, result.get('error'))
        return result

    def test_real_empty_signed_cutoff_complete_registered_native_corpus_and_historical_no_current_source(self):
        before = {p.relative_to(self.source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.source.rglob('*') if p.is_file()}
        result = self.run_capture()
        self.assertTrue(result['result']['inventory_complete']); self.assertTrue(result['result']['replay_context_complete'])
        view = history.read_view(self.app, validate_children=lambda e, m, c: jobs.validate_entry_children(self.app, e, m, c))
        entry = history.selected_capture(view, result['id'])
        self.assertEqual(entry['payload']['component_frontier']['algorithm'], 'sha256')
        self.assertEqual(len(entry['payload']['frontier_digest']), 128)
        self.assertGreaterEqual(entry['payload']['native_inventory']['record_count'], 2)
        self.assertEqual(len(view.capture_closures), 1)
        after = {p.relative_to(self.source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.source.rglob('*') if p.is_file()}
        self.assertEqual(before, after)
        self.config.pop('assurance_history'); shutil.rmtree(self.source); self.allowed.unlink()
        jobs.validate_snapshot(self.app, result)
        self.assertEqual(history.validate_store_snapshot(self.app,
            validate_children=lambda e, m, c: jobs.validate_entry_children(self.app, e, m, c)).sequence, 1)

    def test_identical_source_refresh_preserves_old_selector_and_captured_native_history(self):
        first = self.run_capture(); second = self.run_capture()
        view = history.validate_store_snapshot(self.app, validate_children=lambda e, m, c: jobs.validate_entry_children(self.app, e, m, c))
        self.assertEqual(view.sequence, 2)
        self.assertEqual(history.selected_capture(view, first['id'])['publication']['job_id'], first['id'])
        self.assertEqual(len(view.capture_closures), 2)
        self.assertEqual(first['result']['frontier_digest'], second['result']['frontier_digest'])
        jobs.validate_snapshot(self.app, first); jobs.validate_snapshot(self.app, second)

    def test_opaque_legacy_stays_visible_and_append_only_refresh_refuses_rewritten_history(self):
        member = self.source / 'status/results/SYNTHETIC/result.json'; member.parent.mkdir(parents=True)
        member.write_text('{"recorded_result":"pass","artifacts":[]}\n')
        revision = self.commit(); self.config['assurance_history']['sources'][0]['revision'] = revision
        first = self.run_capture()
        self.assertTrue(first['result']['inventory_complete']); self.assertFalse(first['result']['replay_context_complete'])
        self.assertGreater(first['result']['coverage_gap_count'], 0)
        member.write_text('{"recorded_result":"fail","artifacts":[]}\n')
        self.config['assurance_history']['sources'][0]['revision'] = self.commit()
        second = self.run_capture(expected='failed')
        self.assertEqual(second['error'], 'assurance_history_job_immutable_legacy_frontier_changed')
        self.assertEqual(history.validate_store_snapshot(self.app, validate_children=lambda e, m, c: jobs.validate_entry_children(self.app, e, m, c)).sequence, 1)
        jobs.validate_snapshot(self.app, first)

    def test_unsigned_source_and_request_shaped_origin_refuse_before_retention(self):
        (self.source / 'README.md').write_text('SYNTHETIC unsigned successor\n')
        self.config['assurance_history']['sources'][0]['revision'] = self.commit(signed=False)
        payload = {'source_id': 'SYNTHETIC-legacy', 'revision': self.config['assurance_history']['sources'][0]['revision']}
        before = tuple(self.app.originals.receipt_ids(self.repo))
        with self.assertRaises(RuntimeFault): self.app.prepare_submission(jobs.KIND, self.repo, payload, actor=self.actor)
        self.assertEqual(tuple(self.app.originals.receipt_ids(self.repo)), before)
        with self.assertRaises(RuntimeFault): self.app.prepare_submission(jobs.KIND, self.repo, {**payload, 'root': str(self.source)}, actor=self.actor)

    def test_missing_native_inventory_original_refuses_without_head_repair(self):
        result = self.run_capture()
        view = history.read_view(self.app)
        entry = history.selected_capture(view, result['id'])
        ref = entry['payload']['native_inventory']['reference']['original_reference']
        receipt = self.app.originals.get_receipt(self.repo, ref['id'])
        path = self.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')
        saved = path.read_bytes(); path.write_bytes(saved[:-1] + bytes([saved[-1] ^ 1]))
        with self.assertRaises((RuntimeFault, ValueError)):
            history.validate_store_snapshot(self.app, validate_children=lambda e, m, c: jobs.validate_entry_children(self.app, e, m, c))
        self.assertEqual(history.read_view(self.app).sequence, 1)
