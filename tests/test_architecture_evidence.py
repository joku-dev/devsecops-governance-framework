"""Architecture evidence stays report-only across the local and GitHub adapters."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import intake_architecture_github_actions_run as github
import intake_ci_artifact_bundle as local
import validate_ci_artifact_bundle as preflight


SOURCE = ROOT / "generated/reports/lifecycle-candidates/demo-consumer-operation-20260913"
REPORT = "architecture-governance-report.json"
RELEASE = "architecture-release-input.json"


class ArchitectureEvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.bundle = self.root / "incoming"
        self.bundle.mkdir()
        self.output = self.root / "output"
        self.release = json.loads((SOURCE / RELEASE).read_bytes())
        self.report = json.loads((SOURCE / REPORT).read_bytes())
        self.repository = "synthetic/architecture"
        self.run = dict(id=45, event="push", head_sha=self.report["target"]["release_id"],
                        conclusion="success", updated_at="2026-12-22T00:00:00Z", head_branch="main")
        self.args = SimpleNamespace(
            repository_id=self.repository, pipeline_run_id="45", generated_at=self.run["updated_at"],
            pipeline_name="Synthetic", pipeline_url="", pipeline_event="push", pipeline_status="success",
            branch="main", branch_protected=False, architecture_baseline_ref="architecture-baseline-l1-v0.1.0",
            notes="Synthetic local test",
        )
        for module, name, suffix in ((local, "ARCHITECTURE_RESULTS", "local"),
                                     (github, "STATUS_RESULTS", "github"),
                                     (local, "INTAKE_CONFLICTS", "conflicts"),
                                     (github, "INTAKE_CONFLICTS", "conflicts")):
            guard = patch.object(module, name, self.output / suffix)
            guard.start()
            self.addCleanup(guard.stop)

    def inputs(self, report):
        (self.bundle / RELEASE).write_text(json.dumps(self.release), encoding="utf-8")
        (self.bundle / REPORT).write_text(json.dumps(report), encoding="utf-8")

    def snapshot(self, report):
        return github.write_snapshot(
            repository_id=self.repository, architecture_baseline_ref=self.args.architecture_baseline_ref,
            run=self.run, report=report, release_input=self.release, branch_protected=None,
            branch_protection_lookup={}, artifact_metadata={}, trust={}, notes=self.args.notes,
        )

    def assert_rejected(self, report):
        self.inputs(report)
        errors = []
        preflight.validate_architecture(self.bundle, errors)
        self.assertTrue(errors)
        with self.assertRaises(ValueError):
            local.intake_architecture(self.bundle, self.args)
        with self.assertRaises(ValueError):
            self.snapshot(report)
        self.assertFalse(self.output.exists())

    def test_findings_survive_successful_pipeline_and_nested_zip_intake(self):
        archive = self.root / "input.zip"
        with ZipFile(archive, "w") as bundle:
            for name in (REPORT, RELEASE):
                bundle.write(SOURCE / name, "nested/" + name)
        preflight.extract_bundle(archive, self.bundle)
        errors = []
        preflight.validate_architecture(self.bundle, errors)
        self.assertEqual(errors, [])
        first = local.intake_architecture(self.bundle, self.args)
        original = first.read_bytes()
        self.assertEqual(first, local.intake_architecture(self.bundle, self.args))
        self.assertEqual(first.read_bytes(), original)
        for path in (first, self.snapshot(self.report)):
            value = json.loads(path.read_bytes())
            self.assertEqual(value["overall_status"], "findings")
            self.assertEqual(value["architecture_summary"]["finding_count"], 25)
            self.assertEqual(value["gates"], self.report["gates"])

    def test_four_clean_gates_and_pull_request_checkout_keep_their_context(self):
        for row in self.report["gates"]:
            row.update(status="pass", findings=[], remediations=[])
        self.report["summary"] = dict(gate_count=4, with_findings=0, passed=4, finding_count=0)
        self.inputs(self.report)
        self.run.update(event="pull_request", head_sha="a" * 40)
        for path in (local.intake_architecture(self.bundle, self.args), self.snapshot(self.report)):
            value = json.loads(path.read_bytes())
            self.assertEqual(value["overall_status"], "pass")
            self.assertEqual(value["target"], self.release["target_repository"])
        self.assertEqual(value["repository"]["commit_id"], self.run["head_sha"])
        self.assertEqual(value["pipeline"]["event"], "pull_request")

    def test_missing_inconsistent_or_noninteger_counts_cannot_publish(self):
        for key in self.report["summary"]:
            for bad in (None, 0 if self.report["summary"][key] else 1, False, float(self.report["summary"][key])):
                with self.subTest(key=key, bad=bad):
                    report = deepcopy(self.report)
                    if bad is None:
                        del report["summary"][key]
                    else:
                        report["summary"][key] = bad
                    self.assert_rejected(report)

    def test_empty_mixed_or_contradictory_evidence_cannot_publish(self):
        for case in ("empty", "wrong_target", "duplicate_gate", "missing_gate", "wrong_status", "blank",
                     "wrong_type", "unknown_gate", "empty_release"):
            with self.subTest(case=case):
                report = deepcopy(self.report)
                gates = report["gates"]
                if case == "empty":
                    report = {}
                elif case == "wrong_target":
                    report["target"]["release_id"] = "different"
                elif case == "duplicate_gate":
                    gates[1]["id"] = gates[0]["id"]
                elif case == "missing_gate":
                    gates.pop()
                elif case == "wrong_status":
                    gates[0]["status"] = "pass"
                elif case == "blank":
                    gates[0]["findings"][0] = "   "
                elif case == "wrong_type":
                    gates[0]["findings"] = "invalid"
                elif case == "unknown_gate":
                    gates[0]["id"] = "unrecognized"
                else:
                    self.release = {}
                self.assert_rejected(report)

    def test_multiple_candidates_and_repeated_json_keys_are_rejected(self):
        for name in (REPORT, RELEASE):
            for case in ("multiple", "duplicate_key"):
                with self.subTest(name=name, case=case):
                    self.inputs(self.report)
                    original = self.bundle / name
                    other = self.bundle / "nested" / name
                    if case == "multiple":
                        other.parent.mkdir(exist_ok=True)
                        other.write_bytes(original.read_bytes())
                    else:
                        raw = original.read_text(encoding="utf-8")
                        key = "summary" if name == REPORT else "architecture"
                        original.write_text('{"' + key + '": {},' + raw[1:], encoding="utf-8")
                    errors = []
                    preflight.validate_architecture(self.bundle, errors)
                    self.assertTrue(errors)
                    with self.assertRaises(ValueError):
                        local.intake_architecture(self.bundle, self.args)
                    self.assertFalse(self.output.exists())
                    with self.assertRaises(ValueError):
                        github.read_architecture_bundle(self.bundle)
                    other.unlink(missing_ok=True)

    def test_direct_github_run_cannot_substitute_another_checkout(self):
        for event in ("push", "workflow_dispatch"):
            with self.subTest(event=event):
                self.run.update(event=event, head_sha="f" * 40)
                with self.assertRaises(ValueError):
                    self.snapshot(self.report)
                self.assertFalse(self.output.exists())
