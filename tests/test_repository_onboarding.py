"""Report-only onboarding and the local scanner's execution contract."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_repository_onboarding_readiness as onboarding


class RepositoryOnboardingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name) / "synthetic consumer"
        self.repo.mkdir()

    def scan(self, code):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/check_repo_governance_integration.py"),
             "--target-repo", str(self.repo)], cwd=self.repo, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def report(self, code):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/check_repository_onboarding_readiness.py"),
             "--target-repo", str(self.repo), "--repository-id", "synthetic/consumer",
             "--output-md", "report.md", "--output-json", "report.json"],
            cwd=self.repo, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        report = json.loads((self.repo / "report.json").read_text())
        self.assertEqual((self.repo / "report.md").read_text(), onboarding.render_markdown(report))
        return report

    def integration(self, report):
        return next(c for c in report["checks"] if c["check_id"] == "central_baseline_integration")

    def add_pipeline(self):
        (self.repo / "azure-pipelines.yml").write_text(
            "steps:\n  - script: python scripts/validate_governance_repo.py\n"
            "  - script: opa check policies/opa\n"
        )

    def test_scanner_reports_missing_pipeline_and_references(self):
        result = self.scan(1)
        self.assertEqual(result["status"], "fail")
        self.assertEqual([item["status"] for item in result["checks"]], ["fail"] * 3)
        self.assertEqual(self.report(1)["status"], "not_ready")

    def test_azure_pipeline_is_recognized_by_both_commands(self):
        self.add_pipeline()
        result = self.scan(0)
        self.assertEqual(result["status"], "pass")
        self.assertEqual([item["status"] for item in result["checks"]], ["pass"] * 3)
        report = self.report(0)
        self.assertEqual(report["status"], "ready_with_gaps")
        self.assertEqual(self.integration(report)["status"], "pass")
        quality = next(c for c in report["checks"] if c["check_id"] == "local_quality_gates")
        self.assertEqual(quality["status"], "warn")
        self.assertIn("azure-pipelines.yml", quality["evidence"])

    def test_valid_missing_integration_is_advisory(self):
        (self.repo / "Jenkinsfile").write_text("sh 'pytest'\n")
        result = self.scan(1)
        self.assertEqual([item["status"] for item in result["checks"]], ["pass", "fail", "fail"])
        report = self.report(0)
        self.assertEqual(report["status"], "ready_with_gaps")
        self.assertEqual(self.integration(report)["status"], "warn")
        self.assertIn("scanner_status=fail", self.integration(report)["evidence"])

    def assert_scanner_error(self, result):
        with patch.object(onboarding.subprocess, "run", return_value=result):
            report = onboarding.assess_repository(self.repo, "synthetic/consumer")
        self.assertEqual(report["status"], "not_ready")
        self.assertEqual(self.integration(report)["status"], "fail")
        self.assertIn("scanner_status=error", self.integration(report)["evidence"])
        self.assertIn("scanner", report["summary"]["recommended_next_step"])
        self.assertNotIn("PRIVATE-DIAGNOSTIC", json.dumps(report))

    def test_nonzero_exit_cannot_turn_a_pass_payload_into_readiness(self):
        self.add_pipeline()
        payload = json.dumps(self.scan(0))
        for code in (1, 23, -9):
            with self.subTest(code=code):
                self.assert_scanner_error(subprocess.CompletedProcess([], code, payload, "PRIVATE-DIAGNOSTIC"))

    def test_malformed_incomplete_or_contradictory_scans_are_unavailable(self):
        self.add_pipeline()
        good = self.scan(0)
        wrong_row = copy.deepcopy(good)
        wrong_row["checks"][0]["status"] = "fail"
        duplicate = copy.deepcopy(good)
        duplicate["checks"][1] = duplicate["checks"][0]
        ambiguous = '{"status":"fail",' + json.dumps(good)[1:]
        for body in (ambiguous, "", "PRIVATE-DIAGNOSTIC", "null", "[]", '{"status":"pass"}',
                     json.dumps({**good, "checks": [None]}), json.dumps(duplicate),
                     json.dumps({**good, "target_repo": "other"}), json.dumps(wrong_row),
                     json.dumps({**good, "status": "fail"}), json.dumps({**good, "schema_version": "2"})):
            with self.subTest(body=body[:80]):
                self.assert_scanner_error(subprocess.CompletedProcess([], 0, body, "PRIVATE-DIAGNOSTIC"))

    def test_scanner_start_failure_is_reported_without_private_diagnostics(self):
        self.add_pipeline()
        with patch.object(onboarding.subprocess, "run", side_effect=OSError("PRIVATE-DIAGNOSTIC")):
            report = onboarding.assess_repository(self.repo, "synthetic/consumer")
        self.assertEqual(report["status"], "not_ready")
        self.assertIn("scanner_status=error", self.integration(report)["evidence"])
        self.assertNotIn("PRIVATE-DIAGNOSTIC", onboarding.render_markdown(report))
