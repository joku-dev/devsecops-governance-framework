from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
from threading import Barrier
import unittest

from scripts.lib.axiom_runtime.crypto import CryptoError, CryptographySigner, KeyRegistry, TrustKey
from scripts.lib.axiom_runtime.evidence import EvidenceError, EvidenceStore


class RuntimeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "evidence"
        self.store = EvidenceStore(self.root, b"a" * 32)
        self.addCleanup(self.store.close)
        self.content = b"confidential pipeline output\x00SECRET_VALUE"
        self.metadata = {"revision": "abc", "run_id": "run-1", "attempt": 1,
                         "baseline": "v1", "ruleset_version": "1"}

    def test_round_trip_content_and_metadata_are_encrypted(self):
        saved = self.store.put("repo-a", self.content, self.metadata)
        content, record = self.store.get("repo-a", saved["id"])
        self.assertEqual(content, self.content)
        self.assertEqual(record["metadata"], self.metadata)
        self.assertEqual(record["content_digest"]["algorithm"], "sha512")
        for path in self.root.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                self.assertNotIn(b"SECRET_VALUE", raw)
                self.assertNotIn(b"ruleset_version", raw)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_same_content_dedup_never_shares_context_or_trust(self):
        first = self.store.put("repo-a", self.content, {**self.metadata, "trust": "claimed-high"})
        second = self.store.put("repo-b", self.content, {**self.metadata, "attempt": 2})
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(len(list((self.root / "blobs").glob("*.blob"))), 1)
        self.assertEqual(self.store.get("repo-a", first["id"])[1]["verification"]["provenance"], "unverified")
        self.assertEqual(self.store.get("repo-b", second["id"])[1]["metadata"]["attempt"], 2)
        with self.assertRaisesRegex(EvidenceError, "not_found"):
            self.store.get("repo-b", first["id"])

    def test_same_repo_repeated_content_gets_distinct_receipts(self):
        first = self.store.put("repo-a", self.content, self.metadata)
        second = self.store.put("repo-a", self.content, {**self.metadata, "run_id": "run-2"})
        self.assertEqual(len(self.store.list("repo-a")), 2)
        self.assertNotEqual(first["id"], second["id"])

    def test_ciphertext_tamper_and_wrong_key_rejected(self):
        saved = self.store.put("repo-a", self.content, self.metadata)
        with EvidenceStore(self.root, b"b" * 32) as wrong:
            with self.assertRaisesRegex(EvidenceError, "authentication_failed"):
                wrong.get("repo-a", saved["id"])
        blob = next((self.root / "blobs").glob("*.blob"))
        raw = bytearray(blob.read_bytes()); raw[-1] ^= 1; blob.write_bytes(raw)
        with self.assertRaisesRegex(EvidenceError, "authentication_failed"):
            self.store.get("repo-a", saved["id"])

    def test_receipt_cannot_be_copied_between_repositories(self):
        first = self.store.put("repo-a", self.content, self.metadata)
        second = self.store.put("repo-b", self.content, self.metadata)
        a = next((self.root / "receipts").rglob(first["id"] + ".receipt"))
        b = next((self.root / "receipts").rglob(second["id"] + ".receipt"))
        target = b.parent / a.name
        target.write_bytes(a.read_bytes()); target.chmod(0o600)
        with self.assertRaisesRegex(EvidenceError, "authentication_failed"):
            self.store.get("repo-b", first["id"])

    def test_invalid_key_paths_ids_and_quota_rejected(self):
        with self.assertRaises(EvidenceError):
            EvidenceStore(self.root, b"short")
        with self.assertRaises(EvidenceError):
            self.store.put("repo-a", b"x" * (self.store.max_bytes + 1), self.metadata)
        for identifier in ("../secret", "a" * 31, "a" * 33):
            with self.assertRaises(EvidenceError):
                self.store.get("repo-a", identifier)

    def test_symlink_blob_is_rejected(self):
        saved = self.store.put("repo-a", self.content, self.metadata)
        blob = next((self.root / "blobs").glob("*.blob"))
        outside = self.root.parent / "outside"
        blob.rename(outside); blob.symlink_to(outside)
        with self.assertRaises((OSError, EvidenceError)):
            self.store.get("repo-a", saved["id"])

    def test_symlink_storage_directory_is_rejected(self):
        self.store.close()
        receipts = self.root / "receipts"
        moved = self.root.parent / "other-receipts"
        receipts.rename(moved); receipts.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(EvidenceError):
            EvidenceStore(self.root, b"a" * 32)

    def test_dedup_under_parallel_writes(self):
        with ThreadPoolExecutor(max_workers=4) as executor:
            records = list(executor.map(lambda i: self.store.put("repo-a", self.content,
                {**self.metadata, "attempt": i}), range(12)))
        self.assertEqual(len({record["id"] for record in records}), 12)
        self.assertEqual(len(list((self.root / "blobs").glob("*.blob"))), 1)
        for record in records:
            self.assertEqual(self.store.get("repo-a", record["id"])[0], self.content)

    def test_independent_stores_create_first_lock_and_keep_all_scoped_receipts(self):
        stores = [EvidenceStore(self.root, b"a" * 32) for _ in range(4)]
        for store in stores:
            self.addCleanup(store.close)
        start = Barrier(len(stores))
        def write(index):
            start.wait(timeout=10)
            repository = 'repo-' + str(index % 2)
            return [(repository, stores[index].put(repository, self.content,
                        {**self.metadata, 'writer': index, 'attempt': attempt})) for attempt in range(8)]
        with ThreadPoolExecutor(max_workers=len(stores)) as executor:
            groups = list(executor.map(write, range(len(stores))))
        records = [item for group in groups for item in group]
        self.assertEqual(len({record['id'] for _,record in records}), 32)
        self.assertEqual(len(list((self.root / 'blobs').glob('*.blob'))), 1)
        for repository, record in records:
            content, retained = self.store.get(repository, record['id'])
            self.assertEqual(content, self.content)
            self.assertEqual(retained['metadata'], record['metadata'])
            with self.assertRaisesRegex(EvidenceError, 'not_found'):
                self.store.get('repo-other', record['id'])

    def test_existing_unsafe_lock_is_rejected_without_writing_evidence(self):
        for kind in ('symlink', 'hardlink', 'public'):
            with self.subTest(kind=kind), EvidenceStore(self.root.parent / kind, b'a' * 32) as store:
                target = self.root.parent / (kind + '-outside')
                target.write_bytes(b'unchanged lock target')
                target.chmod(0o600)
                lock = store.root / 'blobs/.write.lock'
                if kind == 'symlink':
                    lock.symlink_to(target)
                elif kind == 'hardlink':
                    os.link(target, lock)
                else:
                    lock.write_bytes(b'public lock')
                    lock.chmod(0o644)
                with self.assertRaises((OSError, EvidenceError)):
                    store.put('repo-a', self.content, self.metadata)
                self.assertEqual(target.read_bytes(), b'unchanged lock target')
                self.assertEqual(list((store.root / 'blobs').glob('*.blob')), [])

    def test_listing_does_not_claim_fresh_verification(self):
        self.store.put("repo-a", self.content, self.metadata)
        listed = self.store.list("repo-a")
        self.assertEqual(listed[0]["verification"]["content"], "not_checked")
        self.assertEqual(self.store.list("missing"), [])

    def test_signed_receipt_binds_repository_and_metadata(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key = MLDSA65PrivateKey.generate()
        private, public = self.root.parent / "private.pem", self.root.parent / "public.pem"
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({"k1": TrustKey("k1", public,
            "2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z")}))
        with EvidenceStore(self.root, b"a" * 32, signer) as signed_store:
            signature = signer.sign(self.content, {"repository_id": "repo-a", "metadata": self.metadata},
                key_id="k1", private_key_path=private)
            record = signed_store.put("repo-a", self.content, self.metadata, signature=signature)
            self.assertEqual(signed_store.get("repo-a", record["id"])[1]["verification"]["signature"], "verified")
            with self.assertRaises(CryptoError):
                signed_store.put("repo-b", self.content, self.metadata, signature=signature)
        with self.assertRaisesRegex(EvidenceError, "verifier_unavailable"):
            self.store.put("repo-a", self.content, self.metadata, signature=signature)


if __name__ == "__main__":
    unittest.main()
