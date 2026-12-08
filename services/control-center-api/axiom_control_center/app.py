"""Read-only public snapshots, with an explicit local-public or protected profile."""

from __future__ import annotations

import logging
import time
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
import httpx2
from jsonschema.exceptions import SchemaError, ValidationError

from . import __version__
from .auth import Identity
from .auth_config import AuthSettings
from .models import ControlResponse, ErrorResponse, HealthResponse, RepositoryListResponse, RepositoryResponse
from .source import PublicSnapshot, Settings


logger = logging.getLogger(__name__)
UNAVAILABLE = {503: {"model": ErrorResponse, "description": "Public source validation failed"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Repository or control is not available"}}


def create_app(settings: Settings | None = None, auth_settings: AuthSettings | None = None,
               *, clock: Callable[[], float] = time.time,
               oidc_transport_factory: Callable[[], httpx2.AsyncBaseTransport] | None = None,
               runtime=None, identity: Identity | None = None, runtime_browser_enabled: bool = False,
               runtime_session_cookie: str | None = None) -> FastAPI:
    # Identity errors are startup failures, never a reason to serve the public profile.
    if identity is not None and (auth_settings is not None or oidc_transport_factory is not None):
        raise ValueError("identity_composition_conflict")
    identity = identity if identity is not None else Identity(
        auth_settings or AuthSettings.from_environment(), clock=clock,
        transport_factory=oidc_transport_factory)
    identity.runtime_enabled = runtime is not None and runtime_browser_enabled
    app_identity = identity
    app = FastAPI(
        title="AXIOM V2.1 Control Center API" if runtime is not None else "AXIOM Control Center public snapshot API",
        version=__version__, docs_url=None, redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        description=("Explicit identity with separately authorized runtime jobs/evidence and retained read-only snapshots. "
                     "Job completion grants no governance, Trust or production approval." if runtime is not None else
                     "Read-only pilot over already published versioned records. "
                     "Explicit public or OIDC profile; no live collector or private audit data."),
    )
    app.include_router(identity.router)

    @app.middleware("http")
    async def prevent_caching(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Cookie"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    try:
        snapshot = PublicSnapshot(settings or Settings.from_environment())
    except (OSError, ValueError, KeyError, TypeError, SchemaError, ValidationError) as exc:
        # Do not expose validator source data or local paths through HTTP.
        logger.error("Public snapshot unavailable: %s", type(exc).__name__)
        snapshot = None

    def data() -> PublicSnapshot:
        if snapshot is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "public_snapshot_unavailable",
                        "message": "The public snapshot could not be validated."},
            )
        return snapshot

    @app.get("/api/v1/health", response_model=HealthResponse | dict[str, str], responses=UNAVAILABLE)
    def health() -> HealthResponse | dict[str, str]:
        if identity.settings.mode == "oidc":
            data()
            return {"status": "ready"}
        return HealthResponse(meta=data().meta)

    @app.get("/api/v1/repositories", response_model=RepositoryListResponse,
             response_model_exclude_unset=True, responses=UNAVAILABLE)
    def repositories(request: Request) -> RepositoryListResponse:
        session = identity.require_session(request)
        response = data().list_response()
        if session is None:
            return response
        return response.model_copy(update={"repositories": [
            repository for repository in response.repositories
            if repository.repository_id in session.repositories
        ]})

    @app.get("/api/v1/repositories/{owner}/{name}", response_model=RepositoryResponse,
             response_model_exclude_unset=True, responses=UNAVAILABLE | NOT_FOUND)
    def repository(owner: str, name: str, request: Request) -> RepositoryResponse:
        identity.require_repository(request, f"{owner}/{name}")
        try:
            return data().repository_response(f"{owner}/{name}")
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "repository_not_found"}) from None

    @app.get("/api/v1/repositories/{owner}/{name}/controls/{control_id}",
             response_model=ControlResponse, response_model_exclude_unset=True,
             responses=UNAVAILABLE | NOT_FOUND)
    def control(owner: str, name: str, control_id: str, request: Request) -> ControlResponse:
        identity.require_repository(request, f"{owner}/{name}")
        try:
            return data().control_response(f"{owner}/{name}", control_id)
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "control_not_found"}) from None

    # Snapshot identity and runtime composition are explicit. A snapshot
    # reader never becomes a runtime operator by mounting the router.
    app.state.identity = app_identity
    if runtime is not None:
        from .runtime_api import RuntimeRequestBoundary, document_runtime_auth
        app.include_router(runtime)
        app.add_middleware(RuntimeRequestBoundary)
        document_runtime_auth(app, session_cookie=runtime_session_cookie)
    return app
