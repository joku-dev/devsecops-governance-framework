"""Access-token validation and a same-origin OIDC browser boundary.

Repository grants come from deployment configuration, never request JSON or an
unverified role header. Tokens stay server-side; persisted browser records are
encrypted independently of the database. Restarting a worker grants no identity.
"""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import hmac
import json
import re
import secrets
import ssl
from pathlib import Path
import threading
import time
from typing import Callable, Mapping
from urllib.parse import urlencode, urlsplit


class AuthenticationError(ValueError):
    def __init__(self, code: str = "invalid_access_token"):
        super().__init__(code)
        self.code = code


def secure_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.fragment):
        raise ValueError("https_auth_endpoint_required")
    return value


def canonical_origin(value: str) -> str:
    parsed = urlsplit(secure_url(value))
    return f"https://{parsed.netloc}"


@dataclass(frozen=True)
class Principal:
    subject: str
    issuer: str
    repository_roles: Mapping[str, frozenset[str]]
    service: bool = False

    @property
    def actor(self) -> str:
        from lib.axiom_runtime.contracts import principal_key
        return principal_key(self.issuer, self.subject)

    def permits(self, repository_id: str, role: str = "viewer") -> bool:
        roles = self.repository_roles.get(repository_id, frozenset())
        if role == "viewer":
            return bool(roles & {"viewer", "operator", "reviewer"})
        return role in roles and not (role == "reviewer" and self.service)


class AccessPolicy:
    """Explicit subject-to-repository grants for one configured OIDC issuer."""

    def __init__(self, grants: Mapping[str, Mapping[str, list[str]]], *, service_subjects=()):
        self.grants = {}
        for subject, repositories in grants.items():
            if not isinstance(subject, str) or not subject:
                raise ValueError("invalid_grant_subject")
            self.grants[subject] = {}
            for repository_id, roles in repositories.items():
                if (not isinstance(repository_id, str) or not repository_id or
                        not isinstance(roles, (list, tuple)) or not roles or
                        any(role not in {"viewer", "operator", "reviewer"} for role in roles)):
                    raise ValueError("invalid_repository_grant")
                self.grants[subject][repository_id] = frozenset(roles)
        self.service_subjects = frozenset(service_subjects)

    def principal(self, claims: dict, issuer: str) -> Principal:
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 1024:
            raise AuthenticationError()
        # A valid identity with zero grants may log in but cannot inspect objects.
        return Principal(subject, issuer, self.grants.get(subject, {}), subject in self.service_subjects)


def identity_tls_context(ca_file: str | None = None) -> ssl.SSLContext:
    """Use system roots or an explicitly configured operator CA; never bypass TLS."""
    if ca_file is not None and (not isinstance(ca_file, str) or not Path(ca_file).is_absolute()):
        raise ValueError("identity_ca_absolute_path_required")
    try:
        return ssl.create_default_context(cafile=ca_file)
    except (OSError, ssl.SSLError) as exc:
        raise ValueError("identity_ca_unavailable") from exc


class JwtAccessVerifier:
    """Validate API access JWTs against fixed trusted HTTPS JWKS configuration."""

    def __init__(self, *, issuer: str, audience: str, jwks_url: str,
                 policy: AccessPolicy, algorithms=("RS256", "PS256", "ES256", "ES384"),
                 access_types=("at+jwt",), jwks_loader: Callable | None = None,
                 ca_file: str | None = None):
        self.issuer, self.jwks_url = secure_url(issuer), secure_url(jwks_url)
        if not audience or not algorithms or any(a not in {"RS256", "PS256", "ES256", "ES384", "EdDSA"} for a in algorithms):
            raise ValueError("invalid_access_token_profile")
        if not access_types or any(t not in {"at+jwt", "application/at+jwt"} for t in access_types):
            raise ValueError("explicit_access_token_type_required")
        self.audience, self.policy = audience, policy
        self.algorithms, self.access_types = tuple(algorithms), tuple(access_types)
        self.tls_context = identity_tls_context(ca_file)
        self.loader = jwks_loader or self._load
        self._keys, self._expires, self._last_refresh = {}, 0.0, 0.0
        self._lock = threading.Lock()

    def _load(self) -> dict:
        import httpx
        with httpx.Client(timeout=5, follow_redirects=False, trust_env=False, verify=self.tls_context) as client:
            with client.stream("GET", self.jwks_url, headers={"Accept": "application/json"}) as response:
                response.raise_for_status()
                raw = bytearray()
                for block in response.iter_bytes():
                    raw.extend(block)
                    if len(raw) > 512 * 1024:
                        raise AuthenticationError("identity_keys_unavailable")
        return json.loads(raw)

    def _key(self, kid: str):
        import jwt
        with self._lock:
            now = time.monotonic()
            if now >= self._expires or (kid not in self._keys and now - self._last_refresh >= 30):
                try:
                    document = self.loader()
                    if not isinstance(document, dict) or not isinstance(document.get("keys"), list) or not 1 <= len(document["keys"]) <= 64:
                        raise ValueError("invalid_jwks")
                    keys = {}
                    for row in document["keys"]:
                        if not isinstance(row, dict) or row.get("use", "sig") != "sig":
                            continue
                        identifier = row.get("kid")
                        if (not isinstance(identifier, str) or not identifier or identifier in keys or
                                row.get("alg") not in self.algorithms or
                                "d" in row or "k" in row or
                                "verify" not in row.get("key_ops", ["verify"])):
                            raise ValueError("invalid_jwks_key")
                        keys[identifier] = jwt.PyJWK.from_dict(row, algorithm=row["alg"])
                    if not keys:
                        raise ValueError("empty_jwks")
                    self._keys, self._expires = keys, now + 300
                    self._last_refresh = now
                except Exception as exc:
                    raise AuthenticationError("identity_keys_unavailable") from exc
            if kid not in self._keys:
                raise AuthenticationError()
            return self._keys[kid]

    def _claims(self, token: str, *, audience: str, types: tuple[str, ...]) -> dict:
        import jwt
        try:
            if not isinstance(token, str) or len(token) > 32768:
                raise AuthenticationError()
            header = jwt.get_unverified_header(token)
            if (header.get("alg") not in self.algorithms or header.get("typ") not in types or
                    not isinstance(header.get("kid"), str) or any(k in header for k in ("jku", "x5u", "crit"))):
                raise AuthenticationError()
            key = self._key(header["kid"])
            if key.algorithm_name != header["alg"]:
                raise AuthenticationError()
            claims = jwt.decode(token, key.key, algorithms=[key.algorithm_name],
                                audience=audience, issuer=self.issuer, leeway=10,
                                options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if any(type(claims[name]) is not int for name in ("exp", "iat")) or ("nbf" in claims and type(claims["nbf"]) is not int):
                raise AuthenticationError()
            return claims
        except AuthenticationError:
            raise
        except Exception as exc:
            raise AuthenticationError() from exc

    def verify(self, token: str) -> Principal:
        return self.policy.principal(self._claims(token, audience=self.audience, types=self.access_types), self.issuer)

    def expires(self, token: str) -> int:
        return self._claims(token, audience=self.audience, types=self.access_types)["exp"]

    def verify_id_token(self, token: str, *, client_id: str, nonce: str) -> dict:
        claims = self._claims(token, audience=client_id, types=("JWT",))
        if (not isinstance(claims.get("nonce"), str) or
                not hmac.compare_digest(claims["nonce"], nonce) or
                (isinstance(claims["aud"], list) and len(claims["aud"]) > 1 and claims.get("azp") != client_id) or
                ("azp" in claims and claims["azp"] != client_id)):
            raise AuthenticationError("invalid_identity_response")
        return claims


class EncryptedBrowserSessions:
    """Opaque encrypted records over the runtime store's durable session table."""

    def __init__(self, store, key: bytes):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if type(key) is not bytes or len(key) != 32:
            raise ValueError("browser_session_aes256_key_required")
        self.store, self.cipher = store, AESGCM(key)

    @staticmethod
    def storage_id(identifier: str) -> str:
        # A read-only database compromise must not reveal a usable session
        # cookie. Cookie entropy is 256 bits; only its one-way digest is stored.
        if not isinstance(identifier, str) or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", identifier) is None:
            raise AuthenticationError("invalid_browser_session")
        return hashlib.sha512(identifier.encode()).hexdigest()

    def put(self, identifier: str, kind: str, value: dict, expires_at: float, *, capacity=None):
        nonce = secrets.token_bytes(12)
        raw = json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
        sealed = self.cipher.encrypt(nonce, raw, (kind + ":" + identifier).encode())
        self.store.session_put(self.storage_id(identifier), {"kind": kind, "sealed": base64.b64encode(nonce + sealed).decode()}, expires_at=expires_at, capacity=capacity)

    def _open(self, identifier: str, kind: str, row) -> dict | None:
        if row is None:
            return None
        try:
            if row["kind"] != kind:
                return None
            raw = base64.b64decode(row["sealed"], validate=True)
            value = json.loads(self.cipher.decrypt(raw[:12], raw[12:], (kind + ":" + identifier).encode()))
            return value if isinstance(value, dict) else None
        except Exception:
            return None

    def get(self, identifier: str, kind: str):
        return self._open(identifier, kind, self.store.session_get(self.storage_id(identifier)))

    def pop(self, identifier: str, kind: str):
        return self._open(identifier, kind, self.store.session_pop(self.storage_id(identifier)))

    def delete(self, identifier: str):
        self.store.session_delete(self.storage_id(identifier))


SESSION_COOKIE = "__Host-axiom-session"
LOGIN_COOKIE = "__Host-axiom-login"


class OidcBrowser:
    """Authorization Code + S256 PKCE; access tokens never reach JavaScript."""

    def __init__(self, *, verifier: JwtAccessVerifier, sessions: EncryptedBrowserSessions,
                 authorization_endpoint: str, token_endpoint: str, client_id: str,
                 client_secret: str, redirect_uri: str, exchange: Callable | None = None):
        self.verifier, self.sessions = verifier, sessions
        self.authorization_endpoint, self.token_endpoint = secure_url(authorization_endpoint), secure_url(token_endpoint)
        self.redirect_uri = secure_url(redirect_uri)
        if (not client_id or not client_secret or urlsplit(self.redirect_uri).query or
                urlsplit(self.authorization_endpoint).query or urlsplit(self.token_endpoint).query):
            raise ValueError("configured_browser_client_required")
        self.client_id, self.client_secret = client_id, client_secret
        self.origin = canonical_origin(self.redirect_uri)
        self.exchange = exchange or self._exchange

    cookie_name = SESSION_COOKIE

    async def start_login(self, request):
        return self.begin()

    async def finish_login(self, request):
        return self.callback(code=request.query_params.get("code", ""),
                             state=request.query_params.get("state", ""),
                             cookie=request.cookies.get(LOGIN_COOKIE))

    async def end_session(self, request):
        from fastapi import Response
        _, row = self.session(request)
        self.check_csrf(request, row)
        self.sessions.delete(request.cookies[SESSION_COOKIE])
        response = Response(status_code=204, headers={"Cache-Control": "no-store"})
        response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite="lax", path="/")
        return response

    def begin(self):
        from fastapi.responses import RedirectResponse
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        self.sessions.put(state, "login", {"nonce": nonce, "verifier": verifier}, time.time() + 300)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = urlencode({"response_type": "code", "client_id": self.client_id, "redirect_uri": self.redirect_uri,
                           "scope": "openid", "state": state, "nonce": nonce,
                           "code_challenge": challenge, "code_challenge_method": "S256"})
        response = RedirectResponse(self.authorization_endpoint + "?" + query, status_code=303)
        response.set_cookie(LOGIN_COOKIE, state, max_age=300, secure=True, httponly=True, samesite="lax", path="/")
        response.headers["Cache-Control"] = "no-store"
        return response

    def _exchange(self, values: dict) -> dict:
        import httpx
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
            with client.stream("POST", self.token_endpoint, data=values,
                               auth=httpx.BasicAuth(self.client_id, self.client_secret),
                               headers={"Accept": "application/json"}) as response:
                response.raise_for_status()
                raw = bytearray()
                for block in response.iter_bytes():
                    raw.extend(block)
                    if len(raw) > 128 * 1024:
                        raise AuthenticationError("identity_response_too_large")
        return json.loads(raw)

    def callback(self, *, code: str, state: str, cookie: str | None):
        from fastapi.responses import RedirectResponse
        if not cookie or not state or len(state) > 128 or not hmac.compare_digest(state, cookie) or not code or len(code) > 8192:
            raise AuthenticationError("invalid_login_state")
        pending = self.sessions.pop(state, "login")
        if pending is None:
            raise AuthenticationError("expired_login_state")
        try:
            tokens = self.exchange({"grant_type": "authorization_code", "code": code,
                                    "redirect_uri": self.redirect_uri, "code_verifier": pending["verifier"]})
            if not isinstance(tokens, dict) or str(tokens.get("token_type", "")).lower() != "bearer":
                raise AuthenticationError("invalid_identity_response")
            token = tokens["access_token"]
            identity = self.verifier.verify_id_token(tokens["id_token"], client_id=self.client_id, nonce=pending["nonce"])
            principal = self.verifier.verify(token)
            if identity["sub"] != principal.subject:
                raise AuthenticationError("identity_subject_mismatch")
            expires = min(self.verifier.expires(token), int(time.time()) + 8 * 3600)
            if expires <= time.time():
                raise AuthenticationError("expired_access_token")
        except AuthenticationError:
            raise
        except Exception as exc:
            raise AuthenticationError("identity_exchange_failed") from exc
        identifier = secrets.token_urlsafe(32)
        self.sessions.put(identifier, "session", {"access_token": token, "csrf": secrets.token_urlsafe(32)}, expires)
        response = RedirectResponse("/#runtime", status_code=303)
        response.set_cookie(SESSION_COOKIE, identifier, max_age=max(0, expires - int(time.time())), secure=True, httponly=True, samesite="lax", path="/")
        response.delete_cookie(LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def session(self, request) -> tuple[Principal, dict]:
        identifier = request.cookies.get(SESSION_COOKIE, "")
        row = self.sessions.get(identifier, "session") if identifier and len(identifier) <= 128 else None
        if row is None:
            raise AuthenticationError("login_required")
        try:
            return self.verifier.verify(row["access_token"]), row
        except (KeyError, TypeError) as exc:
            raise AuthenticationError("invalid_browser_session") from exc

    def check_csrf(self, request, row: dict):
        value = request.headers.get("X-AXIOM-CSRF", "")
        if (request.headers.get("Origin") != self.origin or not value or
                not hmac.compare_digest(value, row["csrf"])):
            raise AuthenticationError("csrf_check_failed")
