"""One OIDC browser identity, independently configured runtime authorization.

Snapshot reader grants are never translated into runtime roles. Native browser
sessions/flows are encrypted, bounded and durable; API access JWTs keep their
separate audience/type validation. The retained snapshot-only profile stays
process-local and single-worker.
"""
from __future__ import annotations

from dataclasses import asdict
import secrets
import hashlib
import json
import time

from fastapi import HTTPException

from .auth import Identity
from .identity import FLOW_COOKIE, OPAQUE, SESSION_COOKIE, Flow, IdentityError, Session
from .runtime_auth import AuthenticationError, EncryptedBrowserSessions


class DurableIdentityStore:
    """Use the shared encrypted store; an overall cap bounds sessions and flows."""

    def __init__(self, sessions: EncryptedBrowserSessions, *, clock=time.time, capacity=2304, profile=None):
        self.sessions, self.clock, self.capacity = sessions, clock, capacity
        self.profile_digest = hashlib.sha512(json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _identifier(self, value):
        return value if isinstance(value, str) and OPAQUE.fullmatch(value) else None

    def _put(self, kind, value, previous):
        if value.expires_at <= self.clock():
            raise IdentityError("Identity record unavailable")
        if self._identifier(previous):
            self.sessions.delete(previous)
        identifier = secrets.token_urlsafe(32)
        row = asdict(value)
        if isinstance(value, Session):
            row['repositories'] = sorted(value.repositories)
        try:
            self.sessions.put(identifier, kind, {"profile": self.profile_digest, "record": row}, value.expires_at, capacity=self.capacity)
        except (ValueError, OSError):
            raise IdentityError("Identity store unavailable") from None
        return identifier

    def add_flow(self, flow: Flow, previous):
        return self._put('cc-flow', flow, previous)

    def consume_flow(self, token):
        if not self._identifier(token):
            return None
        row = self._read(token, 'cc-flow', consume=True)
        return Flow(**row) if row is not None and row.get('expires_at', 0) > self.clock() else None

    def add_session(self, session: Session, previous):
        return self._put('cc-session', session, previous)

    def get_session(self, token):
        if not self._identifier(token):
            return None
        row = self._read(token, 'cc-session')
        if row is None or row.get('expires_at', 0) <= self.clock():
            return None
        return Session(**{**row, 'repositories': frozenset(row['repositories'])})

    def _read(self, token, kind, *, consume=False):
        try:
            value = self.sessions.pop(token, kind) if consume else self.sessions.get(token, kind)
            if value is None or value.get("profile") != self.profile_digest:
                return None
            return value.get("record")
        except (ValueError, OSError):
            raise IdentityError("Identity store unavailable") from None

    def revoke(self, token):
        if self._identifier(token):
            try:
                self.sessions.delete(token)
            except (ValueError, OSError):
                raise IdentityError("Identity store unavailable") from None


class SharedIdentityBrowser:
    """Connect verified OIDC identity to the current trusted runtime grant policy."""

    cookie_name = SESSION_COOKIE

    def __init__(self, identity: Identity, policy):
        if identity.settings.mode != 'oidc':
            raise ValueError('protected_shared_identity_required')
        self.identity, self.policy = identity, policy

    def _session(self, request):
        try:
            return self.identity.require_session(request)
        except HTTPException as error:
            if error.status_code == 401:
                raise AuthenticationError('login_required') from None
            raise

    def session(self, request):
        session = self._session(request)
        principal = self.policy.principal({'sub': session.subject}, session.issuer)
        return principal, {'csrf': session.csrf_token}

    def check_csrf(self, request, row):
        session = self._session(request)
        try:
            self.identity.check_csrf(request, session, header='x-axiom-csrf')
        except HTTPException:
            raise AuthenticationError('csrf_check_failed') from None

    async def start_login(self, request):
        return await self.identity.login(request)

    async def finish_login(self, request):
        return await self.identity.callback(request)

    async def end_session(self, request):
        # Revocation must remain possible after runtime grants are removed.
        session = self._session(request)
        try:
            self.identity.check_csrf(request, session, header='x-axiom-csrf')
        except HTTPException:
            raise AuthenticationError('csrf_check_failed') from None
        return self.identity.revoke_session(request)
