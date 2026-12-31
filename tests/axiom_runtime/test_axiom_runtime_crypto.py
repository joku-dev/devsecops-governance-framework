"""Real provider tests for the new PQ profile, not simulated signatures."""
from __future__ import annotations

import base64
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from scripts.lib.axiom_runtime.crypto import (
    CryptoError, CryptographySigner, Digest, KeyRegistry, OpenSSLSigner,
    TrustKey, canonical_bytes, hash_bytes, verify_digest,
)


class RuntimeCryptoTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.keys = {}
        for name in ("current", "next"):
            key = MLDSA65PrivateKey.generate()
            private = self.root / (name + ".private.pem")
            public = self.root / (name + ".public.pem")
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            private.chmod(0o600)
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo))
            self.keys[name] = TrustKey(name, public, "2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z")
        self.registry = KeyRegistry(self.keys)
        self.signer = CryptographySigner(self.registry)
        self.content = b"real immutable evidence\x00"
        self.metadata = {"repository_id": "repo-a", "metadata": {"revision": "abc", "attempt": 1}}

    def signed(self, name="current"):
        return self.signer.sign(self.content, self.metadata, key_id=name,
            private_key_path=self.root / (name + ".private.pem"))

    def test_real_mldsa65_round_trip_and_key_rotation(self):
        for name in ("current", "next"):
            signed = self.signed(name)
            self.assertEqual(len(base64.b64decode(signed["signature"])), 3309)
            verified = self.signer.verify(self.content, self.metadata, signed)
            self.assertEqual(verified["signature"], "verified")
            self.assertEqual(verified["key_id"], name)
            self.assertEqual(verified["provenance"], "not_established")

    def test_content_context_and_key_identifier_are_bound(self):
        signed = self.signed()
        for content, metadata, signature in (
            (b"different", self.metadata, signed),
            (self.content, {**self.metadata, "repository_id": "repo-b"}, signed),
            (self.content, self.metadata, {**signed, "key_id": "next"}),
        ):
            with self.subTest(content=content, signature_key=signature["key_id"]):
                with self.assertRaises(CryptoError):
                    self.signer.verify(content, metadata, signature)

    def test_tampered_signature_rejected(self):
        signed = self.signed()
        raw = bytearray(base64.b64decode(signed["signature"]))
        raw[-1] ^= 1
        signed["signature"] = base64.b64encode(raw).decode("ascii")
        with self.assertRaisesRegex(CryptoError, "signature_invalid"):
            self.signer.verify(self.content, self.metadata, signed)

    def test_key_revocation_and_expiry_rechecked(self):
        signed = self.signed()
        for changed in (replace(self.keys["current"], revoked=True),
                        replace(self.keys["current"], not_after="2021-01-01T00:00:00Z")):
            verifier = CryptographySigner(KeyRegistry({"current": changed}))
            with self.assertRaises(CryptoError):
                verifier.verify(self.content, self.metadata, signed)

    def test_record_cannot_supply_trust_anchor_or_algorithm(self):
        signed = self.signed()
        for field in ("public_key", "certificate", "native_command"):
            with self.assertRaisesRegex(CryptoError, "signature_envelope"):
                self.signer.verify(self.content, self.metadata, {**signed, field: "untrusted"})
        with self.assertRaises(CryptoError):
            self.signer.verify(self.content, self.metadata, {**signed, "algorithm": "RS256"})

    def test_private_key_must_match_configured_public_key(self):
        with self.assertRaisesRegex(CryptoError, "does_not_match"):
            self.signer.sign(self.content, self.metadata, key_id="current",
                private_key_path=self.root / "next.private.pem")

    def test_no_rsa_fallback(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        path = self.root / "rsa.pem"
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({"current": replace(self.keys["current"], public_key_path=path)}))
        with self.assertRaisesRegex(CryptoError, "mldsa65_key_required"):
            signer.verify(self.content, self.metadata, self.signed())

    def test_key_pin_and_private_permissions(self):
        key = replace(self.keys["current"], public_key_sha512="0" * 128)
        with self.assertRaisesRegex(CryptoError, "pin_mismatch"):
            KeyRegistry({"current": key})
        (self.root / "current.private.pem").chmod(0o644)
        with self.assertRaisesRegex(CryptoError, "permissions"):
            self.signed()

    def test_legacy_digest_verification_does_not_upgrade_trust(self):
        digest = hash_bytes(self.content, "sha256")
        with self.assertRaisesRegex(CryptoError, "explicit_import"):
            verify_digest(self.content, digest)
        verified = verify_digest(self.content, digest, allow_legacy=True)
        self.assertEqual(verified["profile"], "legacy-sha256")
        self.assertEqual(verified["signature"], "not_established")
        with self.assertRaisesRegex(CryptoError, "mismatch"):
            verify_digest(b"changed", digest, allow_legacy=True)

    def test_canonical_serialization_rejects_non_json_and_nonfinite(self):
        for value in ({1: "coercion"}, {"nan": float("nan")}, {"not-json": (1, 2)}):
            with self.assertRaises(CryptoError):
                canonical_bytes(value)
        self.assertEqual(canonical_bytes({"z": 1, "a": 2}), canonical_bytes({"a": 2, "z": 1}))
        with self.assertRaises(CryptoError):
            Digest("sha512", "a" * 64)

    def test_public_key_file_is_snapshotted_from_config(self):
        signed = self.signed()
        self.keys["current"].public_key_path.write_bytes(b"not a key anymore")
        self.assertEqual(self.signer.verify(self.content, self.metadata, signed)["signature"], "verified")

    def test_system_libressl_is_not_silently_accepted(self):
        if Path("/usr/bin/openssl").exists():
            import subprocess
            version = subprocess.run(["/usr/bin/openssl", "version"], capture_output=True, check=True).stdout
            if version.startswith(b"LibreSSL"):
                with self.assertRaisesRegex(CryptoError, "openssl_35_required"):
                    OpenSSLSigner("/usr/bin/openssl", self.registry)


if __name__ == "__main__":
    unittest.main()
