"""Native entrypoint and deployment isolation invariants."""
import base64
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime.bootstrap import load_config, create_runtime


class NativeRuntimeTests(unittest.TestCase):
    def config(self, root):
        return {'state_root': str(root / 'state'), 'database': {'driver': 'sqlite'},
                'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(),
                'repositories': [], 'oidc': {'issuer': 'https://identity.example',
                    'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks'}}

    def test_check_config_has_no_database_or_state_side_effects(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'runtime.json'
            path.write_text(json.dumps(self.config(root)))
            path.chmod(0o600)
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'),
                                     'check-config', '--config', str(path)], capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / 'state').exists())
            self.assertNotIn(base64.b64encode(bytes(range(32))), result.stdout + result.stderr)

    def test_startup_reason_codes_never_emit_private_exception_text(self):
        import errno
        import runpy
        namespace = runpy.run_path(str(ROOT / 'scripts/axiom_runtime.py'))
        reason = namespace['public_failure_reason']
        self.assertEqual(reason(ValueError('identity_ca_unavailable')), 'identity_ca_unavailable')
        secret = 'PRIVATE_KEY_PASSWORD_SENTINEL'
        self.assertEqual(reason(ValueError(secret)), 'runtime_configuration_or_operation_failed')
        self.assertEqual(reason(PermissionError(errno.EACCES, secret, '/private/'+secret)), 'runtime_os_error_13')
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'private-runtime.json'
            # The permission counterexample is public and contains no credentials.
            public_example = b'{"fixture":"SYNTHETIC-readable-config"}'
            path.write_bytes(public_example)
            path.chmod(0o644)
            result = subprocess.run([sys.executable, str(ROOT/'scripts/axiom_runtime.py'),
                'check-config', '--config', str(path)], capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b'[reason=runtime_configuration_requires_private_regular_file]', result.stderr)
            self.assertNotIn(b'SYNTHETIC-readable-config', result.stdout+result.stderr)
            self.assertNotIn(secret.encode(), result.stdout+result.stderr)
            self.assertNotIn(str(path).encode(), result.stdout+result.stderr)

    def test_public_configuration_and_symlink_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'runtime.json'
            path.write_text(json.dumps(self.config(root)))
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                load_config(path)
            path.chmod(0o600)
            link = root / 'link.json'
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                load_config(link)

    def test_invalid_key_and_missing_identity_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'runtime.json'
            path.chmod(0o600) if path.exists() else None
            data = self.config(root)
            data['evidence_key_base64'] = 'AA=='
            path.write_text(json.dumps(data)); path.chmod(0o600)
            with self.assertRaises(ValueError): load_config(path)
            data = self.config(root); data['oidc'] = {}
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError): load_config(path)

    def test_remote_plaintext_bind_is_rejected(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'),
                                 'serve', '--host', '0.0.0.0'], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 2)

    def test_installed_entrypoints_do_not_create_unsigned_bytecode(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('scripts/axiom_runtime.py', 'scripts/package_axiom_runtime.py',
                         'scripts/lib/__init__.py', 'scripts/lib/axiom_runtime/__init__.py',
                         'scripts/lib/axiom_runtime/crypto.py', 'scripts/lib/axiom_runtime/packaging.py'):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            env = dict(os.environ)
            env.pop('PYTHONDONTWRITEBYTECODE', None)
            env.pop('PYTHONPATH', None)
            for name in ('axiom_runtime.py', 'package_axiom_runtime.py'):
                result = subprocess.run([sys.executable, str(root / 'scripts' / name), '--help'],
                                        cwd=root, env=env, capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(root.rglob('__pycache__')), [])

    def test_native_application_intake_survives_reopen(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = self.config(Path(temporary))
            config['repositories'] = [{'provider': 'gitlab', 'instance': 'https://gitlab.example',
                                       'native_id': '42', 'path': 'group/nested/project'}]
            application = create_runtime(config)
            repository = application.jobs.repositories()[0]
            repository_id = repository['id']
            config['oidc']['grants'] = {'operator': {repository_id: ['operator']}}
            from lib.axiom_runtime.contracts import principal_key
            actor = principal_key(config['oidc']['issuer'], 'operator')
            payload = {'content_base64': base64.b64encode(b'actual evidence bytes').decode(),
                       'metadata': {'revision': 'a' * 40, 'run_id': '1'}}
            frozen = application.prepare_submission('intake_evidence', repository_id, payload)
            job = application.jobs.submit('intake_evidence', repository_id, frozen,
                                          idempotency_key='native-roundtrip', actor=actor)
            application.jobs.run_one(application.handlers)
            finished = application.jobs.get(job['id'])
            self.assertEqual(finished['state'], 'succeeded')
            reopened = create_runtime(config)
            stored = reopened.jobs.get(job['id'])
            content, receipt = reopened.evidence.get(repository_id, stored['result']['id'])
            self.assertEqual(content, b'actual evidence bytes')
            self.assertEqual(receipt['verification']['provenance'], 'unverified')

    def test_removed_operator_grant_blocks_already_queued_work(self):
        from lib.axiom_runtime.contracts import principal_key, repository_identity
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = self.config(root)
            config['repositories'] = [{'provider': 'github', 'instance': 'https://github.com',
                                       'native_id': '42', 'path': 'owner/project'}]
            repository_id = repository_identity(config['repositories'][0])[0]
            config['oidc']['grants'] = {'operator': {repository_id: ['operator']}}
            path = root / 'runtime.json'
            path.write_text(json.dumps(config)); path.chmod(0o600)
            app = create_runtime(load_config(path))
            actor = principal_key(config['oidc']['issuer'], 'operator')
            payload = {'content_base64': base64.b64encode(b'not to be imported').decode(), 'metadata': {}}
            job = app.jobs.submit('intake_evidence', repository_id, payload,
                                  idempotency_key='revoked-before-execution', actor=actor)
            config['oidc']['grants'] = {}
            path.write_text(json.dumps(config))
            app.jobs.run_one(app.handlers)
            terminal = app.jobs.get(job['id'])
            self.assertEqual(terminal['state'], 'failed')
            self.assertEqual(terminal['error'], 'operator_authority_revoked')
            self.assertEqual(app.evidence.list(repository_id), [])

    def test_configured_pq_trust_verifies_signed_intake_without_asserting_provenance(self):
        import hashlib
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner
        from lib.axiom_runtime.packaging import load_trust_registry
        from lib.axiom_runtime.contracts import principal_key, repository_identity
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = self.config(root)
            config['repositories'] = [{'provider': 'github', 'instance': 'https://github.com',
                                       'native_id': '42', 'path': 'owner/project'}]
            repo = repository_identity(config['repositories'][0])[0]
            config['oidc']['grants'] = {'operator': {repo: ['operator']}}
            key = MLDSA65PrivateKey.generate()
            private, public = root / 'private.pem', root / 'public.pem'
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            private.chmod(0o600)
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
            registry = root / 'trust.json'
            registry.write_text(json.dumps({'schema_version': 1, 'keys': [{'key_id': 'evidence',
                'public_key_path': str(public), 'not_before': '2020-01-01T00:00:00Z',
                'not_after': '2100-01-01T00:00:00Z', 'revoked': False,
                'public_key_sha512': hashlib.sha512(public.read_bytes()).hexdigest()}]}))
            config['evidence_trust_registry'] = str(registry)
            content, metadata = b'signed evidence content', {'revision': 'a' * 40}
            signature = CryptographySigner(load_trust_registry(registry)).sign(content,
                {'repository_id': repo, 'metadata': metadata}, key_id='evidence', private_key_path=private)
            app = create_runtime(config)
            payload = {'content_base64': base64.b64encode(content).decode(), 'metadata': metadata, 'signature': signature}
            frozen = app.prepare_submission('intake_evidence', repo, payload)
            job = app.jobs.submit('intake_evidence', repo, frozen, idempotency_key='signed',
                                  actor=principal_key(config['oidc']['issuer'], 'operator'))
            app.jobs.run_one(app.handlers)
            result = app.jobs.get(job['id'])
            self.assertEqual(result['state'], 'succeeded')
            self.assertEqual(result['result']['verification']['signature'], 'verified')
            self.assertEqual(result['result']['verification']['provenance'], 'not_established')
            trust = json.loads(registry.read_text())
            trust['keys'][0]['revoked'] = True
            registry.write_text(json.dumps(trust))
            current = app.evidence.get(repo, result['result']['id'])[1]
            self.assertEqual(current['verification']['signature'], 'invalid')


if __name__ == '__main__':
    unittest.main()
