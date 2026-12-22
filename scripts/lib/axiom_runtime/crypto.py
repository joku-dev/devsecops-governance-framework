"""Versioned AXIOM cryptography boundary; no algorithm negotiation from input.

New content references use SHA-512. ML-DSA is performed by an explicitly selected
OpenSSL 3.5+ implementation. A signed input never supplies its own trust anchor.
Symmetric storage encryption is provided by ``cryptography`` in evidence.py.
"""
from __future__ import annotations

import base64
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile


PROFILE = "axiom-pq-v1"
SIGNATURE_ALGORITHM = "ML-DSA-65"
DOMAIN = b"AXIOM-EVIDENCE-SIGNATURE\x00v1\x00"
MAX_MESSAGE_BYTES = 16 * 1024 * 1024
MAX_KEY_BYTES = 64 * 1024


class CryptoError(ValueError):
    """Public stable reason code; never contains keys or native stderr."""


def canonical_bytes(value: object) -> bytes:
    def check(item: object) -> None:
        if type(item) is dict:
            if any(type(key) is not str for key in item):
                raise CryptoError("crypto_non_string_json_key")
            for entry in item.values():
                check(entry)
        elif type(item) is list:
            for entry in item:
                check(entry)
        elif type(item) not in (str, int, float, bool, type(None)):
            raise CryptoError("crypto_non_json_value")
    try:
        check(value)
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError, RecursionError, UnicodeError) as error:
        raise CryptoError("crypto_invalid_json") from error
    if len(raw) > MAX_MESSAGE_BYTES:
        raise CryptoError("crypto_message_limit")
    return raw


@dataclass(frozen=True)
class Digest:
    algorithm: str
    value: str

    def __post_init__(self) -> None:
        length = {"sha256": 64, "sha512": 128}.get(self.algorithm) if type(self.algorithm) is str else None
        if length is None or type(self.value) is not str or not re.fullmatch(
                "[a-f0-9]{" + str(length) + "}", self.value):
            raise CryptoError("crypto_invalid_digest")

    def as_dict(self) -> dict:
        return asdict(self)


def hash_bytes(content: bytes, algorithm: str = "sha512") -> Digest:
    if type(content) is not bytes or algorithm not in ("sha256", "sha512"):
        raise CryptoError("crypto_invalid_digest_input")
    return Digest(algorithm, hashlib.new(algorithm, content).hexdigest())


def verify_digest(content: bytes, digest: Digest | dict, *, allow_legacy: bool = False) -> dict:
    try:
        expected = Digest(**digest) if type(digest) is dict else digest
    except TypeError as error:
        raise CryptoError("crypto_invalid_digest") from error
    if not isinstance(expected, Digest):
        raise CryptoError("crypto_invalid_digest")
    if expected.algorithm == "sha256" and not allow_legacy:
        raise CryptoError("crypto_legacy_digest_requires_explicit_import")
    if hash_bytes(content, expected.algorithm) != expected:
        raise CryptoError("crypto_digest_mismatch")
    return {"algorithm": expected.algorithm, "integrity": "verified",
            "profile": PROFILE if expected.algorithm == "sha512" else "legacy-sha256",
            "signature": "not_established"}


def _instant(value: str | datetime | None) -> datetime:
    try:
        stamp = datetime.now(timezone.utc) if value is None else (
            value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00")))
    except (ValueError, AttributeError) as error:
        raise CryptoError("crypto_invalid_key_time") from error
    if stamp.tzinfo is None:
        raise CryptoError("crypto_key_time_requires_timezone")
    return stamp.astimezone(timezone.utc)


def _key_bytes(path: str | Path, *, private: bool = False) -> bytes:
    selected = Path(path)
    if not selected.is_absolute():
        raise CryptoError("crypto_key_path_must_be_absolute")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(selected, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_KEY_BYTES:
                raise CryptoError("crypto_invalid_key_file")
            if private and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
                raise CryptoError("crypto_private_key_permissions")
            return stream.read(MAX_KEY_BYTES + 1)
    except OSError as error:
        raise CryptoError("crypto_key_unavailable") from error


@dataclass(frozen=True)
class TrustKey:
    key_id: str
    public_key_path: str | Path
    not_before: str
    not_after: str
    revoked: bool = False
    public_key_sha512: str | None = None


class KeyRegistry:
    """Trust comes from deployment configuration, captured once at startup."""

    def __init__(self, keys: dict[str, TrustKey]):
        self._keys: dict[str, tuple[TrustKey, bytes]] = {}
        for key_id, key in keys.items():
            if (not isinstance(key, TrustKey) or key.key_id != key_id
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", key_id)
                    or type(key.revoked) is not bool):
                raise CryptoError("crypto_invalid_trust_key")
            if _instant(key.not_before) >= _instant(key.not_after):
                raise CryptoError("crypto_invalid_key_window")
            raw = _key_bytes(key.public_key_path)
            if key.public_key_sha512 is not None and hash_bytes(raw).value != key.public_key_sha512:
                raise CryptoError("crypto_trust_key_pin_mismatch")
            self._keys[key_id] = (key, raw)

    def select(self, key_id: str, *, at: str | datetime | None = None) -> bytes:
        selected = self._keys.get(key_id)
        if selected is None:
            raise CryptoError("crypto_untrusted_key")
        key, raw = selected
        if key.revoked:
            raise CryptoError("crypto_key_revoked")
        if not (_instant(key.not_before) <= _instant(at) < _instant(key.not_after)):
            raise CryptoError("crypto_key_outside_validity")
        return raw


class OpenSSLSigner:
    """Bounded native ML-DSA adapter; unsupported runtimes fail closed."""

    def __init__(self, binary: str | Path, registry: KeyRegistry, *, expected_sha512: str | None = None):
        original = Path(binary)
        if not original.is_absolute():
            raise CryptoError("crypto_binary_must_be_absolute")
        self.binary = original.resolve(strict=True)
        self.registry = registry
        if expected_sha512 is not None and hash_bytes(self.binary.read_bytes()).value != expected_sha512:
            raise CryptoError("crypto_binary_pin_mismatch")
        version = self._run(["version"]).decode("ascii", errors="replace")
        match = re.match(r"OpenSSL (\d+)\.(\d+)\.", version)
        if not match or tuple(map(int, match.groups())) < (3, 5):
            raise CryptoError("crypto_openssl_35_required")

    def _run(self, arguments: list[str], *, data: bytes | None = None, allow_invalid: bool = False) -> bytes | None:
        try:
            completed = subprocess.run([str(self.binary), *arguments], input=data, capture_output=True,
                                       timeout=15, check=False, env={"PATH": "", "OPENSSL_CONF": os.devnull})
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CryptoError("crypto_native_operation_failed") from error
        if len(completed.stdout) > 1024 * 1024 or len(completed.stderr) > 1024 * 1024:
            raise CryptoError("crypto_native_output_limit")
        if completed.returncode:
            if allow_invalid:
                return None
            raise CryptoError("crypto_native_operation_failed")
        return completed.stdout

    @staticmethod
    def _message(content: bytes, metadata: dict, key_id: str) -> tuple[dict, bytes]:
        if type(content) is not bytes or type(metadata) is not dict:
            raise CryptoError("crypto_invalid_envelope_input")
        payload = {"profile": PROFILE, "algorithm": SIGNATURE_ALGORITHM, "key_id": key_id,
                   "content_digest": hash_bytes(content).as_dict(),
                   "metadata_digest": hash_bytes(canonical_bytes(metadata)).as_dict()}
        return payload, DOMAIN + canonical_bytes(payload)

    def _public(self, folder: Path, key_id: str, at=None) -> Path:
        key = folder / "public.pem"
        key.write_bytes(self.registry.select(key_id, at=at))
        key.chmod(0o600)
        description = self._run(["pkey", "-pubin", "-in", str(key), "-text", "-noout"])
        if b"ML-DSA-65" not in description:
            raise CryptoError("crypto_mldsa65_key_required")
        return key

    def sign(self, content: bytes, metadata: dict, *, key_id: str,
             private_key_path: str | Path) -> dict:
        payload, message = self._message(content, metadata, key_id)
        with tempfile.TemporaryDirectory(prefix="axiom-sign-") as temporary:
            folder = Path(temporary)
            self._public(folder, key_id)
            private = folder / "private.pem"
            descriptor = os.open(private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(_key_bytes(private_key_path, private=True))
            signature = self._run(["pkeyutl", "-sign", "-rawin", "-inkey", str(private)], data=message)
        result = {**payload, "signature": base64.b64encode(signature).decode("ascii")}
        self.verify(content, metadata, result)
        return result

    def verify(self, content: bytes, metadata: dict, envelope: dict, *, at=None) -> dict:
        if type(envelope) is not dict or set(envelope) != {
                "profile", "algorithm", "key_id", "content_digest", "metadata_digest", "signature"}:
            raise CryptoError("crypto_invalid_signature_envelope")
        key_id = envelope["key_id"]
        if type(key_id) is not str:
            raise CryptoError("crypto_invalid_signature_envelope")
        expected, message = self._message(content, metadata, key_id)
        if any(envelope.get(name) != value for name, value in expected.items()):
            raise CryptoError("crypto_signature_binding_mismatch")
        try:
            signature = base64.b64decode(envelope["signature"], validate=True)
        except (ValueError, TypeError) as error:
            raise CryptoError("crypto_invalid_signature_encoding") from error
        if len(signature) != 3309:
            raise CryptoError("crypto_invalid_mldsa65_signature_size")
        with tempfile.TemporaryDirectory(prefix="axiom-verify-") as temporary:
            folder = Path(temporary)
            public = self._public(folder, key_id, at)
            signature_path = folder / "signature.bin"
            signature_path.write_bytes(signature)
            valid = self._run(["pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", str(public),
                               "-sigfile", str(signature_path)], data=message, allow_invalid=True)
            if valid is None:
                raise CryptoError("crypto_signature_invalid")
        return {"signature": "verified", "algorithm": SIGNATURE_ALGORITHM,
                "profile": PROFILE, "key_id": key_id, "provenance": "not_established"}


class CryptographySigner:
    """ML-DSA-65 via the pinned cryptography/OpenSSL native provider.

    This is the preferred portable adapter. Import/algorithm failures are explicit;
    neither RSA nor another ML-DSA parameter set is accepted as a fallback.
    """

    def __init__(self, registry: KeyRegistry):
        try:
            from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey
        except ImportError as error:
            raise CryptoError("crypto_mldsa_provider_unavailable") from error
        self.registry = registry
        self._public_type = MLDSA65PublicKey

    def _public(self, key_id: str, *, at=None):
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        try:
            public = load_pem_public_key(self.registry.select(key_id, at=at))
        except CryptoError:
            raise
        except (ValueError, TypeError) as error:
            raise CryptoError("crypto_invalid_public_key") from error
        if not isinstance(public, self._public_type):
            raise CryptoError("crypto_mldsa65_key_required")
        return public

    def sign(self, content: bytes, metadata: dict, *, key_id: str,
             private_key_path: str | Path) -> dict:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        payload, message = OpenSSLSigner._message(content, metadata, key_id)
        public = self._public(key_id)
        try:
            private = load_pem_private_key(_key_bytes(private_key_path, private=True), password=None)
        except CryptoError:
            raise
        except (ValueError, TypeError) as error:
            raise CryptoError("crypto_invalid_private_key") from error
        if not isinstance(private, MLDSA65PrivateKey) or private.public_key() != public:
            raise CryptoError("crypto_signing_key_does_not_match_trust_anchor")
        signature = private.sign(message)
        return {**payload, "signature": base64.b64encode(signature).decode("ascii")}

    def verify(self, content: bytes, metadata: dict, envelope: dict, *, at=None) -> dict:
        from cryptography.exceptions import InvalidSignature
        if type(envelope) is not dict or set(envelope) != {
                "profile", "algorithm", "key_id", "content_digest", "metadata_digest", "signature"}:
            raise CryptoError("crypto_invalid_signature_envelope")
        key_id = envelope["key_id"]
        if type(key_id) is not str:
            raise CryptoError("crypto_invalid_signature_envelope")
        expected, message = OpenSSLSigner._message(content, metadata, key_id)
        if any(envelope.get(name) != value for name, value in expected.items()):
            raise CryptoError("crypto_signature_binding_mismatch")
        try:
            signature = base64.b64decode(envelope["signature"], validate=True)
        except (ValueError, TypeError) as error:
            raise CryptoError("crypto_invalid_signature_encoding") from error
        if len(signature) != 3309:
            raise CryptoError("crypto_invalid_mldsa65_signature_size")
        try:
            self._public(key_id, at=at).verify(signature, message)
        except InvalidSignature as error:
            raise CryptoError("crypto_signature_invalid") from error
        return {"signature": "verified", "algorithm": SIGNATURE_ALGORITHM,
                "profile": PROFILE, "key_id": key_id, "provenance": "not_established"}
