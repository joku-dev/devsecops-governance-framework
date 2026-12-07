"""Encrypted content-addressed evidence and separately scoped immutable receipts.

A digest identifies content, not authority. Receipts bind a repository and exact
metadata to that content; reusing bytes never imports another receipt's Trust.
Paths and encryption keys are deployment configuration, never request fields.
"""
from __future__ import annotations

import json
import fcntl
import os
from pathlib import Path
import re
import stat
import uuid

from .crypto import CryptoError, CryptographySigner, OpenSSLSigner, canonical_bytes, hash_bytes, verify_digest


class EvidenceError(ValueError):
    """Stable public failure code without native paths or input bytes."""


class EvidenceStore:
    def __init__(self, root: str | Path, key: bytes, signer: OpenSSLSigner | CryptographySigner | None = None,
                 *, max_bytes: int = 16 * 1024 * 1024):
        self._root_fd = None
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as error:
            raise EvidenceError("evidence_aesgcm_dependency_unavailable") from error
        if type(key) is not bytes or len(key) != 32:
            raise EvidenceError("evidence_aes256_key_required")
        if type(max_bytes) is not int or not 1 <= max_bytes <= 256 * 1024 * 1024:
            raise EvidenceError("evidence_invalid_byte_limit")
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.signer = signer
        self._cipher = AESGCM(key)
        if self.root.is_symlink():
            raise EvidenceError("evidence_unsafe_root")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            self._root_fd = os.open(self.root, self._directory_flags())
            self._assert_private(os.fstat(self._root_fd), directory=True)
            for name in ("blobs", "receipts"):
                descriptor = self._directory(self._root_fd, name)
                os.close(descriptor)
        except (OSError, EvidenceError) as error:
            self.close()
            raise EvidenceError("evidence_unsafe_root") from error

    @staticmethod
    def _directory_flags() -> int:
        return os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)

    @staticmethod
    def _assert_private(info: os.stat_result, *, directory: bool = False) -> None:
        required_type = stat.S_ISDIR if directory else stat.S_ISREG
        if (not required_type(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077
                or (not directory and info.st_nlink != 1)):
            raise EvidenceError("evidence_unsafe_storage_permissions")

    def _directory(self, parent: int, name: str) -> int:
        try:
            os.mkdir(name, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        descriptor = os.open(name, self._directory_flags(), dir_fd=parent)
        try:
            self._assert_private(os.fstat(descriptor), directory=True)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    def close(self) -> None:
        if self._root_fd is not None:
            os.close(self._root_fd)
            self._root_fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        try:
            self.close()
        except OSError:
            pass

    def _storage(self, name: str) -> int:
        if self._root_fd is None:
            raise EvidenceError("evidence_store_closed")
        descriptor = os.open(name, self._directory_flags(), dir_fd=self._root_fd)
        try:
            self._assert_private(os.fstat(descriptor), directory=True)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    @staticmethod
    def _repo(repo_id: str) -> str:
        if type(repo_id) is not str or not repo_id or len(repo_id) > 1024 or any(ord(c) < 32 for c in repo_id):
            raise EvidenceError("evidence_invalid_repository")
        return hash_bytes(repo_id.encode("utf-8")).value

    def _receipts(self, repo_id: str, *, create: bool) -> int:
        parent = self._storage("receipts")
        try:
            name = self._repo(repo_id)
            if create:
                return self._directory(parent, name)
            descriptor = os.open(name, self._directory_flags(), dir_fd=parent)
            try:
                self._assert_private(os.fstat(descriptor), directory=True)
            except BaseException:
                os.close(descriptor)
                raise
            return descriptor
        finally:
            os.close(parent)

    @staticmethod
    def _read(directory: int, name: str, limit: int) -> bytes:
        descriptor = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0), dir_fd=directory)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            EvidenceStore._assert_private(info)
            if info.st_size > limit:
                raise EvidenceError("evidence_stored_byte_limit")
            content = stream.read(limit + 1)
            if len(content) > limit:
                raise EvidenceError("evidence_stored_byte_limit")
            return content

    @staticmethod
    def _write_once(directory: int, name: str, content: bytes) -> bool:
        flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        # Concurrent openat(O_CREAT) calls can return ENOENT during first
        # creation on macOS. Elect one creator atomically; all other writers
        # open the persistent existing lock without a competing create.
        try:
            lock = os.open(".write.lock", flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        except FileExistsError:
            lock = os.open(".write.lock", flags, dir_fd=directory)
        try:
            EvidenceStore._assert_private(os.fstat(lock))
            fcntl.flock(lock, fcntl.LOCK_EX)
            return EvidenceStore._atomic_write(directory, name, content)
        finally:
            os.close(lock)

    @staticmethod
    def _atomic_write(directory: int, name: str, content: bytes) -> bool:
        temporary = "." + uuid.uuid4().hex + ".tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                             | getattr(os, "O_NOFOLLOW", 0), 0o600, dir_fd=directory)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
                created = True
            except FileExistsError:
                created = False
        finally:
            os.unlink(temporary, dir_fd=directory)
        os.fsync(directory)
        return created

    def _encrypt(self, raw: bytes, aad: bytes) -> bytes:
        nonce = os.urandom(12)
        return b"AXE1" + nonce + self._cipher.encrypt(nonce, raw, aad)

    def _decrypt(self, raw: bytes, aad: bytes) -> bytes:
        if len(raw) < 32 or raw[:4] != b"AXE1":
            raise EvidenceError("evidence_invalid_encryption_envelope")
        try:
            return self._cipher.decrypt(raw[4:16], raw[16:], aad)
        except Exception as error:
            from cryptography.exceptions import InvalidTag
            if isinstance(error, InvalidTag):
                raise EvidenceError("evidence_authentication_failed") from error
            raise

    @staticmethod
    def _signature_metadata(repo_id: str, metadata: dict) -> dict:
        return {"repository_id": repo_id, "metadata": metadata}

    def put(self, repo_id: str, content: bytes, metadata: dict, *, signature: dict | None = None) -> dict:
        self._repo(repo_id)
        if type(content) is not bytes or len(content) > self.max_bytes or type(metadata) is not dict:
            raise EvidenceError("evidence_invalid_or_oversized_input")
        # Deep copy through the strict serializer; callers cannot mutate saved context.
        saved_metadata = json.loads(canonical_bytes(metadata))
        if len(canonical_bytes(saved_metadata)) > 1024 * 1024:
            raise EvidenceError("evidence_metadata_limit")
        verification = {"content": "sha512_verified", "signature": "unsigned", "provenance": "unverified"}
        if signature is not None:
            if self.signer is None:
                raise EvidenceError("evidence_signature_verifier_unavailable")
            verification.update(self.signer.verify(content, self._signature_metadata(repo_id, saved_metadata), signature))
        digest = hash_bytes(content)
        record = {"schema_version": 1, "id": uuid.uuid4().hex, "repository_id": repo_id,
                  "content_digest": digest.as_dict(), "size_bytes": len(content),
                  "metadata": saved_metadata, "signature": signature,
                  "verification": verification}
        blobs = self._storage("blobs")
        try:
            name = digest.value + ".blob"
            aad = ("AXIOM-BLOB-v1:sha512:" + digest.value).encode("ascii")
            self._write_once(blobs, name, self._encrypt(content, aad))
            # Dedup only reuses content after authenticating the existing ciphertext.
            retained = self._decrypt(self._read(blobs, name, self.max_bytes + 32), aad)
            verify_digest(retained, digest)
        finally:
            os.close(blobs)
        receipts = self._receipts(repo_id, create=True)
        try:
            aad = ("AXIOM-RECEIPT-v1:" + repo_id + ":" + record["id"]).encode("utf-8")
            if not self._write_once(receipts, record["id"] + ".receipt",
                                    self._encrypt(canonical_bytes(record), aad)):
                raise EvidenceError("evidence_receipt_collision")
        finally:
            os.close(receipts)
        return record

    def _record(self, repo_id: str, evidence_id: str) -> dict:
        if type(evidence_id) is not str or not re.fullmatch("[a-f0-9]{32}", evidence_id):
            raise EvidenceError("evidence_not_found")
        try:
            receipts = self._receipts(repo_id, create=False)
            try:
                aad = ("AXIOM-RECEIPT-v1:" + repo_id + ":" + evidence_id).encode("utf-8")
                raw = self._decrypt(self._read(receipts, evidence_id + ".receipt", 2 * 1024 * 1024), aad)
            finally:
                os.close(receipts)
        except FileNotFoundError as error:
            raise EvidenceError("evidence_not_found") from error
        try:
            record = json.loads(raw)
            if (record["id"] != evidence_id or record["repository_id"] != repo_id
                    or record["schema_version"] != 1 or type(record["metadata"]) is not dict):
                raise EvidenceError("evidence_receipt_binding_mismatch")
        except (KeyError, ValueError, TypeError) as error:
            raise EvidenceError("evidence_invalid_receipt") from error
        return record

    def get(self, repo_id: str, evidence_id: str) -> tuple[bytes, dict]:
        record = self._record(repo_id, evidence_id)
        digest = record["content_digest"]
        if (type(digest) is not dict or digest.get("algorithm") != "sha512"
                or not re.fullmatch("[a-f0-9]{128}", digest.get("value", ""))):
            raise EvidenceError("evidence_invalid_content_digest")
        blobs = self._storage("blobs")
        try:
            aad = ("AXIOM-BLOB-v1:sha512:" + digest["value"]).encode("ascii")
            content = self._decrypt(self._read(blobs, digest["value"] + ".blob", self.max_bytes + 32), aad)
        finally:
            os.close(blobs)
        verify_digest(content, digest)
        if len(content) != record["size_bytes"]:
            raise EvidenceError("evidence_size_mismatch")
        # Revocation/expiry are checked on each read; historical receipts stay intact.
        record["verification"] = {"content": "sha512_verified", "signature": "unsigned", "provenance": "unverified"}
        if record["signature"] is not None:
            if self.signer is None:
                record["verification"]["signature"] = "verifier_unavailable"
            else:
                try:
                    record["verification"].update(self.signer.verify(content,
                        self._signature_metadata(repo_id, record["metadata"]), record["signature"]))
                except CryptoError as error:
                    record["verification"].update({"signature": "invalid", "reason": str(error)})
        return content, record

    def list(self, repo_id: str) -> list[dict]:
        try:
            descriptor = self._receipts(repo_id, create=False)
        except FileNotFoundError:
            return []
        try:
            names = sorted(os.listdir(descriptor))
        finally:
            os.close(descriptor)
        if len(names) > 10000:
            raise EvidenceError("evidence_listing_limit")
        result = []
        for name in names:
            if not re.fullmatch("[a-f0-9]{32}\\.receipt", name):
                continue
            record = self._record(repo_id, name[:-8])
            # Listing decrypts receipts; it is not a fresh content/signature check.
            record["verification"] = {"content": "not_checked", "signature": "not_checked", "provenance": "unverified"}
            result.append(record)
        return result
