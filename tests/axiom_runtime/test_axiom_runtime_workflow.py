"""Synthetic end-to-end kernel workflows with real, checksum-pinned OPA.

Provider HTTP contracts use the stateful WireProvider fixture. These tests do
not establish hosted-provider authentication, measured project provenance,
blocking authority, official compliance, or production acceptance.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "services/control-center-api"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.axiom_runtime.bootstrap import configured_policy, create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, digest, principal_key, repository_identity
from lib.axiom_runtime.providers import ProviderRegistry
from lib.portable.runtime import baseline, gate, prepare_evidence, source_digest
from test_axiom_runtime_providers import WireProvider

OPA = Path(os.environ.get("AXIOM_RUNTIME_TEST_OPA", str(ROOT / ".venv-validation/bin/opa")))
ISSUER = "https://identity.example.test"
CANARY = "EXPLICITLY_SYNTHETIC_RUNTIME_WORKFLOW_EVIDENCE"


@unittest.skipUnless(OPA.is_file(), "Pinned OPA is not available; set AXIOM_RUNTIME_TEST_OPA")
class RuntimeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="axiom-runtime-workflow-")
        self.folder = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        self.apps = []
        self.addCleanup(self.close_apps)
        self.operator = principal_key(ISSUER, "operator")
        self.reviewer = principal_key(ISSUER, "reviewer")

    def close_apps(self):
        for app in self.apps:
            app.evidence.close()
            app.jobs.store.close()

    def system(self, provider="github", *, critical=False):
        directory = self.folder / (provider + "-" + str(len(self.apps)))
        directory.mkdir(mode=0o700)
        repository = {"provider": provider, "instance": "https://github.com" if provider == "github" else "https://gitlab.example.test",
                      "native_id": "42", "path": "team/service" if provider == "github" else "team/nested/group/service", "default_branch": "main"}
        repository_id = repository_identity(repository)[0]
        token = directory / "provider-token"
        token.write_text("explicit-synthetic-provider-token")
        token.chmod(0o600)
        config = {"state_root": str(directory / "state"), "database": {"driver": "sqlite"},
                  "evidence_key_base64": base64.b64encode(os.urandom(32)).decode(), "repositories": [repository],
                  "opa": str(OPA), "integrations": {repository_id: {"token_file": str(token), "candidate_prefix": "axiom-candidates/", "target_branch": "main"}},
                  "oidc": {"issuer": ISSUER, "audience": "axiom-runtime", "jwks_url": ISSUER + "/jwks",
                           "grants": {"operator": {repository_id: ["operator"]}, "reviewer": {repository_id: ["reviewer"]}}}}
        app = create_runtime(config)
        self.apps.append(app)
        wire = WireProvider(repository, "explicit-synthetic-provider-token")
        app.providers = ProviderRegistry(config["integrations"], wire)
        policy = configured_policy(config)
        self.assertTrue(policy.principal({"sub": "operator"}, ISSUER).permits(repository_id, "operator"))
        self.assertFalse(policy.principal({"sub": "operator"}, ISSUER).permits(repository_id, "reviewer"))
        bundle = self.bundle(directory, repository, critical=critical)
        return app, config, repository_id, wire, bundle

    def bundle(self, folder, repository, *, critical=False):
        # Equivalent to the existing portable-runtime synthetic artifact, SBOM
        # and scanner fixture. The legacy wire contract uses SHA-256 subject
        # hashes; the new evidence store independently uses SHA-512 and AES-GCM.
        artifact = folder / "artifact.bin"
        artifact.write_bytes(CANARY.encode())
        artifact_digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        (folder / "sbom.json").write_text(json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "components": [],
            "metadata": {"component": {"type": "application", "name": "synthetic-workflow-fixture",
                "hashes": [{"alg": "SHA-256", "content": artifact_digest}]}}}))
        scan = {"scanner": "synthetic-contract-fixture-scanner", "max_severity": "critical" if critical else "none",
                "findings": [{"id": "SYNTHETIC-WORKFLOW-CRITICAL", "severity": "critical"}] if critical else [],
                "artifact_sha256": artifact_digest}
        (folder / "scan.json").write_text(json.dumps(scan))
        binding = baseline()[1]
        context = {"schema_version": "1.0.0", "scm": {**repository, "url": repository["instance"] + "/" + repository["path"]},
            "ci": {"provider": "github-actions" if repository["provider"] == "github" else "gitlab-ci", "instance": repository["instance"],
                   "run_id": "42", "job_id": "job-42", "attempt": 1, "event": "push", "native_reference": "synthetic-workflow:" + CANARY},
            "revision": {"tested": "a" * 40, "source": "a" * 40, "target": None, "branch": "main", "mode": "branch"},
            "change_request": None, "synthetic": True,
            "capabilities": {name: {"status": "available", "source": "synthetic_unit_fixture", "value": value}
                             for name, value in (("direct_push_allowed", False), ("protected_branch", True), ("review_required", True))},
            "governance": {"baseline_id": binding["id"], "baseline_digest": binding["digest"], "domain": "devsecops", "scope": "pipeline-l1",
                           "runtime_version": "1.0.0", "adapter_version": "1.0.0", "runtime_source_digest": source_digest()}}
        # Portable SCM schema does not include deployment's default_branch.
        context["scm"].pop("default_branch", None)
        payload, subjects = prepare_evidence(context, folder, "artifact.bin", "sbom.json", "scan.json")
        return {"context": context, "payload": payload, "subjects": subjects}

    def submit(self, app, repository_id, kind, payload, *, key=None):
        prepared = app.prepare_submission(kind, repository_id, payload)
        return app.jobs.submit(kind, repository_id, prepared, idempotency_key=key or kind, actor=self.operator)

    def execute(self, app, repository_id, kind, payload, *, key=None):
        submitted = self.submit(app, repository_id, kind, payload, key=key)
        result = app.jobs.run_one(app.handlers, worker_id="synthetic-workflow-worker")
        self.assertIsNotNone(result)
        self.assertEqual(result["id"], submitted["id"])
        self.assertEqual(result["state"], "succeeded", result.get("error"))
        return result

    def ingest_and_evaluate(self, app, repository_id, bundle):
        intake = self.execute(app, repository_id, "intake_evidence", {
            "content_base64": base64.b64encode(json.dumps(bundle).encode()).decode(),
            "metadata": {"fixture": "synthetic", "source": "contract-test", "provenance": "unverified", "note": CANARY}})
        receipt = intake["result"]
        self.assertEqual(receipt["content_digest"]["algorithm"], "sha512")
        self.assertEqual(receipt["verification"]["provenance"], "unverified")
        evaluation = self.execute(app, repository_id, "evaluate", {"evidence_id": receipt["id"]})
        result = evaluation["result"]["evaluation"]
        self.assertNotEqual(result["runtime"]["opa_version"], "not_executed")
        self.assertEqual(result["execution"], "complete")
        self.assertTrue(result["context"]["synthetic"])
        self.assertEqual(result["evidence_trust"], "unverified")
        self.assertFalse(result["full_baseline_assessment"])
        self.assertFalse(evaluation["result"]["blocking_authorized"])
        self.assertEqual(result["requested_enforcement"], "report-only")
        self.assertIsNone(result["enforcement_observation"]["blocks_merge"])
        return evaluation

    def prepare_apply(self, app, repository_id, evaluation):
        proposal = self.execute(app, repository_id, "prepare_proposal", {
            "evaluation_job_id": evaluation["id"], "description": "Explicitly synthetic candidate; manual review required."})
        apply_job = self.submit(app, repository_id, "apply_proposal", {"proposal_job_id": proposal["id"]})
        self.assertEqual(apply_job["state"], "awaiting_approval")
        self.assertIsNone(app.jobs.run_one(app.handlers))
        return proposal, apply_job

    def test_real_opa_to_approved_verified_draft_for_both_providers(self):
        for provider in ("github", "gitlab"):
            with self.subTest(provider=provider):
                app, config, repository_id, wire, bundle = self.system(provider)
                evaluation = self.ingest_and_evaluate(app, repository_id, bundle)
                self.assertEqual(evaluation["result"]["evaluation"]["decision"], "pass")
                proposal, apply_job = self.prepare_apply(app, repository_id, evaluation)
                self.assertEqual(wire.writes, [])
                with self.assertRaises(RuntimeFault) as raised:
                    app.jobs.approve(apply_job["id"], actor=self.operator, plan_digest=apply_job["plan_digest"])
                self.assertEqual(raised.exception.code, "self_approval_forbidden")
                app.jobs.approve(apply_job["id"], actor=self.reviewer, plan_digest=apply_job["plan_digest"])
                completed = app.jobs.run_one(app.handlers)
                self.assertEqual(completed["state"], "succeeded", completed.get("error"))
                receipt = completed["result"]
                self.assertTrue(receipt["verified"])
                self.assertTrue(receipt["draft"])
                self.assertFalse(receipt["merged"])
                self.assertFalse(receipt["blocking_authorized"])
                self.assertFalse(receipt["baseline_activated"])
                self.assertEqual(wire.branches["main"], "a" * 40)
                self.assertEqual(len(wire.changes), 1)
                self.assertTrue(any(event["kind"] == "approved" for event in app.jobs.events(apply_job["id"])))
                count = len(wire.writes)
                repeated = self.submit(app, repository_id, "apply_proposal", {"proposal_job_id": proposal["id"]})
                self.assertEqual(repeated["id"], apply_job["id"])
                self.assertIsNone(app.jobs.run_one(app.handlers))
                # An explicit new approved attempt also reconciles the exact
                # existing provider state; it creates no second draft/change.
                retry = self.submit(app, repository_id, "apply_proposal", {"proposal_job_id": proposal["id"]}, key="explicit-reconciliation")
                app.jobs.approve(retry["id"], actor=self.reviewer, plan_digest=retry["plan_digest"])
                repeated = app.jobs.run_one(app.handlers)
                self.assertEqual(repeated["state"], "succeeded")
                self.assertTrue(repeated["result"]["reconciled"])
                self.assertEqual(len(wire.writes), count)
                # Both the DB and content-addressed blobs keep submitted source
                # and result documents encrypted, independently of Trust.
                for path in Path(config["state_root"]).rglob("*"):
                    if path.is_file():
                        self.assertNotIn(CANARY.encode(), path.read_bytes(), str(path))

    def test_real_opa_critical_finding_remains_visible_without_blocking(self):
        app, _, repository_id, wire, bundle = self.system("gitlab", critical=True)
        evaluation = self.ingest_and_evaluate(app, repository_id, bundle)
        result = evaluation["result"]["evaluation"]
        self.assertEqual(result["decision"], "fail")
        self.assertEqual(gate(result, "report-only"), 0)
        self.assertEqual(gate(result, "block-on-error"), 2)
        critical = next(item for item in result["controls"] if item["control_id"] == "DSCB-L1-REQ-010")
        self.assertEqual(critical["status"], "fail")
        self.assertTrue(any("SYNTHETIC-WORKFLOW-CRITICAL" in value for value in critical["policy_findings"]))
        self.assertTrue(any(item["status"] == "not_evaluated" for item in result["controls"]))
        self.assertFalse(wire.writes)

    def test_wrong_repository_evidence_is_rejected_before_evaluation(self):
        app, _, repository_id, wire, bundle = self.system("github")
        bundle["context"]["scm"]["native_id"] = "foreign-repository"
        intake = self.execute(app, repository_id, "intake_evidence", {
            "content_base64": base64.b64encode(json.dumps(bundle).encode()).decode(), "metadata": {"fixture": "synthetic"}})
        with self.assertRaises(RuntimeFault) as raised:
            self.submit(app, repository_id, "evaluate", {"evidence_id": intake["result"]["id"]})
        self.assertEqual(raised.exception.code, "evaluation_repository_mismatch")
        self.assertFalse(wire.writes)

    def test_changed_target_after_approval_never_writes(self):
        app, _, repository_id, wire, bundle = self.system("gitlab")
        evaluation = self.ingest_and_evaluate(app, repository_id, bundle)
        _, apply_job = self.prepare_apply(app, repository_id, evaluation)
        app.jobs.approve(apply_job["id"], actor=self.reviewer, plan_digest=apply_job["plan_digest"])
        wire.branches["main"] = "b" * 40
        result = app.jobs.run_one(app.handlers)
        self.assertEqual((result["state"], result["error"]), ("failed", "proposal_base_revision_changed"))
        self.assertFalse(wire.writes)

    def test_changed_proposal_parent_never_reaches_provider(self):
        app, _, repository_id, wire, bundle = self.system("github")
        evaluation = self.ingest_and_evaluate(app, repository_id, bundle)
        proposal, apply_job = self.prepare_apply(app, repository_id, evaluation)
        app.jobs.approve(apply_job["id"], actor=self.reviewer, plan_digest=apply_job["plan_digest"])
        actual_get = app.jobs.get
        def changed_parent(identifier):
            row = actual_get(identifier)
            if identifier == proposal["id"]:
                # Defensive boundary fixture: simulate a future parent backend
                # returning changed data; immutable SQL state is untouched.
                row = deepcopy(row)
                row["result"]["description"] = "changed after review"
            return row
        with patch.object(app.jobs, "get", side_effect=changed_parent):
            result = app.jobs.run_one(app.handlers)
        self.assertEqual((result["state"], result["error"]), ("failed", "proposal_parent_changed"))
        self.assertFalse(wire.writes)

    def test_reviewer_role_revoked_after_approval_never_writes(self):
        app, config, repository_id, wire, bundle = self.system("gitlab")
        evaluation = self.ingest_and_evaluate(app, repository_id, bundle)
        _, apply_job = self.prepare_apply(app, repository_id, evaluation)
        app.jobs.approve(apply_job["id"], actor=self.reviewer, plan_digest=apply_job["plan_digest"])
        config["oidc"]["grants"]["reviewer"] = {}
        result = app.jobs.run_one(app.handlers)
        self.assertEqual((result["state"], result["error"]), ("failed", "reviewer_authority_revoked"))
        self.assertFalse(wire.writes)


if __name__ == "__main__":
    unittest.main()
