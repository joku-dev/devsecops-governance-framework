"""Read-only, release-bound document review using authenticated package members."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

import yaml

from .. import document_consistency_view as view
from .packaging import PackageError, load_trust_registry, verified_installed_members
from publish_document_consistency_projection import load_json, validate_decisions


def _requirement(name: str) -> bool:
    return name.startswith("docs/governance/source-documents/") and name.endswith(".requirements.md")


def _check_population(register: bytes, paths: frozenset[str]) -> dict[str, dict]:
    documents = yaml.safe_load(register)["documents"]
    population = {}
    seen_paths = set()
    for item in documents:
        name = item["source_path"]
        if not name.endswith(".requirements.md"):
            continue
        if name not in paths or name in seen_paths or item["id"] in population:
            raise PackageError("incomplete or ambiguous review population")
        population[item["id"]] = item
        seen_paths.add(name)
    if not population:
        raise PackageError("empty review population")
    return population


def project_installed(destination: Path, trust_registry: Path, release_id: str, *,
                      report: Path | None = None, manifest: Path | None = None,
                      decisions: list[Path] | None = None, comparison_count: int | None = None) -> dict:
    """Verify all bytes before projecting a saved snapshot or a complete private review."""
    if trust_registry.resolve().is_relative_to(destination.resolve()):
        raise PackageError("external operator registry required")
    private = any(value is not None for value in (report, manifest, decisions, comparison_count))
    required = {view.SOURCE_REGISTER, view.PROJECTION_SCHEMA}
    if private:
        if not (report and manifest and decisions and type(comparison_count) is int and comparison_count > 0):
            raise ValueError("incomplete document review")
        required.update({view.REPORT_SCHEMA, view.MANIFEST_SCHEMA,
                         Path("schemas/document-consistency-human-decision.schema.json"),
                         Path("schemas/document-consistency-review-model.schema.json")})
    else:
        required.add(view.PUBLIC_SNAPSHOT)
    names = {path.as_posix() for path in required}
    members = verified_installed_members(
        destination, load_trust_registry(trust_registry), expected_release_id=release_id,
        select=lambda name: name in names or _requirement(name))
    if not names.issubset(members):
        raise PackageError("missing document review input")
    paths = frozenset(name for name in members if _requirement(name))
    register = members[view.SOURCE_REGISTER.as_posix()]
    population = _check_population(register, paths)

    # Reuse the path-based model on a private copy of verified data only.
    # Neither the installed tree nor private decisions are copied into public output.
    with tempfile.TemporaryDirectory(prefix="axiom-document-review-") as directory:
        root = Path(directory)
        for name, content in members.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        if not private:
            return view.project_public(root, tracked_paths=paths)

        review = load_json(report)
        raw = manifest.read_bytes()
        source = json.loads(raw)
        view._validate(review, root / view.REPORT_SCHEMA)
        view._validate(source, root / view.MANIFEST_SCHEMA)
        if source["source_register_sha256"] != hashlib.sha256(register).hexdigest():
            raise ValueError("review register mismatch")
        documents = source["source_documents"]
        if len({item["id"] for item in documents}) != len(documents) or source["source_count"] != len(documents):
            raise ValueError("ambiguous review sources")
        for item in documents:
            registered = population.get(item["id"])
            if not registered or any(item[key] != registered[key] for key in ("source_path", "version", "status")):
                raise ValueError("review source identity mismatch")
        validate_decisions(review, source, raw, decisions, root=root)
        return view.build_redacted_snapshot(root, review, source, raw, comparison_count, tracked_paths=paths)
