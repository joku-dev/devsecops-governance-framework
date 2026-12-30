"""Synthetic DCR commitments and the read-only source process projection."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_source_document_process_status as process
from lib.document_consistency_view import PROJECTION_SCHEMA, PUBLIC_SNAPSHOT, SOURCE_REGISTER, project_public


class RequirementMappingProjectionTests(unittest.TestCase):
    @staticmethod
    def publication(path):
        # Other tests regenerate these reports. Check the publication candidate
        # in the index even if those tests have already refreshed the worktree.
        if (ROOT / ".git").exists():
            return subprocess.check_output(
                ["git", "show", f":{path}"], cwd=ROOT, encoding="utf-8"
            )
        return (ROOT / path).read_text(encoding="utf-8")

    def test_published_mapping_counts_match_register(self):
        entries = yaml.safe_load(self.publication(
            "model/requirements/requirement-to-artifact-register.yaml"
        ))["entries"]
        # Independently derive current IDs from the recorded successor edges.
        replaced = {ref for entry in entries for ref in entry.get("supersedes", [])}
        effective = sum(entry["id"] not in replaced and entry["decision"]["status"] == "effective"
                        for entry in entries)
        key = "effective_requirement_artifact_links"
        report = "generated/reports/source-document-process-status"
        with self.subTest(projection="source process JSON"):
            status = json.loads(self.publication(report + ".json"))
            phase = next(p for p in status["phases"] if p["id"] == "governance_implementation")
            self.assertEqual(status["summary"][key], effective)
            self.assertEqual(phase["counts"][key], effective)
            self.assertEqual(phase["counts"]["all_links"], len(entries))
        with self.subTest(projection="source process Markdown"):
            self.assertTrue(f"| {key}: {effective}, all_links: {len(entries)} |"
                            in self.publication(report + ".md"), "Process table is stale")
        viewer = self.publication("generated/viewer/status-viewer.html")
        with self.subTest(projection="viewer source process"):
            self.assertTrue(f">{key}: {effective}, all_links: {len(entries)}</td>"
                            in viewer, "Viewer process counts are stale")
        with self.subTest(projection="migration and viewer"):
            migration = json.loads(self.publication(
                "generated/reports/implemented-requirement-migration.json"
            ))
            self.assertEqual(migration["summary"]["confirmed_register_entries"], effective)
            self.assertEqual(migration["summary"]["total_register_entries"], len(entries))
            markdown = self.publication("generated/reports/implemented-requirement-migration.md")
            self.assertIn(f"- Currently effective mappings: {effective}\n", markdown)
            self.assertIn(f"- All register entries including history: {len(entries)}\n", markdown)
            from generate_status_viewer import build_requirement_migration_section

            section = build_requirement_migration_section(migration)
            self.assertTrue(section and section in viewer,
                            "Viewer requirement migration section is stale")


class SourceProcessReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.register = self.root / SOURCE_REGISTER
        self.snapshot = self.root / PUBLIC_SNAPSHOT
        name = "docs/governance/source-documents/SYN-001.requirements.md"
        self.source = self.root / name
        for path in (self.register, self.snapshot, self.source, self.root / PROJECTION_SCHEMA):
            path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / PROJECTION_SCHEMA, self.root / PROJECTION_SCHEMA)
        self.source.write_bytes(b"# Synthetic source\n")
        self.register.write_text(json.dumps({"documents": [
            {"id": "SYN-001", "status": "approved", "source_path": name, "version": "1"}
        ]}), encoding="utf-8")
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith("GIT_"):
                del os.environ[key]
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "--", name], cwd=self.root, check=True)
        # Keep the original public structure, replacing only the synthetic review
        # identity and commitments. This fixture remains a partial semantic review.
        snapshot = json.loads((ROOT / PUBLIC_SNAPSHOT).read_bytes())
        snapshot["review_id"] = "dcr-synthetic-test"
        population = json.dumps([{"path": name, "sha256": process.sha256(self.source)}],
                                sort_keys=True, separators=(",", ":")).encode()
        snapshot["freshness"].update(
            status="current", source_register_sha256=process.sha256(self.register),
            source_population_sha256=hashlib.sha256(population).hexdigest(),
        )
        self.snapshot.write_text(json.dumps(snapshot), encoding="utf-8")
        paths = {key: self.root / getattr(process, key).relative_to(ROOT) for key in (
            "REGISTER", "REQUIREMENT_DELTA", "AUTHORITY_LEDGER", "LIFECYCLE_CASES",
            "DCR_PROJECTION", "DCR_ROLLOUT", "ARTIFACT_REGISTER",
        )}
        roots = patch.multiple(process, ROOT=self.root, **paths)
        roots.start()
        self.addCleanup(roots.stop)

    def check_projection(self, expected):
        before = self.snapshot.read_bytes() if self.snapshot.exists() else None
        report = process.build_report()
        schema = json.loads((ROOT / "schemas/source-document-process-status.schema.json").read_bytes())
        Draft202012Validator(schema).validate(report)
        self.assertEqual(expected, report["consistency_review"]["freshness"])
        if before and expected != "current":
            refreshed = project_public(self.root)
            self.assertEqual(0, refreshed["coverage"]["source_integrity_verified_count"])
        phase = next(p for p in report["phases"] if p["id"] == "consistency_review")
        self.assertEqual("partial" if expected == "current" else "blocked", phase["status"])
        baseline = report["authorized_source_baseline"]
        self.assertEqual("blocked", baseline["status"])
        self.assertEqual("not_recorded", baseline["final_source_baseline_approval"])
        self.assertEqual(expected != "current", "Document Consistency Review projection is not current"
                         in baseline["blocking_reasons"])
        self.assertEqual(before, self.snapshot.read_bytes() if self.snapshot.exists() else None)
        return report

    def test_broken_successor_history_stops_report_generation(self):
        import generate_implemented_requirement_migration as migration
        import generate_pra_requirement_platform_review as platform

        entry = {"id": "RTA-000002", "supersedes": ["RTA-000001"],
                 "decision": {"kind": "derivation", "status": "effective", "equivalence": "equivalent"}}
        process.ARTIFACT_REGISTER.parent.mkdir(parents=True, exist_ok=True)
        process.ARTIFACT_REGISTER.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unknown"):
            process.build_report()
        with patch.object(platform, "ARTIFACT_REGISTER", process.ARTIFACT_REGISTER):
            with self.assertRaisesRegex(ValueError, "unknown"):
                platform.build()
        with patch.object(migration, "ROOT", self.root), patch.object(migration, "CASES", self.root / "empty"):
            with self.assertRaisesRegex(ValueError, "unknown"):
                migration.build()

    def test_matching_commitments_preserve_partial_review(self):
        self.check_projection("current")

    def test_register_drift_invalidates_saved_current_flag(self):
        self.register.write_bytes(self.register.read_bytes() + b"\n")
        self.check_projection("stale")

    def test_source_drift_invalidates_saved_current_flag(self):
        self.source.write_bytes(b"Changed synthetic requirement\n")
        self.check_projection("stale")

    def test_missing_source_and_unavailable_tracking_are_unknown(self):
        with patch.dict(os.environ, PATH=""):
            self.check_projection("unknown")
        with patch.dict(os.environ, GIT_DIR=str(self.root / "missing-git")):
            self.check_projection("unknown")
        self.source.unlink()
        self.check_projection("unknown")

    def test_missing_projection_does_not_fall_back_to_example_review(self):
        self.snapshot.unlink()
        self.assertIsNone(self.check_projection("unknown")["consistency_review"]["review_id"])

    def test_invalid_public_projection_is_rejected(self):
        self.snapshot.write_text('{"freshness": {"status": "current"}}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "schema error"):
            process.build_report()

    def test_intake_workflow_tracks_projection_inputs_and_runs_regressions(self):
        path = ".github/workflows/source-document-intake.yml"
        workflow = yaml.load((ROOT / path).read_bytes(), Loader=yaml.BaseLoader)
        paths = workflow["on"]["pull_request"]["paths"]
        for item in (path, PUBLIC_SNAPSHOT.as_posix(), PROJECTION_SCHEMA.as_posix(),
                     "scripts/lib/document_consistency_view.py",
                     "tests/test_source_document_process_status.py",
                     "model/requirements/requirement-to-artifact-register.yaml",
                     "model/governance/document-consistency/rollout-decision-v2.json"):
            self.assertIn(item, paths)
        steps = workflow["jobs"]["extract-review-inputs"]["steps"]
        self.assertTrue(any("python -m unittest" in step.get("run", "")
                            and "tests/test_source_document_process_status.py" in step["run"]
                            for step in steps))
