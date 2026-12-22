"""Signed immutable runtime packages, independent of the installed application.

Trust anchors are supplied by the operator. Archive keys, names, modes and sizes
are never trusted before bounded parsing and ML-DSA verification. Extraction
does not execute packaged Python and never replaces an existing release.
"""
from __future__ import annotations

from collections.abc import Callable
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unicodedata

from .crypto import CryptographySigner, KeyRegistry, TrustKey, canonical_bytes, hash_bytes


PACKAGE_PROFILE = "axiom-runtime-package-v1"
SIGNING_CONTEXT = {"purpose": "axiom-runtime-release", "package_profile": PACKAGE_PROFILE}
MANIFEST_NAME = ".axiom-package-manifest.json"
SIGNATURE_NAME = ".axiom-package-signature.json"
MAX_FILES = 12000
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_METADATA_BYTES = 8 * 1024 * 1024
RUNTIME_ROOTS = frozenset(("scripts", "services/control-center-api", "schemas", "model", "policies",
                           "architecture", "releases", "config", "status", "generated", "docs", ".agents", ".github"))
FORBIDDEN_PARTS = frozenset((".git", ".svn", ".hg", "__pycache__", "node_modules", ".DS_Store",
                             ".aws", ".ssh", ".venv", "venv", ".pytest_cache", ".mypy_cache"))
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".sqlite", ".sqlite3", ".db", ".pyc")
# Fixed, non-executable inputs for the synthetic lifecycle examples. Never select
# the whole test tree or include a consumer's live ledger by default.
LIFECYCLE_EXAMPLES = frozenset((
    "tests/fixtures/governance-lifecycle/clg02-index.json",
    "tests/fixtures/governance-lifecycle/resources/closure-approval.json",
    "tests/fixtures/governance-lifecycle/resources/decision-approval.json",
    "tests/fixtures/governance-lifecycle/resources/remediation-work.json",
    "tests/fixtures/governance-lifecycle/resources/synthetic-fail-acceptance.json",
    "tests/fixtures/governance-lifecycle/resources/synthetic-fail-report.json",
    "tests/fixtures/governance-lifecycle/resources/synthetic-pass-acceptance.json",
    "tests/fixtures/governance-lifecycle/resources/synthetic-pass-report.json",
))
# Only the two retained operator commands need these synthetic review inputs.
# Exclude adjacent provider responses, decision files and test code from this selection.
DOCUMENT_REVIEW_INPUTS = {
    "scripts/prepare_document_consistency_semantic_catalog_run.py": (
        "tests/fixtures/document-consistency-review-semantic/manifest.json",
        "tests/fixtures/document-consistency-review-semantic/source-a.md",
        "tests/fixtures/document-consistency-review-semantic/source-b.md",
        "tests/fixtures/document-consistency-review-semantic/source-document-register.yaml",
    ),
    "scripts/validate_document_consistency_review_operations.py": (
        "tests/fixtures/document-consistency-review-semantic/manifest.json",
        "tests/fixtures/document-consistency-review-semantic-v2/manifest.json",
        "tests/fixtures/document-consistency-review-operations/synthetic-ledger.json",
    ),
}
TEST_ONLY_SERVICES = frozenset((
    "services/control-center-api/tests/oidc_test_provider.py",
    "services/control-center-api/tests/shared_runtime_test_server.py",
))
PRIVATE_KEY_HEADER = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")
COMPATIBILITY_REGISTRY = "config/portable-runtime-compatibility.json"
ASSESSMENT_MODULE = "scripts/lib/axiom_runtime/assessments.py"
SIGNING_POLICY = "policies/opa/artifact_signing.rego"
SIGNING_PAIR = "config/axiom-artifact-signing-pair.json"
# Pre-contract readers shipped with the same deny rule. Limit the compatibility
# exception to these exact bytes, independent of the manifest's Git label.
LEGACY_SIGNING_POLICY = "1c0d59a4587d9ed21f81f1b27318de66b24db55b30f4cfaa20cb52b85ab3013c"
LEGACY_ASSESSMENTS = frozenset((
    "f62961abbe0e7dd57cbc59a028022d7a54d818623d1bbb673ef51c537c4b91d4",  # ea69c590
    "89a3c63e57729b04eb0a35996ee322f6a4463e5538b1cf7d9b5ee9136d11283b",  # 5155060f
    "a03eac6444bfacb2d7d7b519a0df866b428d46a5703f64888366a5b51d296c9d",  # 6d9cddc3
    "8dabeff39a8811ef3662d2f29227b12384cbe0b34f0715e2c86274ab4a3b78e0",  # 96927fb0
    "3439bef8ef1bb540e3172799b2856d152f86b56624bc1a8cfe6dd2cb950e0268",  # fc596dca
))
# Installer-owned pins for the released-l1 reader. Never load code from a candidate.
DEVSECOPS_BASELINE = {
    "id": "l1-baseline-v1.1.3", "package": "releases/l1/v1.1.3",
    "manifest_sha256": "8af833f2786e176544e2e73ed7dcb594d2af7c988a56208fb0fef986b9486b7d",
}
ARCHITECTURE_BASELINE = {
    "id": "architecture-baseline-l1-v0.1.0", "package": "releases/architecture/l1/v0.1.0",
    "manifest_sha256": "55070535fd3a7f82b693d423b660dbe42351ac71736a97419b6a7536a55464df",
}


class PackageError(ValueError):
    pass


def _json(raw: bytes) -> dict:
    def unique(pairs):
        value = {}
        for key, entry in pairs:
            if key in value:
                raise PackageError("package_duplicate_json_key")
            value[key] = entry
        return value
    def invalid(_):
        raise PackageError("package_nonfinite_json")
    try:
        value = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise PackageError("package_invalid_json") from error
    if type(value) is not dict:
        raise PackageError("package_json_object_required")
    return value


def safe_relative(name: str) -> str:
    if (type(name) is not str or not name or len(name.encode("utf-8")) > 1024 or "\\" in name
            or any(ord(char) < 32 or ord(char) == 127 for char in name)):
        raise PackageError("package_unsafe_path")
    if name in TEST_ONLY_SERVICES:
        raise PackageError("package_test_service_excluded")
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in name.split("/")):
        raise PackageError("package_unsafe_path")
    if any(part in FORBIDDEN_PARTS or part.startswith((".venv-", ".env")) for part in path.parts):
        raise PackageError("package_excluded_path")
    if path.name in (MANIFEST_NAME, SIGNATURE_NAME, "runtime.json", "credentials.json"):
        raise PackageError("package_reserved_or_secret_path")
    if path.name.lower().endswith(SECRET_SUFFIXES):
        raise PackageError("package_secret_or_generated_file")
    return name


def load_trust_registry(path: str | Path) -> KeyRegistry:
    registry_path = Path(path)
    if not registry_path.is_absolute() or registry_path.is_symlink() or not registry_path.is_file():
        raise PackageError("package_operator_trust_registry_required")
    if registry_path.stat().st_size > 1024 * 1024:
        raise PackageError("package_trust_registry_limit")
    data = _json(registry_path.read_bytes())
    if set(data) != {"schema_version", "keys"} or data["schema_version"] != 1 or type(data["keys"]) is not list:
        raise PackageError("package_invalid_trust_registry")
    keys = {}
    for row in data["keys"]:
        if type(row) is not dict:
            raise PackageError("package_invalid_trust_key")
        try:
            key = TrustKey(**row)
        except TypeError as error:
            raise PackageError("package_invalid_trust_key") from error
        if key.key_id in keys or key.public_key_sha512 is None:
            raise PackageError("package_pinned_unique_trust_key_required")
        keys[key.key_id] = key
    if not keys:
        raise PackageError("package_trust_registry_empty")
    return KeyRegistry(keys)


def _git(root: Path, arguments: list[str]) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True,
                            check=False, timeout=30, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if result.returncode:
        raise PackageError("package_git_selection_failed")
    return result.stdout


def _default_selected(name: str) -> bool:
    if name in TEST_ONLY_SERVICES:
        return False
    return (name in LIFECYCLE_EXAMPLES
            or any(name == prefix or name.startswith(prefix + "/") for prefix in RUNTIME_ROOTS)
            or ("/" not in name and name.startswith("requirements-") and name.endswith((".txt", ".lock"))))


def _release_policy(registry_raw: bytes | None) -> dict[str, dict]:
    admitted = {ARCHITECTURE_BASELINE["package"]: dict(ARCHITECTURE_BASELINE)}
    if registry_raw is None:
        return admitted
    registry = _json(registry_raw)
    if (registry.get("schema_version") != "1.0.0" or registry.get("runtime_version") != "1.0.0"
            or type(registry.get("baselines")) is not list):
        raise PackageError("package_invalid_runtime_compatibility_registry")
    ids = set()
    for row in registry["baselines"]:
        if type(row) is not dict:
            raise PackageError("package_invalid_baseline_admission")
        # Match the runtime's actual pipeline-l1 selection boundary.
        if row.get("domain") != "devsecops" or row.get("scope") != "pipeline-l1":
            continue
        name = safe_relative(row.get("package"))
        if (not name.startswith("releases/") or name in admitted
                or type(row.get("id")) is not str or row["id"] in ids
                or not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", row["id"])
                or type(row.get("manifest_sha256")) is not str
                or not re.fullmatch("[a-f0-9]{64}", row["manifest_sha256"])):
            raise PackageError("package_invalid_baseline_admission")
        ids.add(row["id"])
        admitted[name] = {key: row[key] for key in ("id", "package", "manifest_sha256")}
    if registry.get("default_baseline") not in ids:
        raise PackageError("package_default_baseline_not_admitted")
    roots = set(admitted)
    if any(any(parent.as_posix() in roots for parent in PurePosixPath(name).parents) for name in roots):
        raise PackageError("package_overlapping_baseline_admissions")
    return admitted


def _release_root(name: str, admitted: dict[str, dict]) -> str | None:
    return next((root for root in admitted if name.startswith(root + "/")), None)


def _excluded_release(name: str) -> str:
    parts = PurePosixPath(name).parts
    if len(parts) >= 3 and parts[:2] == ("releases", "l1"):
        return "/".join(parts[:3])
    if len(parts) >= 4 and parts[:3] == ("releases", "architecture", "l1"):
        return "/".join(parts[:4])
    return name


def _require_assessment_baselines(files, registry_raw, admitted, selected_roots):
    # Older application packages predate the reader but already ship both
    # baselines. Only standalone tools without these services are exempt.
    if ASSESSMENT_MODULE not in files:
        if ("scripts/lib/axiom_runtime/measured_assurance.py" in files
                or "scripts/lib/axiom_runtime/domain_reports.py" in files):
            raise PackageError("package_required_assessment_module_missing")
        if ("scripts/lib/axiom_runtime/application.py" not in files
                and "scripts/lib/axiom_runtime/bootstrap.py" not in files):
            return
    if registry_raw is None:
        raise PackageError("package_required_baseline_registry_missing")
    if (_json(registry_raw)["default_baseline"] != DEVSECOPS_BASELINE["id"]
            or admitted.get(DEVSECOPS_BASELINE["package"]) != DEVSECOPS_BASELINE):
        raise PackageError("package_required_baseline_binding_mismatch")
    for baseline in (DEVSECOPS_BASELINE, ARCHITECTURE_BASELINE):
        if baseline["package"] not in selected_roots:
            raise PackageError("package_required_baseline_missing")


def _require_signing_pair(payload, files):
    """Check data from the same signed members, without importing candidate code."""
    if SIGNING_PAIR not in files and ASSESSMENT_MODULE not in files:
        return  # Standalone tools and releases predating the assessment service.
    if ASSESSMENT_MODULE not in files:
        raise PackageError("package_required_assessment_module_missing")
    reader = hashlib.sha256(payload[ASSESSMENT_MODULE][0]).hexdigest()
    if SIGNING_PAIR not in files and reader in LEGACY_ASSESSMENTS:
        if SIGNING_POLICY not in files:
            # Standalone baseline readers have no repository-model application.
            if not any("scripts/lib/axiom_runtime/" + name in files for name in
                       ("application.py", "bootstrap.py", "domain_reports.py", "measured_assurance.py")):
                return
        elif hashlib.sha256(payload[SIGNING_POLICY][0]).hexdigest() == LEGACY_SIGNING_POLICY:
            return
    if SIGNING_POLICY not in files or SIGNING_PAIR not in files:
        raise PackageError("package_required_signing_pair_missing")
    raw = payload[SIGNING_PAIR][0]
    if len(raw) > 4096 or _json(raw) != {
        "profile": "axiom-artifact-signing-pair-v1",
        "sha256": {ASSESSMENT_MODULE: reader, SIGNING_POLICY: hashlib.sha256(payload[SIGNING_POLICY][0]).hexdigest()},
    }:
        raise PackageError("package_signing_pair_mismatch")


def _verify_release_payload(payload: dict[str, tuple[bytes, int]], *, files, excluded=()) -> dict:
    registry_raw = payload.get(COMPATIBILITY_REGISTRY, (None, None))[0]
    admitted = _release_policy(registry_raw)
    if any(any(name == root or name.startswith(root + "/") or root.startswith(name + "/")
               for root in admitted) for name in excluded):
        raise PackageError("package_admitted_release_cannot_be_excluded")
    selected_roots = set()
    for name in payload:
        if not name.startswith("releases/"):
            continue
        root = _release_root(name, admitted)
        if root is None:
            raise PackageError("package_unadmitted_release")
        selected_roots.add(root)
    _require_assessment_baselines(files, registry_raw, admitted, selected_roots)
    _require_signing_pair(payload, files)
    included = []
    for root in sorted(selected_roots):
        admission = admitted[root]
        manifest_path = root + "/checksums.sha256"
        if manifest_path not in payload:
            raise PackageError("package_baseline_checksum_manifest_missing")
        raw = payload[manifest_path][0]
        if hashlib.sha256(raw).hexdigest() != admission["manifest_sha256"]:
            raise PackageError("package_baseline_manifest_pin_mismatch")
        members = {manifest_path}
        try:
            lines = raw.decode("utf-8").splitlines()
            for line in lines:
                digest, name = line.split("  ", 1)
                safe_relative(name)
                if (not re.fullmatch("[a-f0-9]{64}", digest) or not name.startswith(root + "/")
                        or name in members or name not in payload):
                    raise PackageError("package_baseline_checksum_members_invalid")
                members.add(name)
                if hashlib.sha256(payload[name][0]).hexdigest() != digest:
                    raise PackageError("package_baseline_checksum_mismatch")
        except PackageError:
            raise
        except (UnicodeError, ValueError) as error:
            raise PackageError("package_baseline_checksum_invalid") from error
        if len(members) <= 1 or members != {name for name in payload if name.startswith(root + "/")}:
            raise PackageError("package_baseline_unverified_or_missing_members")
        metadata_path = root + "/release-metadata.json"
        if metadata_path not in payload or _json(payload[metadata_path][0]).get("release_id") != admission["id"]:
            raise PackageError("package_baseline_release_identity_mismatch")
        included.append({**admission, "verified_checksum_members": len(members) - 1})
    return {"registry": ({"path": COMPATIBILITY_REGISTRY, "sha512": hash_bytes(registry_raw).value}
                         if registry_raw is not None else None),
            "included": included,
            "excluded": [{"package": name, "reason": "unsupported_historical_package", "integrity": "not_assessed"}
                         for name in sorted(set(excluded))]}


def _read_source(root: Path, name: str, *, tracked_mode: int | None = None) -> tuple[bytes, int]:
    safe_relative(name)
    path = root / name
    if any((root.joinpath(*PurePosixPath(name).parts[:index])).is_symlink()
           for index in range(1, len(PurePosixPath(name).parts) + 1)):
        raise PackageError("package_source_symlink")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        mode = stat.S_IMODE(before.st_mode)
        allowed_modes = ((0o600, 0o644, 0o700, 0o755) if tracked_mode in (0o644, 0o755)
                         else (0o600, 0o644, 0o755) if name == COMPATIBILITY_REGISTRY else (0o644, 0o755))
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or mode not in allowed_modes or before.st_size > MAX_FILE_BYTES):
            raise PackageError("package_source_type_mode_or_size_invalid")
        raw = stream.read(MAX_FILE_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) > MAX_FILE_BYTES or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise PackageError("package_source_changed_during_read")
    if PRIVATE_KEY_HEADER.search(raw):
        raise PackageError("package_private_key_material_excluded")
    return raw, mode


def _source_binding(root: Path, name: str) -> tuple[int, ...]:
    info = (root / name).lstat()
    return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_nlink,
            info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _packaged_source(root: Path, name: str, tracked_mode: int | None) -> tuple[bytes, int]:
    raw, physical_mode = _read_source(root, name, tracked_mode=tracked_mode)
    # Git-tracked public source is projected to the explicit index mode, without
    # chmod of its retained source. An untracked private 0600/0700 input is never
    # made public merely because the operator selected a directory containing it.
    if tracked_mode is None and physical_mode not in (0o644, 0o755):
        raise PackageError("package_untracked_private_mode")
    return raw, tracked_mode if tracked_mode is not None else physical_mode


def _included(root: Path, includes: tuple[str, ...]) -> set[str]:
    paths = set()
    for selected in includes:
        name = safe_relative(selected.rstrip("/"))
        path = root / name
        if path.is_symlink() or not path.exists():
            raise PackageError("package_candidate_path_missing_or_linked")
        entries = path.rglob("*") if path.is_dir() else (path,)
        for entry in entries:
            relative = entry.relative_to(root).as_posix()
            if any(part in FORBIDDEN_PARTS or part.startswith(".venv-") for part in entry.relative_to(root).parts):
                continue
            if entry.is_symlink():
                raise PackageError("package_candidate_symlink")
            if entry.is_file():
                if relative in TEST_ONLY_SERVICES:
                    continue
                safe_relative(relative)
                paths.add(relative)
    return paths


def build_package(source_root: str | Path, output: str | Path, *, signer: CryptographySigner,
                  key_id: str, private_key_path: str | Path, includes=(), web_dist: str | Path | None = None) -> dict:
    root = Path(source_root).resolve(strict=True)
    destination = Path(output)
    if destination.exists() or destination.is_symlink():
        raise PackageError("package_output_already_exists")
    revision = _git(root, ["rev-parse", "--verify", "HEAD"]).decode("ascii").strip()
    indexed = _git(root, ["ls-files", "--stage", "-z"])
    indexed_entries = []
    index_modes = {}
    for raw in indexed.split(b"\0"):
        if not raw:
            continue
        description, raw_name = raw.split(b"\t", 1)
        mode, _, stage = description.decode("ascii").split()
        if stage != "0":
            raise PackageError("package_unmerged_index")
        name = raw_name.decode("utf-8")
        indexed_entries.append((name, mode))
        if mode in ("100644", "100755"):
            index_modes[name] = 0o644 if mode == "100644" else 0o755
    registry_path = root / COMPATIBILITY_REGISTRY
    source_registry = (_read_source(root, COMPATIBILITY_REGISTRY,
        tracked_mode=index_modes.get(COMPATIBILITY_REGISTRY))[0] if registry_path.exists() else None)
    admitted = _release_policy(source_registry)
    excluded = set()
    selected = set()
    for name, mode in indexed_entries:
        if _default_selected(name):
            if name.startswith("releases/") and _release_root(name, admitted) is None:
                excluded.add(_excluded_release(name))
                continue
            # Tracked deletions remain absent; their old bytes are never resurrected.
            if not (root / name).exists() and not (root / name).is_symlink():
                continue
            safe_relative(name)
            if mode not in ("100644", "100755"):
                raise PackageError("package_index_links_or_submodules_unsupported")
            selected.add(name)
    explicit = _included(root, tuple(includes))
    if any(name.startswith("releases/") and _release_root(name, admitted) is None for name in explicit):
        raise PackageError("package_explicit_unadmitted_release")
    selected.update(explicit)
    if ("scripts/validate_governance_lifecycle_contracts.py" in selected
            or "scripts/lib/governance_lifecycle/synthetic.py" in selected):
        if not LIFECYCLE_EXAMPLES <= selected.intersection(index_modes):
            raise PackageError("package_lifecycle_examples_incomplete")
    for command, inputs in DOCUMENT_REVIEW_INPUTS.items():
        if command in selected:
            for name in inputs:
                if index_modes.get(name) != 0o644 or not (root / name).is_file():
                    raise PackageError("package_document_review_input_invalid")
                selected.add(name)
    payload = {}
    source_bindings = {}
    for name in sorted(selected):
        before = _source_binding(root, name)
        payload[name] = _packaged_source(root, name, index_modes.get(name))
        if before != _source_binding(root, name):
            raise PackageError("package_source_changed_during_read")
        source_bindings[name] = before
    web_bindings = {}
    if web_dist is not None:
        dist = Path(web_dist)
        if not dist.is_absolute() or dist.is_symlink() or not (dist / "index.html").is_file():
            raise PackageError("package_explicit_built_web_dist_required")
        for path in sorted(dist.rglob("*")):
            if path.is_symlink():
                raise PackageError("package_web_symlink")
            if path.is_file():
                relative = path.relative_to(dist).as_posix()
                name = "web/" + safe_relative(relative)
                if name in payload:
                    raise PackageError("package_web_path_collision")
                before = _source_binding(dist, relative)
                payload[name] = _read_source(dist, relative)
                if before != _source_binding(dist, relative):
                    raise PackageError("package_web_changed_during_read")
                web_bindings[relative] = before
    if (not payload or len(payload) > MAX_FILES or sum(len(raw) for raw, _ in payload.values()) > MAX_TOTAL_BYTES
            or "scripts/axiom_runtime.py" not in payload
            or "services/control-center-api/requirements-runtime.lock" not in payload):
        raise PackageError("package_incomplete_or_oversized_runtime")
    if ASSESSMENT_MODULE in index_modes and ASSESSMENT_MODULE not in payload:
        raise PackageError("package_required_assessment_module_missing")
    if SIGNING_PAIR in index_modes and SIGNING_PAIR not in payload:
        raise PackageError("package_required_signing_pair_missing")
    release_admission = _verify_release_payload(payload, files=payload, excluded=excluded)
    if source_registry is not None and release_admission["included"] and (
            release_admission["registry"] is None
            or release_admission["registry"]["sha512"] != hash_bytes(source_registry).value):
        raise PackageError("package_baseline_registry_not_bound_to_payload")
    manifest = {"schema_version": 1, "profile": PACKAGE_PROFILE,
                "source": {"revision": revision, "revision_is_content_proof": False,
                           "selection": "indexed-worktree-and-explicit-candidate-files",
                           "release_admission": release_admission},
                "entrypoint": "scripts/axiom_runtime.py", "web_root": "web" if web_dist else None,
                "files": [{"path": name, "mode": mode, "size": len(raw), "sha512": hashlib.sha512(raw).hexdigest()}
                          for name, (raw, mode) in sorted(payload.items())]}
    _validate_manifest(manifest)
    raw_manifest = canonical_bytes(manifest)
    if len(raw_manifest) > MAX_METADATA_BYTES:
        raise PackageError("package_manifest_limit")
    envelope = signer.sign(raw_manifest, SIGNING_CONTEXT, key_id=key_id, private_key_path=private_key_path)
    # Detect a changing source tree before publishing the frozen package.
    for name in selected:
        if (_packaged_source(root, name, index_modes.get(name)) != payload[name]
                or _source_binding(root, name) != source_bindings[name]):
            raise PackageError("package_source_changed_during_build")
    if web_dist is not None:
        for name, binding in web_bindings.items():
            if _read_source(dist, name) != payload["web/" + name] or _source_binding(dist, name) != binding:
                raise PackageError("package_web_changed_during_build")
        if {path.relative_to(dist).as_posix() for path in dist.rglob("*") if path.is_file()} != set(web_bindings):
            raise PackageError("package_web_members_changed_during_build")
    if _git(root, ["ls-files", "--stage", "-z"]) != indexed:
        raise PackageError("package_index_changed_during_build")
    if _git(root, ["rev-parse", "--verify", "HEAD"]).decode("ascii").strip() != revision:
        raise PackageError("package_head_changed_during_build")
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive:
                    entries = [("MANIFEST.json", raw_manifest, 0o644),
                               ("SIGNATURE.json", canonical_bytes(envelope), 0o644)]
                    entries += [("payload/" + name, raw, mode) for name, (raw, mode) in sorted(payload.items())]
                    for name, raw, mode in entries:
                        member = tarfile.TarInfo(name)
                        member.size, member.mode, member.mtime = len(raw), mode, 0
                        archive.addfile(member, io.BytesIO(raw))
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return {"release_id": hash_bytes(raw_manifest).value, "archive_sha512": hashlib.sha512(destination.read_bytes()).hexdigest(),
            "files": len(payload), "web_root": manifest["web_root"], "source": manifest["source"]}


def _validate_manifest(manifest: dict) -> dict[str, dict]:
    if (set(manifest) != {"schema_version", "profile", "source", "entrypoint", "web_root", "files"}
            or manifest["schema_version"] != 1 or manifest["profile"] != PACKAGE_PROFILE
            or manifest["entrypoint"] != "scripts/axiom_runtime.py"
            or manifest["web_root"] not in (None, "web") or type(manifest["files"]) is not list
            or not 1 <= len(manifest["files"]) <= MAX_FILES):
        raise PackageError("package_invalid_manifest")
    source = manifest["source"]
    if (type(source) is not dict or set(source) != {"revision", "revision_is_content_proof", "selection", "release_admission"}
            or type(source["revision"]) is not str or not re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", source["revision"])
            or source["revision_is_content_proof"] is not False
            or source["selection"] != "indexed-worktree-and-explicit-candidate-files"):
        raise PackageError("package_invalid_source_context")
    admission = source["release_admission"]
    if (type(admission) is not dict or set(admission) != {"registry", "included", "excluded"}
            or type(admission["included"]) is not list or type(admission["excluded"]) is not list):
        raise PackageError("package_invalid_release_admission_metadata")
    exclusions = set()
    for row in admission["excluded"]:
        if (type(row) is not dict or set(row) != {"package", "reason", "integrity"}
                or row["reason"] != "unsupported_historical_package" or row["integrity"] != "not_assessed"):
            raise PackageError("package_invalid_release_exclusion")
        name = safe_relative(row["package"])
        if not name.startswith("releases/") or name in exclusions:
            raise PackageError("package_invalid_release_exclusion")
        exclusions.add(name)
    files = {}
    portable_names = set()
    total = 0
    for entry in manifest["files"]:
        if type(entry) is not dict or set(entry) != {"path", "mode", "size", "sha512"}:
            raise PackageError("package_invalid_file_manifest")
        name = safe_relative(entry["path"])
        portable_name = unicodedata.normalize("NFC", name).casefold()
        if portable_name in portable_names:
            raise PackageError("package_portable_path_collision")
        portable_names.add(portable_name)
        if (name in files or type(entry["mode"]) is not int or entry["mode"] not in (0o644, 0o755)
                or type(entry["size"]) is not int or not 0 <= entry["size"] <= MAX_FILE_BYTES
                or type(entry["sha512"]) is not str or not re.fullmatch("[a-f0-9]{128}", entry["sha512"])):
            raise PackageError("package_invalid_file_manifest")
        total += entry["size"]
        files[name] = entry
    if (total > MAX_TOTAL_BYTES or "scripts/axiom_runtime.py" not in files
            or "services/control-center-api/requirements-runtime.lock" not in files
            or manifest["web_root"] and "web/index.html" not in files):
        raise PackageError("package_incomplete_or_oversized_runtime")
    if any(any(parent.as_posix() in files for parent in PurePosixPath(name).parents
               if parent.as_posix() != ".") for name in files):
        raise PackageError("package_file_directory_collision")
    if any(any(unicodedata.normalize("NFC", parent.as_posix()).casefold() in portable_names
               for parent in PurePosixPath(name).parents if parent.as_posix() != ".") for name in files):
        raise PackageError("package_portable_file_directory_collision")
    return files


def _verified_archive(archive_path: str | Path, registry: KeyRegistry):
    path = Path(archive_path)
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_TOTAL_BYTES:
            raise PackageError("package_archive_type_or_size_invalid")
        compressed = stream.read(MAX_TOTAL_BYTES + 1)
    # Bound decompression before tarfile interprets arbitrary PAX/long-name headers.
    expanded = io.BytesIO()
    limit = MAX_TOTAL_BYTES + 2 * MAX_METADATA_BYTES + MAX_FILES * 2048
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(compressed), mode="rb") as zipped:
            while block := zipped.read(1024 * 1024):
                if expanded.tell() + len(block) > limit:
                    raise PackageError("package_archive_expansion_limit")
                expanded.write(block)
        expanded.seek(0)
        archive = tarfile.open(fileobj=expanded, mode="r:")
        members = []
        while member := archive.next():
            members.append(member)
            if len(members) > MAX_FILES + 2:
                archive.close()
                raise PackageError("package_member_count_limit")
    except (OSError, EOFError, tarfile.TarError) as error:
        raise PackageError("package_invalid_archive") from error
    names = [entry.name for entry in members]
    if (len(members) > MAX_FILES + 2 or len(set(names)) != len(names)
            or any(entry.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or entry.linkname or entry.size < 0 for entry in members)
            or not {"MANIFEST.json", "SIGNATURE.json"} <= set(names)):
        archive.close()
        raise PackageError("package_links_duplicates_or_metadata_missing")
    if any(expanded.getbuffer()[archive.offset:]):
        archive.close()
        raise PackageError("package_trailing_data")
    for name in ("MANIFEST.json", "SIGNATURE.json"):
        if archive.getmember(name).size > MAX_METADATA_BYTES:
            archive.close()
            raise PackageError("package_metadata_limit")
    raw_manifest = archive.extractfile("MANIFEST.json").read()
    envelope = _json(archive.extractfile("SIGNATURE.json").read())
    manifest = _json(raw_manifest)
    if canonical_bytes(manifest) != raw_manifest:
        archive.close()
        raise PackageError("package_noncanonical_manifest")
    verification = CryptographySigner(registry).verify(raw_manifest, SIGNING_CONTEXT, envelope)
    files = _validate_manifest(manifest)
    if set(names) != {"MANIFEST.json", "SIGNATURE.json", *("payload/" + name for name in files)}:
        archive.close()
        raise PackageError("package_missing_or_extra_members")
    baseline_payload = {}
    for name, entry in files.items():
        member = archive.getmember("payload/" + name)
        if member.mode != entry["mode"] or member.size != entry["size"]:
            archive.close()
            raise PackageError("package_file_mode_or_size_mismatch")
        raw = archive.extractfile(member).read()
        if hashlib.sha512(raw).hexdigest() != entry["sha512"]:
            archive.close()
            raise PackageError("package_file_digest_mismatch")
        if PRIVATE_KEY_HEADER.search(raw):
            archive.close()
            raise PackageError("package_private_key_material_excluded")
        if name.startswith("releases/") or name in (COMPATIBILITY_REGISTRY, SIGNING_PAIR, SIGNING_POLICY, ASSESSMENT_MODULE):
            baseline_payload[name] = (raw, member.mode)
    exclusions = [row["package"] for row in manifest["source"]["release_admission"]["excluded"]]
    try:
        admission = _verify_release_payload(baseline_payload, files=files, excluded=exclusions)
        if admission != manifest["source"]["release_admission"]:
            raise PackageError("package_release_admission_binding_mismatch")
    except Exception:
        archive.close()
        raise
    summary = {"release_id": hash_bytes(raw_manifest).value, "archive_sha512": hashlib.sha512(compressed).hexdigest(),
               "files": len(files), "web_root": manifest["web_root"], "source": manifest["source"],
               "signature": verification}
    return archive, manifest, envelope, summary


def verify_package(archive: str | Path, registry: KeyRegistry) -> dict:
    opened, _, _, summary = _verified_archive(archive, registry)
    opened.close()
    return summary


def verify_installed(destination: str | Path, registry: KeyRegistry, *, expected_release_id: str | None = None) -> dict:
    summary, _ = _verify_installation(destination, registry, expected_release_id, None)
    return summary


def verified_installed_members(destination: str | Path, registry: KeyRegistry, *,
                               expected_release_id: str, select: Callable[[str], bool]) -> dict[str, bytes]:
    """Return selected bytes from the same reads that passed full installation verification."""
    if not expected_release_id:
        raise PackageError("package_release_identity_required")
    _, members = _verify_installation(destination, registry, expected_release_id, select)
    return members


def _verify_installation(destination: str | Path, registry: KeyRegistry, expected_release_id: str | None,
                         select: Callable[[str], bool] | None) -> tuple[dict, dict[str, bytes]]:
    members = {}
    root = Path(destination)
    if root.is_symlink() or not root.is_dir():
        raise PackageError("package_installed_root_invalid")
    for sidecar in (MANIFEST_NAME, SIGNATURE_NAME):
        path = root / sidecar
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_METADATA_BYTES:
            raise PackageError("package_installed_metadata_invalid")
    raw_manifest = (root / MANIFEST_NAME).read_bytes()
    manifest = _json(raw_manifest)
    if canonical_bytes(manifest) != raw_manifest:
        raise PackageError("package_noncanonical_manifest")
    signature = CryptographySigner(registry).verify(raw_manifest, SIGNING_CONTEXT,
        _json((root / SIGNATURE_NAME).read_bytes()))
    release_id = hash_bytes(raw_manifest).value
    if expected_release_id is not None and release_id != expected_release_id:
        raise PackageError("package_release_identity_mismatch")
    files = _validate_manifest(manifest)
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise PackageError("package_installed_link_or_special_file")
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    if actual != set(files) | {MANIFEST_NAME, SIGNATURE_NAME}:
        raise PackageError("package_installed_missing_or_extra_files")
    baseline_payload = {}
    for name, entry in files.items():
        raw, mode = _read_source(root, name)
        if len(raw) != entry["size"] or mode != entry["mode"] or hashlib.sha512(raw).hexdigest() != entry["sha512"]:
            raise PackageError("package_installed_content_mismatch")
        if select is not None and select(name):
            members[name] = raw
        if name.startswith("releases/") or name in (COMPATIBILITY_REGISTRY, SIGNING_PAIR, SIGNING_POLICY, ASSESSMENT_MODULE):
            baseline_payload[name] = (raw, mode)
    exclusions = [row["package"] for row in manifest["source"]["release_admission"]["excluded"]]
    if _verify_release_payload(baseline_payload, files=files, excluded=exclusions) != manifest["source"]["release_admission"]:
        raise PackageError("package_release_admission_binding_mismatch")
    return {"release_id": release_id, "files": len(files), "web_root": manifest["web_root"], "signature": signature}, members


def extract_package(archive_path: str | Path, destination: str | Path, registry: KeyRegistry) -> dict:
    archive, manifest, envelope, summary = _verified_archive(archive_path, registry)
    root = Path(destination)
    try:
        if root.exists() or root.is_symlink():
            return verify_installed(root, registry, expected_release_id=summary["release_id"])
        root.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=".axiom-release-", dir=root.parent))
        try:
            temporary.chmod(0o755)
            for entry in manifest["files"]:
                path = temporary / entry["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, entry["mode"])
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(archive.extractfile("payload/" + entry["path"]).read())
                    stream.flush()
                    os.fsync(stream.fileno())
                path.chmod(entry["mode"])
            (temporary / MANIFEST_NAME).write_bytes(canonical_bytes(manifest))
            (temporary / SIGNATURE_NAME).write_bytes(canonical_bytes(envelope))
            for name in (MANIFEST_NAME, SIGNATURE_NAME):
                (temporary / name).chmod(0o644)
            verify_installed(temporary, registry, expected_release_id=summary["release_id"])
            temporary.rename(root)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        return summary
    finally:
        archive.close()
