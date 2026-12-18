"""SYNTHETIC component fixtures: empty and nonempty governance gap exports."""
import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("open_gap_report", ROOT / "scripts/generate_open_gap_report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class OpenGapReportTests(unittest.TestCase):
    def generate(self, root, *, document_status):
        fixtures = {
            "model/documents/governance-documents.yaml": {"documents": [{
                "id": "SYNTHETIC-DOC-001", "title": "SYNTHETIC policy", "status": document_status,
                "repository_path": "docs/examples/SYNTHETIC-policy.md",
            }]},
            "model/platform/platform-capabilities.yaml": {"capabilities": []},
            "model/waivers/waiver-authorities.yaml": {"authorities": {"low": ["SYNTHETIC-owner"]}},
            "schemas/waiver.schema.json": {"properties": {"risk_classification": {"enum": ["low"]}}},
        }
        (root / "model/controls").mkdir(parents=True, exist_ok=True)
        for name, value in fixtures.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump(value), encoding="utf-8")
        csv_path = root / "generated/xlsx/open_gap_report.csv"
        md_path = root / "generated/reports/open-gap-report.md"
        with patch.multiple(report, ROOT=root, MODEL=root / "model", CSV_OUT=csv_path, MD_OUT=md_path):
            self.assertEqual(0, report.main())
        with csv_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            columns = reader.fieldnames
        return columns, rows, md_path.read_text(encoding="utf-8")

    def test_zero_gaps_keeps_csv_contract_and_replaces_previous_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, nonempty, _ = self.generate(root, document_status="draft")
            self.assertEqual(1, len(nonempty))
            columns, rows, markdown = self.generate(root, document_status="approved")
        self.assertEqual(["gap_id", "category", "severity", "subject", "location", "summary", "recommended_action"], columns)
        self.assertEqual([], rows)
        self.assertIn("Gap Count: `0`", markdown)
        for severity in ["High", "Medium", "Low"]:
            self.assertIn(f"{severity}: `0`", markdown)
        self.assertNotIn("GAP-DOC-SYNTHETIC-DOC-001", markdown)

    def test_draft_remains_a_report_only_finding(self):
        with tempfile.TemporaryDirectory() as directory:
            _, rows, markdown = self.generate(Path(directory), document_status="draft")
        self.assertEqual(1, len(rows))
        self.assertEqual("GAP-DOC-SYNTHETIC-DOC-001", rows[0]["gap_id"])
        self.assertEqual("medium", rows[0]["severity"])
        self.assertEqual("governance_document_status", rows[0]["category"])
        self.assertIn("Gap Count: `1`", markdown)


if __name__ == "__main__":
    unittest.main()
