"""Synthetic DCR decisions exercise the publication gate without publishing."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from jsonschema import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from publish_document_consistency_projection import validate_decisions


class ProjectionDecisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.manifest = {"classification": "SYNTHETIC", "source_documents": []}
        self.path = root / "manifest.json"
        self.path.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.report = {"review_id": "synthetic-dcr", "findings": [
            {"finding_id": f"DCR-SEM-{i:03}", "statement": f"SYNTHETIC Prüfung {i}"}
            for i in (1, 2)
        ]}
        self.paths = []
        for i, finding in enumerate(self.report["findings"], 1):
            canonical = json.dumps(finding, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            decision = {
                "schema_version": "1.0.0", "decision_type": "document_consistency_human_decision",
                "decision_id": f"DCR-DEC-{i:03}", "review_id": self.report["review_id"],
                "finding_id": finding["finding_id"],
                "source_manifest_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
                "finding_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
                "classification": "unclear", "decided_at": "2026-12-14T17:00:00Z",
                "reviewer": {"reviewer_id": "SYNTHETIC", "reviewer_role": "SYNTHETIC"},
                "rationale": "SYNTHETIC fixture grants no authority", "next_action": None,
            }
            path = root / f"decision-{i}.json"
            path.write_text(json.dumps(decision), encoding="utf-8")
            self.paths.append(path)

    def check_decisions(self, paths):
        validate_decisions(self.report, self.manifest, self.path, paths)

    def test_complete_bound_decisions_in_any_order(self):
        self.check_decisions(self.paths[::-1])

    def test_ambiguous_findings_and_substituted_manifest_are_refused(self):
        with self.assertRaisesRegex(ValueError, "manifest bytes"):
            validate_decisions(self.report, {}, self.path, self.paths)
        self.report["findings"].append(self.report["findings"][0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate report finding"):
            self.check_decisions(self.paths)

    def test_missing_duplicate_and_incomplete_decisions_are_refused(self):
        for paths, message in (([], "no human decision"), (self.paths[:1], "do not cover"),
                               (self.paths + self.paths[:1], "duplicate decision")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.check_decisions(paths)

    def test_unknown_stale_or_invalid_decisions_are_refused(self):
        path = self.paths[1]
        decision = json.loads(path.read_bytes())
        for field, value, message in (
            ("finding_id", "DCR-SEM-999", "unknown finding"),
            ("review_id", "different-review", "review ID"),
            ("source_manifest_sha256", "0" * 64, "manifest hash"),
            ("finding_sha256", "0" * 64, "finding hash"),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, message):
                path.write_text(json.dumps({**decision, field: value}), encoding="utf-8")
                self.check_decisions(self.paths)
        del decision["reviewer"]
        path.write_text(json.dumps(decision), encoding="utf-8")
        with self.assertRaises(ValidationError):
            self.check_decisions(self.paths)
