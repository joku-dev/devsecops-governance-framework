from datetime import datetime, timezone
from copy import deepcopy
from pathlib import Path
import importlib.util
import json
import sys
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_portfolio_onboarding_status.py"
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("generate_portfolio_onboarding_status", SCRIPT)
portfolio = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(portfolio)


class PortfolioOnboardingStatusTests(unittest.TestCase):
    def setUp(self):
        self.registry = {
            "integrations": [{
                "repository": "owner/repo",
                "owner": "Repository Owner",
                "action_owner": "Governance Platform Lead",
                "business_or_product_area": "Demo",
                "governance_workflow_ref": "l1-baseline-v1.1.3",
                "governance_mode": "report-only",
            }]
        }
        self.devsecops = {
            "repositories": [{
                "repository_id": "owner/repo",
                "latest_result": {
                    "status": "pass",
                    "pipeline_run_id": "42",
                    "generated_at": "2026-07-01T00:00:00Z",
                },
            }]
        }
        self.architecture = {"repositories": []}

    def test_unchanged_semantic_status_preserves_generated_timestamp(self):
        first = portfolio.build_payload(
            self.registry,
            self.devsecops,
            self.architecture,
            datetime(2026, 7, 2, tzinfo=timezone.utc),
        )
        second = portfolio.build_payload(
            self.registry,
            self.devsecops,
            self.architecture,
            datetime(2026, 7, 3, tzinfo=timezone.utc),
            first,
        )
        self.assertEqual(second, first)
        self.assertEqual(second["repositories"][0]["latest_devsecops"]["freshness"]["status"], "current")

    def test_crossing_freshness_threshold_changes_status_once(self):
        current = portfolio.build_payload(
            self.registry,
            self.devsecops,
            self.architecture,
            datetime(2026, 7, 2, tzinfo=timezone.utc),
        )
        stale = portfolio.build_payload(
            self.registry,
            self.devsecops,
            self.architecture,
            datetime(2026, 8, 2, tzinfo=timezone.utc),
            current,
        )
        self.assertNotEqual(stale["generated_at"], current["generated_at"])
        self.assertTrue(stale["repositories"][0]["stale_or_missing"])
        self.assertEqual(stale["repositories"][0]["latest_devsecops"]["freshness"]["status"], "stale")

    def assess(self):
        values = (self.registry, self.devsecops, self.architecture)
        before = deepcopy(values)
        result = portfolio.build_payload(*values, datetime(2026, 7, 2, tzinfo=timezone.utc))
        self.assertEqual(values, before)
        return result["repositories"][0]

    def test_future_timestamp_does_not_claim_current_evidence(self):
        self.devsecops["repositories"][0]["latest_result"]["generated_at"] = "2026-07-03T00:00:00Z"
        row = self.assess()
        self.assertEqual(row["latest_devsecops"]["freshness"], {"status": "future", "stale_after": None})
        self.assertTrue(row["stale_or_missing"])
        self.assertEqual(row["adoption_state"], "pilot")

    def test_invalid_or_naive_timestamp_has_bounded_noncurrent_diagnostic(self):
        for stamp in ("SYN_PRIVATE_TIMESTAMP", "2026-07-01T00:00:00", " ", False, 8, [], {}):
            with self.subTest(stamp=stamp):
                self.devsecops["repositories"][0]["latest_result"]["generated_at"] = stamp
                row = self.assess()
                self.assertEqual(row["latest_devsecops"]["freshness"], {"status": "invalid", "stale_after": None})
                self.assertIsNone(row["latest_devsecops"]["generated_at"])
                self.assertTrue(row["stale_or_missing"])
                self.assertNotIn("SYN_PRIVATE_TIMESTAMP", json.dumps(row))

    def test_missing_or_unrecognized_mode_is_not_promoted_to_active(self):
        for mode in (None, "", " ", "SYN_UNSUPPORTED_MODE", False, [], {}):
            with self.subTest(mode=mode):
                self.registry["integrations"][0]["governance_mode"] = mode
                row = self.assess()
                self.assertEqual(row["adoption_state"], "unknown")
                self.assertEqual(row["governance_mode"], "unknown")
                self.assertIn("Resolve", row["next_action"])
                self.assertNotIn("SYN_UNSUPPORTED_MODE", json.dumps(row))
        self.registry["integrations"][0].pop("governance_mode")
        self.assertEqual(self.assess()["adoption_state"], "unknown")

    def test_utc_boundary_and_optional_architecture_keep_existing_scope(self):
        now = datetime(2026, 7, 31, tzinfo=timezone.utc)
        self.assertEqual(portfolio.freshness("2026-07-01T00:00:00Z", now)["status"], "current")
        self.assertEqual(portfolio.freshness("2026-07-31T02:00:00+02:00", now)["status"], "current")
        self.assertEqual(portfolio.freshness(None, now)["status"], "missing")
        self.architecture["repositories"] = [{"repository_id": "owner/repo", "latest_result": {
            "status": "pass", "generated_at": "2020-01-01T00:00:00Z",
            "architecture_baseline_ref": "architecture-baseline-l1-v0.1.0",
        }}]
        row = self.assess()
        self.assertEqual(row["latest_architecture"]["freshness"]["status"], "stale")
        self.assertFalse(row["stale_or_missing"])

    def test_generated_projection_matches_registry_and_summary(self):
        registry = yaml.safe_load(
            (ROOT / "status/application-repository-integrations.yaml").read_text(encoding="utf-8")
        )
        payload = json.loads(
            (ROOT / "generated/reports/portfolio-onboarding-status.json").read_text(encoding="utf-8")
        )
        markdown = (ROOT / "generated/reports/portfolio-onboarding-status.md").read_text(encoding="utf-8")
        rows = payload["repositories"]
        summary = payload["summary"]

        self.assertEqual(payload["schema_version"], "2.0.0")
        self.assertEqual(
            [row["repository_id"] for row in rows],
            [entry["repository"] for entry in registry["integrations"]],
        )
        self.assertEqual(summary["repository_count"], len(rows))
        self.assertEqual(
            summary["stale_or_missing_count"],
            sum(row["stale_or_missing"] for row in rows),
        )
        self.assertEqual(
            summary["report_only_count"],
            sum(row["governance_mode"] == "report-only" for row in rows),
        )
        self.assertEqual(summary["active_count"], sum(row["adoption_state"] == "active" for row in rows))
        for row in rows:
            self.assertIn(f"`{row['repository_id']}`", markdown)
        self.assertIn(
            "This report is informational and does not approve waivers or change enforcement modes.",
            markdown,
        )


if __name__ == "__main__":
    unittest.main()
