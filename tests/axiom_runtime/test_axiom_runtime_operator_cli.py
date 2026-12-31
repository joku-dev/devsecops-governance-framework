"""Actual local operator CLI capture/restore with ML-DSA and external test keys.

These are isolated SQLite/native-state tests, not production backup acceptance.
The real application lifetime lease, encrypted jobs/evidence and encrypted native
session records are exercised; quiescence is obtained with application.close().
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
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'services/control-center-api'))
from axiom_control_center.runtime_auth import EncryptedBrowserSessions
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import principal_key, repository_identity


class OperatorBackupCLITests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        self.temporary = tempfile.TemporaryDirectory(prefix='axiom-operator-cli-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.private = self.root / 'backup-private.pem'
        self.public = self.root / 'backup-public.pem'
        key = MLDSA65PrivateKey.generate()
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); self.private.chmod(0o600)
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        self.registry = self.root / 'backup-trust.json'
        self.registry.write_text(json.dumps({'schema_version': 1, 'keys': [{
            'key_id': 'operator-backup-test', 'public_key_path': str(self.public),
            'public_key_sha512': hashlib.sha512(self.public.read_bytes()).hexdigest(),
            'not_before': '2020-01-01T00:00:00Z', 'not_after': '2100-01-01T00:00:00Z'}]}))
        self.registry.chmod(0o600)
        self.backup_key = self.root / 'backup-encryption.key'
        self.backup_key.write_bytes(os.urandom(32)); self.backup_key.chmod(0o600)
        self.runtime_key = os.urandom(32)
        self.session_key = os.urandom(32)
        self.repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '17', 'path': 'team/source'}
        self.repository_id = repository_identity(self.repository)[0]
        issuer = 'https://identity.example.test'
        self.config = {'state_root': str(self.root / 'source-state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(self.runtime_key).decode(), 'repositories': [self.repository],
            'oidc': {'issuer': issuer, 'audience': 'axiom-test', 'jwks_url': issuer + '/jwks',
                'grants': {'operator': {self.repository_id: ['operator', 'viewer']}}}}
        self.apps = []
        self.addCleanup(self.close_apps)
        self.runtime = create_runtime(self.config); self.apps.append(self.runtime)
        self.content = b'CONFIDENTIAL-OPERATOR-CLI-TEST-EVIDENCE'
        payload = self.runtime.prepare_submission('intake_evidence', self.repository_id,
            {'content_base64': base64.b64encode(self.content).decode(), 'metadata': {'origin': 'explicit-operator-cli-test'}})
        submitted = self.runtime.jobs.submit('intake_evidence', self.repository_id, payload,
            idempotency_key='initial-encrypted-evidence', actor=principal_key(issuer, 'operator'))
        completed = self.runtime.jobs.run_one(self.runtime.handlers)
        self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        self.job_id = submitted['id']; self.evidence_id = completed['result']['id']
        self.saved_job = self.runtime.jobs.get(self.job_id)
        self.saved_events = self.runtime.jobs.events(self.job_id)
        self.cookie = 'A' * 43
        self.sessions = EncryptedBrowserSessions(self.runtime.jobs.store, self.session_key)
        self.sessions.put(self.cookie, 'session', {'subject': 'operator', 'fixture': 'session-must-not-return'}, expires_at=4000000000)
        self.assertIsNotNone(self.sessions.get(self.cookie, 'session'))
        self.snapshot = self.root / 'runtime-snapshot.json'

    def close_apps(self):
        for app in self.apps: app.close()

    def target(self, name='restored-state'):
        return {**deepcopy(self.config), 'state_root': str(self.root / name)}

    def invoke(self, action, *, config=None, snapshot=None, **changes):
        selected = self.config if config is None else config
        config_path = self.root / (action + '-config.json')
        config_path.write_text(json.dumps(selected)); config_path.chmod(0o600)
        flags = {'--config': config_path, '--snapshot-file': self.snapshot if snapshot is None else snapshot,
            '--backup-key-file': self.backup_key, '--backup-trust-registry': self.registry,
            '--backup-signing-key-id': 'operator-backup-test', '--deployment-id': 'isolated-cli-test',
            '--snapshot-id': 'snapshot-1', '--runtime-revision': 'a' * 40}
        if action == 'backup-runtime': flags['--backup-signing-key'] = self.private
        flags.update({('--' + key.replace('_', '-')): value for key, value in changes.items()})
        command = [sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), action]
        for flag, value in flags.items(): command.extend([flag, str(value)])
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api')))
        output = result.stdout + result.stderr
        for secret in (self.content, self.private.read_bytes(), self.backup_key.read_bytes(),
                       base64.b64encode(self.runtime_key), str(self.root).encode()):
            self.assertNotIn(secret, output)
        return result

    def backup(self):
        # Closing only the lower-level SQLite store would leave the application's
        # operating lifetime lease active and must not qualify as quiescence.
        self.runtime.close()
        result = self.invoke('backup-runtime')
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_real_cli_roundtrip_retains_jobs_evidence_and_requires_session_reauthentication(self):
        backup = json.loads(self.backup().stdout)
        self.assertEqual((backup['operation'], backup['status']), ('backup', 'completed'))
        self.assertFalse(backup['keys_included']); self.assertFalse(backup['configuration_included'])
        raw = self.snapshot.read_bytes()
        self.assertEqual(self.snapshot.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(self.content, raw)
        self.assertNotIn(self.private.read_bytes(), raw)
        self.assertNotIn(base64.b64encode(self.runtime_key), raw)
        envelope = json.loads(raw)
        self.assertEqual(envelope['signature']['algorithm'], 'ML-DSA-65')
        self.assertEqual(envelope['metadata']['session_policy'], 'excluded_reauthentication_required')
        target = self.target()
        restored_run = self.invoke('restore-runtime', config=target)
        self.assertEqual(restored_run.returncode, 0, restored_run.stderr)
        restored = json.loads(restored_run.stdout)
        self.assertEqual(restored['sessions'], 'reauthentication_required')
        self.assertTrue(restored['restored']['reauthentication_required'])
        self.assertFalse(restored['restored']['sessions_restored'])
        self.assertFalse(restored['production_acceptance'])
        reopened = create_runtime(target); self.apps.append(reopened)
        self.assertEqual(reopened.jobs.get(self.job_id), self.saved_job)
        self.assertEqual(reopened.jobs.events(self.job_id), self.saved_events)
        content, receipt = reopened.evidence.get(self.repository_id, self.evidence_id)
        self.assertEqual(content, self.content)
        self.assertEqual(receipt['verification']['provenance'], 'unverified')
        self.assertIsNone(EncryptedBrowserSessions(reopened.jobs.store, self.session_key).get(self.cookie, 'session'))
        reopened.close()
        source = create_runtime(self.config); self.apps.append(source)
        self.assertIsNotNone(EncryptedBrowserSessions(source.jobs.store, self.session_key).get(self.cookie, 'session'))

    def test_active_application_blocks_cli_capture_until_application_close(self):
        rejected = self.invoke('backup-runtime')
        self.assertEqual(rejected.returncode, 2, rejected.stderr)
        self.assertFalse(self.snapshot.exists())
        self.assertEqual(self.runtime.jobs.get(self.job_id), self.saved_job)
        self.backup()
        self.assertTrue(self.snapshot.is_file())

    def test_cli_will_not_overwrite_an_existing_snapshot_or_existing_restore_destination(self):
        self.backup(); snapshot_hash = hashlib.sha512(self.snapshot.read_bytes()).hexdigest()
        repeated = self.invoke('backup-runtime')
        self.assertEqual(repeated.returncode, 2)
        self.assertEqual(hashlib.sha512(self.snapshot.read_bytes()).hexdigest(), snapshot_hash)
        target = self.target(); first = self.invoke('restore-runtime', config=target)
        self.assertEqual(first.returncode, 0, first.stderr)
        database = Path(target['state_root']) / 'runtime.sqlite3'
        before = database.read_bytes()
        repeated = self.invoke('restore-runtime', config=target)
        self.assertEqual(repeated.returncode, 2)
        self.assertEqual(database.read_bytes(), before)

    def test_wrong_context_signature_and_backup_key_fail_before_destination_creation(self):
        self.backup()
        bad_signature = self.root / 'invalid-signature-snapshot.json'
        envelope = json.loads(self.snapshot.read_bytes())
        signature = envelope['signature']['signature']
        envelope['signature']['signature'] = ('A' if signature[0] != 'A' else 'B') + signature[1:]
        bad_signature.write_text(json.dumps(envelope)); bad_signature.chmod(0o600)
        wrong_key = self.root / 'wrong-backup.key'; wrong_key.write_bytes(os.urandom(32)); wrong_key.chmod(0o600)
        cases = [('deployment', {'deployment_id': 'wrong-deployment'}),
                 ('revision', {'runtime_revision': 'b' * 40}),
                 ('snapshot', {'snapshot_id': 'wrong-snapshot'}),
                 ('signature', {'snapshot': bad_signature}),
                 ('key', {'backup_key_file': wrong_key})]
        for label, kwargs in cases:
            with self.subTest(case=label):
                target = self.target('rejected-' + label)
                failed = self.invoke('restore-runtime', config=target, **kwargs)
                self.assertEqual(failed.returncode, 2, failed.stderr)
                self.assertFalse(Path(target['state_root']).exists())

    def test_wrong_runtime_key_and_repository_context_fail_before_destination_creation(self):
        self.backup()
        for label in ('runtime-key', 'repository'):
            with self.subTest(case=label):
                target = self.target('rejected-' + label)
                if label == 'runtime-key': target['evidence_key_base64'] = base64.b64encode(os.urandom(32)).decode()
                else: target['repositories'][0]['native_id'] = '999'
                failed = self.invoke('restore-runtime', config=target)
                self.assertEqual(failed.returncode, 2)
                self.assertFalse(Path(target['state_root']).exists())

    def test_external_key_file_requires_private_regular_exactly32bytes_and_separate_key(self):
        self.runtime.close()
        short = self.root / 'short.key'; short.write_bytes(b'X' * 31); short.chmod(0o600)
        public = self.root / 'public.key'; public.write_bytes(os.urandom(32)); public.chmod(0o644)
        link = self.root / 'linked.key'; link.symlink_to(self.backup_key)
        runtime = self.root / 'runtime.key'; runtime.write_bytes(self.runtime_key); runtime.chmod(0o600)
        for path in (short, public, link, runtime):
            with self.subTest(path=path.name):
                failed = self.invoke('backup-runtime', backup_key_file=path)
                self.assertEqual(failed.returncode, 2)
                self.assertFalse(self.snapshot.exists())


if __name__ == '__main__': unittest.main()
