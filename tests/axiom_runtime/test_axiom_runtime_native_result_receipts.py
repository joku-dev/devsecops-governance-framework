"""Real encrypted deterministic native slots, not a governance acceptance proof."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from scripts.lib.axiom_runtime.crypto import canonical_bytes
from scripts.lib.axiom_runtime.evidence import EvidenceStore, EvidenceError

PROFILE = 'native-manual-devsecops-l1-intake-v1'
PURPOSE = 'native-manual-record-v1'


class NativeResultReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-native-receipts-')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name) / 'evidence'
        self.store = EvidenceStore(self.root, b'q' * 32); self.addCleanup(self.store.close)
        self.repo = 'opaque-repo-a'; self.key = 'a' * 64
        self.content = b'{"sixteen_decisions":"PRIVATE_NATIVE_CANARY"}'
        self.metadata = {'profile': PROFILE, 'origin': 'native_manual_intake', 'recorded_at': '2026-01-01T00:00:00Z'}

    def put(self, **overrides):
        args = dict(purpose=PURPOSE, key=self.key, content=self.content, metadata=self.metadata)
        args.update(overrides)
        return self.store.put_deterministic(self.repo, **args)

    def receipt_path(self, receipt):
        return self.root / 'receipts' / self.store._repo(self.repo) / (receipt['id'] + '.receipt')

    def test_created_duplicate_reopen_and_conflict_retain_original_bytes_and_time(self):
        created = self.put(); receipt = created['receipt']; path = self.receipt_path(receipt)
        before = path.read_bytes(); duplicate = self.put()
        self.assertEqual(created['outcome'], 'created'); self.assertEqual(duplicate['outcome'], 'duplicate')
        self.assertEqual(duplicate['receipt'], receipt); self.assertEqual(path.read_bytes(), before)
        with EvidenceStore(self.root, b'q' * 32) as reopened:
            same = reopened.put_deterministic(self.repo, purpose=PURPOSE, key=self.key,
                content=self.content, metadata=self.metadata)
            self.assertEqual(same['receipt'], receipt)
        conflict = self.put(content=b'changed sixteen decision result')
        self.assertEqual(conflict['outcome'], 'conflict')
        self.assertEqual(conflict['receipt'], receipt); self.assertEqual(conflict['existing_receipt'], receipt)
        self.assertEqual(path.read_bytes(), before); self.assertEqual(self.store.get(self.repo, receipt['id'])[0], self.content)
        for file in self.root.rglob('*'):
            if file.is_file():
                self.assertNotIn(b'PRIVATE_NATIVE_CANARY', file.read_bytes()); self.assertEqual(file.stat().st_mode & 0o777, 0o600)

    def test_exact_metadata_bool_and_number_difference_is_not_duplicate(self):
        self.put(metadata={**self.metadata, 'decision': True})
        self.assertEqual(self.put(metadata={**self.metadata, 'decision': 1})['outcome'], 'conflict')

    def test_ordinary_put_and_other_receipt_do_not_transfer_authority(self):
        ordinary = self.store.put(self.repo, self.content, self.metadata)
        native = self.put()['receipt']
        self.assertNotEqual(ordinary['id'], native['id'])
        self.assertEqual(native['verification']['provenance'], 'unverified')
        other = self.store.put_deterministic('opaque-repo-b', purpose=PURPOSE, key=self.key,
            content=self.content, metadata=self.metadata)['receipt']
        self.assertNotEqual(native['id'], other['id'])
        self.assertEqual(len(list((self.root / 'blobs').glob('*.blob'))), 1)

    def test_corrupt_receipt_blob_missing_body_and_wrong_key_never_become_conflict(self):
        saved = self.put()['receipt']; path = self.receipt_path(saved); original = path.read_bytes()
        with EvidenceStore(self.root, b'w' * 32) as wrong:
            with self.assertRaisesRegex(EvidenceError, 'authentication_failed'):
                wrong.put_deterministic(self.repo, purpose=PURPOSE, key=self.key, content=b'different', metadata=self.metadata)
        changed = bytearray(original); changed[-1] ^= 1; path.write_bytes(changed)
        with self.assertRaisesRegex(EvidenceError, 'authentication_failed'): self.put(content=b'different')
        path.write_bytes(original)
        blob = self.root / 'blobs' / (saved['content_digest']['value'] + '.blob'); raw = blob.read_bytes()
        blob.unlink()
        with self.assertRaisesRegex(EvidenceError, 'content_missing'): self.put(content=b'different')
        blob.write_bytes(raw); blob.chmod(0o600); bad = bytearray(raw); bad[-1] ^= 1; blob.write_bytes(bad)
        with self.assertRaisesRegex(EvidenceError, 'authentication_failed'): self.put(content=b'different')

    def test_foreign_namespace_and_authenticated_wrong_full_key_are_integrity_errors(self):
        saved = self.put()['receipt']; path = self.receipt_path(saved)
        altered = dict(saved); altered['metadata'] = dict(saved['metadata'])
        altered['metadata']['_deterministic_receipt'] = {**saved['metadata']['_deterministic_receipt'], 'key': 'b' * 64}
        path.write_bytes(self.store._encrypt(canonical_bytes(altered),
            ('AXIOM-RECEIPT-v1:' + self.repo + ':' + saved['id']).encode()))
        with self.assertRaisesRegex(EvidenceError, 'binding_mismatch'): self.put()

    def test_current_cancel_grant_and_claim_checks_happen_outside_filesystem_locks(self):
        def cancelled(): raise RuntimeError('cancelled current operation')
        with self.assertRaisesRegex(RuntimeError, 'cancelled'): self.put(check=cancelled)
        self.assertEqual(list((self.root / 'blobs').glob('*.blob')), [])
        @contextmanager
        def revoked():
            raise RuntimeError('current grant revoked')
            yield
        with self.assertRaisesRegex(RuntimeError, 'grant revoked'): self.put(publish_guard=revoked)
        self.assertEqual(list((self.root / 'blobs').glob('*.blob')), [])

    def test_inventory_drift_before_fence_is_typed_no_hidden_retry_or_write(self):
        @contextmanager
        def guard():
            self.store.put(self.repo, b'unrelated ordinary input', {'origin': 'ordinary'})
            yield
        with self.assertRaisesRegex(EvidenceError, 'state_changed'): self.put(publish_guard=guard)
        expected = self.store._deterministic_id(self.repo, PURPOSE, self.key)
        self.assertFalse((self.root / 'receipts' / self.store._repo(self.repo) / (expected + '.receipt')).exists())

    def test_real_parallel_first_write_has_one_created_slot_and_verified_duplicates(self):
        start = Barrier(4)
        def one(_):
            with EvidenceStore(self.root, b'q' * 32) as store:
                start.wait(timeout=10)
                return store.put_deterministic(self.repo, purpose=PURPOSE, key=self.key,
                    content=self.content, metadata=self.metadata)
        with ThreadPoolExecutor(max_workers=4) as executor: results = list(executor.map(one, range(4)))
        self.assertEqual(sum(r['outcome'] == 'created' for r in results), 1)
        self.assertEqual(sum(r['outcome'] == 'duplicate' for r in results), 3)
        self.assertEqual(len({r['receipt']['id'] for r in results}), 1)
        self.assertEqual(self.store.get(self.repo, results[0]['receipt']['id'])[0], self.content)

    def test_common_name_budget_counts_ordinary_names_and_transient_final_plus_temp(self):
        self.assertEqual(self.store.DETERMINISTIC_NAME_LIMIT, 9000)
        # Reserve4 before STARTED; each later atomic link still needs TWO names.
        with patch.object(self.store, 'DETERMINISTIC_NAME_LIMIT', 5):
            self.put(purpose='native-manual-attempt-v1', key='1' * 64, metadata={**self.metadata, 'phase': 'started'})
            core = self.put(key='2' * 64, metadata=self.core_metadata('2' * 64))['receipt']
            self.put(purpose='native-manual-conflict-v1', key='3' * 64)
            with self.assertRaisesRegex(EvidenceError, 'name_limit'):
                self.finished(core, key='4' * 64, processing='2' * 64)
        self.assertEqual(len(self.store.list(self.repo)), 3)
        receipt_dir = self.root / 'receipts' / self.store._repo(self.repo)
        with patch.object(self.store, 'DETERMINISTIC_NAME_LIMIT', len(list(receipt_dir.iterdir()))):
            with self.assertRaisesRegex(EvidenceError, 'name_limit'): self.put(key='5' * 64)

    def test_metadata_and_native_content_quotas_include_previous_purposes(self):
        self.store.put(self.repo, b'ordinary', {'ordinary': 'x' * 1000})
        with patch.object(self.store, 'DETERMINISTIC_METADATA_LIMIT', 100):
            with self.assertRaisesRegex(EvidenceError, 'metadata_limit'): self.put()
        self.put(content=b'a' * 600)
        with patch.object(self.store, 'DETERMINISTIC_CONTENT_LIMIT', 1000):
            with self.assertRaisesRegex(EvidenceError, 'content_limit'):
                self.put(purpose='native-manual-conflict-v1', key='9' * 64, content=b'b' * 600)

    def test_native_object_caps_fail_before_creating_receipts(self):
        for purpose, cap in self.store.DETERMINISTIC_CAPS.items():
            with self.subTest(purpose=purpose), self.assertRaisesRegex(EvidenceError, 'invalid_input'):
                self.put(purpose=purpose, content=b'x' * (cap + 1))
        self.assertEqual(list((self.root / 'receipts').iterdir()), [])

    def crash_child(self, stage):
        child = os.fork()
        if child == 0:
            store = EvidenceStore(self.root, b'q' * 32)
            original_link = os.link; atomic = EvidenceStore._atomic_write
            def linked(source, destination, **kwargs):
                original_link(source, destination, **kwargs)
                if (stage == 'receipt_alias' and destination.endswith('.receipt')) or (stage == 'blob_alias' and destination.endswith('.blob')):
                    os._exit(23)
            def written(directory, name, content):
                answer = atomic(directory, name, content)
                if stage == 'blob_before_receipt' and name.endswith('.blob'): os._exit(23)
                return answer
            with patch('os.link', side_effect=linked), patch.object(EvidenceStore, '_atomic_write', staticmethod(written)):
                store.put_deterministic(self.repo, purpose=PURPOSE, key=self.key, content=self.content, metadata=self.metadata)
            os._exit(99)
        _, status = os.waitpid(child, 0); self.assertEqual(os.waitstatus_to_exitcode(status), 23)

    def test_real_crash_blob_before_receipt_reuses_authenticated_unauthoritative_body(self):
        self.crash_child('blob_before_receipt')
        self.assertEqual(len(list((self.root / 'blobs').glob('*.blob'))), 1)
        self.assertEqual(self.store.list(self.repo), [])
        result = self.put(); self.assertEqual(result['outcome'], 'created')
        self.assertEqual(self.store.get(self.repo, result['receipt']['id'])[0], self.content)

    def test_real_crash_final_receipt_alias_is_reconciled_only_after_full_authentication(self):
        self.crash_child('receipt_alias')
        receipt_dir = self.root / 'receipts' / self.store._repo(self.repo)
        final = next(receipt_dir.glob('*.receipt')); self.assertEqual(final.stat().st_nlink, 2)
        original = final.read_bytes(); result = self.put()
        self.assertEqual(result['outcome'], 'duplicate'); self.assertEqual(final.read_bytes(), original)
        self.assertEqual(final.stat().st_nlink, 1); self.assertEqual(list(receipt_dir.glob('.*.tmp')), [])
        self.assertEqual(self.store.get(self.repo, result['receipt']['id'])[0], self.content)

    def test_real_crash_expected_blob_alias_is_reconciled_with_its_blob_lock(self):
        self.crash_child('blob_alias'); blob = next((self.root / 'blobs').glob('*.blob'))
        self.assertEqual(blob.stat().st_nlink, 2)
        result = self.put(); self.assertEqual(result['outcome'], 'created')
        self.assertEqual(blob.stat().st_nlink, 1); self.assertEqual(list((self.root / 'blobs').glob('.*.tmp')), [])
        self.assertEqual(self.store.get(self.repo, result['receipt']['id'])[0], self.content)

    def test_unknown_partial_extra_alias_and_corrupt_alias_are_preserved_not_cleaned(self):
        unknown = self.root / 'blobs' / ('.' + '1' * 32 + '.tmp'); unknown.write_bytes(b'incomplete'); unknown.chmod(0o600)
        with self.assertRaisesRegex(EvidenceError, 'partial_present'): self.put()
        self.assertEqual(unknown.read_bytes(), b'incomplete'); unknown.unlink()
        self.crash_child('receipt_alias'); receipt_dir = self.root / 'receipts' / self.store._repo(self.repo)
        final = next(receipt_dir.glob('*.receipt')); extra = receipt_dir / ('.' + '2' * 32 + '.tmp'); os.link(final, extra)
        before = {f.name: f.read_bytes() for f in receipt_dir.iterdir()}
        with self.assertRaisesRegex(EvidenceError, 'unsafe_object|partial_present'): self.put()
        self.assertEqual(before, {f.name: f.read_bytes() for f in receipt_dir.iterdir()})

    def test_shared_wellformed_v1_orphan_is_not_misclassified_as_native_or_deleted(self):
        ordinary = self.store.put('other-opaque-repo', b'foreign ordinary v1 data', {})
        receipt = self.root / 'receipts' / self.store._repo('other-opaque-repo') / (ordinary['id'] + '.receipt'); receipt.unlink()
        blob = self.root / 'blobs' / (ordinary['content_digest']['value'] + '.blob'); before = blob.read_bytes()
        result = self.put(); self.assertEqual(result['outcome'], 'created')
        self.assertEqual(blob.read_bytes(), before)
        self.assertEqual(result['receipt']['verification']['provenance'], 'unverified')

    def test_selected_receipt_symlink_is_rejected_without_target_writes(self):
        saved = self.put()['receipt']; final = self.receipt_path(saved); outside = self.root.parent / 'outside'
        final.rename(outside); before = outside.read_bytes(); final.symlink_to(outside)
        with self.assertRaises((OSError, EvidenceError)): self.put()
        self.assertEqual(outside.read_bytes(), before)

    @staticmethod
    def core_metadata(processing):
        return {'profile': PROFILE, 'classification': 'recorded_manual_result', 'processing_key': processing}

    @staticmethod
    def core_reference(receipt):
        return {'profile': 'axiom-evidence-v1', 'id': receipt['id'],
                'content_digest': dict(receipt['content_digest']),
                'receipt_digest': hashlib.sha512(canonical_bytes({k: v for k, v in receipt.items()
                                                                if k != 'verification'})).hexdigest()}

    def finished(self, core, *, key='f' * 64, processing=None, **overrides):
        metadata = {'profile': PROFILE, 'classification': 'native_manual_attempt',
                    'phase': 'finished', 'processing_key': processing or self.key,
                    'owned_core': self.core_reference(core)}
        return self.put(purpose='native-manual-attempt-v1', key=key,
                        content=b'authenticated finished attempt', metadata={**metadata, **overrides})

    def test_finished_dependency_is_authenticated_once_per_core_outside_publication_guard(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        first = self.finished(core)['receipt']
        self.finished(core, key='1' * 64)
        self.finished(core, key='2' * 64)
        in_guard, core_reads = [], []
        actual = self.store._deterministic_blob
        def observed(directory, digest, size, maximum=None):
            if digest == core['content_digest']:
                core_reads.append(bool(in_guard))
            return actual(directory, digest, size, maximum)
        @contextmanager
        def guard():
            in_guard.append(True)
            try: yield
            finally: in_guard.pop()
        with patch.object(self.store, '_deterministic_blob', side_effect=observed):
            self.put(key='b' * 64, content=b'separate selected bytes', publish_guard=guard)
        self.assertEqual(core_reads, [False])
        with EvidenceStore(self.root, b'q' * 32) as reopened:
            self.assertEqual(reopened.get(self.repo, first['id'])[1]['metadata']['owned_core'], self.core_reference(core))

    def test_incoming_finished_missing_core_is_refused_without_publishing_attempt(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        self.receipt_path(core).unlink()
        with self.assertRaisesRegex(EvidenceError, 'owned_core_missing'): self.finished(core)
        identifier = self.store._deterministic_id(self.repo, 'native-manual-attempt-v1', 'f' * 64)
        self.assertFalse((self.receipt_path(core).parent / (identifier + '.receipt')).exists())
        self.assertFalse(self.receipt_path(core).exists())

    def test_retained_finished_prevents_core_recreation_and_unrelated_native_write(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        self.finished(core); self.receipt_path(core).unlink()
        for arguments in [dict(metadata=self.core_metadata(self.key)), dict(key='b' * 64)]:
            with self.subTest(arguments=arguments), self.assertRaisesRegex(EvidenceError, 'owned_core_missing'):
                self.put(**arguments)
        self.assertFalse(self.receipt_path(core).exists())

    def test_finished_dependency_missing_or_corrupt_blob_is_never_repaired(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']; self.finished(core)
        blob = self.root / 'blobs' / (core['content_digest']['value'] + '.blob'); original = blob.read_bytes()
        blob.unlink()
        with self.assertRaisesRegex(EvidenceError, 'content_missing'): self.put(key='b' * 64)
        blob.write_bytes(original); blob.chmod(0o600)
        changed = bytearray(original); changed[-1] ^= 1; blob.write_bytes(changed)
        with self.assertRaisesRegex(EvidenceError, 'authentication_failed'): self.put(key='b' * 64)
        self.assertEqual(blob.read_bytes(), bytes(changed))

    def test_incoming_owned_core_rejects_malformed_foreign_and_mismatched_full_refs(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']; reference = self.core_reference(core)
        invalid = [None, {**reference, 'id': '0' * 32}, {**reference, 'profile': 'untrusted'},
                   {**reference, 'receipt_digest': '0' * 128},
                   {**reference, 'content_digest': {'algorithm': 'sha512', 'value': '0' * 128}},
                   {**reference, 'extra': True}]
        for value in invalid:
            with self.subTest(reference=value), self.assertRaisesRegex(EvidenceError, 'owned_core_invalid|owned_core_changed'):
                self.finished(core, owned_core=value)
        self.assertEqual(len(self.store.list(self.repo)), 1)

    def test_finished_marker_rejects_wrong_core_semantic_metadata_even_with_valid_ref(self):
        ordinary_native = self.put()['receipt']
        with self.assertRaisesRegex(EvidenceError, 'owned_core_changed'): self.finished(ordinary_native)
        self.assertEqual(len(self.store.list(self.repo)), 1)

    def test_marker_is_mandatory_only_for_native_finished_not_ordinary_metadata_authority(self):
        self.store.put(self.repo, b'ordinary caller claim', {'phase': 'finished', 'owned_core': {'id': '0' * 32}})
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        for purpose, phase in [(PURPOSE, None), ('native-manual-conflict-v1', None),
                               ('native-manual-attempt-v1', 'started')]:
            with self.subTest(purpose=purpose), self.assertRaisesRegex(EvidenceError, 'owned_core_invalid'):
                self.put(purpose=purpose, key='b' * 64,
                    metadata={**self.metadata, 'phase': phase, 'owned_core': self.core_reference(core)})
        with self.assertRaisesRegex(EvidenceError, 'owned_core_invalid'):
            self.put(purpose='native-manual-attempt-v1', key='b' * 64,
                metadata={**self.metadata, 'phase': 'finished', 'processing_key': self.key})
        self.assertEqual(self.finished(core)['outcome'], 'created')

    def test_conflict_finished_marker_points_to_original_committed_core(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        conflict = self.put(content=b'rejected variant', metadata=self.core_metadata(self.key))
        self.assertEqual(conflict['outcome'], 'conflict')
        finish = self.finished(conflict['receipt'])['receipt']
        self.assertEqual(finish['metadata']['owned_core'], self.core_reference(core))
        self.assertEqual(self.store.get(self.repo, core['id'])[0], self.content)

    def test_dependency_deletion_after_preflight_refuses_even_selected_existing_duplicate(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']; self.finished(core)
        selected = self.put(key='b' * 64, content=b'separate selected')['receipt']; before = self.receipt_path(selected).read_bytes()
        @contextmanager
        def guard():
            self.receipt_path(core).unlink()
            yield
        with self.assertRaisesRegex(EvidenceError, 'state_changed'):
            self.put(key='b' * 64, content=b'separate selected', publish_guard=guard)
        self.assertFalse(self.receipt_path(core).exists()); self.assertEqual(self.receipt_path(selected).read_bytes(), before)

    def test_finished_arrival_and_core_loss_cannot_use_existing_current_inventory_bypass(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']
        selected = self.put(key='b' * 64, content=b'separate selected')['receipt']; before = self.receipt_path(selected).read_bytes()
        @contextmanager
        def guard():
            self.finished(core)
            self.receipt_path(core).unlink()
            yield
        with self.assertRaisesRegex(EvidenceError, 'state_changed'):
            self.put(key='b' * 64, content=b'separate selected', publish_guard=guard)
        self.assertFalse(self.receipt_path(core).exists()); self.assertEqual(self.receipt_path(selected).read_bytes(), before)

    def test_exact_concurrent_first_publication_exception_rejects_unrelated_addition(self):
        @contextmanager
        def guard():
            self.assertEqual(self.put()['outcome'], 'created')
            self.store.put(self.repo, b'unrelated ordinary addition', {})
            yield
        with self.assertRaisesRegex(EvidenceError, 'state_changed'): self.put(publish_guard=guard)
        self.assertEqual(len(self.store.list(self.repo)), 2)
        self.assertEqual(self.put()['outcome'], 'duplicate')

    def test_concurrent_different_first_variant_is_not_a_blanket_existing_current_exception(self):
        @contextmanager
        def guard():
            self.put(content=b'first writer different bytes')
            yield
        with self.assertRaisesRegex(EvidenceError, 'state_changed'): self.put(publish_guard=guard)
        self.assertEqual(self.put()['outcome'], 'conflict')

    def test_dependency_change_during_preflight_cannot_be_captured_as_new_valid_baseline(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']; self.finished(core)
        actual = self.store._deterministic_blob; removed = []
        blob = self.root / 'blobs' / (core['content_digest']['value'] + '.blob')
        def delete_after_auth(directory, digest, size, maximum=None):
            answer = actual(directory, digest, size, maximum)
            if digest == core['content_digest'] and not removed:
                blob.unlink(); removed.append(True)
            return answer
        with patch.object(self.store, '_deterministic_blob', side_effect=delete_after_auth):
            with self.assertRaisesRegex(EvidenceError, 'state_changed'):
                self.put(key='b' * 64, content=b'separate selected')
        self.assertEqual(removed, [True]); self.assertFalse(blob.exists())

    def test_dependency_dedup_never_transfers_core_binding_to_different_business_profile(self):
        core = self.put(metadata=self.core_metadata(self.key))['receipt']; self.finished(core)
        with self.assertRaisesRegex(EvidenceError, 'owned_core_changed'):
            self.finished(core, key='b' * 64, profile='different-business-profile-v1')
        self.assertEqual(len(self.store.list(self.repo)), 2)
