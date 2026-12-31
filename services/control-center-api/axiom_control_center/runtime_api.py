"""Authenticated transport for the shared AXIOM runtime application.

No governance decision is derived here. Object access is checked before returning
jobs, evidence or results; the application freezes and validates every submission.
"""
from __future__ import annotations

import asyncio
import base64
import time
import threading
import difflib
import hashlib
import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .runtime_auth import AuthenticationError, LOGIN_COOKIE, SESSION_COOKIE


PREFIX = "/api/runtime/v1"


class RuntimeRequestBoundary:
    """Bound runtime request bodies and prevent caching of protected responses.

    Snapshot requests pass through unchanged. The limit includes JSON/base64
    expansion of the 16 MiB intake limit; it is enforced before JSON parsing,
    including requests without Content-Length.
    """

    def __init__(self, app, maximum_body_bytes=24 * 1024 * 1024):
        self.app, self.maximum_body_bytes = app, maximum_body_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith(PREFIX + "/"):
            return await self.app(scope, receive, send)
        async def private_send(message):
            if message["type"] == "http.response.start":
                headers = [(key, value) for key, value in message.get("headers", []) if key.lower() not in (b"cache-control", b"pragma")]
                message = {**message, "headers": headers + [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]}
            await send(message)
        if scope.get("method") not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, private_send)
        # Only this authenticated route consumes its body incrementally. Its
        # handler enforces the deployment's encrypted-store quota and byte cap.
        if (scope.get('method') == 'POST'
                and re.fullmatch(re.escape(PREFIX) + r'/repositories/[^/]+/originals/stages', scope.get('path', ''))):
            return await self.app(scope, receive, private_send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            data = message.get("body", b"")
            size += len(data)
            if size > self.maximum_body_bytes:
                response = JSONResponse({"detail": {"code": "runtime_request_too_large"}}, status_code=413)
                return await response(scope, receive, private_send)
            chunks.append(data)
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        delivered = False
        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()
        return await self.app(scope, bounded_receive, private_send)


class JobSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["capture_assurance_history", "verify_assurance_proof", "intake_native_result", "intake_source", "intake_evidence", "evaluate", "prepare_proposal", "apply_proposal", "inspect_ci", "catalog_ci", "collect_ci", "assess_evidence", "compare_sources", "record_source_review", "verify_evidence", "import_original", "capture_ci_facts", "capture_scm_source", "collect_ci_originals", "assess_measured", "assess_consolidated"]
    repository_id: str = Field(min_length=1, max_length=256)
    payload: dict[str, Any]


class OriginalRecoverySubmission(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    idempotency_key: str = Field(min_length=1, max_length=128)


class ApprovalSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    plan_digest: str = Field(pattern=r"^[0-9a-f]{128}$")


class RecoveryInfoModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    state: Literal["blocked", "held"]
    reason: Literal["recovery_resume_required", "recovery_source_retired", "recovery_fresh_review_required", "recovery_human_decision_required", "recovery_uncertain_outcome", "package_update_admission_required", "package_update_reprepare_required"]
    checkpoint_id: str


class RuntimeJobModel(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    id: str
    kind: str
    repository_id: str
    payload: dict[str, Any]
    actor: str
    state: str
    plan_digest: str
    created_at: str
    updated_at: str
    attempt: int
    result: dict[str, Any] | None
    error: str | None
    cancellation_requested: bool
    approval: dict[str, Any] | None
    recovery: RecoveryInfoModel | None = None


class JobResponse(BaseModel):
    job: RuntimeJobModel


class JobListResponse(BaseModel):
    jobs: list[RuntimeJobModel]


class RuntimeRepositoryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    provider: str
    instance: str
    native_id: str
    path: str | None = None
    display_name: str | None = None
    github_reviews: Literal[True] | None = None


class RepositoryResponse(BaseModel):
    repository: RuntimeRepositoryModel


class RepositoryListResponse(BaseModel):
    repositories: list[RuntimeRepositoryModel]


class EventsResponse(BaseModel):
    events: list[dict[str, Any]]


class EvidenceListResponse(BaseModel):
    evidence: list[dict[str, Any]]


class EvidenceResponse(BaseModel):
    evidence: dict[str, Any]


class ProposalFileReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    path: str
    sha512: str = Field(pattern=r"^[0-9a-f]{128}$")
    size_bytes: int = Field(ge=0, le=128 * 1024)
    content_utf8: str
    diff: str


class ProposalReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    job_id: str
    repository_id: str
    proposal_job_id: str
    approval_plan_digest: str = Field(pattern=r"^[0-9a-f]{128}$")
    provider_plan_digest: str = Field(pattern=r"^[0-9a-f]{128}$")
    title: str
    description: str
    base_revision: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    source_branch: str
    source_revision: str | None
    target_branch: str
    target_revision: str
    revision_observation: Literal["prepared_snapshot"]
    provider_refreshed: Literal[False]
    approval_allowed: bool
    files: list[ProposalFileReview] = Field(min_length=1, max_length=8)

class JoinedProposalFileReview(ProposalFileReview):
    size_bytes: int = Field(ge=0, le=512 * 1024)


class JoinedProposalReviewResponse(ProposalReviewResponse):
    version: Literal[2]
    profile: Literal["axiom-native-joined-report-plan-v1"]
    native_origin_digest: str = Field(pattern=r"^[0-9a-f]{128}$")
    files: list[JoinedProposalFileReview] = Field(min_length=2, max_length=2)



class PackageUpdateAdmission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PackageUpdateSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source_kind: Literal['job', 'evidence', 'original']
    source_id: str = Field(min_length=1, max_length=128)
    target_id: str = Field(min_length=1, max_length=128)
    profile: Literal['axiom-evidence-v1', 'axiom-original-stream-v1'] | None = None


class PackageUpdateReprepare(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    old_job_id: str = Field(pattern=r'^job_[a-f0-9]{32}$')
    selection: list[PackageUpdateSelection] | None = Field(default=None, max_length=128)


def create_runtime_api(jobs, verifier, *, application=None, browser=None, capabilities=None, source_case_context=None,
                       review_sources=None) -> APIRouter:
    """The caller explicitly composes trusted stores, providers and identity policy."""
    router = APIRouter(prefix=PREFIX, tags=["AXIOM runtime"])
    measured_case_slot = threading.BoundedSemaphore(1)

    def failure(exc):
        # Core faults carry stable public codes. Native error text and input data
        # are deliberately not included in HTTP errors.
        from lib.axiom_runtime.contracts import RuntimeFault
        if isinstance(exc, RuntimeFault):
            raise HTTPException(exc.status, detail={"code": exc.code}) from None
        if isinstance(exc, AuthenticationError):
            status = 403 if exc.code == "csrf_check_failed" else 401
            raise HTTPException(status, detail={"code": exc.code},
                                headers={"WWW-Authenticate": "Bearer"} if status == 401 else None) from None
        raise HTTPException(503, detail={"code": "runtime_operation_unavailable"}) from None

    def principal(request: Request, *, write=False):
        authorization = request.headers.get("Authorization")
        try:
            if authorization is not None:
                parts = authorization.split(" ")
                if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
                    raise AuthenticationError()
                return verifier.verify(parts[1])
            if browser is None:
                raise AuthenticationError("login_required")
            user, row = browser.session(request)
            if write:
                browser.check_csrf(request, row)
            return user
        except AuthenticationError as exc:
            failure(exc)

    def allowed(user, repository_id: str, role="viewer"):
        if not user.permits(repository_id):
            raise HTTPException(404, detail={"code": "repository_not_found"})
        if not user.permits(repository_id, role):
            raise HTTPException(403, detail={"code": "insufficient_repository_permission"})

    def get_job(identifier, user, role="viewer"):
        try:
            job = jobs.get(identifier)
        except Exception as exc:
            failure(exc)
        if not user.permits(job["repository_id"]):
            raise HTTPException(404, detail={"code": "job_not_found"})
        allowed(user, job["repository_id"], role)
        return job

    def public_repository(row, sources):
        # Native credentials, integration paths and server configuration are not
        # part of this presentation contract.
        result = {key: row[key] for key in ("id", "provider", "instance", "native_id", "path", "display_name") if key in row}
        source = sources.get(row["id"])
        if source is not None and source.path == row.get("path"):
            result["github_reviews"] = True
        return result

    def package_update_operator(request, *, write=False):
        user = principal(request, write=write)
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        # Update status covers the complete installation, including repositories
        # omitted from this user's visible repository list.
        try:
            rows = jobs.repositories()
            if not rows or any(not user.permits(row['id'], 'operator') for row in rows):
                raise HTTPException(403, detail={"code": "package_update_operator_required"})
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)
        return user

    def package_update_check(request, actor, *, write=False):
        def check():
            current = package_update_operator(request, write=write)
            if current.actor != actor:
                raise HTTPException(403, detail={"code": "package_update_identity_changed"})
        return check

    @router.get('/package-updates')
    def package_update_status(request: Request, update_id: str | None = None, limit: int = 20, cursor: str | None = None):
        user = package_update_operator(request)
        try:
            value = application.package_update_status(actor=user.actor, update_id=update_id, limit=limit, cursor=cursor,
                check=package_update_check(request, user.actor))
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.post('/package-updates/{update_id}/admit')
    def package_update_admit(update_id: str, body: PackageUpdateAdmission, request: Request):
        user = package_update_operator(request, write=True)
        try:
            value = application.package_update_admit(update_id, actor=user.actor,
                check=package_update_check(request, user.actor, write=True))
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.post('/package-updates/{update_id}/reprepare', status_code=202)
    def package_update_reprepare(update_id: str, body: PackageUpdateReprepare, request: Request):
        user = package_update_operator(request, write=True)
        key = request.headers.get('Idempotency-Key', '')
        if not 1 <= len(key) <= 128 or any(ord(c) < 33 or ord(c) > 126 for c in key):
            raise HTTPException(400, detail={"code": "idempotency_key_required"})
        selection = None if body.selection is None else [row.model_dump(exclude_none=True) for row in body.selection]
        try:
            value = application.package_update_reprepare(update_id, body.old_job_id, key, actor=user.actor, selection=selection,
                check=package_update_check(request, user.actor, write=True))
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, status_code=202, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/health")
    def health(request: Request):
        # Liveness is intentionally public for native service supervision. It
        # does not expose identity configuration, repository state or readiness.
        return {"status": "ok", "mode": "runtime"}

    @router.get("/capabilities")
    def describe(request: Request):
        user = principal(request)
        declared = capabilities() if callable(capabilities) else capabilities
        return {"mode": "runtime", "capabilities": declared or {}, "service_identity": user.service,
                "repository_roles": {key: sorted(value) for key, value in user.repository_roles.items()}}

    @router.get("/repositories", response_model=RepositoryListResponse, response_model_exclude_unset=True)
    def repositories(request: Request):
        user = principal(request)
        try:
            rows = jobs.repositories()
            sources = review_sources() if review_sources else {}
            return {"repositories": [public_repository(row, sources) for row in rows if user.permits(row.get("id", row.get("repository_id", "")))]}
        except Exception as exc:
            failure(exc)

    @router.get("/repositories/{repository_id}", response_model=RepositoryResponse, response_model_exclude_unset=True)
    def repository(repository_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id)
        try:
            return {"repository": public_repository(jobs.repository(repository_id), review_sources() if review_sources else {})}
        except Exception as exc:
            failure(exc)

    @router.get("/repositories/{repository_id}/github-reviews")
    def github_reviews(repository_id: str, request: Request):
        # A browser request only reads a private, bounded snapshot. It cannot
        # request a token, select a provider URL or cause an external call.
        allowed(principal(request), repository_id)
        try:
            row = jobs.repository(repository_id)
            source = review_sources().get(repository_id) if review_sources else None
            if source is not None and source.path == row.get("path"):
                return JSONResponse(source.read(), headers={"Cache-Control": "no-store"})
        except Exception as exc:
            failure(exc)
        raise HTTPException(404, detail={"code": "github_reviews_not_configured"})

    @router.post("/jobs", status_code=202, response_model=JobResponse,
                 openapi_extra={"parameters": [{"in": "header", "name": "Idempotency-Key", "required": True,
                                                "schema": {"type": "string", "minLength": 1, "maxLength": 128}}]})
    def submit(body: JobSubmission, request: Request, response: Response):
        user = principal(request, write=True)
        allowed(user, body.repository_id, "reviewer" if body.kind == "record_source_review" else "operator")
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128 or any(ord(c) < 33 or ord(c) > 126 for c in key):
            raise HTTPException(400, detail={"code": "idempotency_key_required"})
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            payload = application.prepare_submission(body.kind, body.repository_id, body.payload, actor=user.actor, idempotency_key=key)
            job = jobs.submit(body.kind, body.repository_id, payload, idempotency_key=key, actor=user.actor)
        except Exception as exc:
            failure(exc)
        response.headers["Location"] = PREFIX + "/jobs/" + job["id"]
        response.headers["Cache-Control"] = "no-store"
        return {"job": job}

    @router.get("/repositories/{repository_id}/jobs", response_model=JobListResponse)
    def job_list(repository_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id)
        try:
            return {"jobs": jobs.list_jobs(repository_id, limit=100)}
        except Exception as exc:
            failure(exc)

    @router.get("/repositories/{repository_id}/proposal-references")
    def proposal_references(repository_id: str, request: Request, limit: int = 20, cursor: str | None = None):
        """Authenticated stored proposal references; report bodies stay unread."""
        user = principal(request)
        allowed(user, repository_id)
        try:
            value = jobs.proposal_references(repository_id, limit=limit, cursor=cursor)
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/repositories/{repository_id}/assurance-contracts")
    def assurance_contracts(repository_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id, "viewer")
        try:
            from lib.axiom_runtime.assurance_links import contracts
            value = contracts(application, repository_id)
            return JSONResponse(value, headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        except Exception as error:
            failure(error)

    @router.get("/repositories/{repository_id}/assurance-references")
    def assurance_references(repository_id: str, request: Request, kind: str, limit: int = 20, cursor: str | None = None):
        user = principal(request)
        allowed(user, repository_id, "viewer")
        try:
            from lib.axiom_runtime.assurance_links import references
            value = references(application, repository_id, kind=kind, limit=limit, cursor=cursor)
            return JSONResponse(value, headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        except Exception as error:
            failure(error)

    @router.get("/repositories/{repository_id}/assurance-references/{job_id}/members")
    def assurance_reference_members(repository_id: str, job_id: str, request: Request, limit: int = 20, cursor: str | None = None):
        user = principal(request)
        allowed(user, repository_id, "viewer")
        try:
            from lib.axiom_runtime.assurance_links import members
            value = members(application, repository_id, job_id, limit=limit, cursor=cursor)
            return JSONResponse(value, headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        except Exception as error:
            failure(error)

    @router.get("/repositories/{repository_id}/assurance-references/{job_id}")
    def assurance_reference(repository_id: str, job_id: str, request: Request, kind: str):
        user = principal(request)
        allowed(user, repository_id, "viewer")
        try:
            from lib.axiom_runtime.assurance_links import reference
            value = reference(application, repository_id, job_id, kind=kind)
            return JSONResponse(value, headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        except Exception as error:
            failure(error)

    @router.get("/repositories/{repository_id}/assurance-proofs/{proof_id}")
    def assurance_proof(repository_id: str, proof_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id, "viewer")
        try:
            from lib.axiom_runtime.assurance_proofs import read
            return JSONResponse(read(application, repository_id, proof_id),
                headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
        except Exception as error:
            failure(error)

    @router.get("/repositories/{repository_id}/native-manual-results")
    def native_manual_results(repository_id: str, request: Request, limit: int = 20, cursor: str | None = None,
                              profile: str = 'native-manual-devsecops-l1-intake-v1'):
        user = principal(request)
        allowed(user, repository_id)
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            from lib.axiom_runtime.native_result_intake import history
            value = history(application, repository_id, limit=limit, cursor=cursor, profile=profile)
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/jobs/{job_id}", response_model=JobResponse)
    def job(job_id: str, request: Request):
        return {"job": get_job(job_id, principal(request))}

    @router.get("/jobs/{job_id}/events", response_model=EventsResponse)
    def events(job_id: str, request: Request):
        user = principal(request)
        get_job(job_id, user)
        try:
            return {"events": jobs.events(job_id)}
        except Exception as exc:
            failure(exc)

    @router.get("/jobs/{job_id}/result")
    def result(job_id: str, request: Request):
        row = get_job(job_id, principal(request))
        if row.get("result") is None:
            raise HTTPException(409, detail={"code": "job_result_unavailable"})
        return {"job_id": job_id, "repository_id": row["repository_id"], "state": row["state"], "result": row["result"]}

    @router.get("/jobs/{job_id}/measured-case")
    def measured_case(job_id: str, request: Request):
        # On-demand local closure verification. Never invoke the live action preflight.
        user = principal(request)
        row = get_job(job_id, user, "operator")
        if user.service:
            raise HTTPException(403, detail={"code": "measured_case_session_required"})
        if row.get("kind") != "assess_measured" or row.get("state") != "succeeded":
            raise HTTPException(409, detail={"code": "measured_case_job_ineligible"})
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        if not measured_case_slot.acquire(blocking=False):
            raise HTTPException(429, detail={"code": "measured_case_read_busy"}, headers={"Retry-After": "5"})
        try:
            from lib.axiom_runtime.measured_case import prepare_case
            from .measured_case_view import project
            if application.operator_configuration()["oidc"]["issuer"] != user.issuer:
                raise HTTPException(403, detail={"code": "measured_case_identity_mismatch"})
            value = prepare_case(application, row["repository_id"], job_id, subject=user.subject)
            current = principal(request)
            rebound = get_job(job_id, current, "operator")
            if (current.actor != user.actor or current.service or rebound != row
                    or application.operator_configuration()["oidc"]["issuer"] != current.issuer):
                raise HTTPException(409, detail={"code": "measured_case_access_changed"})
            result = project(value, row)
            return JSONResponse(result, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)
        finally:
            measured_case_slot.release()

    @router.get("/jobs/{job_id}/source-case")
    def source_case(job_id: str, request: Request):
        """Current decision support for one recorded, separately reviewed source pair."""
        row = get_job(job_id, principal(request))
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            from lib.axiom_runtime.source_case_reads import read
            value = read(application, row, context_port=source_case_context)
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/jobs/{job_id}/native-result")
    def native_result(job_id: str, request: Request):
        """One recorded candidate, consumed by the protected Control Center."""
        row = get_job(job_id, principal(request))
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            from lib.axiom_runtime.native_result_reads import read
            from lib.viewer_app import project
            candidate = read(application, row)
            value = project({"repositories": []}, {"repositories": []}, [],
                            native_candidates=(candidate,))
        except Exception as exc:
            failure(exc)
        return JSONResponse(value, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/jobs/{job_id}/artifacts/{artifact_name}")
    def report_artifact(job_id: str, artifact_name: str, request: Request):
        """Resolve only named, stored report outputs after repository access checks."""
        row = get_job(job_id, principal(request))
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        if artifact_name not in ("assessment.json", "report.md"):
            raise HTTPException(404, detail={"code": "report_artifact_not_found"})
        try:
            from lib.axiom_runtime.native_report_jobs import artifact
            raw, media_type = artifact(application, row, artifact_name)
        except Exception as exc:
            failure(exc)
        return Response(content=raw, media_type=media_type, headers={
            "Content-Disposition": 'attachment; filename="' + artifact_name + '"',
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        })

    @router.get("/jobs/{job_id}/proposal-review", response_model=ProposalReviewResponse | JoinedProposalReviewResponse)
    def proposal_review(job_id: str, request: Request):
        """Present the exact stored plan; never fetch or regenerate a provider plan."""
        from lib.axiom_runtime.contracts import RuntimeFault, digest, repository_identity
        from lib.axiom_runtime.providers import MAX_FILES, MAX_FILE_BYTES, PLAN_FIELDS, JOINED_PLAN_FIELDS, JOINED_FILE_BYTES, JOINED_PLAN_PROFILE, JOINED_TOTAL_BYTES, _derived, _safe_path
        user = principal(request)
        row = get_job(job_id, user)
        if row["kind"] != "apply_proposal":
            raise HTTPException(409, detail={"code": "proposal_review_not_applicable"})
        try:
            parent_id = row["payload"]["proposal_job_id"]
            if type(parent_id) is not str or not re.fullmatch(r"job_[0-9a-f]{32}", parent_id):
                raise RuntimeFault("proposal_review_parent_invalid", 409)
            parent = get_job(parent_id, user)
            if (parent["repository_id"] != row["repository_id"] or parent["kind"] != "prepare_proposal"
                    or parent["state"] != "succeeded"):
                raise RuntimeFault("proposal_review_parent_invalid", 409)
            result = parent["result"]
            if type(result) is not dict or digest(result) != row["payload"]["parent_result_digest"]:
                raise RuntimeFault("proposal_review_parent_changed", 409)
            plan = result["plan"]
            joined = type(plan) is dict and plan.get("version") == 2
            fields = JOINED_PLAN_FIELDS if joined else PLAN_FIELDS
            if joined:
                if application is None: raise RuntimeFault("proposal_joined_origin_required", 409)
                from lib.axiom_runtime.native_report_jobs import recorded_joined_plan
                recorded_joined_plan(application, parent)
                if plan.get("profile") != JOINED_PLAN_PROFILE: raise RuntimeFault("proposal_joined_origin_required", 409)
            maximum = JOINED_FILE_BYTES if joined else MAX_FILE_BYTES
            if type(plan) is not dict or set(plan) != fields | {"plan_digest", "source_branch", "body"}:
                raise RuntimeFault("proposal_review_plan_invalid", 409)
            if (plan != _derived({key: plan[key] for key in fields}) or type(plan["version"]) is not int or plan["version"] != (2 if joined else 1)
                    or plan["repository_id"] != row["repository_id"]
                    or repository_identity(plan["repository"])[0] != row["repository_id"]
                    or type(plan["base_revision"]) is not str
                    or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", plan["base_revision"])
                    or type(plan["target_branch"]) is not str or not plan["target_branch"]
                    or type(plan["title"]) is not str or type(plan["description"]) is not str
                    or type(plan["files"]) is not list or not 1 <= len(plan["files"]) <= MAX_FILES):
                raise RuntimeFault("proposal_review_plan_invalid", 409)
            files, paths = [], set()
            for item in plan["files"]:
                if type(item) is not dict or set(item) != {"path", "sha512", "size", "content_base64"}:
                    raise RuntimeFault("proposal_review_file_invalid", 409)
                path = item["path"]
                # This pure validation also excludes protected governance paths;
                # provider configuration and credentials are never consulted.
                prefix = path.split("/", 1)[0] + "/" if type(path) is str else ""
                _safe_path(path, (prefix,))
                raw = base64.b64decode(item["content_base64"], validate=True)
                if (path in paths or type(item["size"]) is not int or len(raw) != item["size"]
                        or len(raw) > maximum or hashlib.sha512(raw).hexdigest() != item["sha512"]):
                    raise RuntimeFault("proposal_review_file_changed", 409)
                content = raw.decode("utf-8")
                if any(ord(char) < 32 and char not in "\r\n\t" for char in content):
                    raise RuntimeFault("proposal_review_text_required", 409)
                paths.add(path)
                files.append({"path": path, "sha512": item["sha512"], "size_bytes": len(raw),
                              "content_utf8": content,
                              "diff": "".join(difflib.unified_diff([], content.splitlines(keepends=True),
                                  fromfile="/dev/null", tofile="b/" + path))})
            if joined and (len(files) != 2 or sum(f["size_bytes"] for f in files) > JOINED_TOTAL_BYTES): raise RuntimeFault("proposal_review_file_changed", 409)
            return {"version": 2 if joined else 1, **({"profile": JOINED_PLAN_PROFILE, "native_origin_digest": digest(plan["native_origin"])} if joined else {}), "job_id": row["id"], "repository_id": row["repository_id"],
                    "proposal_job_id": parent["id"], "approval_plan_digest": row["plan_digest"],
                    "provider_plan_digest": plan["plan_digest"], "title": plan["title"],
                    "description": plan["description"], "base_revision": plan["base_revision"],
                    "source_branch": plan["source_branch"], "source_revision": None,
                    "target_branch": plan["target_branch"], "target_revision": plan["base_revision"],
                    "revision_observation": "prepared_snapshot", "provider_refreshed": False,
                    "approval_allowed": user.permits(row["repository_id"], "reviewer")
                        and row["actor"] != user.actor and row["state"] == "awaiting_approval"
                        and (row.get("recovery") is None or
                             row["recovery"].get("state") == "held"
                             and row["recovery"].get("reason") == "recovery_fresh_review_required"),
                    "files": files}
        except RuntimeFault as exc:
            failure(exc)
        except (KeyError, TypeError, ValueError, UnicodeError):
            raise HTTPException(409, detail={"code": "proposal_review_unavailable"}) from None

    @router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
    def cancel(job_id: str, request: Request):
        user = principal(request, write=True)
        get_job(job_id, user, "operator")
        try:
            return {"job": jobs.cancel(job_id, actor=user.actor)}
        except Exception as exc:
            failure(exc)

    @router.post("/jobs/{job_id}/approve", response_model=JobResponse)
    def approve(job_id: str, body: ApprovalSubmission, request: Request):
        user = principal(request, write=True)
        get_job(job_id, user, "reviewer")
        try:
            return {"job": jobs.approve(job_id, actor=user.actor, plan_digest=body.plan_digest)}
        except Exception as exc:
            failure(exc)

    @router.post("/jobs/{job_id}/revoke", response_model=JobResponse)
    def revoke(job_id: str, request: Request):
        user = principal(request, write=True)
        get_job(job_id, user, "reviewer")
        try:
            return {"job": jobs.revoke(job_id, actor=user.actor)}
        except Exception as exc:
            failure(exc)

    @router.post('/repositories/{repository_id}/originals/stages/recover')
    def recover_originals(repository_id: str, body: OriginalRecoverySubmission, request: Request):
        user = principal(request, write=True)
        allowed(user, repository_id, 'operator')
        if application is None:
            raise HTTPException(503, detail={'code': 'runtime_application_unavailable'})
        try:
            from lib.axiom_runtime.original_intake import recover_inputs
            return {'staged_inputs': recover_inputs(application, repository_id,
                    actor=user.actor, idempotency_key=body.idempotency_key),
                    'authority': 'unpublished_input', 'requires_job': 'import_original'}
        except Exception as exc:
            failure(exc)

    @router.post('/repositories/{repository_id}/originals/stages', status_code=201)
    async def stage_original(repository_id: str, request: Request):
        user = principal(request, write=True)
        allowed(user, repository_id, 'operator')
        if application is None:
            raise HTTPException(503, detail={'code': 'runtime_application_unavailable'})
        if request.headers.get('content-type', '').lower() != 'application/octet-stream':
            raise HTTPException(415, detail={'code': 'original_octet_stream_required'})
        if request.headers.get('content-encoding', 'identity').lower() != 'identity':
            raise HTTPException(415, detail={'code': 'original_content_encoding_unsupported'})
        length = request.headers.get('content-length')
        if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 12):
            raise HTTPException(400, detail={'code': 'original_content_length_invalid'})
        try:
            from lib.axiom_runtime.original_intake import begin_intake
            from lib.axiom_runtime.originals import CHUNK_BYTES
            with begin_intake(application, repository_id, actor=user.actor,
                    idempotency_key=request.headers.get('Idempotency-Key', ''),
                    expected_size=int(length) if length is not None else None) as writer:
                # Total deadline also bounds clients which never finish a chunk.
                deadline = time.monotonic() + 900
                iterator = request.stream().__aiter__()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise HTTPException(408, detail={'code': 'original_upload_deadline_exceeded'})
                    try:
                        chunk = await asyncio.wait_for(iterator.__anext__(), remaining)
                    except StopAsyncIteration:
                        break
                    except TimeoutError:
                        raise HTTPException(408, detail={'code': 'original_upload_deadline_exceeded'}) from None
                    # Bounded synchronous writes leave no orphan background
                    # writer if the request task is disconnected or cancelled.
                    for offset in range(0, len(chunk), CHUNK_BYTES):
                        writer.write(chunk[offset:offset + CHUNK_BYTES])
                facts = writer.finish()
            return {'staged_facts': facts, 'authority': 'unpublished_input', 'requires_job': 'import_original'}
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)

    @router.get("/repositories/{repository_id}/evidence", response_model=EvidenceListResponse)
    def evidence_list(repository_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id)
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            return {"evidence": application.list_evidence(repository_id)}
        except Exception as exc:
            failure(exc)

    lifecycle_slot = threading.BoundedSemaphore(1)

    @router.get("/repositories/{repository_id}/evidence/{evidence_id}/lifecycle")
    def lifecycle_history(repository_id: str, evidence_id: str, request: Request):
        def reader():
            user = principal(request)
            allowed(user, repository_id)
            if user.service:
                raise HTTPException(403, detail={"code": "lifecycle_user_required"})
            if application is None:
                raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
            if application.operator_configuration()["oidc"]["issuer"] != user.issuer:
                raise HTTPException(403, detail={"code": "lifecycle_identity_mismatch"})
            return user.actor

        try:
            actor = reader()
            if not lifecycle_slot.acquire(blocking=False):
                raise HTTPException(429, detail={"code": "lifecycle_read_busy"}, headers={"Retry-After": "5"})
            try:
                from lib.axiom_runtime.lifecycle_view import read_history
                result = read_history(application, repository_id, evidence_id)
                if reader() != actor:
                    raise HTTPException(409, detail={"code": "lifecycle_access_changed"})
                return JSONResponse(result, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
            finally:
                lifecycle_slot.release()
        except HTTPException:
            raise
        except Exception as exc:
            failure(exc)

    @router.get("/repositories/{repository_id}/evidence/{evidence_id}", response_model=EvidenceResponse)
    def evidence_get(repository_id: str, evidence_id: str, request: Request):
        user = principal(request)
        allowed(user, repository_id)
        if application is None:
            raise HTTPException(503, detail={"code": "runtime_application_unavailable"})
        try:
            return {"evidence": application.get_evidence(repository_id, evidence_id)}
        except Exception as exc:
            failure(exc)

    @router.get("/session")
    def session(request: Request):
        if browser is None:
            raise HTTPException(503, detail={"code": "browser_login_unavailable"})
        try:
            user, row = browser.session(request)
            return JSONResponse({"subject": user.subject, "service_identity": user.service, "csrf": row["csrf"],
                                 "repository_roles": {key: sorted(value) for key, value in user.repository_roles.items()}},
                                headers={"Cache-Control": "no-store"})
        except AuthenticationError as exc:
            failure(exc)

    @router.get("/auth/login")
    async def login(request: Request):
        if browser is None:
            raise HTTPException(503, detail={"code": "browser_login_unavailable"})
        return await browser.start_login(request)

    @router.get("/auth/callback")
    async def callback(request: Request):
        if browser is None:
            raise HTTPException(503, detail={"code": "browser_login_unavailable"})
        try:
            return await browser.finish_login(request)
        except AuthenticationError as exc:
            failure(exc)

    @router.post("/auth/logout")
    async def logout(request: Request):
        if browser is None:
            raise HTTPException(503, detail={"code": "browser_login_unavailable"})
        try:
            return await browser.end_session(request)
        except AuthenticationError as exc:
            failure(exc)

    for route in router.routes:
        if route.path in (PREFIX + "/health", PREFIX + "/auth/login", PREFIX + "/auth/callback"):
            continue
        browser_auth = {"RuntimeSession": []}
        if route.methods & {"POST", "PUT", "PATCH", "DELETE"}:
            browser_auth["RuntimeCSRF"] = []
        security = [browser_auth] if route.path in (PREFIX + "/session", PREFIX + "/auth/logout") else [{"RuntimeAccessToken": []}, browser_auth]
        route.openapi_extra = {**(route.openapi_extra or {}), "security": security}
    return router


def document_runtime_auth(app, *, session_cookie=None):
    """Add transport security definitions only to an explicitly enabled runtime."""
    previous_openapi = app.openapi
    def openapi():
        schema = previous_openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {}).update({
            "RuntimeAccessToken": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT access token (at+jwt)"},
            "RuntimeSession": {"type": "apiKey", "in": "cookie", "name": session_cookie or SESSION_COOKIE},
            "RuntimeCSRF": {"type": "apiKey", "in": "header", "name": "X-AXIOM-CSRF"},
        })
        return schema
    app.openapi = openapi
