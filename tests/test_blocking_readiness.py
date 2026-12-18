from pathlib import Path
import json
import sys
import tempfile
import unittest
from copy import deepcopy
import subprocess
from unittest.mock import patch

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_blocking_readiness import assess
from lib.release_integrity import verify_release_integrity


class BlockingReadinessTests(unittest.TestCase):
    def model(self):
        return {"thresholds": {"minimum_mainline_successes": 3, "minimum_intake_events": 10,
                               "minimum_intake_success_rate_pct": 99.0, "minimum_trust_level": "provenance_verified"},
                "manual_approvals": {}}

    def matching_inputs(self):
        repo = "owner/repo"
        return {
            "integrations": {"integrations": [{"repository": repo, "governance_mode": "report-only"}]},
            "devsecops": {"repositories": [{"repository_id": repo, "latest_result": {
                "status": "pass", "commit_id": "abc", "governance_baseline_ref": "l1-baseline-v1.1.3",
                "trust": {"effective_level": "provenance_verified", "replay": "pass", "check_summary": {"fail": 0}},
            }, "history": [{"pipeline_event": "push", "branch": "main", "status": "pass"} for _ in range(3)]}]},
            "architecture": {"repositories": []},
            "typed": {"repositories": [{"repository_id": repo, "latest_result": {
                "commit_id": "abc", "collector_status": "collected", "freshness": "pass",
                "content_integrity": "pass", "replay": "pass",
            }}]},
            "health": {"dimensions": [{"dimension": "repository_id", "value": repo,
                                      "metrics": {"total": 10, "success_rate_pct": 100.0}}]},
            "model": self.model(),
        }

    def assessment(self, values):
        before = deepcopy(values)
        with tempfile.TemporaryDirectory() as directory:
            report = assess(**values, conflict_root=Path(directory) / "conflicts")
        self.assertEqual(values, before)
        self.assertEqual(report["enforcement"], "report_only")
        self.assertFalse(report["enforcement_change_authorized"])
        Draft202012Validator(json.loads((ROOT / "schemas/blocking-readiness.schema.json").read_text())).validate(report)
        return report["repositories"][0]

    def test_missing_empty_or_nonstring_matching_commits_do_not_establish_identity(self):
        for value in (None, "", " \t", False, 7, [], {}):
            with self.subTest(value=value):
                values = self.matching_inputs()
                for domain in ("devsecops", "typed"):
                    values[domain]["repositories"][0]["latest_result"]["commit_id"] = value
                row = self.assessment(values)
                self.assertFalse(row["technical_ready"])
                check = next(c for c in row["criteria"] if c["id"] == "typed_evidence_current_and_clean")
                self.assertEqual(check["status"], "fail")
                self.assertFalse(check["observed"]["same_commit"])
        values = self.matching_inputs()
        for domain in ("devsecops", "typed"):
            values[domain]["repositories"][0]["latest_result"].pop("commit_id")
        self.assertFalse(self.assessment(values)["technical_ready"])

    def test_missing_or_different_typed_commit_is_not_current(self):
        for domain in ("devsecops", "typed"):
            for value in (None, "different", " abc "):
                with self.subTest(domain=domain, value=value):
                    values = self.matching_inputs()
                    values[domain]["repositories"][0]["latest_result"]["commit_id"] = value
                    self.assertFalse(self.assessment(values)["technical_ready"])

    def test_existing_architecture_result_requires_same_explicit_commit(self):
        for value in (None, "", " ", False, 7, [], {}, "different", " abc "):
            with self.subTest(value=value):
                values = self.matching_inputs()
                values["architecture"]["repositories"] = [{"repository_id": "owner/repo",
                    "latest_result": {"status": "pass", "commit_id": value}}]
                row = self.assessment(values)
                self.assertFalse(row["technical_ready"])
                check = next(c for c in row["criteria"] if c["id"] == "architecture_result_clean")
                self.assertTrue(check["required"])
                self.assertEqual(check["status"], "fail")
                self.assertFalse(check["observed"]["same_commit"])
        values["architecture"]["repositories"][0]["latest_result"].pop("commit_id")
        self.assertFalse(self.assessment(values)["technical_ready"])

    def test_matching_short_or_full_architecture_commit_keeps_report_only_readiness(self):
        for commit in ("abc", "a" * 40):
            with self.subTest(commit=commit):
                values = self.matching_inputs()
                for domain in ("devsecops", "typed"):
                    values[domain]["repositories"][0]["latest_result"]["commit_id"] = commit
                values["architecture"]["repositories"] = [{"repository_id": "owner/repo",
                    "latest_result": {"status": "pass", "commit_id": commit}}]
                row = self.assessment(values)
                self.assertTrue(row["technical_ready"])
                self.assertEqual(row["decision"], "ready_for_approval")
                self.assertEqual(row["manual_approval"], "pending")

    def test_recorded_approval_does_not_override_commit_mismatch(self):
        values = self.matching_inputs()
        values["model"]["manual_approvals"] = {"owner/repo": {"status": "approved"}}
        values["typed"]["repositories"][0]["latest_result"]["commit_id"] = "different"
        row = self.assessment(values)
        self.assertEqual(row["manual_approval"], "approved")
        self.assertFalse(row["technical_ready"])
        self.assertEqual(row["decision"], "not_ready")

    def test_prefix_or_unknown_baseline_cannot_establish_a_release_pin(self):
        for baseline in (None, "", "l1-baseline-v", "l1-baseline-vSYN-unreleased",
                         "l1-baseline-v99.0.0", "l1-baseline-v1.1.3/../other", False, {}):
            with self.subTest(baseline=baseline):
                values = self.matching_inputs()
                values["devsecops"]["repositories"][0]["latest_result"]["governance_baseline_ref"] = baseline
                row = self.assessment(values)
                self.assertFalse(row["technical_ready"])
                self.assertEqual(row["decision"], "not_ready")
                check = next(c for c in row["criteria"] if c["id"] == "released_baseline_pinned")
                self.assertEqual(check["status"], "fail")

    def test_verifiable_local_release_keeps_its_existing_assurance_mode(self):
        observations = {item["tag"]: item for item in verify_release_integrity(ROOT)["tag_assessments"]}
        for baseline in ("l1-baseline-v1.1.3", "l1-baseline-v1.2.1"):
            with self.subTest(baseline=baseline):
                values = self.matching_inputs()
                values["devsecops"]["repositories"][0]["latest_result"]["governance_baseline_ref"] = baseline
                row = self.assessment(values)
                check = next(c for c in row["criteria"] if c["id"] == "released_baseline_pinned")
                self.assertEqual(check["status"], "pass")
                self.assertEqual(observations[baseline]["status"], "verified")
                self.assertEqual(check["observed"]["local_identity"]["assurance_mode"],
                                 observations[baseline]["assurance_mode"])
                self.assertEqual(row["manual_approval"], "pending")

    def test_unavailable_release_verification_has_bounded_nonready_diagnostic(self):
        with patch("generate_blocking_readiness.verify_release_integrity", side_effect=OSError("SYN_PRIVATE_ERROR")):
            row = self.assessment(self.matching_inputs())
        self.assertFalse(row["technical_ready"])
        self.assertNotIn("SYN_PRIVATE_ERROR", json.dumps(row))
        check = next(c for c in row["criteria"] if c["id"] == "released_baseline_pinned")
        self.assertEqual(check["observed"]["local_identity"]["status"], "unavailable")

    def test_selected_verified_pin_does_not_require_an_unrelated_tag_to_pass(self):
        observations = verify_release_integrity(ROOT)
        observations["verification_errors"].append("SYN_UNRELATED_TAG_FAILURE")
        observations["unverified_release_tags"].append("SYN-other-baseline")
        with patch("generate_blocking_readiness.verify_release_integrity", return_value=observations):
            row = self.assessment(self.matching_inputs())
        self.assertTrue(row["technical_ready"])
        self.assertEqual(row["manual_approval"], "pending")

    def test_unknown_recorded_mode_is_displayed_without_an_enforcement_claim(self):
        values = self.matching_inputs()
        values["integrations"]["integrations"][0]["governance_mode"] = "SYN_UNSUPPORTED_MODE"
        row = self.assessment(values)
        self.assertEqual(row["current_mode"], "unknown")
        self.assertTrue(row["technical_ready"])
        self.assertEqual(row["manual_approval"], "pending")
        self.assertNotIn("SYN_UNSUPPORTED_MODE", json.dumps(row))

    def test_direct_signed_tag_does_not_authorize_changed_worktree_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            copied = Path(directory) / "repo"
            subprocess.run(["git", "clone", "--shared", "--no-hardlinks", str(ROOT), str(copied)],
                           check=True, capture_output=True)
            values = self.matching_inputs()
            values["devsecops"]["repositories"][0]["latest_result"]["governance_baseline_ref"] = "l1-baseline-v1.2.1"
            with patch("generate_blocking_readiness.ROOT", copied):
                self.assertTrue(self.assessment(values)["technical_ready"])
                metadata = copied / "releases/l1/v1.2.1/release-metadata.json"
                document = json.loads(metadata.read_text())
                document["SYN_UNAUTHENTICATED_WORKTREE_CHANGE"] = True
                metadata.write_text(json.dumps(document))
                row = self.assessment(values)
            self.assertFalse(row["technical_ready"])
            check = next(c for c in row["criteria"] if c["id"] == "released_baseline_pinned")
            self.assertEqual(check["observed"]["local_identity"]["status"], "unverified")

    def test_current_report_is_schema_valid_and_does_not_authorize_enforcement(self):
        report = json.loads((ROOT / "generated/reports/blocking-readiness.json").read_text())
        schema = json.loads((ROOT / "schemas/blocking-readiness.schema.json").read_text())
        Draft202012Validator(schema).validate(report)
        self.assertFalse(report["enforcement_change_authorized"])
        self.assertEqual(report["summary"]["repositories"], 3)
        self.assertEqual(report["summary"]["ready"], 0)
        self.assertEqual(report["summary"]["already_blocking_but_not_ready"], 0)

    def test_complete_technical_fixture_is_only_ready_for_human_approval(self):
        repo = "owner/repo"
        latest = {"status": "pass", "commit_id": "abc", "governance_baseline_ref": "l1-baseline-v1.1.3",
                  "trust": {"effective_level": "provenance_verified", "replay": "pass", "check_summary": {"fail": 0}}}
        history = [{"pipeline_event": "push", "branch": "main", "status": "pass"} for _ in range(3)]
        with tempfile.TemporaryDirectory() as directory:
            result = assess(
                integrations={"integrations": [{"repository": repo, "governance_mode": "report-only"}]},
                devsecops={"generated_at": "2026-07-17T00:00:00Z", "repositories": [{"repository_id": repo, "latest_result": latest, "history": history}]},
                architecture={"generated_at": "2026-07-17T00:00:00Z", "repositories": []},
                typed={"generated_at": "2026-07-17T00:00:00Z", "repositories": [{"repository_id": repo, "latest_result": {"commit_id": "abc", "collector_status": "collected", "freshness": "pass", "content_integrity": "pass", "replay": "pass"}}]},
                health={"dimensions": [{"dimension": "repository_id", "value": repo, "metrics": {"total": 10, "success_rate_pct": 100.0}}]},
                model=self.model(), conflict_root=Path(directory) / "conflicts",
            )
        assessment = result["repositories"][0]
        self.assertTrue(assessment["technical_ready"])
        self.assertEqual(assessment["decision"], "ready_for_approval")
        self.assertEqual(assessment["manual_approval"], "pending")
        self.assertFalse(result["enforcement_change_authorized"])

    def test_conflict_or_architecture_findings_prevent_readiness(self):
        repo = "owner/repo"
        latest = {"status": "pass", "commit_id": "abc", "governance_baseline_ref": "l1-baseline-v1.1.3",
                  "trust": {"effective_level": "provenance_verified", "replay": "pass", "check_summary": {"fail": 0}}}
        history = [{"pipeline_event": "push", "branch": "main", "status": "pass"} for _ in range(3)]
        with tempfile.TemporaryDirectory() as directory:
            conflicts = Path(directory) / "conflicts"
            conflicts.mkdir()
            (conflicts / "owner__repo-conflict.json").write_text("{}")
            result = assess(
                integrations={"integrations": [{"repository": repo, "governance_mode": "block-on-error"}]},
                devsecops={"generated_at": "2026-07-17T00:00:00Z", "repositories": [{"repository_id": repo, "latest_result": latest, "history": history}]},
                architecture={"generated_at": "2026-07-17T00:00:00Z", "repositories": [{"repository_id": repo, "latest_result": {"status": "findings"}}]},
                typed={"generated_at": "2026-07-17T00:00:00Z", "repositories": [{"repository_id": repo, "latest_result": {"commit_id": "abc", "collector_status": "collected", "freshness": "pass", "content_integrity": "pass", "replay": "pass"}}]},
                health={"dimensions": [{"dimension": "repository_id", "value": repo, "metrics": {"total": 10, "success_rate_pct": 100.0}}]},
                model=self.model(), conflict_root=conflicts,
            )
        assessment = result["repositories"][0]
        self.assertFalse(assessment["technical_ready"])
        self.assertEqual(assessment["mode_alignment"], "already_blocking_but_not_ready")


# Only disposable deployment qualification opts into independent processes.
if __name__ != "__main__":
    from tests.disposable_cases import load_tests


if __name__ == "__main__":
    unittest.main()
