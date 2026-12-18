"""HTTP identity contract; only these routes may create/delete local sessions."""

from datetime import datetime, timezone
import hmac
import time
from typing import Callable, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
import httpx2
from pydantic import BaseModel, ConfigDict

from .auth_config import AuthSettings
from .identity import (FLOW_COOKIE, FLOW_TTL_SECONDS, OPAQUE, SESSION_COOKIE, IdentityError,
                       OIDCProvider, Session, SessionStore, IdentityStore)


class UserIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    issuer: str
    subject: str
    display_name: str
    roles: list[Literal["reader"]]


class SessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    mode: Literal["public", "oidc"]
    authenticated: bool
    user: UserIdentity | None
    csrf_token: str | None
    expires_at: str | None
    runtime_enabled: bool = False


def set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, path="/", secure=True,
                        httponly=True, samesite="lax")


def clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")


class Identity:
    def __init__(self, settings: AuthSettings, *, clock: Callable[[], float] = time.time,
                 transport_factory: Callable[[], httpx2.AsyncBaseTransport] | None = None,
                 store: IdentityStore | None = None, session_guard: Callable[[Session], None] | None = None):
        self.settings = settings
        self.clock = clock
        self.store = store if store is not None else SessionStore(clock)
        self.runtime_enabled = False
        self.session_guard = session_guard
        self.provider = (OIDCProvider(settings, clock, transport_factory)
                         if settings.mode == "oidc" else None)
        self.router = APIRouter(prefix="/api/v1/auth", tags=["identity"])
        self.router.add_api_route("/session", self.session, methods=["GET"],
                                  response_model=SessionResponse)
        self.router.add_api_route("/login", self.login, methods=["GET"])
        self.router.add_api_route("/callback", self.callback, methods=["GET"])
        self.router.add_api_route("/logout", self.logout, methods=["POST"], status_code=204)

    def stored_session(self, request: Request) -> Session | None:
        try:
            session = self.store.get_session(request.cookies.get(SESSION_COOKIE))
            if session is not None and self.session_guard is not None:
                self.session_guard(session)
            return session
        except IdentityError:
            raise HTTPException(503, detail={"code": "identity_store_unavailable"}) from None

    def require_session(self, request: Request) -> Session | None:
        if self.settings.mode == "public":
            return None
        session = self.stored_session(request)
        if session is None:
            raise HTTPException(401, detail={"code": "authentication_required"})
        return session

    def require_repository(self, request: Request, repository_id: str) -> None:
        session = self.require_session(request)
        if session is not None and repository_id not in session.repositories:
            raise HTTPException(404, detail={"code": "repository_not_found"})

    async def session(self, request: Request, response: Response) -> SessionResponse:
        session = self.stored_session(request)
        if session is None:
            if SESSION_COOKIE in request.cookies:
                clear_cookie(response, SESSION_COOKIE)
            return SessionResponse(mode=self.settings.mode, authenticated=False,
                                   user=None, csrf_token=None, expires_at=None, runtime_enabled=self.runtime_enabled)
        return SessionResponse(
            mode="oidc", authenticated=True, runtime_enabled=self.runtime_enabled,
            user=UserIdentity(issuer=session.issuer, subject=session.subject,
                              display_name=session.display_name,
                              roles=["reader"] if session.repositories else []),
            csrf_token=session.csrf_token,
            expires_at=datetime.fromtimestamp(session.expires_at, timezone.utc).isoformat().replace("+00:00", "Z"),
        )

    def failure(self, code: Literal["login_failed", "login_unavailable"]) -> RedirectResponse:
        response = RedirectResponse(f"{self.settings.public_origin}/?auth_error={code}", status_code=303)
        clear_cookie(response, FLOW_COOKIE)
        return response

    async def login(self, request: Request) -> Response:
        if self.provider is None:
            raise HTTPException(404, detail={"code": "identity_not_enabled"})
        try:
            url, flow = await self.provider.begin()
            token = self.store.add_flow(flow, request.cookies.get(FLOW_COOKIE))
        except IdentityError:
            return self.failure("login_unavailable")
        response = RedirectResponse(url, status_code=303)
        set_cookie(response, FLOW_COOKIE, token, FLOW_TTL_SECONDS)
        return response

    async def callback(self, request: Request) -> Response:
        if self.provider is None:
            raise HTTPException(404, detail={"code": "identity_not_enabled"})
        # Consume before any await/network operation, including failed attempts.
        try:
            flow = self.store.consume_flow(request.cookies.get(FLOW_COOKIE))
        except IdentityError:
            return self.failure("login_unavailable")
        params = request.query_params
        invalid = (flow is None or any(len(params.getlist(name)) > 1 for name in
                   ("code", "state", "error", "error_description", "error_uri", "iss")))
        state, code = params.get("state", ""), params.get("code", "")
        if (invalid or not OPAQUE.fullmatch(state) or not hmac.compare_digest(state, flow.state)
                or "error" in params or not 1 <= len(code) <= 4096
                or "iss" in params and params["iss"] != self.settings.issuer
                or flow.metadata.get("authorization_response_iss_parameter_supported") is True and "iss" not in params):
            return self.failure("login_failed")
        try:
            session = await self.provider.complete(flow, code)
            token = self.store.add_session(session, request.cookies.get(SESSION_COOKIE))
        except IdentityError:
            return self.failure("login_failed")
        response = RedirectResponse(f"{self.settings.public_origin}/", status_code=303)
        clear_cookie(response, FLOW_COOKIE)
        set_cookie(response, SESSION_COOKIE, token, max(1, int(session.expires_at - self.clock())))
        return response

    def check_csrf(self, request: Request, session: Session, *, header="x-csrf-token") -> None:
        csrf = request.headers.get(header, "")
        if (len(request.headers.getlist("origin")) != 1
                or request.headers.get("origin") != self.settings.public_origin
                or len(request.headers.getlist(header)) != 1
                or not OPAQUE.fullmatch(csrf)
                or not hmac.compare_digest(csrf, session.csrf_token)):
            raise HTTPException(403, detail={"code": "csrf_validation_failed"})

    def revoke_session(self, request: Request) -> Response:
        try:
            self.store.revoke(request.cookies.get(SESSION_COOKIE))
            self.store.consume_flow(request.cookies.get(FLOW_COOKIE))
        except IdentityError:
            raise HTTPException(503, detail={"code": "identity_store_unavailable"}) from None
        response = Response(status_code=204)
        clear_cookie(response, SESSION_COOKIE)
        clear_cookie(response, FLOW_COOKIE)
        return response

    async def logout(self, request: Request) -> Response:
        if self.provider is None:
            raise HTTPException(404, detail={"code": "identity_not_enabled"})
        session = self.require_session(request)
        self.check_csrf(request, session)
        return self.revoke_session(request)
