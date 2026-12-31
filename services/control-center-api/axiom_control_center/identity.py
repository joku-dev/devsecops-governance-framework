"""OIDC Code + PKCE BFF and bounded, process-local opaque sessions.

No provider token, authorization code, verifier or claim set is put in a cookie.
Only the verified identity and locally mapped repository grants survive login.
"""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import math
import re
import secrets
from threading import Lock
import time
from typing import Callable, Protocol

from authlib.integrations.base_client import OAuthError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.oidc.core import CodeIDToken
import httpx2
from joserfc import jwk, jwt
from joserfc.errors import JoseError

from .auth_config import AuthSettings, https_url, unique_object, url_origin


SESSION_COOKIE = "__Host-axiom_session"
FLOW_COOKIE = "__Host-axiom_login"
FLOW_TTL_SECONDS = 300
MAX_FLOWS = 256
MAX_SESSIONS = 2048
MAX_PROVIDER_BYTES = 256 * 1024
OPAQUE = re.compile(r"[A-Za-z0-9_-]{43}\Z")


class IdentityError(Exception):
    """Safe category only; provider text and credential material are never exposed."""


class UniqueJSONDecoder(json.JSONDecoder):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, object_pairs_hook=unique_object, **kwargs)


class LimitedStream(httpx2.AsyncByteStream):
    def __init__(self, stream: httpx2.AsyncByteStream):
        self.stream = stream

    async def __aiter__(self):
        total = 0
        async for chunk in self.stream:
            total += len(chunk)
            if total > MAX_PROVIDER_BYTES:
                raise IdentityError("Provider response exceeds limit")
            yield chunk

    async def aclose(self) -> None:
        await self.stream.aclose()


class LimitedTransport(httpx2.AsyncBaseTransport):
    """Bound response bytes through HTTPX's public custom-transport interface."""

    def __init__(self, inner: httpx2.AsyncBaseTransport):
        self.inner = inner

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        response = await self.inner.handle_async_request(request)
        response.stream = LimitedStream(response.stream)
        return response

    async def aclose(self) -> None:
        await self.inner.aclose()


@dataclass(frozen=True)
class Flow:
    state: str = field(repr=False)
    nonce: str = field(repr=False)
    verifier: str = field(repr=False)
    expires_at: float
    metadata: dict = field(repr=False)


@dataclass(frozen=True)
class Session:
    issuer: str
    subject: str
    display_name: str
    repositories: frozenset[str]
    csrf_token: str = field(repr=False)
    expires_at: float


class IdentityStore(Protocol):
    def add_flow(self, flow: Flow, previous: str | None) -> str: ...
    def consume_flow(self, token: str | None) -> Flow | None: ...
    def add_session(self, session: Session, previous: str | None) -> str: ...
    def get_session(self, token: str | None) -> Session | None: ...
    def revoke(self, token: str | None) -> None: ...


class SessionStore:
    """One worker only. Expiry, capacity and single-use flow consumption are atomic."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self.flows: dict[str, Flow] = {}
        self.sessions: dict[str, Session] = {}
        self.lock = Lock()

    @staticmethod
    def key(token: str | None) -> str | None:
        if not isinstance(token, str) or not OPAQUE.fullmatch(token):
            return None
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def _prune(self) -> None:
        now = self.clock()
        for collection in (self.flows, self.sessions):
            for key in [key for key, value in collection.items() if value.expires_at <= now]:
                del collection[key]

    def add_flow(self, flow: Flow, previous: str | None) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self._prune()
            self.flows.pop(self.key(previous), None)
            if len(self.flows) >= MAX_FLOWS:
                raise IdentityError("Login capacity reached")
            self.flows[self.key(token)] = flow
        return token

    def consume_flow(self, token: str | None) -> Flow | None:
        with self.lock:
            self._prune()
            return self.flows.pop(self.key(token), None)

    def get_session(self, token: str | None) -> Session | None:
        with self.lock:
            self._prune()
            return self.sessions.get(self.key(token))

    def revoke(self, token: str | None) -> None:
        with self.lock:
            self.sessions.pop(self.key(token), None)

    def add_session(self, session: Session, previous: str | None) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self._prune()
            self.sessions.pop(self.key(previous), None)
            if len(self.sessions) >= MAX_SESSIONS or session.expires_at <= self.clock():
                raise IdentityError("Session unavailable")
            self.sessions[self.key(token)] = session
        return token


class OIDCProvider:
    def __init__(self, settings: AuthSettings, clock: Callable[[], float],
                 transport_factory: Callable[[], httpx2.AsyncBaseTransport] | None = None):
        self.settings = settings
        self.clock = clock
        self.transport_factory = transport_factory
        self.ssl_context = settings.tls_context()
        self.metadata_cache: tuple[float, dict] | None = None
        self.keys_cache: tuple[float, str, dict[str, jwk.RSAKey]] | None = None
        self.metadata_lock = asyncio.Lock()
        self.keys_lock = asyncio.Lock()

    def client_arguments(self) -> dict:
        inner = (self.transport_factory() if self.transport_factory else
                 httpx2.AsyncHTTPTransport(verify=self.ssl_context, trust_env=False, retries=0))
        return {
            "transport": LimitedTransport(inner), "follow_redirects": False,
            "timeout": httpx2.Timeout(5.0), "trust_env": False,
            # Avoid compressed expansion after the transport's byte limit.
            "headers": {"Accept": "application/json", "Accept-Encoding": "identity"},
        }

    def oauth_client(self) -> AsyncOAuth2Client:
        client = AsyncOAuth2Client(
            self.settings.client_id, self.settings.client_secret,
            token_endpoint_auth_method="client_secret_basic", scope="openid profile",
            redirect_uri=self.settings.redirect_uri, code_challenge_method="S256",
            event_hooks={"response": [self.require_success]}, **self.client_arguments(),
        )
        client.register_compliance_hook("access_token_response", self.strict_token_document)
        return client

    @staticmethod
    def strict_token_document(response: httpx2.Response) -> httpx2.Response:
        value = json.loads(response.content, object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            raise IdentityError("Invalid token response document")
        return response

    @staticmethod
    async def require_success(response: httpx2.Response) -> None:
        response.raise_for_status()
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise IdentityError("Compressed provider responses are unsupported")

    def endpoint(self, value: object) -> str:
        if not isinstance(value, str):
            raise IdentityError("Missing provider endpoint")
        https_url(value)
        if url_origin(value) not in self.settings.trusted_endpoint_origins:
            raise IdentityError("Provider endpoint origin is not trusted")
        return value

    async def json_document(self, url: str) -> dict:
        async with httpx2.AsyncClient(event_hooks={"response": [self.require_success]},
                                     **self.client_arguments()) as client:
            response = await client.get(self.endpoint(url))
            await self.require_success(response)
            value = json.loads(response.content, object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            raise IdentityError("Invalid provider document")
        return value

    async def metadata(self) -> dict:
        async with self.metadata_lock:
            if self.metadata_cache and self.metadata_cache[0] > self.clock():
                return self.metadata_cache[1]
            value = await self.json_document(
                self.settings.issuer.rstrip("/") + "/.well-known/openid-configuration")
            if value.get("issuer") != self.settings.issuer:
                raise IdentityError("Discovery issuer mismatch")
            for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                self.endpoint(value.get(name))
            for name, expected in self.settings.pinned_endpoints:
                if value.get(name) != expected:
                    raise IdentityError("Configured identity endpoint mismatch")
            for name, required, default in (
                ("response_types_supported", "code", []),
                ("id_token_signing_alg_values_supported", "RS256", []),
                ("token_endpoint_auth_methods_supported", "client_secret_basic", ["client_secret_basic"]),
                ("code_challenge_methods_supported", "S256", []),
                ("grant_types_supported", "authorization_code", ["authorization_code"]),
            ):
                supported = value.get(name, default)
                if not isinstance(supported, list) or required not in supported:
                    raise IdentityError("Provider does not support the required OIDC profile")
            self.metadata_cache = (self.clock() + 300, value)
            return value

    async def signing_key(self, url: str, kid: str | None) -> jwk.RSAKey:
        async with self.keys_lock:
            cached = self.keys_cache
            fresh = cached is not None and cached[0] + 300 > self.clock() and cached[1] == url
            # Unknown kid can refresh a live cache at most once per 10 seconds.
            if fresh and (kid in cached[2] or kid is None or cached[0] + 10 > self.clock()):
                keys = cached[2]
            else:
                document = await self.json_document(url)
                rows = document.get("keys")
                if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
                    raise IdentityError("Invalid provider key set")
                keys = {}
                for row in rows:
                    if not isinstance(row, dict):
                        raise IdentityError("Invalid provider key")
                    if row.get("kty") != "RSA" or row.get("use", "sig") != "sig" or row.get("alg", "RS256") != "RS256":
                        continue
                    if row.get("key_ops", ["verify"]) != ["verify"]:
                        continue
                    if any(name in row for name in ("d", "p", "q", "dp", "dq", "qi", "oth")):
                        raise IdentityError("Private signing key in provider document")
                    key_id = row.get("kid", "")
                    if not isinstance(key_id, str) or len(key_id) > 256 or key_id in keys:
                        raise IdentityError("Ambiguous provider key identifier")
                    key = jwk.RSAKey.import_key(row)
                    if not 2048 <= key.raw_value.key_size <= 8192:
                        raise IdentityError("Unsupported RSA key size")
                    keys[key_id] = key
                if not keys:
                    raise IdentityError("No acceptable provider signing key")
                self.keys_cache = (self.clock(), url, keys)
            if kid is None and len(keys) == 1:
                return next(iter(keys.values()))
            if kid is not None and kid in keys:
                return keys[kid]
            raise IdentityError("Unknown or missing signing key identifier")

    async def begin(self) -> tuple[str, Flow]:
        try:
            metadata = await self.metadata()
            flow = Flow(
                state=secrets.token_urlsafe(32), nonce=secrets.token_urlsafe(32),
                verifier=secrets.token_urlsafe(48), expires_at=self.clock() + FLOW_TTL_SECONDS,
                metadata=metadata,
            )
            async with self.oauth_client() as client:
                url, _ = client.create_authorization_url(
                    metadata["authorization_endpoint"], state=flow.state,
                    code_verifier=flow.verifier, nonce=flow.nonce, response_mode="query")
            return url, flow
        except (httpx2.HTTPError, OAuthError, JoseError, ValueError, KeyError, TypeError) as exc:
            raise IdentityError("Login unavailable") from exc

    async def complete(self, flow: Flow, code: str) -> Session:
        try:
            async with self.oauth_client() as client:
                token = await client.fetch_token(
                    flow.metadata["token_endpoint"], grant_type="authorization_code", code=code,
                    code_verifier=flow.verifier, redirect_uri=self.settings.redirect_uri,
                )
            raw = token.get("id_token")
            access = token.get("access_token")
            if (not isinstance(raw, str) or len(raw) > 32768
                    or not isinstance(access, str) or not 1 <= len(access) <= 16384
                    or token.get("token_type", "").lower() != "bearer"):
                raise IdentityError("Invalid token response")
            parts = raw.split(".")
            if len(parts) != 3:
                raise IdentityError("Expected a signed compact ID token")
            header = json.loads(base64.urlsafe_b64decode(parts[0] + "=" * (-len(parts[0]) % 4)),
                                object_pairs_hook=unique_object)
            if (not isinstance(header, dict) or header.get("alg") != "RS256"
                    or any(name in header for name in ("jku", "x5u", "jwk", "crit", "b64"))
                    or header.get("typ", "JWT") != "JWT"):
                raise IdentityError("Unsupported ID-token signature header")
            kid = header.get("kid")
            if kid is not None and (not isinstance(kid, str) or not 1 <= len(kid) <= 256):
                raise IdentityError("Invalid signing key identifier")
            key = await self.signing_key(flow.metadata["jwks_uri"], kid)
            decoded = jwt.decode(raw, key, algorithms=["RS256"], decoder_cls=UniqueJSONDecoder)
            claims = decoded.claims
            now = self.clock()
            if claims.get("iss") != self.settings.issuer or not isinstance(claims.get("iss"), str):
                raise IdentityError("ID-token issuer mismatch")
            subject = claims.get("sub")
            if not isinstance(subject, str) or not 1 <= len(subject) <= 255 or any(ord(c) < 32 for c in subject):
                raise IdentityError("Invalid subject")
            # This deliberately narrow profile accepts only this client as audience.
            if claims.get("aud") not in (self.settings.client_id, [self.settings.client_id]):
                raise IdentityError("ID-token audience mismatch")
            if "azp" in claims and claims["azp"] != self.settings.client_id:
                raise IdentityError("ID-token authorized-party mismatch")
            if (not isinstance(claims.get("nonce"), str) or not OPAQUE.fullmatch(claims["nonce"])
                    or not hmac.compare_digest(claims["nonce"], flow.nonce)):
                raise IdentityError("ID-token nonce mismatch")
            for name in ("iat", "exp", "nbf", "auth_time"):
                if name not in claims and name not in {"iat", "exp"}:
                    continue
                value = claims.get(name)
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise IdentityError("Invalid token time")
            if claims["exp"] <= now or claims["iat"] > now + 30 or claims["iat"] >= claims["exp"]:
                raise IdentityError("Expired or future ID token")
            if "at_hash" in claims and (not isinstance(claims["at_hash"], str) or not claims["at_hash"]):
                raise IdentityError("Invalid access-token hash")
            CodeIDToken(claims, decoded.header, options={
                "iss": {"essential": True, "value": self.settings.issuer},
                "aud": {"essential": True, "value": self.settings.client_id},
            }, params={"nonce": flow.nonce, "client_id": self.settings.client_id,
                       "access_token": access}).validate(now=now, leeway=30)
            groups = claims.get(self.settings.group_claim, [])
            if (not isinstance(groups, list) or len(groups) > 1000
                    or any(not isinstance(group, str) or not 1 <= len(group) <= 512 for group in groups)):
                raise IdentityError("Invalid signed group claims")
            # No userinfo, distributed-claim URL, email, roles or admin fallback.
            repositories = self.settings.policy.repositories_for(
                self.settings.issuer, subject, frozenset(groups))
            display_name = claims.get("name")
            if (not isinstance(display_name, str) or not 1 <= len(display_name) <= 256
                    or any(ord(c) < 32 for c in display_name)):
                display_name = subject
            return Session(
                issuer=self.settings.issuer, subject=subject, display_name=display_name,
                repositories=repositories, csrf_token=secrets.token_urlsafe(32),
                expires_at=min(now + self.settings.session_ttl_seconds, claims["exp"]),
            )
        except (httpx2.HTTPError, OAuthError, JoseError, ValueError, KeyError, TypeError,
                OverflowError, AttributeError) as exc:
            raise IdentityError("Login failed") from exc
