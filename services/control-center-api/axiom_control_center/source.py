"""Adapt accepted public files without collecting, evaluating or writing data.

The legacy viewer projector selects official index results and measured history.
Legacy validators check stored bindings. Their intake/assurance builders and the
viewer build function must never be called by this service.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from .models import (
    ControlResponse, EvidenceSource, MeasuredDetail, MeasuredSummary, Meta,
    OfficialResult, OfficialResults, RepositoryDetail, RepositoryListResponse,
    RepositoryResponse, RepositorySummary, SourceRef, StoredControl,
)


CODE_ROOT = Path(__file__).resolve().parents[3]
# Reuse the existing core in place. This is a Python adapter, not the local
# Workbench server and not a fork of governance evaluation code.
sys.path.insert(0, str(CODE_ROOT / "scripts"))
from lib import control_evidence_assurance, measured_l1, viewer_app  # noqa: E402
from lib.evidence_trust import project_trust  # noqa: E402


PUBLIC_REPOSITORY = "https://github.com/joku-dev/devsecops-governance-framework"
INDEXES = {
    "devsecops": "status/repository-results-index.json",
    "architecture": "status/architecture-results-index.json",
}
SCHEMAS = {
    "devsecops": "schemas/governance-results-index.schema.json",
    "architecture": "schemas/architecture-results-index.schema.json",
    "measured": "schemas/measured-l1-assessment.schema.json",
    "assurance": "schemas/control-evidence-assurance.schema.json",
    "trust": "schemas/evidence-trust-record.schema.json",
}
SNAPSHOT_DIRECTORIES = (
    "status/measured-l1-results", "status/control-evidence-assurance",
)
REPOSITORY_ID = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SNAPSHOT_NAME = re.compile(r"^run-[1-9][0-9]*-attempt-[1-9][0-9]*\.json$")
MEASURED_KEYS = (
    "run", "reference_baseline", "profile", "enforcement",
    "official_compliance_result", "production_approval", "risk_acceptance",
    "summary", "evidence_binding",
)


class SourceError(ValueError):
    """The complete public snapshot cannot safely be served."""


@dataclass(frozen=True)
class Settings:
    data_root: Path

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(Path(os.environ.get("AXIOM_DATA_ROOT", str(CODE_ROOT))))


class PublicSources:
    """Small allowlisted reader; request parameters never become file paths."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        if not self.root.is_dir():
            raise SourceError("Public snapshot directory is unavailable")
        self.raw: dict[str, bytes] = {}
        self.revision: str | None = None

    def path(self, relative: str) -> Path:
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or path.as_posix() != relative:
            raise SourceError("Unsafe source reference")
        candidate = self.root
        for part in path.parts:
            candidate /= part
            if candidate.is_symlink():
                raise SourceError("Symlinked public source is not accepted")
        if not candidate.resolve().is_relative_to(self.root):
            raise SourceError("Source escapes public snapshot directory")
        return candidate

    def read(self, relative: str) -> Any:
        if relative not in self.raw:
            self.raw[relative] = self.path(relative).read_bytes()
        return json.loads(self.raw[relative])

    def schema(self, name: str) -> dict:
        relative = SCHEMAS[name]
        schema = self.read(relative)
        # The schemas used here have only local references. Never resolve a
        # network/file reference supplied through a replacement schema.
        def local_refs(value: Any) -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == "$ref" and not str(child).startswith("#"):
                        raise SourceError("External schema references are not supported")
                    local_refs(child)
            elif isinstance(value, list):
                for child in value:
                    local_refs(child)
        local_refs(schema)
        # Existing validators locate schemas relative to the unchanged core.
        if name in {"measured", "assurance"}:
            if (CODE_ROOT / relative).read_bytes() != self.raw[relative]:
                raise SourceError("Public bundle schema differs from the core schema")
        return schema

    def preflight_snapshots(self, directory: str) -> list[dict]:
        folder = self.path(directory)
        records = []
        if not folder.exists():
            return records
        for path in sorted(folder.rglob("*")):
            if path.is_symlink():
                raise SourceError("Symlinked public snapshot entry is not accepted")
            if path.is_dir() or path.suffix != ".json":
                continue
            relative = path.relative_to(self.root).as_posix()
            local = path.relative_to(folder)
            if len(local.parts) != 2 or not SNAPSHOT_NAME.fullmatch(local.name):
                raise SourceError("Unexpected public snapshot path")
            record = self.read(relative)
            expected = snapshot_path(directory, record)
            if relative != expected:
                raise SourceError("Public snapshot identity does not match its path")
            records.append(record)
        return records

    def verify_and_pin(self) -> None:
        # Catch a source changing between preflight and the legacy loaders.
        for relative, raw in self.raw.items():
            if self.path(relative).read_bytes() != raw:
                raise SourceError("Public source changed during snapshot loading")
        try:
            top = self._git("rev-parse", "--show-toplevel").decode().strip()
            if Path(top).resolve() != self.root:
                return  # A packaged data directory inside another checkout.
            revision = self._git("rev-parse", "HEAD").decode().strip()
        except (OSError, subprocess.SubprocessError):
            if (self.root / ".git").exists():
                raise SourceError("The checkout source revision could not be verified") from None
            return  # Explicit public Docker bundle: hashes, no commit claims.
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            return
        for relative, raw in self.raw.items():
            try:
                committed = self._git("show", f"{revision}:{relative}")
            except subprocess.SubprocessError as exc:
                raise SourceError("Public source is not versioned at the source revision") from exc
            if committed != raw:
                raise SourceError("Public source differs from its committed version")
        self.revision = revision

    def _git(self, *args: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(self.root), *args],
            stderr=subprocess.DEVNULL, timeout=10,
        )

    def reference(self, relative: str) -> SourceRef:
        raw = self.raw[relative]
        return SourceRef(
            path=relative, sha256=hashlib.sha256(raw).hexdigest(),
            revision=self.revision,
            url=(f"{PUBLIC_REPOSITORY}/blob/{self.revision}/{relative}"
                 if self.revision else None),
        )


def snapshot_path(directory: str, record: dict) -> str:
    repository_id = record["repository_id"]
    if not REPOSITORY_ID.fullmatch(repository_id):
        raise SourceError("Unexpected repository identity")
    run = record["run"]
    return (f"{directory}/{repository_id.replace('/', '__')}/"
            f"run-{run['id']}-attempt-{run['attempt']}.json")


def validate_official_source(sources: PublicSources, domain: str, row: dict) -> bool:
    """Validate the selected source and report whether it is an official main push."""
    latest = row["latest_result"]
    relative = latest["source_file"]
    directory = "status/results" if domain == "devsecops" else "status/architecture-results"
    expected_parent = f"{directory}/{row['repository_id'].replace('/', '__')}"
    if PurePosixPath(relative).parent.as_posix() != expected_parent or not relative.endswith(".json"):
        raise SourceError("Official result source is outside its repository scope")
    snapshot = sources.read(relative)
    baseline = "governance_baseline_ref" if domain == "devsecops" else "architecture_baseline_ref"
    expected = {
        "status": snapshot["overall_status"],
        "pipeline_run_id": snapshot["pipeline"]["pipeline_run_id"],
        "commit_id": snapshot["repository"]["commit_id"],
        "generated_at": snapshot["generated_at"], baseline: snapshot[baseline],
    }
    if snapshot["repository_id"] != row["repository_id"]:
        raise SourceError("Official result repository binding differs")
    for key, value in expected.items():
        if latest[key] != value:
            raise SourceError("Official index differs from its selected source")
    for key in ("control_evaluation_summary", "architecture_summary"):
        if key in latest and latest[key] != snapshot.get(key, {}):
            raise SourceError("Official summary differs from its selected source")
    optional = {
        "pipeline_url": snapshot["pipeline"].get("pipeline_url", ""),
        "pipeline_event": snapshot["pipeline"].get("event", "unknown"),
        "branch": snapshot["repository"].get("branch", "unknown"),
    }
    if any(latest[key] != value for key, value in optional.items() if key in latest):
        raise SourceError("Official run context differs from its selected source")
    trust = snapshot.get("trust")
    if trust is not None:
        Draft202012Validator(sources.schema("trust"), format_checker=FormatChecker()).validate(trust)
        captured = trust["capture"]["source"]
        context = {
            "repository_id": snapshot["repository_id"],
            "commit_id": snapshot["repository"]["commit_id"],
            "run_id": snapshot["pipeline"]["pipeline_run_id"],
        }
        if any(captured[key] != value for key, value in context.items() if key in captured):
            raise SourceError("Stored Trust context differs from the selected result")
        if "governance_domain" in trust["capture"] and trust["capture"]["governance_domain"] != domain:
            raise SourceError("Stored Trust domain differs from the selected result")
    # This existing function summarizes recorded checks only. It performs no
    # attestation, collection, replay assessment or freshness re-evaluation.
    if latest["trust"] != project_trust(snapshot):
        raise SourceError("Official stored Trust projection differs from its source")
    return viewer_app.is_main_push(optional["branch"], optional["pipeline_event"])


class PublicSnapshot:
    """One validated in-memory snapshot; reload by restarting the pilot."""

    def __init__(self, settings: Settings):
        sources = PublicSources(settings.data_root)
        indexes = {}
        for domain, relative in INDEXES.items():
            data = sources.read(relative)
            Draft202012Validator(sources.schema(domain), format_checker=FormatChecker()).validate(data)
            seen = set()
            for row in data["repositories"]:
                repository_id = row["repository_id"]
                if not REPOSITORY_ID.fullmatch(repository_id) or repository_id in seen:
                    raise SourceError("Duplicate or invalid repository in public index")
                seen.add(repository_id)
                # A fallback is valid tracked data. Its source must still pass
                # all integrity checks, even when history mislabels the event.
                if not validate_official_source(sources, domain, row):
                    row["latest_result"] = None
            indexes[domain] = data
        sources.schema("measured")
        sources.schema("assurance")
        preflight_l1 = sources.preflight_snapshots(SNAPSHOT_DIRECTORIES[0])
        preflight_assurance = sources.preflight_snapshots(SNAPSHOT_DIRECTORIES[1])
        l1 = measured_l1.load_snapshots(sources.path(SNAPSHOT_DIRECTORIES[0]))
        assurances = control_evidence_assurance.load_snapshots(sources.path(SNAPSHOT_DIRECTORIES[1]))
        # Match preflight content despite the loaders' chronological ordering.
        if sorted(l1, key=lambda r: (r["run"]["id"], r["run"]["attempt"])) != sorted(
            preflight_l1, key=lambda r: (r["run"]["id"], r["run"]["attempt"])):
            raise SourceError("Measured sources changed during validation")
        if sorted(assurances, key=lambda r: (r["run"]["id"], r["run"]["attempt"])) != sorted(
            preflight_assurance, key=lambda r: (r["run"]["id"], r["run"]["attempt"])):
            raise SourceError("Assurance sources changed during validation")
        for item in assurances:
            expected = snapshot_path(SNAPSHOT_DIRECTORIES[0], item)
            if item["source_assessment"]["source_file"] != expected or expected not in sources.raw:
                raise SourceError("Assurance source is outside the loaded measured snapshot set")
            control_evidence_assurance.validate_assurance_source(item, sources.root)
        # No Security/Staging/consolidated data is implied by this measured-CI slice.
        projection = viewer_app.project(
            indexes["devsecops"], indexes["architecture"], [],
            l1_snapshots=l1, assurance_snapshots=assurances,
        )
        sources.verify_and_pin()
        self.meta = Meta(
            api_version="1", mode="public_snapshot", read_only=True, live=False,
            loaded_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            source_revision=sources.revision,
            source_revision_verified=sources.revision is not None,
            index_generated_at={k: v["generated_at"] for k, v in indexes.items()},
        )
        self.sources = sources
        self.repositories: dict[str, RepositoryDetail] = {}
        self.measured: dict[str, dict] = {}
        self.assurances: dict[str, dict] = {}
        for projected in projection["repositories"]:
            repository_id = projected["id"]
            official = {}
            for domain in INDEXES:
                latest = projected[domain]
                official[domain] = (OfficialResult(
                    **deepcopy(latest), source=sources.reference(latest["source_file"]),
                ) if latest else None)
            measured = projected["l1_assessment"]
            detail = None
            if measured:
                self.measured[repository_id] = deepcopy(measured)
                assurance = projected["control_assurance"]
                # The existing viewer selects assurance independently. Only
                # attach that record when it is the exact selected L1 context.
                if assurance and (
                    assurance["run"] != measured["run"]
                    or assurance["reference_baseline"] != measured["reference_baseline"]
                    or assurance["source_assessment"]["evidence_binding"] != measured["evidence_binding"]
                    or assurance["source_assessment"]["profile"] != measured["profile"]
                ):
                    assurance = None
                if assurance:
                    self.assurances[repository_id] = deepcopy(assurance)
                detail = MeasuredDetail(
                    **self._measured_values(measured),
                    controls=[StoredControl(**deepcopy(c)) for c in measured["controls"]],
                    verification=deepcopy(measured["verification"]),
                    assurance_summary=deepcopy(assurance["summary"]) if assurance else None,
                    assurance_verified_at=assurance["verified_at"] if assurance else None,
                    assurance_source=self._assurance_source(assurance),
                )
            self.repositories[repository_id] = RepositoryDetail(
                repository_id=repository_id, official_results=OfficialResults(**official),
                measured_l1=detail,
            )

    def _measured_values(self, measured: dict) -> dict:
        return {key: deepcopy(measured[key]) for key in MEASURED_KEYS} | {
            "source": self.sources.reference(snapshot_path(SNAPSHOT_DIRECTORIES[0], measured)),
        }

    def _assurance_source(self, assurance: dict | None) -> SourceRef | None:
        return (self.sources.reference(snapshot_path(SNAPSHOT_DIRECTORIES[1], assurance))
                if assurance else None)

    def list_response(self) -> RepositoryListResponse:
        return RepositoryListResponse(meta=self.meta, repositories=[
            RepositorySummary(
                repository_id=item.repository_id, official_results=item.official_results,
                measured_l1=MeasuredSummary(**self._measured_values(self.measured[item.repository_id]))
                if item.measured_l1 else None,
            ) for item in self.repositories.values()
        ])

    def repository_response(self, repository_id: str) -> RepositoryResponse:
        return RepositoryResponse(meta=self.meta, repository=self.repositories[repository_id])

    def control_response(self, repository_id: str, control_id: str) -> ControlResponse:
        measured = self.measured[repository_id]
        control = next((c for c in measured["controls"] if c["control_id"] == control_id), None)
        if control is None:
            raise KeyError(control_id)
        assurance = self.assurances.get(repository_id)
        assurance_control = next(
            (c for c in assurance["controls"] if c["control_id"] == control_id), None,
        ) if assurance else None
        return ControlResponse(
            meta=self.meta, repository_id=repository_id,
            assessment=MeasuredSummary(**self._measured_values(measured)),
            control=StoredControl(**deepcopy(control)),
            evidence_sources=[EvidenceSource(ref=ref, **deepcopy(measured["sources"][ref]))
                              for ref in control["evidence_refs"]],
            assurance=deepcopy(assurance_control),
            assurance_source=self._assurance_source(assurance),
            assurance_verified_at=assurance["verified_at"] if assurance else None,
        )
