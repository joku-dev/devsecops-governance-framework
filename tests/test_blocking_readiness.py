from pathlib import Path
import json
import sys
import tempfile
import unittest
from copy import deepcopy

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_blocking_readiness import assess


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


if __name__ == "__main__":
    unittest.main()
