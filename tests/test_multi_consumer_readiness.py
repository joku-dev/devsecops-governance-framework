from pathlib import Path
from copy import deepcopy
import importlib.util
import json
import sys
import unittest

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_multi_consumer_readiness.py"
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("generate_multi_consumer_readiness", SCRIPT)
readiness = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(readiness)


def fixtures():
    repositories = ["owner/one", "owner/two"]
    registry = {
        "integrations": [
            {"repository": repository, "governance_mode": "report-only"}
            for repository in repositories
        ],
        "summary": {"integrated_repositories": 2},
    }
    devsecops = {
        "repositories": [
            {
                "repository_id": repository,
                "results_path": f"status/results/{repository.replace('/', '__')}/",
                "latest_result": {
                    "source_file": f"status/results/{repository.replace('/', '__')}/result.json"
                },
            }
            for repository in repositories
        ]
    }
    portfolio = {
        "generated_at": "2026-07-17T12:00:00Z",
        "repositories": [{"repository_id": repository} for repository in repositories],
    }
    event = {
        "event_id": "a" * 64,
        "repository_id": "owner/one",
        "completed_at": "2026-07-17T12:00:03Z",
        "_source_file": "status/intake-events/owner__one/event.json",
    }
    concurrency = (
        "group: test-${{ github.event.client_payload.repository_id || inputs.repository_id }}-"
        "${{ github.event.client_payload.run_id || inputs.run_id }}\n"
        "cancel-in-progress: false"
    )
    return {
        "registry": registry,
        "indexes": {
            "devsecops": devsecops,
            "architecture": {"repositories": []},
            "typed_evidence": {"repositories": []},
        },
        "portfolio": portfolio,
        "intake_health": {
            "generated_at": "2026-07-17T12:00:03Z",
            "dimensions": [{"dimension": "repository_id", "value": "owner/one"}],
        },
        "events": [event],
        "workflows": {"workflow-a.yml": concurrency, "workflow-b.yml": concurrency},
    }


class MultiConsumerReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(
            (ROOT / "schemas" / "multi-consumer-readiness.schema.json").read_text(encoding="utf-8")
        )

    def test_ready_report_is_schema_valid(self):
        report = readiness.build_report(**fixtures())

        Draft202012Validator(self.schema).validate(report)
        self.assertTrue(report["ready"])
        self.assertEqual(report["summary"]["registered_consumers"], 2)
        self.assertEqual(report["summary"]["failed_checks"], 0)
        self.assertEqual(report["repositories"][0]["telemetry_events"], 1)

    def test_missing_registered_devsecops_result_fails_readiness(self):
        values = fixtures()
        values["indexes"]["devsecops"]["repositories"].pop()

        report = readiness.build_report(**values)

        self.assertFalse(report["ready"])
        check = next(item for item in report["checks"] if item["id"] == "devsecops_registry_coverage")
        self.assertEqual(check["result"], "fail")

    def test_cross_consumer_result_path_fails_isolation(self):
        values = fixtures()
        values["indexes"]["devsecops"]["repositories"][0]["results_path"] = (
            "status/results/owner__two/"
        )

        report = readiness.build_report(**values)

        check = next(item for item in report["checks"] if item["id"] == "result_storage_isolated")
        self.assertEqual(check["result"], "fail")

    def assert_isolation_failure(self, values):
        before = deepcopy(values)
        report = readiness.build_report(**values)
        self.assertEqual(values, before)
        Draft202012Validator(self.schema).validate(report)
        self.assertFalse(report["ready"])
        self.assertEqual(report["enforcement"], "report_only")
        check = next(c for c in report["checks"] if c["id"] == "result_storage_isolated")
        self.assertEqual(check["result"], "fail")

    def test_noncanonical_latest_source_cannot_escape_or_alias_a_consumer(self):
        for suffix in ("../owner__two/foreign.json", "./result.json", "/result.json",
                       "%2e%2e/owner__two/foreign.json", "result.json?other", "result.json#other",
                       "nested\\result.json", "nested/../../foreign.json", "result.json\x00", ""):
            with self.subTest(suffix=suffix):
                values = fixtures()
                values["indexes"]["devsecops"]["repositories"][0]["latest_result"]["source_file"] = (
                    "status/results/owner__one/" + suffix
                )
                self.assert_isolation_failure(values)
        values["indexes"]["devsecops"]["repositories"][0]["latest_result"]["source_file"] = (
            "status/results/owner__one"
        )
        self.assert_isolation_failure(values)

    def test_duplicate_rows_cannot_hide_a_foreign_source_in_any_domain(self):
        for domain in ("devsecops", "architecture", "typed_evidence"):
            for duplicate_is_foreign in (False, True):
                with self.subTest(domain=domain, foreign=duplicate_is_foreign):
                    values = fixtures()
                    expected = readiness.expected_results_path(domain, "owner/one")
                    original = deepcopy(values["indexes"]["devsecops"]["repositories"][0])
                    original["results_path"] = expected
                    original["latest_result"]["source_file"] = expected + "result.json"
                    duplicate = deepcopy(original)
                    if duplicate_is_foreign:
                        duplicate["latest_result"]["source_file"] = (
                            readiness.expected_results_path(domain, "owner/two") + "foreign.json"
                        )
                    if domain == "devsecops":
                        values["indexes"][domain]["repositories"].insert(0, duplicate)
                    else:
                        values["indexes"][domain]["repositories"] = [duplicate, original]
                    self.assert_isolation_failure(values)

    def test_historical_and_typed_latest_sources_remain_in_the_consumer_namespace(self):
        for domain in ("devsecops", "architecture", "typed_evidence"):
            for field in ("history", "latest_results"):
                for suffix in ("../owner__two/foreign.json", "./result.json", "result.json?other"):
                    with self.subTest(domain=domain, field=field, suffix=suffix):
                        values = fixtures()
                        row = deepcopy(values["indexes"]["devsecops"]["repositories"][0])
                        expected = readiness.expected_results_path(domain, "owner/one")
                        row["results_path"] = expected
                        row["latest_result"]["source_file"] = expected + "current.json"
                        row[field] = [{"source_file": expected + "valid-old.json"},
                                      {"source_file": expected + suffix}]
                        if domain == "devsecops":
                            values["indexes"][domain]["repositories"][0] = row
                        else:
                            values["indexes"][domain]["repositories"] = [row]
                        self.assert_isolation_failure(values)

    def test_telemetry_sources_require_canonical_consumer_paths(self):
        for suffix in ("../owner__two/event.json", "./event.json", "/event.json",
                       "%2e%2e/owner__two/event.json", "event.json?other",
                       "nested\\event.json", "event.json\x00", ""):
            with self.subTest(suffix=suffix):
                values = fixtures()
                values["events"][0]["_source_file"] = "status/intake-events/owner__one/" + suffix
                before = deepcopy(values)
                report = readiness.build_report(**values)
                self.assertEqual(values, before)
                Draft202012Validator(self.schema).validate(report)
                self.assertFalse(report["ready"])
                check = next(c for c in report["checks"] if c["id"] == "telemetry_identity_isolated")
                self.assertEqual(check["result"], "fail")

    def test_canonical_histories_typed_latest_and_telemetry_keep_report_only_readiness(self):
        values = fixtures()
        for domain in ("devsecops", "architecture", "typed_evidence"):
            if domain != "devsecops":
                values["indexes"][domain]["repositories"] = [
                    deepcopy(values["indexes"]["devsecops"]["repositories"][0])
                ]
            row = values["indexes"][domain]["repositories"][0]
            expected = readiness.expected_results_path(domain, "owner/one")
            row["results_path"] = expected
            row["latest_result"]["source_file"] = expected + "current.json"
            row["history"] = [{"source_file": expected + "history/old.json"}]
            if domain == "typed_evidence":
                row["latest_results"] = [{"source_file": expected + "typed/sbom.json"},
                                         {"source_file": expected + "typed/scan.json"}]
        values["events"][0]["_source_file"] = "status/intake-events/owner__one/history/event.json"
        before = deepcopy(values)
        report = readiness.build_report(**values)
        self.assertEqual(values, before)
        self.assertTrue(report["ready"])
        self.assertEqual(report["enforcement"], "report_only")
        self.assertEqual(report["summary"]["passed_checks"], 9)
        Draft202012Validator(self.schema).validate(report)

    def test_optional_domains_and_canonical_nested_sources_remain_supported(self):
        values = fixtures()
        values["indexes"]["devsecops"]["repositories"][0]["latest_result"]["source_file"] = (
            "status/results/owner__one/history/result.json"
        )
        report = readiness.build_report(**values)
        self.assertTrue(report["ready"])
        self.assertEqual(report["summary"]["architecture_consumers"], 0)
        self.assertEqual(report["summary"]["typed_evidence_consumers"], 0)
        Draft202012Validator(self.schema).validate(report)

    def test_unscoped_workflow_fails_concurrency_check(self):
        values = fixtures()
        values["workflows"]["workflow-a.yml"] = "group: global\ncancel-in-progress: true"

        report = readiness.build_report(**values)

        check = next(item for item in report["checks"] if item["id"] == "intake_concurrency_isolated")
        self.assertEqual(check["result"], "fail")


if __name__ == "__main__":
    unittest.main()
