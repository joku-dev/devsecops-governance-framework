"""Synthetic source identities/signers; real Git blobs and signed package reads.

Factories are private resolver ports. Tests supply explicit SYNTHETIC resolver
identities; they do not establish production origin authority or change Trust.
The retained6d inventory test reads actual historical files, without rewriting
or normalizing them. No database or provider calls are needed.
"""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lib.axiom_runtime import assurance_history_sources as sources
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled
import test_axiom_runtime_packaging as package_fixture

ROOT = Path(__file__).resolve().parents[2]
PINNED = '6d9cddc329e523d747b5a91472bf9cba0cf3609f'
RESULT = 'status/results/synthetic/reported.json'
README = 'status/typed-evidence-results/README.md'


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL)


def identity(root, revision, source_id='synthetic-history'):
    return encoded({'kind': 'git', 'source_id': source_id, 'revision': revision,
        'tree': git(root, 'rev-parse', revision + '^{tree}').decode().strip(),
        'origin_reference': 'synthetic:test-origin'})


class AssuranceHistorySourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.repo = self.folder / 'source'
        self.repo.mkdir()
        git(self.repo, 'init', '-q')
        self.write(RESULT, b'{"synthetic":true}')
        self.write(README, b'SYNTHETIC auxiliary; not a result\n')
        self.revision = self.commit()

    def write(self, name, raw):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(0o644)
        return path

    def commit(self):
        git(self.repo, 'add', '-A')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Synthetic fixture',
            '-c', 'user.email=synthetic@example.invalid', 'commit', '-qm', 'SYNTHETIC history fixture')
        return git(self.repo, 'rev-parse', 'HEAD').decode().strip()

    def source(self, revision=None, **kwargs):
        revision = revision or self.revision
        return sources.git_snapshot(self.repo, revision, source_id='synthetic-history',
            authenticated_identity=identity(self.repo, revision), **kwargs)

    def assert_refused(self, operation):
        with self.assertRaises(RuntimeFault) as raised:
            operation()
        self.assertTrue(raised.exception.code.startswith('assurance_history_source_'))

    def test_pinned_git_capture_ignores_modified_worktree_untracked_files_and_later_head(self):
        source = self.source()
        original = sources.capture_legacy_source(source)
        self.write(RESULT, b'{"changed":true}')
        self.write('status/results/untracked.json', b'{"new":true}')
        self.assertEqual(sources.capture_legacy_source(source), original)
        later = self.commit()
        self.assertNotEqual(later, self.revision)
        self.assertEqual(sources.capture_legacy_source(source), original)
        self.assertNotEqual(sources.capture_legacy_source(self.source(later)), original)
        self.assertEqual(original.files[0].raw, b'{"synthetic":true}')
        self.assertTrue(original.inventory_complete)
        self.assertFalse(original.replay_context_complete)
        self.assertEqual(original.files[0].gaps, ('missing_trust', 'missing_replay_context'))
        self.assertEqual(original.files[1].classification, 'auxiliary')
        self.assertEqual(original.files[1].gaps, ())
        self.assertNotIn(str(self.repo).encode(), original.descriptor)
        with self.assertRaises(FrozenInstanceError):
            source.revision = later
        with self.assertRaises(FrozenInstanceError):
            original.files[0].raw = b'changed'

    def test_actual_retained89_json_and_one_readme_preserve64_trust_and25_opaque(self):
        snapshot = sources.git_snapshot(ROOT, PINNED, source_id='retained-6d-history',
            authenticated_identity=identity(ROOT, PINNED, 'retained-6d-history'))
        result = sources.capture_legacy_source(snapshot)
        names = git(ROOT, 'ls-tree', '-r', '--name-only', PINNED, '--', *sources.ROOTS).decode().splitlines()
        self.assertEqual([x.path for x in result.files], sorted(names))
        self.assertEqual(len(result.files), 90)
        self.assertEqual(sum(f.path.endswith('.json') for f in result.files), 89)
        self.assertEqual(sum(f.classification == 'trust_record' for f in result.files), 64)
        self.assertEqual(sum(f.classification == 'opaque_pretrust' for f in result.files), 25)
        for member in result.files:
            with self.subTest(path=member.path):
                original = git(ROOT, 'show', PINNED + ':' + member.path)
                self.assertEqual(member.raw, original)
                if member.trust_payload is not None:
                    self.assertEqual(json.loads(member.trust_payload), json.loads(original)['trust'])
                elif member.classification == 'opaque_pretrust':
                    self.assertEqual(member.gaps, ('missing_trust', 'missing_replay_context'))
        self.assertTrue(result.inventory_complete)
        self.assertFalse(result.replay_context_complete)
        self.assertEqual(result.frontier_digest, hashlib.sha256(result.descriptor).hexdigest())

    def test_actual_git_mode_is_retained_and_changes_frontier_even_when_body_is_equal(self):
        first = sources.capture_legacy_source(self.source())
        (self.repo / RESULT).chmod(0o755)
        changed = self.commit()
        second = sources.capture_legacy_source(self.source(changed))
        self.assertEqual(first.files[0].raw, second.files[0].raw)
        self.assertEqual(json.loads(first.descriptor)['files'][0]['mode'], 0o644)
        self.assertEqual(json.loads(second.descriptor)['files'][0]['mode'], 0o755)
        self.assertNotEqual(first.frontier_digest, second.frontier_digest)

    def test_plain_typed_snapshot_or_replaced_inventory_is_not_factory_capability(self):
        source = self.source()
        counterfeit = sources.SourceSnapshot(source.source_id, source.profile, source.revision,
            source.immutable_identity, source.inventory, source.reader, source.complete_roots)
        self.assert_refused(lambda: sources.capture_legacy_source(counterfeit))
        self.assert_refused(lambda: sources.capture_legacy_source(replace(source, inventory=())))

    def test_git_symbolic_revision_wrong_tree_unsafe_or_extra_identity_are_refused(self):
        self.assert_refused(lambda: sources.git_snapshot(self.repo, 'HEAD', source_id='synthetic-history',
            authenticated_identity=identity(self.repo, self.revision)))
        good = json.loads(identity(self.repo, self.revision))
        for change in ({'tree': '0' * 40}, {'source_id': 'other'}, {'revision': '0' * 40},
                       {'origin_reference': 'https://user:secret@example.invalid'}, {'private_path': '/tmp/private'}):
            with self.subTest(change=tuple(change)):
                value = {**good, **change}
                self.assert_refused(lambda: sources.git_snapshot(self.repo, self.revision,
                    source_id='synthetic-history', authenticated_identity=encoded(value)))

    def test_strict_json_malformed_trust_and_unexpected_member_kinds_refuse(self):
        cases = [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}', b'\xff', b'[]',
                 b'{"trust":null}', b'{"trust":{"effective_level":"attested"}}',
                 b'{"a":' + b'[' * 66 + b'0' + b']' * 66 + b'}']
        for index, raw in enumerate(cases):
            with self.subTest(case=index):
                self.write(RESULT, raw)
                revision = self.commit()
                source = self.source(revision)
                self.assert_refused(lambda: sources.capture_legacy_source(source))
        self.write('status/architecture-results/unexplained.txt', b'not approved auxiliary')
        revision = self.commit()
        self.assert_refused(lambda: self.source(revision))

    def test_git_symlink_member_and_root_refuse_instead_of_empty_or_followed_capture(self):
        member = self.repo / 'status/results/link.json'
        member.symlink_to(RESULT)
        revision = self.commit()
        self.assert_refused(lambda: self.source(revision))
        member.unlink()
        shutil.rmtree(self.repo / 'status/results')
        (self.repo / 'status/results').symlink_to(self.repo / 'status/typed-evidence-results')
        revision = self.commit()
        self.assert_refused(lambda: self.source(revision))

    def test_actual_oversize_blob_and_inventory_boundaries_refuse_without_truncation(self):
        self.write(RESULT, b' ' * (sources.MAX_FILE_BYTES + 1))
        revision = self.commit()
        self.assert_refused(lambda: self.source(revision))
        one = sources.SourceFile('status/results/0.json', 0, hashlib.sha256(b'').hexdigest(),
            hashlib.sha512(b'').hexdigest(), 'devsecops', 0o644)
        self.assert_refused(lambda: sources._inventory(tuple(replace(one,
            path='status/results/' + str(n) + '.json') for n in range(sources.MAX_FILES + 1))))
        big = replace(one, size=sources.MAX_FILE_BYTES)
        self.assert_refused(lambda: sources._inventory(tuple(replace(big,
            path='status/results/' + str(n) + '.json') for n in range(65))))
        self.assert_refused(lambda: sources._inventory((one, one)))
        self.assert_refused(lambda: sources._inventory((replace(one, path='status/results/../outside.json'),)))

    def test_proven_empty_pinned_tree_distinct_from_unreadable_source_and_cancelled_capture(self):
        shutil.rmtree(self.repo / 'status')
        revision = self.commit()
        empty = sources.capture_legacy_source(self.source(revision))
        self.assertEqual(empty.files, ())
        self.assertTrue(empty.inventory_complete)
        source = self.source()
        with self.assertRaises(JobCancelled):
            sources.capture_legacy_source(source, check=lambda: True)
        removed = self.folder / 'removed-repository'
        self.repo.rename(removed)
        self.assert_refused(lambda: sources.capture_legacy_source(source))

    def package(self, *, payload_path=RESULT):
        fixture = package_fixture.RuntimePackagingTests(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        if payload_path is not None:
            path = fixture.source / payload_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'{"synthetic":true}')
        fixture.git('add', '.')
        built = fixture.build()
        root = fixture.root / 'installed'
        package_fixture.extract_package(fixture.archive, root, fixture.registry)
        # Actual ML-DSA verification using the separately generated fixture
        # trust registry occurs before the private resolver constructs a port.
        verified = package_fixture.verify_installed(root, fixture.registry,
            expected_release_id=built['release_id'])
        raw = (root / sources.packaging.MANIFEST_NAME).read_bytes()
        manifest = json.loads(raw)
        revision = manifest['source']['revision']
        context = encoded({'kind': 'installed-package', 'source_id': 'synthetic-package',
            'revision': revision, 'release_id': verified['release_id'],
            'manifest_sha512': hashlib.sha512(raw).hexdigest(), 'origin_reference': 'synthetic:publisher-1'})
        return fixture, root, manifest, revision, context

    def package_source(self, root, manifest, revision, context):
        return sources.package_snapshot(root, source_id='synthetic-package', revision=revision,
            authenticated_identity=context, manifest=manifest['files'])

    def test_actual_signed_package_complete_manifest_positive_and_original_trust_preservation(self):
        fixture, root, manifest, revision, context = self.package()
        before = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in root.rglob('*') if p.is_file()}
        source = self.package_source(root, manifest, revision, context)
        result = sources.capture_legacy_source(source)
        self.assertEqual(len(result.files), 1)
        self.assertEqual(result.files[0].raw, b'{"synthetic":true}')
        self.assertTrue(result.inventory_complete)
        self.assertFalse(result.replay_context_complete)
        self.assertNotIn(str(root).encode(), result.descriptor)
        self.assertEqual(before, {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in root.rglob('*') if p.is_file()})
        self.assertEqual(package_fixture.verify_installed(root, fixture.registry)['release_id'],
                         json.loads(context)['release_id'])

    def test_signed_package_history_root_files_refuse_but_absent_roots_are_complete_empty(self):
        # Every candidate is a genuinely signed, installed and independently
        # ML-DSA-verified synthetic package before the source factory runs.
        for blocked in ('status', *sources.ROOTS):
            with self.subTest(blocked_path=blocked):
                fixture, root, manifest, revision, context = self.package(payload_path=blocked)
                self.assertTrue((root / blocked).is_file())
                self.assertEqual(package_fixture.verify_installed(root, fixture.registry)['release_id'],
                                 json.loads(context)['release_id'])
                with self.assertRaises(RuntimeFault) as raised:
                    self.package_source(root, manifest, revision, context)
                self.assertEqual(raised.exception.code, 'assurance_history_source_package_root_not_directory')
        fixture, root, manifest, revision, context = self.package(payload_path=None)
        self.assertFalse((root / 'status').exists())
        result = sources.capture_legacy_source(self.package_source(root, manifest, revision, context))
        self.assertEqual(result.files, ())
        self.assertTrue(result.inventory_complete)
        self.assertTrue(result.replay_context_complete)
        self.assertEqual(package_fixture.verify_installed(root, fixture.registry)['release_id'],
                         json.loads(context)['release_id'])

    def test_package_omission_extra_missing_symlink_mode_and_nonhistory_drift_refuse(self):
        fixture, root, manifest, revision, context = self.package()
        source = self.package_source(root, manifest, revision, context)
        omitted = deepcopy(manifest)
        omitted['files'] = [row for row in omitted['files'] if row['path'] != RESULT]
        self.assert_refused(lambda: self.package_source(root, omitted, revision, context))
        extra = root / 'extra.json'
        extra.write_bytes(b'{}')
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        extra.unlink()
        payload = root / RESULT
        raw = payload.read_bytes()
        payload.unlink()
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        payload.symlink_to(root / 'model/example.json')
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        payload.unlink()
        payload.write_bytes(raw)
        payload.chmod(0o755)
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        payload.chmod(0o644)
        other = root / 'model/example.json'
        other.write_bytes(b'{"report_only":false}')
        self.assert_refused(lambda: sources.capture_legacy_source(source))

    def test_package_metadata_drift_wrong_full_identity_and_duplicate_manifest_refuse(self):
        fixture, root, manifest, revision, context = self.package()
        source = self.package_source(root, manifest, revision, context)
        duplicate = deepcopy(manifest)
        duplicate['files'].append(duplicate['files'][0])
        self.assert_refused(lambda: self.package_source(root, duplicate, revision, context))
        wrong = json.loads(context)
        wrong['manifest_sha512'] = '0' * 128
        self.assert_refused(lambda: self.package_source(root, manifest, revision, encoded(wrong)))
        wrong_revision = json.loads(context)
        wrong_revision['revision'] = '0' * 40
        self.assert_refused(lambda: self.package_source(root, manifest, '0' * 40, encoded(wrong_revision)))
        sidecar = root / sources.packaging.SIGNATURE_NAME
        sidecar.write_bytes(sidecar.read_bytes() + b'\n')
        self.assert_refused(lambda: sources.capture_legacy_source(source))

    def test_package_history_subset_limits_precede_any_payload_buffering(self):
        fixture, root, manifest, revision, context = self.package()
        original = next(row for row in manifest['files'] if row['path'] == RESULT)
        cases = ([{**original, 'size': sources.MAX_FILE_BYTES + 1}],
            [{**original, 'path': 'status/results/' + str(n) + '.json', 'size': sources.MAX_FILE_BYTES}
             for n in range(65)],
            [{**original, 'path': 'status/results/' + str(n) + '.json', 'size': 0}
             for n in range(sources.MAX_FILES + 1)])
        for rows in cases:
            with self.subTest(members=len(rows)):
                # Deliberately invalid supplied manifest rows test the bounded
                # preflight. No claimed authentication or successful capture.
                with self.assertRaises(RuntimeFault) as raised:
                    sources.package_snapshot(root, source_id='synthetic-package', revision=revision,
                        authenticated_identity=context, manifest=rows)
                self.assertEqual(raised.exception.code, 'assurance_history_source_inventory_limit')

    def test_package_directory_link_special_file_unreadability_and_payload_bounds_refuse(self):
        fixture, root, manifest, revision, context = self.package()
        source = self.package_source(root, manifest, revision, context)
        target = root / 'status/results'
        moved = fixture.root / 'moved-results'
        target.rename(moved)
        target.symlink_to(moved, target_is_directory=True)
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        target.unlink()
        moved.rename(target)
        special = root / 'special'
        os.mkfifo(special)
        self.assert_refused(lambda: sources.capture_legacy_source(source))
        special.unlink()
        payload = root / RESULT
        payload.chmod(0o000)
        try:
            self.assert_refused(lambda: sources.capture_legacy_source(source))
        finally:
            payload.chmod(0o644)
        payload.write_bytes(b' ' * (sources.MAX_FILE_BYTES + 1))
        self.assert_refused(lambda: sources.capture_legacy_source(source))


if __name__ == '__main__':
    unittest.main()
