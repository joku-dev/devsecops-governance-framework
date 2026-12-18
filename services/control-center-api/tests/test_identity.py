"""Real signed OIDC/PKCE exchanges and repository-bound authorization regressions."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import httpx2
from joserfc import jwk

from axiom_control_center.app import create_app
from axiom_control_center.auth_config import AuthSettings, AuthorizationPolicy
from axiom_control_center.identity import (FLOW_COOKIE, MAX_FLOWS, MAX_SESSIONS,
                                           SESSION_COOKIE, Flow, IdentityError, Session, SessionStore)
from axiom_control_center.source import CODE_ROOT, Settings
from oidc_test_provider import TestProvider, b64url


REPOSITORY = "joku-dev/ha-CPsWMS"
OTHER_REPOSITORY = "joku-dev/ai-native-engineering-factory"
REPOSITORIES = "/api/v1/repositories"
DETAIL = f"{REPOSITORIES}/{REPOSITORY}"
CONTROL = DETAIL + "/controls/DSCB-L1-REQ-001"
AUTH = "/api/v1/auth"
ORIGIN = "https://control.example.test"


def policy(issuer: str) -> AuthorizationPolicy:
    return AuthorizationPolicy.model_validate({"version": 1, "grants": [
        {"issuer": issuer, "group": "axiom-readers", "role": "reader", "repositories": [REPOSITORY]},
        {"issuer": issuer, "subject": "test-second-reader", "role": "reader", "repositories": [OTHER_REPOSITORY]},
    ]})


class IdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = float(int(time.time()))
        self.clock = lambda: self.now
        self.provider = TestProvider(clock=self.clock)
        self.settings = AuthSettings(
            mode="oidc", public_origin=ORIGIN, issuer=self.provider.issuer,
            client_id=self.provider.client_id, client_secret=self.provider.client_secret,
            policy=policy(self.provider.issuer),
        )
        self.app = self.make_app()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN)
        self.idp = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=self.provider.app),
                                     base_url=self.provider.issuer)

    def make_app(self):
        return create_app(Settings(CODE_ROOT), self.settings, clock=self.clock,
                          oidc_transport_factory=lambda: httpx2.ASGITransport(app=self.provider.app))

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.idp.aclose()

    async def pending_callback(self, account="reader", client=None):
        browser = client or self.client
        login = await browser.get(AUTH + "/login")
        self.assertEqual(login.status_code, 303)
        self.assertTrue(login.headers["location"].startswith(self.provider.issuer + "/authorize?"))
        page = await self.idp.get(login.headers["location"])
        self.assertEqual(page.status_code, 200)
        ticket = re.search(r'name="request_id" value="([A-Za-z0-9_-]+)"', page.text).group(1)
        authorization = await self.idp.get("/test-login", params={"request_id": ticket, "account": account})
        self.assertEqual(authorization.status_code, 303)
        return authorization.headers["location"], login

    async def login(self, account="reader", client=None):
        callback, login = await self.pending_callback(account, client)
        response = await (client or self.client).get(callback)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], ORIGIN + "/", response.text)
        return response, login

    async def assert_rejected_token(self):
        callback, _ = await self.pending_callback()
        response = await self.client.get(callback)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], ORIGIN + "/?auth_error=login_failed")
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)
        self.assertEqual((await self.client.get(DETAIL)).status_code, 401)

    async def test_anonymous_data_is_denied_even_with_spoofed_identity_headers(self):
        for path in (REPOSITORIES, DETAIL, CONTROL, REPOSITORIES + "/unknown/unknown"):
            with self.subTest(path=path):
                response = await self.client.get(path, headers={
                    "Authorization": "Bearer forged", "X-Forwarded-User": "test-reader",
                    "X-Auth-Request-Groups": "axiom-readers", "X-Role": "admin",
                })
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json(), {"detail": {"code": "authentication_required"}})
                self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual((await self.client.get("/api/v1/health")).json(), {"status": "ready"})
        self.assertEqual((await self.client.get(AUTH + "/session")).json(), {
            "mode": "oidc", "authenticated": False, "user": None, "csrf_token": None, "expires_at": None, "runtime_enabled": False,
        })

    async def test_signed_code_pkce_login_and_opaque_cookie_contract(self):
        response, login = await self.login()
        query = parse_qs(urlsplit(login.headers["location"]).query)
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], ["openid profile"])
        self.assertEqual(query["redirect_uri"], [self.settings.redirect_uri])
        self.assertNotIn("code_verifier", query)
        exchange = self.provider.token_requests[0]
        self.assertEqual(b64url(hashlib.sha256(exchange["code_verifier"].encode()).digest()), query["code_challenge"][0])
        for cookie_header in (login.headers["set-cookie"], response.headers.get_list("set-cookie")[-1]):
            for flag in ("Secure", "HttpOnly", "SameSite=lax", "Path=/"):
                self.assertIn(flag, cookie_header)
            self.assertNotIn("Domain=", cookie_header)
        self.assertRegex(self.client.cookies[SESSION_COOKIE], r"^[A-Za-z0-9_-]{43}$")
        self.assertNotIn(FLOW_COOKIE, self.client.cookies)
        session = (await self.client.get(AUTH + "/session")).json()
        self.assertEqual(session["user"], {"issuer": self.provider.issuer, "subject": "test-reader",
                                          "display_name": "Test Reader", "roles": ["reader"]})
        self.assertTrue(session["authenticated"])
        self.assertRegex(session["csrf_token"], r"^[A-Za-z0-9_-]{43}$")
        self.assertFalse(any(word in json.dumps(session) for word in ("id_token", "access_token", "refresh_token", "verifier")))
        self.assertEqual(response.headers["referrer-policy"], "no-referrer")
        self.assertEqual((await self.client.get(CONTROL)).status_code, 200)
        self.assertEqual((await self.client.get(CONTROL)).json()["meta"]["mode"], "public_snapshot")

    async def test_list_and_every_direct_route_enforce_exact_repository_grants(self):
        await self.login()
        listing = (await self.client.get(REPOSITORIES)).json()
        self.assertEqual([row["repository_id"] for row in listing["repositories"]], [REPOSITORY])
        for path in (f"{REPOSITORIES}/{OTHER_REPOSITORY}", f"{REPOSITORIES}/{OTHER_REPOSITORY}/controls/DSCB-L1-REQ-001",
                     f"{REPOSITORIES}/joku-dev/ha-CPsWMS-private", f"{REPOSITORIES}/joku-dev/HA-CPsWMS"):
            self.assertEqual((await self.client.get(path)).status_code, 404)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN) as second:
            await self.login("second-reader", second)
            self.assertEqual((await second.get(DETAIL)).status_code, 404)
            self.assertEqual((await second.get(CONTROL)).status_code, 404)
            self.assertEqual([row["repository_id"] for row in (await second.get(REPOSITORIES)).json()["repositories"]],
                             [OTHER_REPOSITORY])

    async def test_unknown_subject_and_admin_email_distributed_claims_do_not_grant_access(self):
        self.provider.claim_overrides = {"roles": ["admin"], "admin": True, "email": "test-reader@example.test",
                                         "_claim_names": {"groups": "src1"},
                                         "_claim_sources": {"src1": {"endpoint": "https://untrusted.example/groups"}}}
        await self.login("noaccess")
        self.assertEqual((await self.client.get(REPOSITORIES)).json()["repositories"], [])
        self.assertEqual((await self.client.get(DETAIL)).status_code, 404)
        self.assertEqual((await self.client.get(CONTROL)).status_code, 404)
        self.assertEqual((await self.client.get(AUTH + "/session")).json()["user"]["roles"], [])
        self.assertEqual(self.provider.jwks_requests, 1)

    async def test_missing_groups_only_preserves_explicit_subject_grants(self):
        self.provider.omit_claims = {"groups"}
        await self.login()
        self.assertEqual((await self.client.get(REPOSITORIES)).json()["repositories"], [])
        await self.login("second-reader")
        self.assertEqual([row["repository_id"] for row in (await self.client.get(REPOSITORIES)).json()["repositories"]],
                         [OTHER_REPOSITORY])

    async def test_callback_is_browser_bound_single_use_and_rejects_duplicate_parameters(self):
        callback, _ = await self.pending_callback()
        flow_cookie = self.client.cookies[FLOW_COOKIE]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN) as stranger:
            self.assertIn("auth_error=login_failed", (await stranger.get(callback)).headers["location"])
        self.assertEqual(len(self.provider.token_requests), 0)
        # The legitimate browser can still consume its own flow.
        first, replay = await asyncio.gather(self.client.get(callback), self.client.get(callback))
        self.assertEqual(sorted([first.headers["location"], replay.headers["location"]]),
                         sorted([ORIGIN + "/", ORIGIN + "/?auth_error=login_failed"]))
        self.assertEqual(len(self.provider.token_requests), 1)
        self.client.cookies.set(FLOW_COOKIE, flow_cookie, domain="control.example.test", path="/")
        self.assertIn("auth_error=login_failed", (await self.client.get(callback)).headers["location"])
        for suffix in ("&state=other", "&code=other", "&error=access_denied", "&iss=https://evil.example"):
            with self.subTest(suffix=suffix):
                pending, _ = await self.pending_callback()
                self.assertIn("auth_error=login_failed", (await self.client.get(pending + suffix)).headers["location"])
        self.assertEqual(len(self.provider.token_requests), 1)

    async def test_wrong_state_and_expired_flow_are_consumed_before_token_exchange(self):
        callback, _ = await self.pending_callback()
        params = parse_qs(urlsplit(callback).query)
        params["state"] = ["x" * 43]
        bad = self.settings.redirect_uri + "?" + urlencode(params, doseq=True)
        self.assertIn("auth_error=login_failed", (await self.client.get(bad)).headers["location"])
        self.assertIn("auth_error=login_failed", (await self.client.get(callback)).headers["location"])
        callback, _ = await self.pending_callback()
        self.now += 301
        self.assertIn("auth_error=login_failed", (await self.client.get(callback)).headers["location"])
        self.assertEqual(self.provider.token_requests, [])

    async def test_idp_really_checks_pkce_and_consumes_authorization_codes(self):
        callback, login = await self.pending_callback()
        code = parse_qs(urlsplit(callback).query)["code"][0]
        response = await self.idp.post("/token", data={
            "grant_type": "authorization_code", "code": code, "code_verifier": "x" * 64,
            "redirect_uri": self.settings.redirect_uri,
        }, auth=(self.provider.client_id, self.provider.client_secret))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_grant")
        self.assertIn("auth_error=login_failed", (await self.client.get(callback)).headers["location"])
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)

    async def test_invalid_signed_claims_fail_closed(self):
        cases = [
            {"iss": "https://other.example"}, {"iss": [self.provider.issuer]},
            {"sub": ["test-reader"]}, {"sub": ""}, {"aud": "wrong-client"},
            {"aud": [self.provider.client_id, "another-client"]},
            {"azp": "another-client"}, {"azp": [self.provider.client_id]},
            {"nonce": "x" * 43}, {"nonce": ["nonce"]},
            {"exp": int(self.now)}, {"exp": True}, {"exp": str(int(self.now) + 500)},
            {"iat": int(self.now) + 120}, {"iat": False}, {"nbf": int(self.now) + 120},
            {"at_hash": "mismatch"}, {"at_hash": []},
            {"groups": "axiom-readers"}, {"groups": [12]},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                self.provider.claim_overrides = overrides
                await self.assert_rejected_token()
        self.provider.claim_overrides = {}
        for name in ("iss", "sub", "aud", "exp", "iat", "nonce"):
            with self.subTest(missing=name):
                self.provider.omit_claims = {name}
                await self.assert_rejected_token()

    async def test_bad_signature_none_hmac_and_header_urls_are_rejected(self):
        self.provider.signing_key = jwk.RSAKey.generate_key(2048)
        await self.assert_rejected_token()
        self.provider.signing_key = self.provider.key
        for header in ({"alg": "none"}, {"alg": "HS256"}):
            with self.subTest(header=header):
                def transform(token):
                    parts = token.split(".")
                    value = json.loads(base64.urlsafe_b64decode(parts[0] + "=" * (-len(parts[0]) % 4)))
                    value.update(header)
                    parts[0] = b64url(json.dumps(value).encode())
                    if header.get("alg") == "none":
                        parts[2] = ""
                    if header.get("alg") == "HS256":
                        parts[2] = b64url(hmac.new(b"forged-key", ".".join(parts[:2]).encode(), hashlib.sha256).digest())
                    return ".".join(parts)
                self.provider.token_transform = transform
                await self.assert_rejected_token()
        self.provider.token_transform = lambda value: value
        for header in ({"jku": "https://evil.example/jwks"},
                       {"x5u": "https://evil.example/cert"}, {"kid": "unknown-key"}):
            with self.subTest(correctly_signed_header=header):
                # Header is part of the actual valid RSA signature. These cases
                # must fail on the header/key policy, not a modified signature.
                self.provider.header_overrides = header
                await self.assert_rejected_token()

    async def test_code_flow_accepts_optional_access_token_hash_omission(self):
        self.provider.omit_claims = {"at_hash"}
        self.provider.claim_overrides = {"aud": [self.provider.client_id], "azp": self.provider.client_id}
        await self.login()
        self.assertEqual((await self.client.get(DETAIL)).status_code, 200)

    async def test_discovery_mismatch_untrusted_origins_and_no_downgrade(self):
        for override in ({"issuer": "https://wrong.example"},
                         {"token_endpoint": "https://evil.example/token"},
                         {"jwks_uri": "http://idp.example.test/jwks"},
                         {"authorization_endpoint": "https://idp.example.test@evil.example/auth"},
                         {"code_challenge_methods_supported": ["plain"]},
                         {"token_endpoint_auth_methods_supported": ["none"]}):
            with self.subTest(override=override):
                self.provider.metadata_overrides = override
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.make_app()), base_url=ORIGIN) as client:
                    login = await client.get(AUTH + "/login")
                    self.assertEqual(login.headers["location"], ORIGIN + "/?auth_error=login_unavailable")
                    self.assertEqual((await client.get(REPOSITORIES)).status_code, 401)
                    self.assertEqual((await client.get(AUTH + "/session")).json()["mode"], "oidc")
        self.provider.metadata_overrides = {}
        self.provider.omit_metadata = {"code_challenge_methods_supported"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.make_app()), base_url=ORIGIN) as client:
            login = await client.get(AUTH + "/login")
            self.assertEqual(login.headers["location"], ORIGIN + "/?auth_error=login_unavailable")
            self.assertEqual((await client.get(REPOSITORIES)).status_code, 401)

    async def test_logout_requires_exact_origin_and_csrf_and_revokes_server_session(self):
        await self.login()
        session = (await self.client.get(AUTH + "/session")).json()
        cookie = self.client.cookies[SESSION_COOKIE]
        self.assertEqual((await self.client.get(AUTH + "/logout")).status_code, 405)
        for origin, csrf in ((None, session["csrf_token"]), ("null", session["csrf_token"]),
                             ("https://evil.example", session["csrf_token"]),
                             (ORIGIN + "/", session["csrf_token"]), (ORIGIN, "wrong"), (ORIGIN, None)):
            with self.subTest(origin=origin, csrf=bool(csrf)):
                headers = {key: value for key, value in (("Origin", origin), ("X-CSRF-Token", csrf)) if value is not None}
                response = await self.client.post(AUTH + "/logout", headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertEqual((await self.client.get(DETAIL)).status_code, 200)
        response = await self.client.post(AUTH + "/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
        self.assertEqual(response.status_code, 204)
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)
        self.client.cookies.set(SESSION_COOKIE, cookie, domain="control.example.test", path="/")
        self.assertEqual((await self.client.get(DETAIL)).status_code, 401)
        self.assertFalse((await self.client.get(AUTH + "/session")).json()["authenticated"])

    async def test_session_rotation_restart_and_absolute_token_bounded_expiry(self):
        await self.login()
        original = self.client.cookies[SESSION_COOKIE]
        await self.login()
        rotated = self.client.cookies[SESSION_COOKIE]
        self.assertNotEqual(original, rotated)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN,
                                     cookies={SESSION_COOKIE: original}) as old:
            self.assertEqual((await old.get(DETAIL)).status_code, 401)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.make_app()), base_url=ORIGIN,
                                     cookies={SESSION_COOKIE: rotated}) as restarted:
            self.assertEqual((await restarted.get(DETAIL)).status_code, 401)
        self.now += 599
        self.assertEqual((await self.client.get(DETAIL)).status_code, 200)
        self.now += 1
        self.assertEqual((await self.client.get(DETAIL)).status_code, 401)
        self.assertFalse((await self.client.get(AUTH + "/session")).json()["authenticated"])


class IdentityConfigurationTests(unittest.TestCase):
    def test_runtime_requires_explicit_valid_mode_and_rejects_partial_config(self):
        for environment in ({}, {"AXIOM_AUTH_MODE": "wrong"}, {"AXIOM_AUTH_MODE": "oidc"},
                            {"AXIOM_AUTH_MODE": "public", "AXIOM_OIDC_CLIENT_ID": "accidental"}):
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True):
                with self.assertRaises(ValueError):
                    create_app(Settings(CODE_ROOT))
        with patch.dict(os.environ, {"AXIOM_AUTH_MODE": "public"}, clear=True):
            self.assertEqual(AuthSettings.from_environment().mode, "public")

    def test_operator_files_are_validated_and_secrets_are_not_in_repr(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "secret").write_text("a-private-client-secret\n")
            (root / "policy.json").write_text(policy("https://idp.example.test").model_dump_json())
            environment = {
                "AXIOM_AUTH_MODE": "oidc", "AXIOM_PUBLIC_ORIGIN": ORIGIN,
                "AXIOM_OIDC_ISSUER": "https://idp.example.test", "AXIOM_OIDC_CLIENT_ID": "test-client",
                "AXIOM_OIDC_CLIENT_SECRET_FILE": str(root / "secret"), "AXIOM_AUTHORIZATION_FILE": str(root / "policy.json"),
            }
            with patch.dict(os.environ, environment, clear=True):
                settings = AuthSettings.from_environment()
                self.assertNotIn("a-private-client-secret", repr(settings))
                for change in ({"AXIOM_PUBLIC_ORIGIN": "http://localhost"},
                               {"AXIOM_PUBLIC_ORIGIN": ORIGIN + "/redirect"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://CONTROL.EXAMPLE.TEST:443"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://control.example.test:443"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://CONTROL.EXAMPLE.TEST"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://127.1"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://0x7f000001"},
                               {"AXIOM_PUBLIC_ORIGIN": "https://127.000.000.001"},
                               {"AXIOM_OIDC_ISSUER": "https://wrong.example"},
                               {"AXIOM_SESSION_TTL_SECONDS": "3601"},
                               {"WEB_CONCURRENCY": "2"},
                               {"AXIOM_OIDC_ALLOWED_ENDPOINT_ORIGINS": "https://idp.example.test/path"}):
                    with self.subTest(change=change), patch.dict(os.environ, change):
                        with self.assertRaises(ValueError):
                            AuthSettings.from_environment()
                with patch.dict(os.environ, {"AXIOM_OIDC_CLIENT_SECRET_FILE": str(root / "missing")}):
                    with self.assertRaises(OSError):
                        AuthSettings.from_environment()
                (root / "policy.json").write_text('{"version":1,"version":1,"grants":[]}')
                with self.assertRaises(ValueError):
                    AuthSettings.from_environment()
                with self.assertRaises(ValueError):
                    AuthorizationPolicy.model_validate({"version": True, "grants": []})

    def test_no_wildcard_admin_email_or_ambiguous_policy_grants(self):
        original = {"issuer": "https://idp.example.test", "subject": "test-reader", "role": "reader",
                    "repositories": [REPOSITORY]}
        for changes in ({"repositories": ["*"]}, {"repositories": ["joku-dev/*"]}, {"role": "admin"},
                        {"group": "axiom-readers"}, {"subject": "*"}, {"subject": None},
                        {"email": "test-reader@example.test"}, {"repositories": [REPOSITORY, REPOSITORY]}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    AuthorizationPolicy.model_validate({"version": 1, "grants": [{**original, **changes}]})

    def test_in_memory_stores_are_bounded_and_expire_without_eviction_of_other_users(self):
        now = [1000.0]
        store = SessionStore(lambda: now[0])
        flow = Flow("state", "nonce", "verifier", 1100.0, {})
        tokens = [store.add_flow(flow, None) for _ in range(MAX_FLOWS)]
        with self.assertRaises(IdentityError):
            store.add_flow(flow, None)
        self.assertIs(store.consume_flow(tokens[0]), flow)
        self.assertIsNone(store.consume_flow(tokens[0]))
        session = Session("issuer", "subject", "Name", frozenset({REPOSITORY}), "csrf", 1100.0)
        for _ in range(MAX_SESSIONS):
            token = store.add_session(session, None)
        with self.assertRaises(IdentityError):
            store.add_session(session, None)
        self.assertIs(store.get_session(token), session)
        now[0] = 1100.0
        self.assertIsNone(store.get_session(token))
        self.assertEqual(len(store.flows), 0)
        self.assertEqual(len(store.sessions), 0)


if __name__ == "__main__":
    unittest.main()
