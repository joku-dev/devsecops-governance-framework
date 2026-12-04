"""HTTP contracts. Stored governance values retain their original meaning."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceRef(Contract):
    path: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    revision: str | None
    url: str | None


class Meta(Contract):
    api_version: Literal["1"] = "1"
    mode: Literal["public_snapshot"] = "public_snapshot"
    read_only: Literal[True] = True
    live: Literal[False] = False
    loaded_at: str
    source_revision: str | None
    source_revision_verified: bool
    index_generated_at: dict[str, str]


class OfficialResult(Contract):
    status: str
    pipeline_run_id: str
    commit_id: str
    generated_at: str
    source_file: str
    trust: dict[str, JsonValue]
    governance_baseline_ref: str | None = None
    architecture_baseline_ref: str | None = None
    pipeline_url: str | None = None
    branch: str | None = None
    pipeline_event: str | None = None
    control_evaluation_summary: dict[str, int] | None = None
    architecture_summary: dict[str, int] | None = None
    source: SourceRef


class OfficialResults(Contract):
    devsecops: OfficialResult | None
    architecture: OfficialResult | None


class RecordedRun(Contract):
    id: str
    attempt: int
    commit: str
    branch: str
    event: str
    created_at: str
    updated_at: str


class StoredControl(Contract):
    control_id: str
    title: str
    assessment: Literal["measured", "partial", "gap", "findings"]
    evidence_refs: list[str]
    observation: str
    remaining: str
    tools: list[str]


class MeasuredSummary(Contract):
    run: RecordedRun
    reference_baseline: str
    profile: str
    enforcement: Literal["report-only"]
    official_compliance_result: Literal[False]
    production_approval: Literal[False]
    risk_acceptance: Literal[False]
    summary: dict[str, int]
    evidence_binding: str
    source: SourceRef


class MeasuredDetail(MeasuredSummary):
    controls: list[StoredControl]
    verification: dict[str, bool]
    assurance_summary: dict[str, JsonValue] | None
    assurance_verified_at: str | None
    assurance_source: SourceRef | None


class RepositorySummary(Contract):
    repository_id: str
    official_results: OfficialResults
    measured_l1: MeasuredSummary | None


class RepositoryDetail(RepositorySummary):
    measured_l1: MeasuredDetail | None


class EvidenceSource(Contract):
    ref: str
    artifact_id: str
    bytes: int
    sha256: str
    verification: str


class RepositoryListResponse(Contract):
    meta: Meta
    repositories: list[RepositorySummary]


class RepositoryResponse(Contract):
    meta: Meta
    repository: RepositoryDetail


class ControlResponse(Contract):
    meta: Meta
    repository_id: str
    assessment: MeasuredSummary
    control: StoredControl
    evidence_sources: list[EvidenceSource]
    assurance: dict[str, JsonValue] | None
    assurance_source: SourceRef | None
    assurance_verified_at: str | None


class HealthResponse(Contract):
    status: Literal["ready"] = "ready"
    source_validity: Literal["validated_at_load"] = "validated_at_load"
    meta: Meta


class ErrorDetail(Contract):
    code: str
    message: str | None = None


class ErrorResponse(Contract):
    detail: ErrorDetail
