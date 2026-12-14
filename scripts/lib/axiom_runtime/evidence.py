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
from contextlib import contextmanager, nullcontext

from .crypto import CryptoError, CryptographySigner, OpenSSLSigner, canonical_bytes, hash_bytes, verify_digest


class EvidenceError(ValueError):
    """Stable public failure code without native paths or input bytes."""


class EvidenceStore:
    def __init__(self, root: str | Path, key: bytes, signer: OpenSSLSigner | CryptographySigner | None = None,
                 *, max_bytes: int = 16 * 1024 * 1024, create: bool = True, writable: bool | None = None):
        self._root_fd = None
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as error:
            raise EvidenceError("evidence_aesgcm_dependency_unavailable") from error
        if type(key) is not bytes or len(key) != 32:
            raise EvidenceError("evidence_aes256_key_required")
        if type(max_bytes) is not int or not 1 <= max_bytes <= 256 * 1024 * 1024:
            raise EvidenceError("evidence_invalid_byte_limit")
        if type(create) is not bool or writable is not None and type(writable) is not bool:
            raise EvidenceError("evidence_mode_invalid")
        self.writable = create if writable is None else writable
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.signer = signer
        self._cipher = AESGCM(key)
        if self.root.is_symlink():
            raise EvidenceError("evidence_unsafe_root")
        if create:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            self._root_fd = os.open(self.root, self._directory_flags())
            self._assert_private(os.fstat(self._root_fd), directory=True)
            for name in ("blobs", "receipts"):
                if create:
                    try: os.mkdir(name, 0o700, dir_fd=self._root_fd)
                    except FileExistsError: pass
                descriptor = self._storage(name)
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
        if not self.writable: raise EvidenceError("evidence_readonly_store")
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
        if not self.writable: raise EvidenceError("evidence_readonly_store")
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

    # Native admission limits are separate from old put/list behavior. Names
    # include locks and both names during atomic link publication.
    DETERMINISTIC_NAME_LIMIT = 9000
    DETERMINISTIC_METADATA_LIMIT = 16 * 1024 * 1024
    DETERMINISTIC_CONTENT_LIMIT = 64 * 1024 * 1024
    DETERMINISTIC_CAPS = {
        "native-manual-joined-record-v1": 512 * 1024,
        "native-manual-joined-attempt-v1": 16 * 1024,
        "native-manual-joined-conflict-v1": 32 * 1024,
        "native-manual-record-v1": 128 * 1024,
        "native-manual-attempt-v1": 16 * 1024,
        "native-manual-conflict-v1": 32 * 1024,
        "native-source-lineage-body-v1": 8 * 1024 * 1024,
        "native-source-lineage-manifest-v1": 128 * 1024,
    }
    _DETERMINISTIC_FIELD = "_deterministic_receipt"

    @staticmethod
    def _joined_purpose_profile(purpose, metadata):
        joined = purpose in ("native-manual-joined-record-v1", "native-manual-joined-attempt-v1", "native-manual-joined-conflict-v1")
        if joined != (metadata.get("profile") == "native-manual-joined-assurance-intake-v1"):
            raise EvidenceError("evidence_deterministic_profile_required")

    @staticmethod
    def _deterministic_id(repo_id, purpose, key):
        return hash_bytes(canonical_bytes([
            "AXIOM-DETERMINISTIC-RECEIPT-ID-v1", purpose, repo_id, key])).value[:32]

    @contextmanager
    def _deterministic_lock(self, directory):
        if not self.writable: raise EvidenceError("evidence_readonly_store")
        flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(".write.lock", flags | os.O_CREAT | os.O_EXCL,
                                 0o600, dir_fd=directory)
        except FileExistsError:
            descriptor = os.open(".write.lock", flags, dir_fd=directory)
        try:
            self._assert_private(os.fstat(descriptor))
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            current = os.stat(".write.lock", dir_fd=directory, follow_symlinks=False)
            actual = os.fstat(descriptor)
            if (current.st_dev, current.st_ino) != (actual.st_dev, actual.st_ino):
                raise EvidenceError("evidence_deterministic_lock_changed")
            yield
        finally:
            os.close(descriptor)

    def _deterministic_root(self):
        if self._root_fd is None:
            raise EvidenceError("evidence_store_closed")
        actual = os.fstat(self._root_fd)
        current = self.root.lstat()
        self._assert_private(actual, directory=True)
        if (not stat.S_ISDIR(current.st_mode)
                or (current.st_dev, current.st_ino) != (actual.st_dev, actual.st_ino)):
            raise EvidenceError("evidence_deterministic_root_changed")

    @staticmethod
    def _deterministic_stat(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_ctime_ns, info.st_nlink, info.st_mode, info.st_uid)

    def _deterministic_inventory(self, directory, *, maximum):
        names = []
        with os.scandir(directory) as entries:
            for entry in entries:
                names.append(entry.name)
                if len(names) > maximum:
                    raise EvidenceError("evidence_deterministic_name_limit")
        return tuple((name, self._deterministic_stat(os.stat(
            name, dir_fd=directory, follow_symlinks=False))) for name in sorted(names))

    def _deterministic_read(self, directory, name, maximum):
        """Read selected object; authenticate before its sole alias is removed."""
        try:
            descriptor = os.open(name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0), dir_fd=directory)
        except FileNotFoundError:
            return None, None
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                    or stat.S_IMODE(before.st_mode) != 0o600 or before.st_nlink not in (1, 2)):
                raise EvidenceError("evidence_deterministic_unsafe_object")
            if before.st_size > maximum:
                raise EvidenceError("evidence_deterministic_object_limit")
            alias = None
            if before.st_nlink == 2:
                matches = []
                for candidate, facts in self._deterministic_inventory(directory, maximum=10000):
                    if candidate != name and facts[:2] == (before.st_dev, before.st_ino):
                        matches.append(candidate)
                if len(matches) != 1 or re.fullmatch(r"\.[a-f0-9]{32}\.tmp", matches[0]) is None:
                    raise EvidenceError("evidence_deterministic_partial_present")
                temporary = os.stat(matches[0], dir_fd=directory, follow_symlinks=False)
                if self._deterministic_stat(temporary) != self._deterministic_stat(before):
                    raise EvidenceError("evidence_deterministic_partial_present")
                alias = (name, matches[0], self._deterministic_stat(before))
            raw = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (len(raw) > maximum or self._deterministic_stat(before) != self._deterministic_stat(after)
                    or self._deterministic_stat(current) != self._deterministic_stat(after)):
                raise EvidenceError("evidence_deterministic_object_changed")
            return raw, alias

    def _deterministic_blob(self, blobs, digest, size, maximum=None):
        if (type(digest) is not dict or digest.get("algorithm") != "sha512"
                or re.fullmatch(r"[a-f0-9]{128}", digest.get("value", "")) is None):
            raise EvidenceError("evidence_invalid_content_digest")
        name = digest["value"] + ".blob"
        raw, alias = self._deterministic_read(blobs, name, min(self.max_bytes, maximum if maximum is not None else self.max_bytes) + 32)
        if raw is None:
            raise EvidenceError("evidence_deterministic_content_missing")
        content = self._decrypt(raw, ("AXIOM-BLOB-v1:sha512:" + digest["value"]).encode())
        verify_digest(content, digest)
        if type(size) is not int or len(content) != size:
            raise EvidenceError("evidence_size_mismatch")
        return content, alias

    def _deterministic_existing(self, receipts, blobs, repo_id, identifier, binding):
        raw, receipt_alias = self._deterministic_read(receipts, identifier + ".receipt", 2 * 1024 * 1024)
        if raw is None:
            return None, None, []
        try:
            record = json.loads(self._decrypt(raw, ("AXIOM-RECEIPT-v1:" + repo_id + ":" + identifier).encode()))
            if (type(record["schema_version"]) is not int or record["schema_version"] != 1 or record["id"] != identifier
                    or record["repository_id"] != repo_id or type(record["metadata"]) is not dict
                    or canonical_bytes(record["metadata"].get(self._DETERMINISTIC_FIELD)) != canonical_bytes(binding)
                    or record["signature"] is not None
                    or set(record) != {"schema_version", "id", "repository_id", "content_digest", "size_bytes", "metadata", "signature", "verification"}
                    or canonical_bytes(record["verification"]) != canonical_bytes({"content": "sha512_verified", "signature": "unsigned", "provenance": "unverified"})):
                raise EvidenceError("evidence_deterministic_binding_mismatch")
            cap = min(self.max_bytes, self.DETERMINISTIC_CAPS[binding["purpose"]])
            if type(record["size_bytes"]) is not int or not 0 <= record["size_bytes"] <= cap:
                raise EvidenceError("evidence_deterministic_object_limit")
            content, blob_alias = self._deterministic_blob(blobs, record["content_digest"], record["size_bytes"], cap)
            if len(content) > self.DETERMINISTIC_CAPS[binding["purpose"]]:
                raise EvidenceError("evidence_deterministic_object_limit")
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise EvidenceError("evidence_deterministic_invalid_receipt") from error
        aliases = [(receipts, receipt_alias)] if receipt_alias else []
        if blob_alias:
            aliases.append((blobs, blob_alias))
        return record, content, aliases

    def _deterministic_owned_core(self, receipts, blobs, repo_id, binding, metadata, verified):
        """Authenticate retained ownership; never recreate a missing dependency.

        Only the server-reserved native namespace gives this metadata meaning.
        The caller invokes this during bounded preflight, outside the DB fence.
        """
        self._joined_purpose_profile(binding["purpose"], metadata)
        record_purpose = "native-manual-joined-record-v1" if binding["purpose"] == "native-manual-joined-attempt-v1" else "native-manual-record-v1"
        finished = binding["purpose"] in ("native-manual-attempt-v1", "native-manual-joined-attempt-v1") and metadata.get("phase") == "finished"
        if not finished:
            if "owned_core" in metadata:
                raise EvidenceError("evidence_deterministic_owned_core_invalid")
            return
        processing = metadata.get("processing_key")
        reference = metadata.get("owned_core")
        if (type(processing) is not str or re.fullmatch(r"[a-f0-9]{64}", processing) is None
                or type(reference) is not dict
                or set(reference) != {"profile", "id", "content_digest", "receipt_digest"}
                or reference.get("profile") != "axiom-evidence-v1"
                or type(reference.get("id")) is not str
                or reference["id"] != self._deterministic_id(repo_id, record_purpose, processing)
                or type(reference.get("content_digest")) is not dict
                or set(reference["content_digest"]) != {"algorithm", "value"}
                or reference["content_digest"].get("algorithm") != "sha512"
                or type(reference["content_digest"].get("value")) is not str
                or re.fullmatch(r"[a-f0-9]{128}", reference["content_digest"]["value"]) is None
                or type(reference.get("receipt_digest")) is not str
                or re.fullmatch(r"[a-f0-9]{128}", reference["receipt_digest"]) is None):
            raise EvidenceError("evidence_deterministic_owned_core_invalid")
        expected = canonical_bytes(reference)
        if reference["id"] in verified:
            if verified[reference["id"]] != (expected, binding["profile"]):
                raise EvidenceError("evidence_deterministic_owned_core_changed")
            return
        core_binding = {"version": 1, "purpose": record_purpose, "key": processing,
                        "repository_id": repo_id, "profile": binding["profile"]}
        record, _, aliases = self._deterministic_existing(
            receipts, blobs, repo_id, reference["id"], core_binding)
        if record is None:
            raise EvidenceError("evidence_deterministic_owned_core_missing")
        # Unreconciled dependency aliases are preserved; only the selected
        # object's fully authenticated alias reconciliation remains supported.
        if aliases:
            raise EvidenceError("evidence_deterministic_partial_present")
        core_metadata = {"profile": binding["profile"], "classification": "recorded_manual_result",
                         "processing_key": processing, self._DETERMINISTIC_FIELD: core_binding}
        actual = {"profile": "axiom-evidence-v1", "id": record["id"],
                  "content_digest": record["content_digest"],
                  "receipt_digest": hash_bytes(canonical_bytes({k: v for k, v in record.items()
                                                              if k != "verification"})).value}
        if canonical_bytes(record["metadata"]) != canonical_bytes(core_metadata) or canonical_bytes(actual) != expected:
            raise EvidenceError("evidence_deterministic_owned_core_changed")
        verified[reference["id"]] = (expected, binding["profile"])

    @staticmethod
    def _deterministic_parallel_first(token, now, identifier, digest):
        """Only this receipt/blob may have appeared since first preflight."""
        receipt_name, blob_name = identifier + ".receipt", digest + ".blob"
        old_receipts, old_blobs = map(dict, token)
        new_receipts, new_blobs = map(dict, now)
        if receipt_name in old_receipts or receipt_name not in new_receipts:
            return False
        del new_receipts[receipt_name]
        if blob_name not in old_blobs:
            if blob_name not in new_blobs:
                return False
            del new_blobs[blob_name]
        return new_receipts == old_receipts and new_blobs == old_blobs

    def _deterministic_quota(self, receipts, blobs, repo_id, identifier, binding, aliases, incoming):
        inventory = self._deterministic_inventory(receipts, maximum=self.DETERMINISTIC_NAME_LIMIT)
        blob_before = self._deterministic_inventory(blobs, maximum=10000)
        known_receipt_temps = {alias[1] for directory, alias in aliases if directory == receipts}
        known_blob_temps = {alias[1] for directory, alias in aliases if directory == blobs}
        metadata_bytes = native_bytes = 0
        ownership = []
        for name, info in inventory:
            if name == ".write.lock":
                self._assert_private(os.stat(name, dir_fd=receipts, follow_symlinks=False))
                continue
            if name in known_receipt_temps:
                continue
            if re.fullmatch(r"[a-f0-9]{32}\.receipt", name) is None:
                raise EvidenceError("evidence_deterministic_partial_present")
            if name == identifier + ".receipt":
                raw, _ = self._deterministic_read(receipts, name, 2 * 1024 * 1024)
                plain = self._decrypt(raw, ("AXIOM-RECEIPT-v1:" + repo_id + ":" + name[:-8]).encode())
                record = json.loads(plain)
            else:
                # Other receipts are bounded metadata only; no foreign bodies.
                record = self._record(repo_id, name[:-8])
                plain = canonical_bytes(record)
            metadata_bytes += len(plain)
            if metadata_bytes > self.DETERMINISTIC_METADATA_LIMIT:
                raise EvidenceError("evidence_deterministic_metadata_limit")
            saved = record["metadata"].get(self._DETERMINISTIC_FIELD)
            if saved is not None:
                if (type(saved) is not dict or type(saved.get("version")) is not int or saved.get("version") != 1
                        or saved.get("purpose") not in self.DETERMINISTIC_CAPS
                        or saved.get("repository_id") != repo_id
                        or set(saved) != {"version", "purpose", "key", "repository_id", "profile"}
                        or saved.get("profile") != record["metadata"].get("profile")
                        or type(saved.get("key")) is not str
                        or re.fullmatch(r"[a-f0-9]{64}", saved["key"]) is None
                        or self._deterministic_id(repo_id, saved["purpose"], saved["key"]) != record["id"]
                        or type(record["size_bytes"]) is not int or record["size_bytes"] < 0
                        or record["size_bytes"] > self.DETERMINISTIC_CAPS[saved["purpose"]]):
                    raise EvidenceError("evidence_deterministic_binding_mismatch")
                self._joined_purpose_profile(saved["purpose"], record["metadata"])
                native_bytes += record["size_bytes"]
                ownership.append((saved, record["metadata"]))
        if native_bytes > self.DETERMINISTIC_CONTENT_LIMIT:
            raise EvidenceError("evidence_deterministic_content_limit")
        # Authenticate all extant FINISHED ownership, including receipts from
        # jobs which failed after publication. Dedup is operation-local only.
        verified = {}
        for saved_binding, metadata in ownership:
            self._deterministic_owned_core(receipts, blobs, repo_id, saved_binding, metadata, verified)
        self._deterministic_owned_core(receipts, blobs, repo_id, binding, incoming, verified)
        blob_inventory = self._deterministic_inventory(blobs, maximum=10000)
        if (blob_inventory != blob_before
                or self._deterministic_inventory(receipts, maximum=self.DETERMINISTIC_NAME_LIMIT) != inventory):
            raise EvidenceError("evidence_deterministic_state_changed")
        for name, info in blob_inventory:
            if name == ".write.lock" or name in known_blob_temps:
                continue
            if re.fullmatch(r"[a-f0-9]{128}\.blob", name) is None:
                raise EvidenceError("evidence_deterministic_partial_present")
            if (not stat.S_ISREG(info[6]) or info[7] != os.geteuid()
                    or stat.S_IMODE(info[6]) & 0o077):
                raise EvidenceError("evidence_deterministic_unsafe_object")
            # Unexplained hardlinks/partials cannot be treated as free quota.
            if info[5] != 1 and not any(directory == blobs and alias[0] == name for directory, alias in aliases):
                raise EvidenceError("evidence_deterministic_partial_present")
        return (inventory, blob_inventory), metadata_bytes, native_bytes

    def _deterministic_unlink_alias(self, directory, alias):
        if not self.writable: raise EvidenceError("evidence_readonly_store")
        final, temporary, expected = alias
        a = os.stat(final, dir_fd=directory, follow_symlinks=False)
        b = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
        if (self._deterministic_stat(a) != expected or self._deterministic_stat(b) != expected
                or a.st_nlink != 2 or stat.S_IMODE(a.st_mode) != 0o600):
            raise EvidenceError("evidence_deterministic_object_changed")
        os.unlink(temporary, dir_fd=directory)
        os.fsync(directory)
        current = os.stat(final, dir_fd=directory, follow_symlinks=False)
        self._assert_private(current)
        if (current.st_dev, current.st_ino, current.st_size) != expected[:3]:
            raise EvidenceError("evidence_deterministic_object_changed")

    def put_deterministic(self, repo_id, *, purpose, key, content, metadata,
                          check=lambda: None, publish_guard=None):
        """Trusted native port; caller identity is not an HTTP receipt ID.

        Preflight authenticates bounded metadata outside the DB claim fence.
        Publication consistently acquires DB fence before filesystem locks.
        Unknown partials are preserved and refused, never garbage-collected.
        Well-formed v1 blobs belong to a shared cross-repository pool; absence
        of a native receipt is not a global orphan/authority determination.
        """
        if not self.writable: raise EvidenceError("evidence_readonly_store")
        self._repo(repo_id)
        if type(purpose) is not str or purpose not in self.DETERMINISTIC_CAPS:
            raise EvidenceError("evidence_deterministic_invalid_purpose")
        if (type(key) is not str or re.fullmatch(r"[a-f0-9]{64}", key) is None
                or type(content) is not bytes or len(content) > min(self.max_bytes, self.DETERMINISTIC_CAPS[purpose])
                or type(metadata) is not dict or self._DETERMINISTIC_FIELD in metadata):
            raise EvidenceError("evidence_deterministic_invalid_input")
        saved = json.loads(canonical_bytes(metadata))
        if len(canonical_bytes(saved)) > 1024 * 1024:
            raise EvidenceError("evidence_metadata_limit")
        if type(saved.get("profile")) is not str or not saved["profile"]:
            raise EvidenceError("evidence_deterministic_profile_required")
        identifier = self._deterministic_id(repo_id, purpose, key)
        self._joined_purpose_profile(purpose, saved)
        binding = {"version": 1, "purpose": purpose, "key": key,
                   "repository_id": repo_id, "profile": saved["profile"]}
        saved[self._DETERMINISTIC_FIELD] = binding
        digest = hash_bytes(content)
        record = {"schema_version": 1, "id": identifier, "repository_id": repo_id,
                  "content_digest": digest.as_dict(), "size_bytes": len(content),
                  "metadata": saved, "signature": None,
                  "verification": {"content": "sha512_verified", "signature": "unsigned", "provenance": "unverified"}}
        raw_record = canonical_bytes(record)
        check(); self._deterministic_root()
        receipts = self._receipts(repo_id, create=True)
        try:
            blobs = self._storage("blobs")
        except BaseException:
            os.close(receipts)
            raise
        try:
            with self._deterministic_lock(receipts), self._deterministic_lock(blobs):
                existing, previous, aliases = self._deterministic_existing(receipts, blobs, repo_id, identifier, binding)
                # A blob linked before its receipt is unauthoritative. Reuse it
                # only after full hash/tag validation against this exact body.
                if existing is None:
                    name = digest.value + ".blob"
                    raw, alias = self._deterministic_read(blobs, name, min(self.max_bytes, self.DETERMINISTIC_CAPS[purpose]) + 32)
                    if raw is not None:
                        retained = self._decrypt(raw, ("AXIOM-BLOB-v1:sha512:" + digest.value).encode())
                        verify_digest(retained, digest)
                        if alias: aliases.append((blobs, alias))
                token, metadata_bytes, native_bytes = self._deterministic_quota(
                    receipts, blobs, repo_id, identifier, binding, aliases, saved)
                if existing is None:
                    reserve = 4 if purpose == "native-manual-attempt-v1" and saved.get("phase") == "started" else 2
                    if len(token[0]) + reserve > self.DETERMINISTIC_NAME_LIMIT:
                        raise EvidenceError("evidence_deterministic_name_limit")
                    if metadata_bytes + len(raw_record) > self.DETERMINISTIC_METADATA_LIMIT:
                        raise EvidenceError("evidence_deterministic_metadata_limit")
                    if native_bytes + len(content) > self.DETERMINISTIC_CONTENT_LIMIT:
                        raise EvidenceError("evidence_deterministic_content_limit")
            check(); self._deterministic_root()
            guard = publish_guard() if publish_guard is not None else nullcontext()
            with guard:
                check(); self._deterministic_root()
                with self._deterministic_lock(receipts), self._deterministic_lock(blobs):
                    current, current_content, current_aliases = self._deterministic_existing(
                        receipts, blobs, repo_id, identifier, binding)
                    now = (self._deterministic_inventory(receipts, maximum=self.DETERMINISTIC_NAME_LIMIT),
                           self._deterministic_inventory(blobs, maximum=10000))
                    if now != token:
                        # A competing exact first publication is the sole
                        # exception. Unrelated new FINISHED witnesses/dependency
                        # changes must never use an existing-current bypass.
                        if (existing is not None or current is None or current_aliases
                                or current_content != content
                                or canonical_bytes(current["metadata"]) != canonical_bytes(saved)
                                or not self._deterministic_parallel_first(token, now, identifier, digest.value)):
                            raise EvidenceError("evidence_deterministic_state_changed")
                    else:
                        if current is None:
                            current_aliases = aliases
                        for directory, alias in current_aliases:
                            self._deterministic_unlink_alias(directory, alias)
                    if current is not None:
                        outcome = "duplicate" if current_content == content and canonical_bytes(current["metadata"]) == canonical_bytes(saved) else "conflict"
                        result = {"outcome": outcome, "receipt": current, "existing_receipt": current}
                    else:
                        # Both temporary+final names count; reserve4 never
                        # exempts this actual link-boundary capacity check.
                        if len(now[0]) + 2 > self.DETERMINISTIC_NAME_LIMIT:
                            raise EvidenceError("evidence_deterministic_name_limit")
                        self._atomic_write(blobs, digest.value + ".blob", self._encrypt(content,
                            ("AXIOM-BLOB-v1:sha512:" + digest.value).encode()))
                        retained, _ = self._deterministic_blob(blobs, digest.as_dict(), len(content), self.DETERMINISTIC_CAPS[purpose])
                        if retained != content:
                            raise EvidenceError("evidence_deterministic_content_mismatch")
                        created = self._atomic_write(receipts, identifier + ".receipt", self._encrypt(
                            raw_record, ("AXIOM-RECEIPT-v1:" + repo_id + ":" + identifier).encode()))
                        if not created:
                            raise EvidenceError("evidence_deterministic_state_changed")
                        retained, retained_content, leftover = self._deterministic_existing(
                            receipts, blobs, repo_id, identifier, binding)
                        if retained_content != content or canonical_bytes(retained["metadata"]) != canonical_bytes(saved) or leftover:
                            raise EvidenceError("evidence_deterministic_publication_failed")
                        result = {"outcome": "created", "receipt": retained, "existing_receipt": None}
                check(); self._deterministic_root()
            check()
            return result
        finally:
            os.close(blobs)
            os.close(receipts)
