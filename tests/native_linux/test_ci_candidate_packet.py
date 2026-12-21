"""SYN actual Git/ML-DSA RC transport; no install, provider or private production key."""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch
import zipfile

import test_candidate as candidate_fixture

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ci_candidate_plan', ROOT / 'scripts/ci/axiom_test_plan.py')
ci = importlib.util.module_from_spec(spec); spec.loader.exec_module(ci)


class ActualCandidatePacketTests(unittest.TestCase):
    def setUp(self):
        self.f = candidate_fixture.NativeCandidateAdmission(methodName='runTest')
        self.f.setUp(); self.addCleanup(self.f.doCleanups)
        reader = self.f.source / 'scripts/lib/axiom_runtime/permissions.py'
        reader.parent.mkdir(parents=True)
        reader.write_bytes((ROOT / reader.relative_to(self.f.source)).read_bytes())
        self.reader_digest = hashlib.sha256(reader.read_bytes()).hexdigest()
        key = self.f.source / 'config/test-public.pub'; key.parent.mkdir()
        key.write_bytes(self.f.public.read_bytes())
        profile = json.loads(self.f.registry_path.read_text())
        profile['keys'][0]['public_key_path'] = 'config/test-public.pub'
        self.profile = 'config/test-public-trust.json'
        (self.f.source / self.profile).write_text(json.dumps(profile))
        for path in (reader, key, self.f.source / self.profile):
            path.chmod(0o644)
        self.f.git('add', '.'); self.f.commit('SYNTHETIC reviewed public root profile')
        self.source = self.f.git('rev-parse', 'HEAD').decode().strip()
        self.original = self.f.root / 'selected-RC.tar.gz'
        self.package = self.f.build(self.original)
        self.f.private.unlink()  # Neither sender admission nor receiver may resign.
        self.digest = hashlib.sha256(self.original.read_bytes()).hexdigest()
        self.zip = self.f.root / 'provider.zip'
        with zipfile.ZipFile(self.zip, 'w') as archive:
            archive.writestr('candidate.tar.gz', self.original.read_bytes())
        self.metadata = self.f.root / 'provider.json'
        self.metadata.write_text(json.dumps({'id': 17, 'expired': False, 'workflow_run': {'head_sha': self.source}}))
        self.environment = patch.dict(os.environ, {'GITHUB_RUN_ID': '1234', 'CANDIDATE_ARTIFACT_ID': '17',
            'CANDIDATE_ZIP': str(self.zip), 'CANDIDATE_METADATA': str(self.metadata)})
        self.environment.start(); self.addCleanup(self.environment.stop)
        (self.f.root / 'sender').mkdir(); (self.f.root / 'receiver').mkdir()
        self.sender = self.f.root / 'sender/packet'; self.receiver = self.f.root / 'receiver/packet'

    expected_profile = {'ubuntu_version': '24.04', 'architecture': 'x86_64'}

    def install_summary(self, binding):
        return {'status': 'passed', 'package_mode': 'supplied_candidate', 'signature_verified': True,
            'release_id': binding['release_id'], 'archive_sha512': binding['archive_sha512'],
            'source_revision': self.source,
            'qualified_source_tree': self.f.git('rev-parse', 'HEAD^{tree}').decode().strip(),
            'expected_profile': self.expected_profile, **self.expected_profile,
            'checks': {'installed-private-configuration-acl': {'passed': True, 'reader_sha256': self.reader_digest,
                'cases': ['reader', 'masked-user', 'extra-user', 'owning-group', 'named-group']},
                **{name: {'passed': True} for name in ('native-https-tls13-and-refusals',
                'authenticated-worker-evidence', 'staged-tls-keeps-active-material',
                'restart-durable-state-and-idempotency', 'tamper-rejected', 'package-inputs-preserved')}}}

    def prepare(self):
        return ci.candidate_packet(self.f.source, self.sender, self.source, self.digest, self.profile)

    def receive(self):
        return ci.candidate_packet(self.f.source, self.receiver, self.source, self.digest, self.profile, received=True)

    def copy_packet(self):
        shutil.copytree(self.sender, self.receiver)

    def test_actual_signed_bytes_independent_git_roots_and_same_run_survive_transfer(self):
        before = self.original.read_bytes()
        binding, registry = self.prepare()
        self.assertTrue(binding['signature_verified'])
        self.assertFalse(binding['installed_artifact_qualified'] or binding['release_authorized'])
        self.assertEqual(binding['release_id'], self.package['release_id'])
        self.assertEqual(json.loads(registry.read_text())['keys'][0]['public_key_path'],
                         str(self.f.source / 'config/test-public.pub'))
        self.copy_packet(); received, _ = self.receive()
        self.assertEqual(received, binding)
        self.assertEqual((self.receiver / 'candidate.tar.gz').read_bytes(), before)
        self.assertEqual(self.original.read_bytes(), before)

    def test_matching_hash_of_unsigned_nonarchive_is_not_a_release_admission(self):
        raw = b'SYNTHETIC invalid TAR with a perfectly matching digest'
        with zipfile.ZipFile(self.zip, 'w') as archive: archive.writestr('candidate.tar.gz', raw)
        with self.assertRaises(ValueError):
            ci.candidate_packet(self.f.source, self.sender, self.source, hashlib.sha256(raw).hexdigest(), self.profile)
        self.assertFalse((self.sender / 'binding.json').exists())

    def test_received_packet_cannot_supply_trust_or_borrow_another_run(self):
        self.prepare(); self.copy_packet()
        (self.receiver / 'trust.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'exact_candidate_packet_required'): self.receive()
        (self.receiver / 'trust.json').unlink()
        with patch.dict(os.environ, {'GITHUB_RUN_ID': 'other-run'}):
            with self.assertRaises(ValueError): self.receive()

    def test_changed_reviewed_profile_or_public_key_refuses(self):
        key = self.f.source / 'config/test-public.pub'; key.write_bytes(key.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'differs_from_checked_source'): self.prepare()
        self.assertFalse(self.sender.exists())

    def test_results_require_actual_matching_install_and_update_summary(self):
        binding, _ = self.prepare()
        summary = self.f.root / 'installed.json'
        summary.write_text(json.dumps(self.install_summary(binding)))
        result = ci.candidate_result(self.sender, summary, 'install', self.source, self.digest, root=self.f.source, expected_profile=self.expected_profile)
        self.assertTrue(result['installation_qualified'] and result['installed_artifact_qualified'])
        summary.write_text(json.dumps({'status': 'passed', 'packages': {'B': {'release_id': binding['release_id'],
                                                         'archive_sha512': binding['archive_sha512']}}}))
        self.assertTrue(ci.candidate_result(self.sender, summary, 'update', self.source, self.digest, root=self.f.source, expected_profile=self.expected_profile)['update_qualified'])
        mismatched = self.install_summary(binding)
        mismatched['archive_sha512'] = '0' * 128
        summary.write_text(json.dumps(mismatched))
        with self.assertRaisesRegex(ValueError, 'summary_mismatch'):
            ci.candidate_result(self.sender, summary, 'install', self.source, self.digest, root=self.f.source, expected_profile=self.expected_profile)

    def test_missing_partial_or_foreign_installed_acl_evidence_refuses(self):
        binding, _ = self.prepare()
        summary = self.f.root / 'incomplete-acl.json'
        for field, value in [(None, None), ('passed', 1), ('passed', False),
                             ('reader_sha256', '0'*64), ('cases', ['reader', 'masked-user'])]:
            record = self.install_summary(binding)
            acl = record['checks'].pop('installed-private-configuration-acl')
            if field:
                acl[field] = value
                record['checks']['installed-private-configuration-acl'] = acl
            summary.write_text(json.dumps(record))
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, 'operating_checks'):
                ci.candidate_result(self.sender, summary, 'install', self.source, self.digest,
                                    root=self.f.source, expected_profile=self.expected_profile)

    def test_failed_or_rebuilt_summary_cannot_be_a_supplied_rc_success(self):
        binding, _ = self.prepare()
        summary = self.f.root / 'not-qualified.json'
        record = self.install_summary(binding)
        for field, value in [('status', 'failed'), ('package_mode', 'synthetic_build'), ('signature_verified', False)]:
            bad = deepcopy(record); bad[field] = value
            summary.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                ci.candidate_result(self.sender, summary, 'install', self.source, self.digest, root=self.f.source, expected_profile=self.expected_profile)

    def test_each_installation_requires_current_source_actual_profile_and_complete_checks(self):
        binding, _ = self.prepare()
        summary = self.f.root / 'foreign-profile.json'
        for field, value in [('source_revision', '0'*40), ('qualified_source_tree', '0'*40),
                ('expected_profile', {'ubuntu_version': '26.04', 'architecture': 'aarch64'}),
                ('ubuntu_version', '26.04'), ('architecture', 'aarch64'), ('checks', {})]:
            record = self.install_summary(binding); record[field] = value
            summary.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'source_profile_or_operating'):
                ci.candidate_result(self.sender, summary, 'install', self.source, self.digest,
                                    root=self.f.source, expected_profile=self.expected_profile)
