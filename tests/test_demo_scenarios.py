"""Local examples exercise the demo route without publishing consumer results."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import control_evaluation
import run_demo


class DemoScenarioTests(unittest.TestCase):
    def setUp(self):
        self.green = ROOT / "demo/inputs/release-candidate-green.json"

    def test_examples_use_one_policy_evaluation_per_control_report(self):
        execute = subprocess.run
        for name in ("green", "red"):
            with self.subTest(name=name), patch.object(subprocess, "run", wraps=execute) as calls:
                example = ROOT / f"demo/inputs/release-candidate-{name}.json"
                summary = run_demo.render_scenario(name, example)
                queries = [call.args[0][-1] for call in calls.call_args_list
                           if call.args[0][:2] == ["opa", "eval"]]
                self.assertCountEqual(queries, control_evaluation.POLICY_QUERIES.values())
                self.assertEqual(len(queries), 10)
                self.assertEqual(summary["input_file"], str(example.relative_to(ROOT)))
                self.assertIs(summary["pass"], name == "green")
                report = summary["control_evaluations"]
                self.assertEqual(report["summary"]["total_controls"], len(control_evaluation.load_controls()))
                self.assertEqual(summary["failing_policies"], [
                    key for key, row in report["policy_results"].items() if row["status"] == "fail"
                ])
                for key, row in report["policy_results"].items():
                    self.assertEqual(summary["policy_results"][key], {
                        "pass": row["status"] == "pass", "deny_messages": row["deny_messages"]
                    })

    def project(self, report):
        with patch.object(run_demo, "generate_control_evaluation_report", return_value=report):
            return run_demo.render_scenario("green", self.green)

    def test_control_error_never_becomes_a_finding_or_pass(self):
        report = json.loads((ROOT / "generated/demo/green-control-evaluation.json").read_bytes())
        report["policy_results"]["sbom"] = {
            "status": "error", "deny_count": -1, "deny_messages": ["synthetic failure"]
        }
        with self.assertRaisesRegex(ValueError, "sbom"):
            self.project(report)

    def test_missing_extra_or_inconsistent_results_are_rejected(self):
        report = json.loads((ROOT / "generated/demo/green-control-evaluation.json").read_bytes())
        results = report["policy_results"]
        for invalid in ({}, dict(results, extra=results["sbom"]),
                        {k: v for k, v in results.items() if k != "sbom"}):
            with self.assertRaises(ValueError):
                self.project(dict(report, policy_results=invalid))
        for change in ({"deny_messages": {}}, {"deny_count": False}, {"deny_count": 1},
                       {"status": "fail"}, {"status": "unknown"}, {"deny_messages": [1],
                        "deny_count": 1, "status": "fail"}):
            row = dict(results["sbom"], **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.project(dict(report, policy_results=dict(results, sbom=row)))

    def test_foreign_input_cannot_be_substituted(self):
        report = json.loads((ROOT / "generated/demo/green-control-evaluation.json").read_bytes())
        report["input_file"] = "demo/inputs/release-candidate-red.json"
        with self.assertRaises(ValueError):
            self.project(report)

    def test_failed_second_evaluation_does_not_replace_first_summary(self):
        with tempfile.TemporaryDirectory() as output:
            old = Path(output) / "green-summary.json"
            old.write_text("previous\n", encoding="utf-8")
            with patch.object(run_demo, "OUTPUT", Path(output)), patch.object(run_demo, "ensure_success"), \
                    patch.object(run_demo, "render_scenario", side_effect=[
                        json.loads((ROOT / "generated/demo/green-summary.json").read_bytes()),
                        ValueError("synthetic second evaluation failure")
                    ]), self.assertRaises(ValueError):
                run_demo.main()
            self.assertEqual(old.read_text(encoding="utf-8"), "previous\n")
            self.assertEqual(list(Path(output).iterdir()), [old])
