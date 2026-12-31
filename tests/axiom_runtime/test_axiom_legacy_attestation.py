"""Actual legacy verification on macOS without depending on system LibreSSL."""
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.evidence_attestation import _verify_ed25519, canonical_statement, load_trust_roots


class LegacyAttestationPortabilityTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2]
        self.attestation = json.loads((root / 'docs/examples/evidence-attestation.example.json').read_text())
        registry = load_trust_roots(root / 'model/evidence/evidence-trust-roots.yaml')
        self.key = next(row['public_key_pem'] for row in registry['roots']
                        if row['key_id'] == self.attestation['key_id'])
        self.content = canonical_statement(self.attestation['statement'])

    def test_representative_signature_uses_actual_crypto_without_system_cli(self):
        with patch('lib.evidence_attestation.subprocess.run', side_effect=AssertionError('system CLI must not be required')):
            self.assertTrue(_verify_ed25519(self.key, self.content, self.attestation['signature'])[0])
            self.assertFalse(_verify_ed25519(self.key, self.content + b'changed', self.attestation['signature'])[0])

    def test_wrong_key_type_and_invalid_encoding_are_rejected(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ec import generate_private_key, SECP256R1
        key = generate_private_key(SECP256R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.assertFalse(_verify_ed25519(key, self.content, self.attestation['signature'])[0])
        for signature in ('???', base64.b64encode(b'too short').decode()):
            self.assertFalse(_verify_ed25519(self.key, self.content, signature)[0])
