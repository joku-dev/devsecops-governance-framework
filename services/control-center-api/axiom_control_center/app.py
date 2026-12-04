"""Local, public-data-only HTTP adapter. No Workbench or write endpoints."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from jsonschema.exceptions import SchemaError, ValidationError

from . import __version__
from .models import ControlResponse, ErrorResponse, HealthResponse, RepositoryListResponse, RepositoryResponse
from .source import PublicSnapshot, Settings


logger = logging.getLogger(__name__)
UNAVAILABLE = {503: {"model": ErrorResponse, "description": "Public source validation failed"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Repository or control is not available"}}


def create_app(settings: Settings | None = None, *, runtime=None) -> FastAPI:
    app = FastAPI(
        title="AXIOM Control Center public snapshot API",
        version=__version__, docs_url=None, redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        description=("Local read-only pilot over already published versioned records. "
                     "No live collector state, authentication or private-data boundary."),
    )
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

    @app.get("/api/v1/health", response_model=HealthResponse, responses=UNAVAILABLE)
    def health() -> HealthResponse:
        return HealthResponse(meta=data().meta)

    @app.get("/api/v1/repositories", response_model=RepositoryListResponse,
             response_model_exclude_unset=True, responses=UNAVAILABLE)
    def repositories() -> RepositoryListResponse:
        return data().list_response()

    @app.get("/api/v1/repositories/{owner}/{name}", response_model=RepositoryResponse,
             response_model_exclude_unset=True, responses=UNAVAILABLE | NOT_FOUND)
    def repository(owner: str, name: str) -> RepositoryResponse:
        try:
            return data().repository_response(f"{owner}/{name}")
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "repository_not_found"}) from None

    @app.get("/api/v1/repositories/{owner}/{name}/controls/{control_id}",
             response_model=ControlResponse, response_model_exclude_unset=True,
             responses=UNAVAILABLE | NOT_FOUND)
    def control(owner: str, name: str, control_id: str) -> ControlResponse:
        try:
            return data().control_response(f"{owner}/{name}", control_id)
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "control_not_found"}) from None

    # Runtime composition is explicit. The public snapshot never obtains a
    # privileged identity or connects to a state store as a side effect.
    if runtime is not None:
        from .runtime_api import RuntimeRequestBoundary, document_runtime_auth
        app.include_router(runtime)
        app.add_middleware(RuntimeRequestBoundary)
        document_runtime_auth(app)
    return app
