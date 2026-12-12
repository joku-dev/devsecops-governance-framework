"""Portable encrypted/signed *offline snapshot bytes*, not a live backup service.

The caller supplies an already quiesced, bounded snapshot and its exact context.
This module captures no files, configuration, keys, database state or processes.
Opening a bundle verifies authenticity and decrypts bytes; it never restores them.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re

from .crypto import SIGNATURE_ALGORITHM, canonical_bytes


PROFILE = "axiom-offline-snapshot-v2"
ENCRYPTION = "AES-256-GCM"
AAD_DOMAIN = b"AXIOM-OFFLINE-SNAPSHOT-A256GCM\x00v2\x00"
SIGNING_CONTEXT = {"purpose": "axiom-offline-snapshot", "profile": PROFILE}
MAX_CONTENT_BYTES = 64 * 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024
MAX_CIPHERTEXT_BYTES = MAX_CONTENT_BYTES + 16
MAX_BUNDLE_BYTES = 4 * ((MAX_CIPHERTEXT_BYTES + 2) // 3) + MAX_METADATA_BYTES + 16384
FIELDS = frozenset(("schema_version", "profile", "encryption", "nonce", "metadata",
                    "content_digest", "content_size", "ciphertext_digest", "ciphertext", "signature"))


class BackupError(ValueError):
    """Stable codes only; no plaintext, keys, metadata values or native errors."""


def _encoded(value: dict) -> bytes:
    try:
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError, RecursionError, RuntimeError, UnicodeError) as error:
        raise BackupError("backup_invalid_envelope") from error
    if len(raw) > MAX_BUNDLE_BYTES:
        raise BackupError("backup_bundle_limit")
    return raw


def _metadata(value: dict) -> tuple[dict, bytes]:
    if type(value) is not dict:
        raise BackupError("backup_metadata_object_required")
    try:
        raw = canonical_bytes(value)
    except (ValueError, TypeError, RuntimeError) as error:
        raise BackupError("backup_metadata_invalid") from error
    if len(raw) > MAX_METADATA_BYTES:
        raise BackupError("backup_metadata_limit")
    return json.loads(raw), raw


def _digest(content: bytes) -> dict:
    return {"algorithm": "sha512", "value": hashlib.sha512(content).hexdigest()}


def _header(envelope: dict) -> dict:
    return {name: envelope[name] for name in (
        "schema_version", "profile", "encryption", "nonce", "metadata", "content_digest", "content_size")}


def _cipher(key: bytes):
    if type(key) is not bytes or len(key) != 32:
        raise BackupError("backup_aes256_key_required")
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as error:
        raise BackupError("backup_crypto_provider_unavailable") from error
    return AESGCM(key)



def _signing_key_id(metadata):
    selected = metadata.get("signing_key_id")
    if type(selected) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", selected):
        raise BackupError("backup_signer_context_invalid")
    return selected

def seal_snapshot(content: bytes, metadata: dict, *, encryption_key: bytes,
                  signer, key_id: str, private_key_path) -> bytes:
    """Encrypt and sign admitted bytes; metadata is an assertion by the caller."""
    if type(content) is not bytes or len(content) > MAX_CONTENT_BYTES:
        raise BackupError("backup_snapshot_byte_limit")
    snapshot_metadata, _ = _metadata(metadata)
    if _signing_key_id(snapshot_metadata) != key_id:
        raise BackupError("backup_signer_context_mismatch")
    cipher = _cipher(encryption_key)
    nonce = os.urandom(12)
    header = {"schema_version": 1, "profile": PROFILE, "encryption": ENCRYPTION,
              "nonce": base64.b64encode(nonce).decode("ascii"), "metadata": snapshot_metadata,
              "content_digest": _digest(content), "content_size": len(content)}
    ciphertext = cipher.encrypt(nonce, content, AAD_DOMAIN + _encoded(header))
    unsigned = {**header, "ciphertext_digest": _digest(ciphertext),
                "ciphertext": base64.b64encode(ciphertext).decode("ascii")}
    try:
        signature = signer.sign(_encoded(unsigned), SIGNING_CONTEXT,
                                key_id=key_id, private_key_path=private_key_path)
    except (ValueError, TypeError, OSError) as error:
        raise BackupError("backup_signing_failed") from error
    if type(signature) is not dict or signature.get("algorithm") != SIGNATURE_ALGORITHM:
        raise BackupError("backup_mldsa65_signature_required")
    if signature.get("key_id") != key_id:
        raise BackupError("backup_signer_context_mismatch")
    return _encoded({**unsigned, "signature": signature})


def _parsed(bundle: bytes) -> dict:
    if type(bundle) is not bytes or not bundle or len(bundle) > MAX_BUNDLE_BYTES:
        raise BackupError("backup_bundle_byte_limit")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise BackupError("backup_duplicate_json_key")
            result[key] = value
        return result
    def invalid(_):
        raise BackupError("backup_nonfinite_json")
    try:
        envelope = json.loads(bundle, object_pairs_hook=unique, parse_constant=invalid)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise BackupError("backup_invalid_json") from error
    if (type(envelope) is not dict or set(envelope) != FIELDS
            or type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1
            or envelope["profile"] != PROFILE or envelope["encryption"] != ENCRYPTION
            or type(envelope["content_size"]) is not int
            or not 0 <= envelope["content_size"] <= MAX_CONTENT_BYTES
            or type(envelope["nonce"]) is not str or len(envelope["nonce"]) != 16
            or type(envelope["ciphertext"]) is not str
            or len(envelope["ciphertext"]) > 4 * ((MAX_CIPHERTEXT_BYTES + 2) // 3)
            or type(envelope["signature"]) is not dict
            or envelope["signature"].get("algorithm") != SIGNATURE_ALGORITHM):
        raise BackupError("backup_unsupported_or_invalid_envelope")
    for name in ("content_digest", "ciphertext_digest"):
        digest = envelope[name]
        if (type(digest) is not dict or set(digest) != {"algorithm", "value"}
                or digest["algorithm"] != "sha512" or type(digest["value"]) is not str
                or len(digest["value"]) != 128 or any(c not in "0123456789abcdef" for c in digest["value"])):
            raise BackupError("backup_sha512_digest_required")
    _metadata(envelope["metadata"])
    if _encoded(envelope) != bundle:
        raise BackupError("backup_noncanonical_envelope")
    return envelope


def open_snapshot(bundle: bytes, expected_metadata: dict, *, encryption_key: bytes,
                  verifier) -> bytes:
    """Verify trusted signature before decryption; return bytes without restoring."""
    envelope = _parsed(bundle)
    expected_metadata, expected = _metadata(expected_metadata)
    expected_signer = _signing_key_id(expected_metadata)
    unsigned = {name: value for name, value in envelope.items() if name != "signature"}
    try:
        verified = verifier.verify(_encoded(unsigned), SIGNING_CONTEXT, envelope["signature"])
    except (ValueError, TypeError, OSError) as error:
        raise BackupError("backup_signature_invalid") from error
    if (envelope["signature"].get("key_id") != expected_signer
            or _signing_key_id(envelope["metadata"]) != expected_signer
            or type(verified) is not dict or verified.get("signature") != "verified"
            or verified.get("key_id") != expected_signer):
        raise BackupError("backup_signer_context_mismatch")
    if canonical_bytes(envelope["metadata"]) != expected:
        raise BackupError("backup_context_mismatch")
    try:
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ciphertext = base64.b64decode(envelope["ciphertext"], validate=True)
    except (ValueError, TypeError, binascii.Error) as error:
        raise BackupError("backup_invalid_ciphertext_encoding") from error
    if len(nonce) != 12 or len(ciphertext) != envelope["content_size"] + 16:
        raise BackupError("backup_ciphertext_size_mismatch")
    if _digest(ciphertext) != envelope["ciphertext_digest"]:
        raise BackupError("backup_ciphertext_digest_mismatch")
    try:
        from cryptography.exceptions import InvalidTag
        content = _cipher(encryption_key).decrypt(nonce, ciphertext, AAD_DOMAIN + _encoded(_header(envelope)))
    except InvalidTag as error:
        raise BackupError("backup_authentication_failed") from error
    if len(content) != envelope["content_size"] or _digest(content) != envelope["content_digest"]:
        raise BackupError("backup_content_digest_mismatch")
    return content
