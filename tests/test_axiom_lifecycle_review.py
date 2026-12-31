"""Offline AXIOM reviews. Injected GitHub fixtures never confer personal authority."""
import base64
from copy import deepcopy
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import axiom_lifecycle_review as cli
import test_lifecycle_live_evidence as producer
import test_lifecycle_pilot_actions as consent
from assess_governance_repository_security import assess
from lib.governance_lifecycle.adapter import json_bytes, strict_json
from lib.governance_lifecycle.contracts import ContractError, canonical_digest
from lib.governance_lifecycle.live_evidence import collect_preflight
from lib.governance_lifecycle.review import FORMAT, advance, load_profile, preflight, prepare, review
from lib.governance_lifecycle.store import load_transactions


def retained(profile):
    return {"format": FORMAT, "profile": profile.name,
            "receipts": load_transactions(ROOT / profile.admission.VALIDATION_LEDGER),
            "actions": load_transactions(ROOT / profile.actions.ACTION_LEDGER)}


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.profile = load_profile("grs-002")

    def failure(self):
        source = producer.LiveEvidenceTests()
        source.setUp()
        model = yaml.safe_load(source.files["model/controls/governance-repository-security.yaml"])
        observation = deepcopy(source.report["observation"])
        observation["repository"]["required_approving_reviews"] = 0
        source.report = assess(model, observation)
        source.repack()
        directory = self.work / "synthetic"
        collect_preflight("123", directory, fetch=source.fake_fetch, captured_at=producer.AT)
        return cli.read_capture(directory, self.profile)

    def opened(self):
        history, outcome = advance(self.profile, None, capture=self.failure(), at=producer.AT)
        self.assertEqual(outcome, "eligible_for_pilot")
        self.assertEqual(review(self.profile, history)["finding_state"], "open")
        return history

    def request(self, history):
        fixture = consent.PilotActionTests()
        fixture.setUp()
        fixture.receipts = history["receipts"]
        reference = fixture.decision()
        draft = prepare(self.profile, history, reference["body"], reference["discussion_number"],
                        at=reference["created_at"])
        self.assertEqual(reference, draft)
        return fixture, draft

    def run_cli(self, *args, refused=False):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/axiom_lifecycle_review.py"),
                                 "--profile", self.profile.name, *args], cwd=self.work,
                                capture_output=True, timeout=60)
        if refused:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertNotIn(b"PRIVATE-REVIEW", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        output = strict_json(result.stdout)
        for key in ("official_state", "live_activation_approved", "provider_authenticated",
                    "consent_granted", "action_executed"):
            self.assertIs(output[key], False)
        self.assertEqual(output["enforcement"], "report_only")
        return output

    def test_preflight_replays_original_capture_directory_without_writes(self):
        capture = self.failure()
        result = self.run_cli("preflight", "--capture", "synthetic")
        self.assertEqual(result["criterion"]["status"], "fail")
        self.assertEqual(result["source"]["run_id"], 123)
        self.assertEqual(capture, cli.read_capture(self.work / "synthetic", self.profile))

    def test_preflight_rejects_changed_provider_inventory_and_unpinned_profile(self):
        capture = self.failure()
        supplied = strict_json(base64.b64decode(capture["profile.json"]))
        supplied["source"]["reference_files"] = {}
        with patch.object(self.profile.admission, "replay_embedded") as replay:
            for field, data in (("profile.json", supplied), ("artifacts-page-1.json", {"artifacts": [], "total_count": 1})):
                modified = {**capture, field: base64.b64encode(json_bytes(data)).decode()}
                with self.assertRaises((ContractError, KeyError)):
                    preflight(self.profile, modified)
            replay.assert_not_called()
        (self.work / "synthetic/report.json").write_bytes(b"PRIVATE-REVIEW")
        self.run_cli("preflight", "--capture", "synthetic", refused=True)

    def test_stored_observations_reconstruct_each_original_receipt(self):
        original = retained(self.profile)
        self.assertTrue(original["receipts"])
        history = None
        for revision, receipt in enumerate(original["receipts"], start=1):
            history, outcome = advance(self.profile, history, capture=receipt["capture"],
                                       at=receipt["recorded_at"])
            self.assertEqual(outcome, receipt["outcome"])
            self.assertEqual(history["receipts"], original["receipts"][:revision])
            self.assertEqual(history["actions"], [])
            projection = review(self.profile, history)
            self.assertEqual(projection["revision"], revision)
            self.assertEqual(projection["receipt_head"]["id"], receipt["transaction_id"])

    def test_observation_replay_is_idempotent_and_conflict_is_quarantined(self):
        history = self.opened()
        same, outcome = advance(self.profile, history, capture=history["receipts"][0]["capture"],
                                at="2026-12-01T12:00:00Z")
        self.assertEqual((same, outcome), (history, "duplicate"))
        source = producer.LiveEvidenceTests()
        source.setUp()
        # Keep the run and artifact identities, but supply a different producer report.
        self.assertNotEqual(source.artifact["digest"], "sha256:" + history["receipts"][0]["source"]["artifact_sha256"])
        other = self.work / "second"
        collect_preflight("123", other, fetch=source.fake_fetch, captured_at=producer.AT)
        changed, outcome = advance(self.profile, history, capture=cli.read_capture(other, self.profile),
                                   at=producer.AT)
        self.assertEqual(outcome, "quarantined")
        self.assertEqual(len(history["receipts"]), 1)
        self.assertEqual(review(self.profile, changed)["finding_state"], "needs_clarification")
        with self.assertRaises(ContractError):
            self.request(changed)

    def test_observation_rejects_stale_initial_capture_and_missing_history(self):
        capture = self.failure()
        with self.assertRaises(ContractError):
            advance(self.profile, None, capture=capture, at="2026-12-01T12:00:00Z")
        self.run_cli("observe", "--capture", "synthetic", "--output", "new", refused=True)
        self.run_cli("observe", "--history", "absent", "--history-sha256", "0" * 64,
                     "--capture", "synthetic", "--output", "new", refused=True)
        self.assertFalse((self.work / "new").exists())

    def test_preparation_binds_current_scope_subject_and_revision_without_consent(self):
        history = self.opened()
        _, draft = self.request(history)
        self.assertEqual(draft["expected_revision"], 1)
        self.assertEqual(draft["required_role"], "remediation_decider")
        self.assertIsNone(draft["expected_action_head"])
        self.assertEqual(history["actions"], [])

    def test_preparation_refuses_missing_failure_history_and_stale_evidence(self):
        history = self.opened()
        _, draft = self.request(history)
        for candidate in (retained(self.profile), {**history, "receipts": []}, history):
            with self.assertRaises(ContractError):
                prepare(self.profile, candidate, draft["body"], 1, at="2026-12-01T00:00:00Z")

    def test_action_and_withdrawal_are_replayed_without_modifying_input(self):
        history = self.opened()
        fixture, draft = self.request(history)
        proof = fixture.snapshot(draft)
        changed, outcome = advance(self.profile, history, snapshot=proof, at=consent.at(3))
        self.assertEqual(outcome, "eligible_for_pilot")
        self.assertEqual(history["actions"], [])
        self.assertIsNotNone(review(self.profile, changed)["active_decision"])
        fixture.actions = changed["actions"]
        old_id = proof["result"]["relevant_comments"][-1]["id"]
        withdrawn = fixture.snapshot(draft, disposition="reject", previous=old_id, issued=consent.at(4))
        changed, outcome = advance(self.profile, changed, snapshot=withdrawn, at=consent.at(5))
        self.assertEqual(outcome, "withdrawn")
        projection = review(self.profile, changed)
        self.assertIsNone(projection["active_decision"])
        self.assertEqual(projection["withdrawn"], [changed["actions"][0]["transaction_id"]])

    def test_action_refuses_stale_head_or_wrong_subject(self):
        history = self.opened()
        fixture, draft = self.request(history)
        for mutation in ({"expected_revision": 9}, {"required_subject_id": "github-user:123"}):
            fixture.comments.clear()
            with self.assertRaises((ContractError, ValueError)):
                proof = fixture.snapshot({**draft, **mutation})
                advance(self.profile, history, snapshot=proof, at=consent.at(3))

    def test_consumer_replays_supplied_closure_with_independent_policy_evaluation(self):
        self.profile = load_profile("operation-readiness")
        history = retained(self.profile)
        raw = json_bytes(history)
        (self.work / "history").write_bytes(raw)
        output = self.run_cli("refresh", "--history", "history", "--history-sha256", hashlib.sha256(raw).hexdigest())
        state = output["projection"]
        self.assertEqual(state["scope"]["rule_id"], "operation_readiness")
        self.assertEqual(state["finding_state"], "closed")
        self.assertIsNotNone(state["active_closure"])
        self.assertEqual((state["receipts"], state["actions"]), (3, 4))
        self.assertEqual((self.work / "history").read_bytes(), raw)

    def test_consumer_rejects_missing_prefix_wrong_scope_and_substituted_policy(self):
        profile = load_profile("operation-readiness")
        history = retained(profile)
        with self.assertRaises(ContractError):
            review(self.profile, history)
        with self.assertRaises(ContractError):
            review(profile, {**history, "receipts": history["receipts"][1:]})
        row = history["receipts"][0]
        row["capture"]["producer/policies/opa/architecture_operation_readiness.rego"] = "eA=="
        row["transaction_id"] = "transaction:" + canonical_digest({k: v for k, v in row.items() if k != "transaction_id"})
        with patch("subprocess.run") as run:
            with self.assertRaises(ContractError):
                review(profile, history)
            run.assert_not_called()

    def test_refresh_and_duplicate_emit_only_exclusive_external_review_history(self):
        history = retained(self.profile)
        raw = json_bytes(history)
        (self.work / "history").write_bytes(raw)
        (self.work / "capture").write_bytes(json_bytes(history["receipts"][0]["capture"]))
        args = ["--history", "history", "--history-sha256", hashlib.sha256(raw).hexdigest()]
        before = self.run_cli("refresh", *args)["projection"]
        observed = self.run_cli("observe", *args, "--capture", "capture", "--output", "new")
        self.assertEqual(observed["outcome"], "duplicate")
        self.assertEqual(before, observed["projection"])
        self.assertEqual((self.work / "new").read_bytes(), raw)
        self.assertEqual((self.work / "new").stat().st_mode & 0o777, 0o600)
        self.run_cli("observe", *args, "--capture", "capture", "--output", "new", refused=True)

    def test_refresh_refuses_truncation_edited_content_and_substituted_digest(self):
        history = retained(self.profile)
        digest = hashlib.sha256(json_bytes(history)).hexdigest()
        history["receipts"].pop()
        (self.work / "history").write_bytes(json_bytes(history))
        self.run_cli("refresh", "--history", "history", "--history-sha256", digest, refused=True)
        history["receipts"][0]["official_state"] = 0
        with self.assertRaises(ContractError):
            review(self.profile, history)

    def test_prepare_cli_only_returns_a_draft_for_the_selected_consumer(self):
        self.profile = load_profile("operation-readiness")
        raw = json_bytes(retained(self.profile))
        (self.work / "history").write_bytes(raw)
        (self.work / "body").write_bytes(json_bytes({"kind": "role_withdrawal", "reason": "Synthetic review"}))
        result = self.run_cli("prepare", "--history", "history", "--history-sha256",
                              hashlib.sha256(raw).hexdigest(), "--discussion-number", "900000", "--body", "body")
        self.assertEqual(result["draft_request"]["expected_revision"], 7)
        self.assertEqual(result["draft_request"]["required_role"], "role_registry_owner")
        self.assertEqual(result["draft_request"]["scope"]["rule_id"], "operation_readiness")
        self.assertEqual((self.work / "history").read_bytes(), raw)

    def test_action_cli_rejects_an_invalid_snapshot_without_creating_a_candidate(self):
        raw = json_bytes(retained(self.profile))
        (self.work / "history").write_bytes(raw)
        (self.work / "invalid").write_bytes(json_bytes({"request": "PRIVATE-REVIEW"}))
        self.run_cli("action", "--history", "history", "--history-sha256", hashlib.sha256(raw).hexdigest(),
                     "--snapshot", "invalid", "--output", "new", refused=True)
        self.assertFalse((self.work / "new").exists())

    def test_capture_alias_and_internal_output_refused_before_replay(self):
        self.failure()
        (self.work / "synthetic/link").symlink_to(self.work / "synthetic/profile.json")
        self.run_cli("preflight", "--capture", "synthetic", refused=True)
        self.run_cli("observe", "--initial", "--capture", "synthetic", "--output", "synthetic/leak", refused=True)
        self.run_cli("observe", "--initial", "--capture", "synthetic", "--output",
                     str(ROOT / "generated/reports/lifecycle-candidates/no-review.json"), refused=True)
        self.assertFalse((self.work / "synthetic/leak").exists())
