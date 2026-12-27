"""Real Git/ML-DSA candidate admission; no root, install, provider or network use."""
import contextlib
import base64
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('native_linux_candidate', ROOT/'tests/native_linux/qualify.py')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


class CandidateArguments(unittest.TestCase):
    base = ['--disposable-machine-id', 'SYNTHETIC-only', '--expected-ubuntu-version', '24.04',
            '--expected-architecture', 'x86_64', '--ansible-playbook', '/SYNTHETIC/ansible',
            '--web-dist', '/SYNTHETIC/web', '--output', '/SYNTHETIC/result.json']
    candidate = ['--candidate-archive', '/SYNTHETIC/archive.tar.gz',
                 '--candidate-archive-sha512', 'a'*128,
                 '--candidate-trust-registry', '/SYNTHETIC/independent-trust.json']

    def test_default_and_complete_candidate_requests_parse(self):
        self.assertIsNone(native.arguments(self.base).candidate_archive)
        args = native.arguments(self.base+self.candidate)
        self.assertEqual(args.candidate_archive, Path('/SYNTHETIC/archive.tar.gz'))
        self.assertEqual(args.candidate_archive_sha512, 'a'*128)

    def test_every_partial_group_and_invalid_digest_refuses_before_host_inspection(self):
        for flags in (self.candidate[:2], self.candidate[2:4], self.candidate[4:],
                      self.candidate[:4], self.candidate[2:], self.candidate[:2]+self.candidate[4:]):
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                native.arguments(self.base+flags)
        for digest in ('', 'A'*128, 'a'*127, 'refs/heads/main'):
            flags = self.candidate.copy(); flags[3] = digest
            with self.subTest(digest=digest), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                native.arguments(self.base+flags)


class NativeCandidateAdmission(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import CryptographySigner
        from lib.axiom_runtime.packaging import load_trust_registry
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); self.source = self.root/'source'; self.source.mkdir()
        self.files = {'scripts/axiom_runtime.py': b"print('SYNTHETIC candidate')\n",
            'services/control-center-api/requirements-runtime.lock': b'# SYNTHETIC locked fixture\n',
            'model/example.json': b'{"SYNTHETIC":true}\n'}
        for name, raw in self.files.items():
            path = self.source/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(raw)
            path.chmod(0o644)
        (self.source/'scripts/axiom_runtime.py').chmod(0o755)
        self.git('init', '--template=', '-q'); self.git('add', '.')
        self.commit('SYNTHETIC clean source')
        self.web = self.root/'web-build'; self.web.mkdir()
        (self.web/'index.html').write_bytes(b'<html>SYNTHETIC build</html>')
        (self.web/'index.html').chmod(0o644)
        self.work = self.root/'qualifier-work'; self.work.mkdir()
        self.private, self.public = self.root/'test.private.pem', self.root/'test.public.pem'
        key = MLDSA65PrivateKey.generate()
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); self.private.chmod(0o600)
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        self.registry_path = self.root/'independent-trust.json'
        self.registry_path.write_text(json.dumps({'schema_version': 1, 'keys': [{'key_id': 'SYNTHETIC-only',
            'public_key_path': str(self.public), 'public_key_sha512': hashlib.sha512(self.public.read_bytes()).hexdigest(),
            'not_before': '2020-01-01T00:00:00Z', 'not_after': '2100-01-01T00:00:00Z', 'revoked': False}]}))
        self.registry = load_trust_registry(self.registry_path); self.signer = CryptographySigner(self.registry)
        self.archive = self.root/'caller-candidate.tar.gz'
        self.built = self.build(self.archive)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.source), *args], stderr=subprocess.DEVNULL)

    def commit(self, message):
        self.git('-c', 'user.name=SYNTHETIC CI fixture', '-c', 'user.email=fixture@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', message)

    def build(self, path, **kwargs):
        from lib.axiom_runtime.packaging import build_package
        return build_package(self.source, path, signer=self.signer, key_id='SYNTHETIC-only',
                             private_key_path=self.private, web_dist=self.web, **kwargs)

    def admit(self, archive=None, expected=None, registry=None):
        return native.admit_native_archive(self.source, archive or self.archive,
            expected or self.built['archive_sha512'], registry or self.registry_path, self.web)

    def test_supplied_archive_is_verified_reused_without_build_or_private_key_and_preserved(self):
        before = native.input_fingerprint(self.archive)
        self.private.unlink()  # Admission must need only the independently selected public anchor.
        args = SimpleNamespace(candidate_archive=self.archive, candidate_archive_sha512=self.built['archive_sha512'],
                               candidate_trust_registry=self.registry_path, web_dist=self.web)
        archive, registry, _, package, inputs = native.select_native_archive(args, self.work, self.source)
        self.assertEqual((archive, registry), (self.archive, self.registry_path))
        self.assertEqual(package['release_id'], self.built['release_id'])
        self.assertEqual(package['signature']['signature'], 'verified')
        self.assertEqual(package['qualified_source_tree'], self.git('rev-parse', 'HEAD^{tree}').decode().strip())
        self.assertEqual(list(self.work.iterdir()), [])
        native.require_inputs_unchanged(inputs)
        self.assertEqual(native.input_fingerprint(self.archive), before)

    def test_default_mode_still_builds_actual_test_signed_package(self):
        args = SimpleNamespace(candidate_archive=None, web_dist=self.web)
        archive, registry, _, package, inputs = native.select_native_archive(args, self.work, self.source)
        self.assertEqual(archive, self.work/'candidate.tar.gz')
        self.assertEqual(registry, self.work/'trust.json')
        self.assertTrue((self.work/'publisher-TEST.private.pem').is_file())
        self.assertEqual(package['signature']['signature'], 'verified')
        native.require_inputs_unchanged(inputs)

    def test_missing_modified_wrong_digest_or_untrusted_archive_refuses_without_output(self):
        with self.assertRaisesRegex(ValueError, 'regular_input_required'):
            self.admit(archive=self.root/'missing.tar.gz')
        with self.assertRaisesRegex(ValueError, 'digest_mismatch'):
            self.admit(expected='0'*128)
        data = json.loads(self.registry_path.read_text()); data['keys'][0]['revoked'] = True
        untrusted = self.root/'revoked-trust.json'; untrusted.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'revoked'):
            self.admit(registry=untrusted)
        self.archive.write_bytes(self.archive.read_bytes()+b'SYNTHETIC tamper')
        with self.assertRaisesRegex(ValueError, 'digest_mismatch'):
            self.admit()
        self.assertEqual(list(self.work.iterdir()), [])

    def test_tampered_signature_refuses_even_with_matching_archive_hash(self):
        changed = self.root/'bad-signature.tar.gz'
        with tarfile.open(self.archive, 'r:gz') as original, tarfile.open(changed, 'w:gz') as output:
            for member in original.getmembers():
                raw = original.extractfile(member).read()
                if member.name == 'SIGNATURE.json':
                    envelope = json.loads(raw)
                    signature = bytearray(base64.b64decode(envelope['signature'])); signature[-1] ^= 1
                    envelope['signature'] = base64.b64encode(signature).decode()
                    raw = json.dumps(envelope).encode(); member.size = len(raw)
                output.addfile(member, io.BytesIO(raw))
        with self.assertRaisesRegex(ValueError, 'signature_invalid'):
            self.admit(changed, hashlib.sha512(changed.read_bytes()).hexdigest())
        self.assertEqual(list(self.work.iterdir()), [])

    def test_validly_signed_same_label_but_foreign_content_or_subset_refuses(self):
        path = self.source/'model/example.json'
        path.write_bytes(b'{"foreign":"signed but not the Git blob"}\n')
        foreign = self.root/'foreign.tar.gz'; built = self.build(foreign)
        path.write_bytes(self.files['model/example.json'])
        self.assertEqual(self.git('status', '--porcelain'), b'')
        with self.assertRaisesRegex(ValueError, 'exact_git_content_required'):
            self.admit(foreign, built['archive_sha512'])
        path.unlink()
        subset = self.root/'subset.tar.gz'; built = self.build(subset)
        path.write_bytes(self.files['model/example.json'])
        with self.assertRaisesRegex(ValueError, 'complete_source_set_required'):
            self.admit(subset, built['archive_sha512'])

    def test_document_review_inputs_are_required_only_for_their_commands(self):
        from lib.axiom_runtime import packaging

        # All fixtures exist in Git. Each command selects only its own inputs.
        commands = packaging.DOCUMENT_REVIEW_INPUTS
        for name in set().union(*commands.values()):
            path = self.source/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'SYNTHETIC review fixture\n')
            path.chmod(0o644)
        self.git('add', '.')
        self.commit('SYNTHETIC fixtures without commands')
        extra = self.root/'extra.tar.gz'
        unexpected = next(iter(commands.values()))[0]
        built = self.build(extra, includes=(unexpected,))
        with self.assertRaisesRegex(ValueError, 'complete_source_set_required'):
            self.admit(extra, built['archive_sha512'])

        for index, command in enumerate(commands):
            with self.subTest(command=command):
                (self.source/command).write_bytes(b'# SYNTHETIC review command\n')
                self.git('add', command)
                self.commit('SYNTHETIC review command')
                archive = self.root/f'review-{index}.tar.gz'
                built = self.build(archive)
                self.admit(archive, built['archive_sha512'])

        # A signed package built by an older selector still lacks required inputs.
        subset = self.root/'missing-review.tar.gz'
        with patch.object(packaging, 'DOCUMENT_REVIEW_INPUTS', {}):
            built = self.build(subset)
        with self.assertRaisesRegex(ValueError, 'complete_source_set_required'):
            self.admit(subset, built['archive_sha512'])

        for state in ('executable', 'missing'):
            with self.subTest(state=state):
                if state == 'executable':
                    (self.source/unexpected).chmod(0o755)
                    self.git('add', '--chmod=+x', unexpected)
                else:
                    self.git('rm', '-q', unexpected)
                self.commit('SYNTHETIC invalid fixture ' + state)
                archive = self.root/f'{state}.tar.gz'
                with patch.object(packaging, 'DOCUMENT_REVIEW_INPUTS', {}):
                    built = self.build(archive)
                with self.assertRaisesRegex(ValueError, 'document_review_input_invalid'):
                    self.admit(archive, built['archive_sha512'])

    def test_foreign_revision_and_dirty_controller_refuse(self):
        path = self.source/'model/example.json'; path.write_bytes(b'{"new":true}\n')
        with self.assertRaisesRegex(ValueError, 'clean_tracked_source_required'):
            self.admit()
        self.git('add', '.'); self.commit('SYNTHETIC successor')
        with self.assertRaisesRegex(ValueError, 'exact_revision_required'):
            self.admit()
        self.assertEqual(list(self.work.iterdir()), [])

    def test_foreign_web_bytes_mode_or_members_refuse(self):
        index = self.web/'index.html'
        original = index.read_bytes(); index.write_bytes(b'<html>foreign</html>')
        with self.assertRaisesRegex(ValueError, 'exact_web_content_required'):
            self.admit()
        index.write_bytes(original); index.chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'exact_web_content_required'):
            self.admit()
        index.chmod(0o644)
        extra = self.web/'extra.js'
        extra.write_bytes(b'SYNTHETIC extra')
        extra.chmod(0o600)
        with self.assertRaisesRegex(ValueError, 'package_source_type_mode_or_size_invalid'):
            self.admit()
        extra.chmod(0o644)
        with self.assertRaisesRegex(ValueError, 'exact_web_set_required'):
            self.admit()

    def test_links_hardlinks_directory_fifo_and_relative_input_refuse_without_blocking(self):
        link = self.root/'linked.tar.gz'; link.symlink_to(self.archive)
        directory = self.root/'directory'; directory.mkdir()
        fifo = self.root/'fifo'; os.mkfifo(fifo)
        for path in (link, directory, fifo, Path('relative.tar.gz')):
            with self.subTest(path=path), self.assertRaises(ValueError):
                native.input_fingerprint(path)
        hardlink = self.root/'hardlink'; os.link(self.archive, hardlink)
        with self.assertRaisesRegex(ValueError, 'regular_bounded_input_required'):
            native.input_fingerprint(self.archive)

    def test_final_preservation_rejects_archive_bytes_mode_or_anchor_change(self):
        _, _, inputs = self.admit()
        self.archive.chmod(0o644)
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            native.require_inputs_unchanged(inputs)
        _, _, inputs = self.admit()
        self.archive.write_bytes(self.archive.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            native.require_inputs_unchanged(inputs)

    def test_final_preservation_rejects_independent_registry_change(self):
        _, _, inputs = self.admit()
        self.registry_path.write_text(self.registry_path.read_text()+'\n')
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            native.require_inputs_unchanged(inputs)

    def test_final_preservation_rejects_public_anchor_change(self):
        _, _, inputs = self.admit()
        self.public.write_bytes(b'SYNTHETIC changed public anchor')
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            native.require_inputs_unchanged(inputs)


if __name__ == '__main__':
    unittest.main()
