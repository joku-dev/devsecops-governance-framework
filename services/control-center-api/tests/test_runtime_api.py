"""Real signed-token, durable-job and browser-boundary integration tests."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI

from axiom_control_center.runtime_api import PREFIX, RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import (
    AccessPolicy, AuthenticationError, EncryptedBrowserSessions, JwtAccessVerifier,
    OidcBrowser, Principal, SESSION_COOKIE,
)
from lib.axiom_runtime.contracts import RuntimeFault, digest
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore


ISSUER = "https://identity.example/realm/axiom"
AUDIENCE = "axiom-runtime"


class SigningFixture:
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        self.public.update({"kid": "key-1", "alg": "RS256", "use": "sig"})
        self.loads = 0

    def jwks(self):
        self.loads += 1
        return {"keys": [self.public]}

    def token(self, *, subject="alice", audience=AUDIENCE, issuer=ISSUER, typ="at+jwt", expires=None, **extra):
        now = int(time.time())
        claims = {"iss": issuer, "aud": audience, "sub": subject, "iat": now - 1,
                  "exp": expires if expires is not None else now + 600, **extra}
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "key-1", "typ": typ})

    def verifier(self, policy=None):
        return JwtAccessVerifier(issuer=ISSUER, audience=AUDIENCE,
                                 jwks_url="https://identity.example/jwks", policy=policy or AccessPolicy({}),
                                 jwks_loader=self.jwks)


def request(app, path, *, method="GET", token=None, body=None, headers=None):
    async def run():
        actual = dict(headers or {})
        if token:
            actual["Authorization"] = "Bearer " + token
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://control.example") as client:
            return await client.request(method, PREFIX + path, json=body, headers=actual)
    return asyncio.run(run())


class Application:
    def prepare_submission(self, kind, repository_id, payload, *, actor=None, idempotency_key=None):
        if kind == "evaluate" and set(payload) != {"evidence_id"}:
            raise RuntimeFault("evaluation_payload_invalid")
        return {**payload, "resolved_revision": "a" * 40, "baseline_id": "fixture-baseline"}

    def list_evidence(self, repository_id):
        return [{"id": "evidence-1", "repository_id": repository_id}]

    def get_evidence(self, repository_id, evidence_id):
        if evidence_id != "evidence-1":
            raise RuntimeFault("evidence_not_found", 404)
        return {"id": evidence_id, "repository_id": repository_id}


class RuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing = SigningFixture()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.jobs = RuntimeJobs(SQLiteStore(Path(self.directory.name) / "state.sqlite"))
        self.repo = self.jobs.register_repository({"provider": "github", "instance": "https://github.com", "native_id": "123", "path": "team/repo", "credential_ref": "NEVER-EXPOSE"})["id"]
        self.other = self.jobs.register_repository({"provider": "gitlab", "instance": "https://gitlab.example", "native_id": "123", "path": "team/repo"})["id"]
        self.policy = AccessPolicy({"alice": {self.repo: ["viewer", "operator"]},
                                   "bob": {self.repo: ["reviewer"]},
                                   "reader": {self.repo: ["viewer"]},
                                   "ci": {self.repo: ["operator", "reviewer"]}}, service_subjects=["ci"])
        self.verifier = self.signing.verifier(self.policy)
        self.app = FastAPI()
        self.app.include_router(create_runtime_api(self.jobs, self.verifier, application=Application()))
        self.app.add_middleware(RuntimeRequestBoundary)

    def call(self, path, *, subject="alice", **kwargs):
        return request(self.app, path, token=self.signing.token(subject=subject), **kwargs)

    def submit(self, kind="evaluate", payload=None, subject="alice", key="request-1"):
        return self.call("/jobs", subject=subject, method="POST",
                         headers={"Idempotency-Key": key},
                         body={"kind": kind, "repository_id": self.repo, "payload": payload or {"evidence_id": "evidence-1"}})

    def test_github_reviews_require_current_grant_and_configured_repository(self):
        from datetime import datetime, timezone
        from lib.axiom_runtime.review_snapshots import ReviewSource
        source = ReviewSource(self.repo, 'team/repo', Path(self.directory.name), {'app_id': 123})
        sources = {self.repo: source}
        self.app = FastAPI()
        self.app.include_router(create_runtime_api(self.jobs, self.verifier, review_sources=lambda: sources))
        path = '/repositories/' + self.repo + '/github-reviews'
        self.assertEqual(request(self.app, path).status_code, 401)
        self.assertEqual(self.call(path, subject='unknown').status_code, 404)
        self.assertEqual(self.call(path, subject='reader').status_code, 503)
        snapshot = dict(repository_id=self.repo, checked_at=datetime.now(timezone.utc).isoformat(),
                        partial=False, rows=[])
        source.write(source.snapshot(), snapshot)
        with patch('lib.axiom_runtime.github_review_reader.read_github_reviews') as call_provider:
            response = self.call(path, subject='reader')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(response.json(), snapshot)
            self.assertEqual(self.call(path, method='POST').status_code, 405)
            rows = self.call('/repositories', subject='reader').json()['repositories']
            self.assertTrue(rows[0]['github_reviews'])
            self.assertNotIn('app_id', str(rows))
            self.assertNotIn(self.directory.name, str(rows))
            self.assertEqual(self.call('/repositories/' + self.other + '/github-reviews').status_code, 404)
            self.policy.grants.pop('reader')
            self.assertEqual(self.call(path, subject='reader').status_code, 404)
            sources.clear()
            self.assertEqual(self.call(path).status_code, 404)
            self.assertNotIn('github_reviews', self.call('/repositories/' + self.repo).json()['repository'])
            call_provider.assert_not_called()

    def test_ci_submission_uses_real_preparation_and_repository_operator_acl(self):
        from lib.axiom_runtime.application import RuntimeApplication
        app = FastAPI()
        app.include_router(create_runtime_api(self.jobs, self.verifier,
                           application=RuntimeApplication(self.jobs, None)))
        selector = {"run_id": "123", "attempt": 1, "revision": "a" * 40}
        body = {"kind": "inspect_ci", "repository_id": self.repo, "payload": selector}
        response = request(app, "/jobs", method="POST", body=body,
                           token=self.signing.token(), headers={"Idempotency-Key": "ci-real-preparation"})
        self.assertEqual(response.status_code, 202, response.text)
        job = response.json()["job"]
        self.assertEqual((job["kind"], job["state"]), ("inspect_ci", "queued"))
        for subject in ("reader", "bob"):
            denied = request(app, "/jobs", method="POST", body=body,
                             token=self.signing.token(subject=subject), headers={"Idempotency-Key": "ci-denied"})
            self.assertEqual(denied.status_code, 403)
        wrong_scope = request(app, "/jobs", method="POST", body={**body, "repository_id": self.other},
                              token=self.signing.token(), headers={"Idempotency-Key": "ci-wrong-repo"})
        # An inaccessible repository is hidden rather than disclosed to callers.
        self.assertEqual(wrong_scope.status_code, 404)
        invalid = request(app, "/jobs", method="POST", body={**body, "payload": {**selector, "provider": "os.system"}},
                          token=self.signing.token(), headers={"Idempotency-Key": "ci-invalid"})
        self.assertEqual(invalid.status_code, 400)

    def test_ci_catalog_and_collection_keep_the_http_operator_boundary(self):
        from lib.axiom_runtime.application import RuntimeApplication
        app = FastAPI()
        app.include_router(create_runtime_api(self.jobs, self.verifier, application=RuntimeApplication(self.jobs, None)))
        selector = {"run_id": "123", "attempt": 1, "revision": "a" * 40}
        for kind in ("catalog_ci", "collect_ci"):
            payload = {**selector, **({"job_id": "7", "artifact_id": "9"} if kind == "collect_ci" else {})}
            body = {"kind": kind, "repository_id": self.repo, "payload": payload}
            allowed = request(app, "/jobs", method="POST", body=body,
                token=self.signing.token(), headers={"Idempotency-Key": kind})
            self.assertEqual(allowed.status_code, 202, allowed.text)
            for subject in ("reader", "bob"):
                denied = request(app, "/jobs", method="POST", body=body,
                    token=self.signing.token(subject=subject), headers={"Idempotency-Key": kind + subject})
                self.assertEqual(denied.status_code, 403)
            invalid = request(app, "/jobs", method="POST", body={**body, "payload": {**payload, "url": "https://untrusted.example"}},
                token=self.signing.token(), headers={"Idempotency-Key": kind + "-url"})
            self.assertEqual(invalid.status_code, 400)

    def test_only_minimal_liveness_is_public(self):
        response = request(self.app, "/health")
        self.assertEqual(response.json(), {"status": "ok", "mode": "runtime"})
        self.assertEqual(request(self.app, "/repositories").status_code, 401)
        response = self.call("/repositories")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["repositories"]), 1)
        self.assertNotIn("NEVER-EXPOSE", response.text)

    def test_server_side_object_access_and_role_headers(self):
        self.assertEqual(self.call("/repositories/" + self.other).status_code, 404)
        response = self.submit(subject="reader")
        self.assertEqual(response.status_code, 403)
        response = self.call("/jobs", subject="reader", method="POST", headers={"Idempotency-Key": "x", "X-Role": "operator"},
                             body={"kind": "evaluate", "repository_id": self.repo, "payload": {"evidence_id": "evidence-1"}})
        self.assertEqual(response.status_code, 403)

    def test_job_submission_freezes_context_and_retries_idempotently(self):
        first = self.submit()
        self.assertEqual(first.status_code, 202, first.text)
        identifier = first.json()["job"]["id"]
        self.assertEqual(first.headers["Location"], PREFIX + "/jobs/" + identifier)
        self.assertEqual(self.submit().json()["job"]["id"], identifier)
        changed = self.submit(payload={"evidence_id": "another"})
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(len(self.call(f"/repositories/{self.repo}/jobs").json()["jobs"]), 1)
        self.jobs.run_one({"evaluate": lambda job, cancelled: {"revision": job["payload"]["resolved_revision"], "verdict": "finding"}})
        result = self.call(f"/jobs/{identifier}/result")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["result"]["verdict"], "finding")
        self.assertTrue(self.call(f"/jobs/{identifier}/events").json()["events"])

    def test_arbitrary_commands_missing_idempotency_and_actor_override_rejected(self):
        body = {"kind": "shell", "repository_id": self.repo, "payload": {"command": "id"}}
        self.assertEqual(self.call("/jobs", method="POST", body=body).status_code, 422)
        body["kind"] = "evaluate"
        body["payload"] = {"evidence_id": "evidence-1"}
        self.assertEqual(self.call("/jobs", method="POST", body=body).status_code, 400)
        body["actor"] = "approved-owner"
        self.assertEqual(self.call("/jobs", method="POST", body=body, headers={"Idempotency-Key": "one"}).status_code, 422)

    def test_foreign_jobs_results_events_and_evidence_are_hidden(self):
        foreign = self.jobs.submit("evaluate", self.other, {}, actor="other", idempotency_key="foreign")
        for suffix in ("", "/events", "/result"):
            self.assertEqual(self.call("/jobs/" + foreign["id"] + suffix).status_code, 404)
        self.assertEqual(self.call(f"/repositories/{self.other}/evidence").status_code, 404)
        self.assertEqual(self.call(f"/repositories/{self.repo}/evidence").status_code, 200)
        self.assertEqual(self.call(f"/repositories/{self.repo}/evidence/missing").status_code, 404)

    def test_distinct_human_reviewer_and_exact_plan_are_required(self):
        job = self.submit("apply_proposal", {"proposal_job_id": "proposal-1"}).json()["job"]
        path = "/jobs/" + job["id"] + "/approve"
        self.assertEqual(self.call(path, method="POST", body={"plan_digest": job["plan_digest"]}).status_code, 403)
        self.assertEqual(self.call(path, subject="ci", method="POST", body={"plan_digest": job["plan_digest"]}).status_code, 403)
        self.assertEqual(self.call(path, subject="bob", method="POST", body={"plan_digest": "0" * 128}).status_code, 409)
        approval = self.call(path, subject="bob", method="POST", body={"plan_digest": job["plan_digest"]})
        self.assertEqual(approval.status_code, 200, approval.text)
        revoked = self.call("/jobs/" + job["id"] + "/revoke", subject="bob", method="POST")
        self.assertEqual(revoked.json()["job"]["state"], "awaiting_approval")

    def test_cancellation_has_actual_state(self):
        job = self.submit().json()["job"]
        response = self.call("/jobs/" + job["id"] + "/cancel", method="POST")
        self.assertEqual(response.json()["job"]["state"], "cancelled")
        self.assertEqual(self.call("/jobs/" + job["id"] + "/result").status_code, 409)

    def proposal(self, *, repository=None, parent_kind="prepare_proposal", pending=False, plan_change=None, digest_change=None):
        from lib.axiom_runtime.providers import _derived
        repository = repository or self.repo
        selected = self.jobs.repository(repository)
        profile = {key: selected[key] for key in ("provider", "instance", "native_id", "path")}
        raw = b'{"candidate":true,"official_acceptance":false}\n'
        core = {"version": 1, "repository_id": repository, "repository": profile,
                "base_revision": "a" * 40, "target_branch": "main", "evaluation_digest": "b" * 128,
                "description": "Review these exact candidate bytes", "title": "AXIOM governance candidate",
                "files": [{"path": "axiom-candidates/report.json", "content_base64": base64.b64encode(raw).decode(),
                           "sha512": hashlib.sha512(raw).hexdigest(), "size": len(raw)}]}
        if plan_change:
            plan_change(core)
        plan = _derived(core)
        parent = self.jobs.submit(parent_kind, repository, {}, idempotency_key="parent-" + secrets.token_hex(4), actor="parent-operator")
        if not pending:
            self.jobs.run_one({parent_kind: lambda *_: {"plan": plan, "action": "create_candidate_change"}})
            parent = self.jobs.get(parent["id"])
        result_digest = digest(parent["result"])
        job = self.jobs.submit("apply_proposal", self.repo,
            {"proposal_job_id": parent["id"], "parent_result_digest": digest_change or result_digest},
            idempotency_key="apply-" + secrets.token_hex(4), actor=self.verifier.verify(self.signing.token()).actor)
        return job, parent, plan

    def test_proposal_review_loads_bound_parent_without_provider_calls(self):
        job, parent, plan = self.proposal()
        with patch("lib.axiom_runtime.providers.HTTPSJSONTransport.request", side_effect=AssertionError("provider call forbidden")):
            response = self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob")
        self.assertEqual(response.status_code, 200, response.text)
        review = response.json()
        self.assertEqual(review["proposal_job_id"], parent["id"])
        self.assertEqual(review["approval_plan_digest"], job["plan_digest"])
        self.assertEqual(review["provider_plan_digest"], plan["plan_digest"])
        self.assertTrue(review["approval_allowed"])
        self.assertEqual(review["source_revision"], None)
        self.assertEqual(review["target_revision"], plan["base_revision"])
        self.assertIs(review["provider_refreshed"], False)
        file = review["files"][0]
        self.assertEqual(file["sha512"], hashlib.sha512(file["content_utf8"].encode()).hexdigest())
        self.assertEqual(file["size_bytes"], len(file["content_utf8"].encode()))
        self.assertIn("--- /dev/null", file["diff"])
        self.assertIn("+++ b/axiom-candidates/report.json", file["diff"])
        self.assertIn('+{"candidate":true', file["diff"])
        self.assertNotIn("content_base64", response.text)

    def test_proposal_review_does_not_authorize_reader_service_or_self_approval(self):
        job, _, _ = self.proposal()
        # A submitter who also holds reviewer rights still cannot approve their
        # own plan; this is independent of the absence of a reviewer grant.
        self.policy.grants["alice"][self.repo] = frozenset({"operator", "reviewer"})
        for subject in ("reader", "ci", "alice"):
            with self.subTest(subject=subject):
                response = self.call("/jobs/" + job["id"] + "/proposal-review", subject=subject)
                self.assertEqual(response.status_code, 200)
                self.assertIs(response.json()["approval_allowed"], False)
        self.assertEqual(request(self.app, "/jobs/" + job["id"] + "/proposal-review").status_code, 401)

    def test_proposal_review_rejects_cross_repository_and_wrong_kind_parent(self):
        job, _, _ = self.proposal(repository=self.other)
        response = self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob")
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("Review these exact", response.text)
        job, _, _ = self.proposal(parent_kind="evaluate")
        self.assertEqual(self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob").status_code, 409)

    def test_proposal_review_rejects_pending_missing_and_changed_parent(self):
        job, _, _ = self.proposal(pending=True)
        self.assertEqual(self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob").status_code, 409)
        # Cancel the pending parent before creating the next isolated fixture.
        self.jobs.cancel(job["payload"]["proposal_job_id"], actor="parent-operator")
        job, _, _ = self.proposal(digest_change="0" * 128)
        self.assertEqual(self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob").status_code, 409)
        missing = self.jobs.submit("apply_proposal", self.repo,
            {"proposal_job_id": "job_" + "f" * 32, "parent_result_digest": "0" * 128},
            idempotency_key="missing-parent", actor="operator")
        self.assertEqual(self.call("/jobs/" + missing["id"] + "/proposal-review", subject="bob").status_code, 404)

    def test_proposal_review_rechecks_file_hash_size_encoding_and_protected_paths(self):
        mutations = [lambda core: core["files"][0].update(sha512="0" * 128),
                     lambda core: core["files"][0].update(size=999),
                     lambda core: core["files"][0].update(content_base64="!invalid!"),
                     lambda core: core["files"][0].update(path="policies/opa/changed.rego"),
                     lambda core: core.update(base_revision="not-a-commit")]
        for change in mutations:
            with self.subTest(change=change):
                job, _, _ = self.proposal(plan_change=change)
                self.assertIn(self.call("/jobs/" + job["id"] + "/proposal-review", subject="bob").status_code, (403, 409))

    def test_protected_responses_are_not_cached(self):
        response = self.call("/repositories")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Pragma"], "no-cache")

    def test_explicit_mount_has_typed_openapi_and_default_snapshot_stays_separate(self):
        from axiom_control_center.app import create_app
        from axiom_control_center.source import CODE_ROOT, Settings
        from axiom_control_center.auth_config import AuthSettings
        app = create_app(Settings(CODE_ROOT), AuthSettings.public(), runtime=create_runtime_api(self.jobs, self.verifier, application=Application()))
        schema = app.openapi()
        self.assertIn("RuntimeAccessToken", schema["components"]["securitySchemes"])
        operation = schema["paths"][PREFIX + "/jobs"]["post"]
        self.assertTrue(operation["responses"]["202"]["content"]["application/json"]["schema"]["$ref"].endswith("/JobResponse"))
        self.assertEqual(operation["parameters"][0]["name"], "Idempotency-Key")
        self.assertEqual(operation["security"][0], {"RuntimeAccessToken": []})
        self.assertNotIn(PREFIX + "/health", create_app(Settings(CODE_ROOT), AuthSettings.public()).openapi()["paths"])

    def test_body_limit_is_enforced_for_chunked_requests(self):
        async def run():
            app = FastAPI()
            app.include_router(create_runtime_api(self.jobs, self.verifier, application=Application()))
            app.add_middleware(RuntimeRequestBoundary, maximum_body_bytes=64)
            async def chunks():
                for _ in range(3):
                    yield b"x" * 32
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://control.example") as client:
                response = await client.post(PREFIX + "/jobs", content=chunks())
                self.assertEqual(response.status_code, 413)
                self.assertEqual(response.json()["detail"]["code"], "runtime_request_too_large")
        asyncio.run(run())


class TokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing = SigningFixture()

    def test_real_jwks_signature_and_context(self):
        verifier = self.signing.verifier(AccessPolicy({"alice": {"repo-1": ["viewer"]}}))
        principal = verifier.verify(self.signing.token())
        self.assertTrue(principal.permits("repo-1"))
        self.assertFalse(principal.permits("repo-2"))
        self.assertFalse(principal.permits("repo-1", "operator"))

    def test_wrong_issuer_audience_expiry_type_and_signature_fail(self):
        verifier = self.signing.verifier()
        invalid = [self.signing.token(issuer="https://other.example"),
                   self.signing.token(audience="other-api"),
                   self.signing.token(expires=int(time.time()) - 100),
                   self.signing.token(typ="JWT"),
                   self.signing.token()[:-20] + "x" * 20]
        for token in invalid:
            with self.subTest(token=token[-12:]), self.assertRaises(AuthenticationError):
                verifier.verify(token)

    def test_jwks_rotation_and_unknown_key(self):
        signing = SigningFixture()
        verifier = signing.verifier()
        verifier.verify(signing.token())
        rotated = SigningFixture()
        rotated.public["kid"] = "key-2"
        token = jwt.encode({"sub": "alice", "iss": ISSUER, "aud": AUDIENCE, "iat": int(time.time()), "exp": int(time.time()) + 600}, rotated.key,
                           algorithm="RS256", headers={"kid": "key-2", "typ": "at+jwt"})
        verifier.loader = rotated.jwks
        verifier._last_refresh = 0
        verifier.verify(token)
        self.assertEqual(rotated.loads, 1)

    def test_non_https_and_symmetric_token_profiles_rejected(self):
        for changes in ({"jwks_url": "http://identity.example/jwks"}, {"algorithms": ["HS256"]}, {"access_types": ["JWT"]}):
            params = {"issuer": ISSUER, "audience": AUDIENCE, "jwks_url": "https://identity.example/jwks", "policy": AccessPolicy({}), **changes}
            with self.assertRaises(ValueError):
                JwtAccessVerifier(**params)

    def test_id_token_nonce_and_authorized_party_are_bound(self):
        verifier = self.signing.verifier()
        token = self.signing.token(audience="browser-client", typ="JWT", nonce="expected-nonce")
        self.assertEqual(verifier.verify_id_token(token, client_id="browser-client", nonce="expected-nonce")["sub"], "alice")
        with self.assertRaises(AuthenticationError):
            verifier.verify_id_token(token, client_id="browser-client", nonce="other-nonce")
        wrong_party = self.signing.token(audience=["browser-client", "another"], typ="JWT", nonce="expected-nonce", azp="another")
        with self.assertRaises(AuthenticationError):
            verifier.verify_id_token(wrong_party, client_id="browser-client", nonce="expected-nonce")


class BrowserTests(unittest.TestCase):
    def test_pkce_cookie_bound_state_encrypted_restart_and_csrf(self):
        async def run():
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "state.sqlite"
                store = SQLiteStore(path)
                jobs = RuntimeJobs(store)
                repo = jobs.register_repository({"provider": "github", "instance": "https://github.com", "native_id": "1", "path": "team/repo"})["id"]
                signing = SigningFixture()
                verifier = signing.verifier(AccessPolicy({"alice": {repo: ["operator"]}}))
                key = secrets.token_bytes(32)
                sessions = EncryptedBrowserSessions(store, key)
                observed = {}
                def exchange(values):
                    observed["exchange"] = values
                    return {"token_type": "Bearer", "access_token": signing.token(),
                            "id_token": signing.token(audience="browser-client", typ="JWT", nonce=observed["nonce"])}
                browser = OidcBrowser(verifier=verifier, sessions=sessions,
                                      authorization_endpoint="https://identity.example/authorize",
                                      token_endpoint="https://identity.example/token", client_id="browser-client", client_secret="private-secret",
                                      redirect_uri="https://control.example" + PREFIX + "/auth/callback", exchange=exchange)
                app = FastAPI(); app.include_router(create_runtime_api(jobs, verifier, browser=browser, application=Application()))
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://control.example") as client:
                    start = await client.get(PREFIX + "/auth/login")
                    self.assertEqual(start.status_code, 303)
                    self.assertIn("HttpOnly", start.headers["set-cookie"])
                    self.assertIn("Secure", start.headers["set-cookie"])
                    query = parse_qs(urlsplit(start.headers["Location"]).query)
                    self.assertEqual(query["code_challenge_method"], ["S256"])
                    observed["nonce"] = query["nonce"][0]
                    state = query["state"][0]
                    callback = await client.get(PREFIX + "/auth/callback", params={"code": "one-use-code", "state": state})
                    self.assertEqual(callback.status_code, 303, callback.text)
                    self.assertNotIn("access_token", callback.text)
                    self.assertIn("code_verifier", observed["exchange"])
                    self.assertNotIn("client_secret", observed["exchange"])
                    self.assertEqual((await client.get(PREFIX + "/auth/callback", params={"code": "one-use-code", "state": state})).status_code, 401)
                    identifier = client.cookies.get(SESSION_COOKIE)
                    persisted = store.session_get(sessions.storage_id(identifier))
                    self.assertEqual(set(persisted), {"kind", "sealed"})
                    self.assertNotIn("access_token", json.dumps(persisted))
                    self.assertIsNone(store.session_get(identifier))
                    reopened = EncryptedBrowserSessions(SQLiteStore(path), key)
                    self.assertIsNotNone(reopened.get(identifier, "session"))
                    self.assertIsNone(EncryptedBrowserSessions(store, secrets.token_bytes(32)).get(identifier, "session"))
                    session = (await client.get(PREFIX + "/session")).json()
                    body = {"kind": "evaluate", "repository_id": repo, "payload": {"evidence_id": "evidence-1"}}
                    bad = await client.post(PREFIX + "/jobs", json=body, headers={"Idempotency-Key": "browser-1"})
                    self.assertEqual(bad.status_code, 403)
                    headers = {"Idempotency-Key": "browser-1", "Origin": "https://control.example", "X-AXIOM-CSRF": session["csrf"]}
                    good = await client.post(PREFIX + "/jobs", json=body, headers=headers)
                    self.assertEqual(good.status_code, 202, good.text)
                    self.assertEqual((await client.post(PREFIX + "/auth/logout", headers=headers)).status_code, 204)
                    self.assertEqual((await client.get(PREFIX + "/session")).status_code, 401)
        asyncio.run(run())
