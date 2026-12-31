"""TEST ONLY: ephemeral OIDC provider for signed-token integration/browser tests.

This module is excluded from the runtime image. Account selection has no password
and must never be exposed as a real identity provider. Each process generates a
new RSA key; codes are short-lived, single-use and bound to client, redirect, PKCE.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from html import escape
import json
import os
from pathlib import Path
import secrets
import time
from typing import Callable
from urllib.parse import parse_qs, unquote_plus, urlencode, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from joserfc import jwk, jwt


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


class TestProvider:
    __test__ = False

    def __init__(self, *, issuer="https://idp.example.test", client_id="axiom-test",
                 client_secret="test-secret-is-not-a-production-credential",
                 redirect_uri="https://control.example.test/api/v1/auth/callback",
                 clock: Callable[[], float] = time.time):
        self.issuer, self.client_id, self.client_secret = issuer, client_id, client_secret
        self.redirect_uri, self.clock = redirect_uri, clock
        self.key = jwk.RSAKey.generate_key(2048, parameters={"kid": "ephemeral-test-key"})
        self.signing_key = self.key
        self.claim_overrides: dict = {}
        self.omit_claims: set[str] = set()
        self.header_overrides: dict = {}
        self.metadata_overrides: dict = {}
        self.omit_metadata: set[str] = set()
        self.token_transform: Callable[[str], str] = lambda value: value
        self.token_document_transform: Callable[[dict], dict] = lambda value: value
        self.jwks_document: dict | None = None
        self.pending: dict[str, dict] = {}
        self.codes: dict[str, dict] = {}
        self.token_requests: list[dict] = []
        self.discovery_requests = 0
        self.jwks_requests = 0
        self.accounts = {
            "reader": {"sub": "test-reader", "name": "Test Reader", "groups": ["axiom-readers"]},
            "history": {"sub": "test-history", "name": "History", "groups": ["axiom-readers"]},
            "noaccess": {"sub": "test-noaccess", "name": "No Access", "groups": []},
            "second-reader": {"sub": "test-second-reader", "name": "Second Reader", "groups": []},
        }
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        self.app.state.test_provider = self
        self.app.get("/.well-known/openid-configuration")(self.discovery)
        self.app.get("/jwks")(self.jwks)
        self.app.get("/authorize", response_class=HTMLResponse)(self.authorize)
        self.app.get("/test-login")(self.login)
        self.app.post("/token")(self.token)

    async def discovery(self):
        self.discovery_requests += 1
        document = {
            "issuer": self.issuer,
            "authorization_endpoint": self.issuer + "/authorize",
            "token_endpoint": self.issuer + "/token",
            "jwks_uri": self.issuer + "/jwks",
            "response_types_supported": ["code"], "grant_types_supported": ["authorization_code"],
            "subject_types_supported": ["public"], "id_token_signing_alg_values_supported": ["RS256"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic"],
            "code_challenge_methods_supported": ["S256"],
            "authorization_response_iss_parameter_supported": True,
            **self.metadata_overrides,
        }
        return {name: value for name, value in document.items() if name not in self.omit_metadata}

    async def jwks(self):
        self.jwks_requests += 1
        return self.jwks_document or {"keys": [self.key.as_dict(private=False)]}

    def prune(self):
        for collection in (self.pending, self.codes):
            for key in [key for key, value in collection.items() if value["expires_at"] <= self.clock()]:
                del collection[key]

    async def authorize(self, request: Request):
        self.prune()
        params = dict(request.query_params)
        if (any(len(request.query_params.getlist(key)) != 1 for key in params)
                or params.get("client_id") != self.client_id
                or params.get("redirect_uri") != self.redirect_uri
                or params.get("response_type") != "code"
                or params.get("code_challenge_method") != "S256"
                or len(params.get("code_challenge", "")) != 43
                or not params.get("state") or not params.get("nonce")
                or "openid" not in params.get("scope", "").split()
                or len(self.pending) >= 128):
            raise HTTPException(400, detail="Invalid test authorization request")
        ticket = secrets.token_urlsafe(24)
        self.pending[ticket] = {**params, "expires_at": self.clock() + 120}
        return HTMLResponse(
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Test identity provider</title></head>'
            '<body><h1>Test identity provider</h1><p>TEST ONLY · ephemeral identities · no passwords</p>'
            '<form method="get" action="/test-login"><input type="hidden" name="request_id" value="'
            + escape(ticket, quote=True) + '"><button type="submit" name="account" value="reader">Reader</button> '
            '<button type="submit" name="account" value="history">History</button> '
            '<button type="submit" name="account" value="noaccess">No access</button></form></body></html>',
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )

    async def login(self, request_id: str, account: str):
        self.prune()
        params = self.pending.pop(request_id, None)
        if params is None or account not in self.accounts or len(self.codes) >= 128:
            raise HTTPException(400, detail="Invalid test login")
        code = secrets.token_urlsafe(32)
        self.codes[code] = {**params, "account": account, "expires_at": self.clock() + 60}
        return RedirectResponse(self.redirect_uri + "?" + urlencode({
            "code": code, "state": params["state"], "iss": self.issuer,
        }), status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    async def token(self, request: Request):
        self.prune()
        body = await request.body()
        if len(body) > 16384:
            raise HTTPException(400, detail="Oversized test request")
        params = parse_qs(body.decode(), keep_blank_values=True)
        if any(len(values) != 1 for values in params.values()):
            raise HTTPException(400, detail="Ambiguous token request")
        values = {key: items[0] for key, items in params.items()}
        self.token_requests.append(values)
        authorization = request.headers.get("authorization", "")
        try:
            kind, credentials = authorization.split(" ", 1)
            username, secret = base64.b64decode(credentials, validate=True).decode().split(":", 1)
            authenticated = (kind == "Basic" and unquote_plus(username) == self.client_id
                             and hmac.compare_digest(unquote_plus(secret), self.client_secret))
        except (ValueError, UnicodeError):
            authenticated = False
        if not authenticated:
            return JSONResponse({"error": "invalid_client"}, status_code=401)
        # Even invalid verifier/redirect attempts consume an already presented code.
        grant = self.codes.pop(values.get("code", ""), None)
        verifier = values.get("code_verifier", "")
        if (grant is None or values.get("grant_type") != "authorization_code"
                or values.get("redirect_uri") != self.redirect_uri
                or not 43 <= len(verifier) <= 128
                or not hmac.compare_digest(b64url(hashlib.sha256(verifier.encode()).digest()),
                                           grant["code_challenge"])):
            return JSONResponse({"error": "invalid_grant"}, status_code=400)
        access = secrets.token_urlsafe(32)
        claims = {
            "iss": self.issuer, "aud": self.client_id, "iat": int(self.clock()),
            "exp": int(self.clock()) + 600, "nonce": grant["nonce"],
            "at_hash": b64url(hashlib.sha256(access.encode("ascii")).digest()[:16]),
            **self.accounts[grant["account"]], **self.claim_overrides,
        }
        for name in self.omit_claims:
            claims.pop(name, None)
        token = jwt.encode({"alg": "RS256", "kid": "ephemeral-test-key", "typ": "JWT",
                            **self.header_overrides}, claims, self.signing_key, algorithms=["RS256"])
        payload = self.token_document_transform({
            "access_token": access, "token_type": "Bearer", "expires_in": 600,
            "id_token": self.token_transform(token),
        })
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def create_app() -> FastAPI:
    """Factory for the HTTPS, loopback-only browser-test process."""
    issuer = os.environ["TEST_OIDC_ISSUER"]
    if urlsplit(issuer).scheme != "https" or urlsplit(issuer).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("The test provider requires a loopback HTTPS issuer")
    return TestProvider(
        issuer=issuer, client_id=os.environ["TEST_OIDC_CLIENT_ID"],
        client_secret=Path(os.environ["TEST_OIDC_CLIENT_SECRET_FILE"]).read_text().rstrip("\r\n"),
        redirect_uri=os.environ["TEST_OIDC_REDIRECT_URI"],
    ).app
