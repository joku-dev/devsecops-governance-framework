"""Offline bundle cryptography tests; no live snapshot/restore claim."""
from __future__ import annotations

import base64
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.lib.axiom_runtime.backups import (
    BackupError, MAX_CONTENT_BYTES, SIGNING_CONTEXT, open_snapshot, seal_snapshot,
)
from scripts.lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


class OfflineSnapshotTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        private = MLDSA65PrivateKey.generate()
        self.private_path = self.root / "private.pem"
        self.public_path = self.root / "public.pem"
        self.private_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.private_path.chmod(0o600)
        self.public_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        self.key = TrustKey("backup-key-1", self.public_path, "2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z")
        self.signer = CryptographySigner(KeyRegistry({self.key.key_id: self.key}))
        self.encryption_key = b"\x9a" * 32
        self.content = b"offline supplied snapshot\x00confidential-data"
        self.metadata = {"repository_id": "repo-a", "snapshot_id": "snapshot-1",
                         "schema_version": 2, "purpose": "offline-test", "keys_included": False,
                         "signing_key_id": self.key.key_id}

    def seal(self, content=None, metadata=None, **kwargs):
        return seal_snapshot(self.content if content is None else content,
            self.metadata if metadata is None else metadata, encryption_key=self.encryption_key,
            signer=self.signer, key_id=self.key.key_id, private_key_path=self.private_path, **kwargs)

    def open(self, bundle, metadata=None, **kwargs):
        options = {"encryption_key": self.encryption_key, "verifier": self.signer, **kwargs}
        return open_snapshot(bundle, self.metadata if metadata is None else metadata, **options)

    def signed_variant(self, bundle, change):
        envelope = json.loads(bundle)
        envelope.pop("signature")
        change(envelope)
        signature = self.signer.sign(encoded(envelope), SIGNING_CONTEXT,
            key_id=self.key.key_id, private_key_path=self.private_path)
        return encoded({**envelope, "signature": signature})

    def test_real_mldsa_aes_round_trip_empty_and_maximum_content(self):
        for content in (b"", self.content, b"x" * MAX_CONTENT_BYTES):
            with self.subTest(length=len(content)):
                bundle = self.seal(content=content)
                self.assertEqual(self.open(bundle), content)
                self.assertNotIn(b"confidential-data", bundle)
                envelope = json.loads(bundle)
                self.assertEqual(envelope["signature"]["algorithm"], "ML-DSA-65")
                self.assertEqual(len(base64.b64decode(envelope["nonce"])), 12)

    def test_other_trusted_signer_cannot_replace_the_expected_snapshot_authority(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        other = MLDSA65PrivateKey.generate()
        private = self.root / "other-private.pem"
        public = self.root / "other-public.pem"
        private.write_bytes(other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        private.chmod(0o600)
        public.write_bytes(other.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        other_key = TrustKey("other-authority", public, "2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z")
        registry = CryptographySigner(KeyRegistry({self.key.key_id: self.key, other_key.key_id: other_key}))
        envelope = json.loads(self.seal())
        envelope.pop("signature")
        envelope["signature"] = registry.sign(encoded(envelope), SIGNING_CONTEXT, key_id=other_key.key_id, private_key_path=private)
        # The alternate signature is cryptographically trusted, but its identity
        # does not satisfy the operator's expected snapshot signing authority.
        with patch("cryptography.hazmat.primitives.ciphers.aead.AESGCM.decrypt") as decrypt:
            with self.assertRaisesRegex(BackupError, "signer_context_mismatch"):
                self.open(encoded(envelope), verifier=registry)
            decrypt.assert_not_called()
        with patch("cryptography.hazmat.primitives.ciphers.aead.AESGCM.encrypt") as encrypt:
            with self.assertRaisesRegex(BackupError, "signer_context_mismatch"):
                seal_snapshot(self.content, self.metadata, encryption_key=self.encryption_key,
                    signer=registry, key_id=other_key.key_id, private_key_path=private)
            encrypt.assert_not_called()

    def test_repeated_sealing_uses_distinct_nonces_and_ciphertext(self):
        a, b = self.seal(), self.seal()
        self.assertNotEqual(a, b)
        self.assertNotEqual(json.loads(a)["nonce"], json.loads(b)["nonce"])
        self.assertNotEqual(json.loads(a)["ciphertext"], json.loads(b)["ciphertext"])
        self.assertEqual(self.open(a), self.open(b))

    def test_wrong_encryption_key_and_short_keys_rejected_without_plaintext(self):
        bundle = self.seal()
        for key in (b"wrong-key" * 4, b"short", "not bytes"):
            with self.subTest(key_length=len(key)):
                with self.assertRaises(BackupError) as failure:
                    self.open(bundle, encryption_key=key)
                self.assertNotIn("confidential-data", str(failure.exception))
        with self.assertRaises(BackupError):
            seal_snapshot(self.content, self.metadata, encryption_key=b"short", signer=self.signer,
                key_id=self.key.key_id, private_key_path=self.private_path)

    def test_signature_verified_before_aes_decryption(self):
        envelope = json.loads(self.seal())
        signature = envelope["signature"]["signature"]
        envelope["signature"]["signature"] = ("A" if signature[0] != "A" else "B") + signature[1:]
        with patch("cryptography.hazmat.primitives.ciphers.aead.AESGCM.decrypt") as decrypt:
            with self.assertRaisesRegex(BackupError, "signature_invalid"):
                self.open(encoded(envelope))
            decrypt.assert_not_called()

    def test_ciphertext_and_context_tampering_are_rejected(self):
        original = self.seal()
        for field in ("ciphertext", "nonce"):
            envelope = json.loads(original)
            value = envelope[field]
            envelope[field] = ("A" if value[0] != "A" else "B") + value[1:]
            with self.assertRaisesRegex(BackupError, "signature_invalid"):
                self.open(encoded(envelope))
        with self.assertRaisesRegex(BackupError, "context_mismatch"):
            self.open(original, metadata={**self.metadata, "repository_id": "repo-b"})

    def test_even_resigned_metadata_change_fails_authenticated_decryption(self):
        changed_metadata = {**self.metadata, "snapshot_id": "other"}
        changed = self.signed_variant(self.seal(), lambda envelope: envelope.update(metadata=changed_metadata))
        with self.assertRaisesRegex(BackupError, "authentication_failed"):
            self.open(changed, metadata=changed_metadata)

    def test_recomputed_ciphertext_hash_does_not_replace_aes_authentication(self):
        import hashlib
        def mutate(envelope):
            raw = bytearray(base64.b64decode(envelope["ciphertext"]))
            raw[-1] ^= 1
            envelope["ciphertext"] = base64.b64encode(raw).decode()
            envelope["ciphertext_digest"]["value"] = hashlib.sha512(raw).hexdigest()
        changed = self.signed_variant(self.seal(), mutate)
        with self.assertRaisesRegex(BackupError, "authentication_failed"):
            self.open(changed)

    def test_revoked_expired_and_untrusted_signers_rejected(self):
        original = self.seal()
        for key in (replace(self.key, revoked=True), replace(self.key, not_after="2021-01-01T00:00:00Z")):
            verifier = CryptographySigner(KeyRegistry({key.key_id: key}))
            with self.assertRaisesRegex(BackupError, "signature_invalid"):
                self.open(original, verifier=verifier)
        with self.assertRaisesRegex(BackupError, "signature_invalid"):
            self.open(original, verifier=CryptographySigner(KeyRegistry({})))

    def test_algorithms_versions_unknown_fields_and_type_coercions_rejected(self):
        bundle = self.seal()
        for field, value in (("encryption", "RSA"), ("profile", "legacy"), ("schema_version", True),
                             ("content_size", True), ("unknown_field", "not permitted")):
            envelope = json.loads(bundle); envelope[field] = value
            with self.subTest(field=field):
                with self.assertRaises(BackupError):
                    self.open(encoded(envelope))
        envelope = json.loads(bundle); envelope["signature"]["algorithm"] = "RS256"
        with self.assertRaises(BackupError):
            self.open(encoded(envelope))
        envelope = json.loads(bundle); envelope["content_digest"]["algorithm"] = "sha256"
        with self.assertRaises(BackupError):
            self.open(encoded(envelope))

    def test_duplicate_keys_nonfinite_json_truncation_and_noncanonical_json_rejected(self):
        bundle = self.seal()
        duplicate = b'{"schema_version":1,' + bundle[1:]
        nested_duplicate = bundle.replace(b'"repository_id":"repo-a"', b'"repository_id":"repo-a","repository_id":"repo-b"')
        for changed in (duplicate, nested_duplicate, bundle[:-7], b"not JSON", bundle + b"\n",
                        bundle.replace(b'"content_size":', b'"untrusted":NaN,"content_size":')):
            with self.subTest(length=len(changed)):
                with self.assertRaises(BackupError):
                    self.open(changed)

    def test_content_metadata_and_bundle_budgets_are_enforced(self):
        with self.assertRaisesRegex(BackupError, "snapshot_byte_limit"):
            self.seal(content=b"x" * (MAX_CONTENT_BYTES + 1))
        with self.assertRaisesRegex(BackupError, "metadata_limit"):
            self.seal(metadata={"large": "x" * (64 * 1024)})
        for metadata in ({1: "coercion"}, {"nonfinite": float("nan")}, []):
            with self.assertRaises(BackupError):
                self.seal(metadata=metadata)


if __name__ == "__main__":
    unittest.main()
