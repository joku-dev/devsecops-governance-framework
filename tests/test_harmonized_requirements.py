from pathlib import Path
import hashlib
import os
import sys
import json
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

import yaml


ROOT = Path(__file__).resolve().parents[1]


class PublicArtifactHygieneTests(unittest.TestCase):
    def scan(self, *files):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "scripts/check_public_artifact_hygiene.py"), *files],
            env={**os.environ, "PUBLIC_ARTIFACT_FORBIDDEN_TERMS": "SyntheticTenant"},
            text=True, capture_output=True, check=False,
        )

    def test_scans_every_input_including_wide_xml_and_binary_attachments(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            text = folder / "overview.md"
            text.write_text("public description", encoding="utf-8")
            office = folder / "report.docx"
            with ZipFile(office, "w") as archive:
                archive.writestr("word/document.xml", "<document>public</document>".encode("utf-16"))
                archive.writestr("word/media/image.png", b"\x89PNG")
            result = self.scan(text, office)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("passed for 2 paths", result.stdout)

    def test_detects_forbidden_term_in_office_xml_without_printing_the_term(self):
        with tempfile.TemporaryDirectory() as temporary:
            office = Path(temporary) / "slides.pptx"
            for encoding in ("utf-8", "utf-16", "utf-16-be", "utf-16-le"):
                with self.subTest(encoding=encoding):
                    with ZipFile(office, "w") as archive:
                        archive.writestr("docProps/core.xml", "<name>synthetictenant</name>".encode(encoding))
                    result = self.scan(office)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("docProps/core.xml", result.stdout)
                    self.assertNotIn("synthetictenant", (result.stdout + result.stderr).casefold())

    def test_diagnostics_redact_file_and_member_names_containing_the_configured_term(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            text = folder / "SyntheticTenant.md"
            text.write_text("synthetictenant", encoding="utf-8")
            office = folder / "report.xlsx"
            with ZipFile(office, "w") as archive:
                archive.writestr("xl/SYNTHETICTENANT.xml", "<name>SyntheticTenant</name>")
            for path, code in ((text, 1), (office, 1), (folder / "synthetictenant.txt", 2)):
                with self.subTest(path=path):
                    result = self.scan(path)
                    self.assertEqual(result.returncode, code)
                    diagnostic = result.stdout + result.stderr
                    self.assertIn("[redacted]", diagnostic)
                    self.assertNotIn("synthetictenant", diagnostic.casefold())

    def test_duplicate_member_does_not_hide_the_first_match_and_incomplete_takes_priority(self):
        with tempfile.TemporaryDirectory() as temporary:
            office = Path(temporary) / "report.xlsx"
            with ZipFile(office, "w") as archive:
                archive.writestr("docProps/core.xml", "<name>SyntheticTenant</name>")
                with self.assertWarns(UserWarning):
                    archive.writestr("docProps/core.xml", "<name>public</name>")
            self.assertEqual(self.scan(office).returncode, 1)
            result = self.scan(office, Path(temporary) / "missing")
            self.assertEqual(result.returncode, 2)
            self.assertIn("docProps/core.xml", result.stdout)
            self.assertIn("incomplete", result.stderr)
            self.assertNotIn("passed", result.stdout)

    def test_refuses_missing_directory_malformed_or_undecodable_inputs_even_after_clean_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            clean = folder / "clean.md"
            clean.write_text("public", encoding="utf-8")
            broken = folder / "broken.xlsx"
            broken.write_bytes(b"not an archive")
            unreadable = folder / "bad.docx"
            with ZipFile(unreadable, "w") as archive:
                archive.writestr("docProps/core.xml", b"<name>\xff</name>")
            binary = folder / "binary.md"
            binary.write_bytes(b"\xfe")
            empty = folder / "empty.pptx"
            with ZipFile(empty, "w"):
                pass
            for path in (folder / "missing", folder, broken, unreadable, binary, empty):
                with self.subTest(path=path):
                    result = self.scan(clean, path)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("incomplete", result.stderr)
                    self.assertNotIn("passed", result.stdout)
                    self.assertNotIn("Traceback", result.stderr)


class HarmonizedRequirementsCandidateTests(unittest.TestCase):
    def setUp(self):
        self.model = yaml.safe_load(
            (ROOT / "model" / "requirements" / "harmonized-devsecops-requirements.yaml").read_text(encoding="utf-8")
        )
        self.mapping = yaml.safe_load(
            (ROOT / "model" / "traceability" / "standards-to-harmonized-requirements.yaml").read_text(encoding="utf-8")
        )
        self.report = json.loads(
            (ROOT / "generated" / "reports" / "harmonized-requirements-coverage.json").read_text(encoding="utf-8")
        )
        self.maturity_mapping = yaml.safe_load(
            (ROOT / "model" / "traceability" / "harmonized-requirements-to-maturity-levels.yaml").read_text(
                encoding="utf-8"
            )
        )
        self.maturity_report = json.loads(
            (ROOT / "generated" / "reports" / "harmonized-requirements-maturity.json").read_text(encoding="utf-8")
        )

    def test_candidate_cannot_authorize_runtime_governance(self):
        self.assertEqual(self.model["status"], "candidate")
        self.assertFalse(self.model["normative"])
        self.assertEqual(self.model["enforcement"], "none")
        self.assertEqual(self.model["derivation_policy"], "review_only")
        self.assertFalse(any(self.report["decision_boundary"].values()))

    def test_every_source_and_harmonized_requirement_is_mapped(self):
        mappings = self.mapping["mappings"]
        self.assertEqual(self.mapping["summary"]["mapped_source_requirements"], len(mappings))
        self.assertEqual(self.mapping["summary"]["unmapped_source_requirements"], 0)
        known = {item["id"] for item in self.model["requirements"]}
        referenced = {target for item in mappings for target in item["harmonized_requirement_ids"]}
        self.assertEqual(referenced, known)
        self.assertTrue(all(item["review_status"] == "human_review_required" for item in mappings))

    def test_public_mapping_contains_no_source_requirement_text(self):
        self.assertFalse(self.mapping["public_source_text_included"])
        forbidden_keys = {"source_text", "original_text", "description", "title"}
        for item in self.mapping["mappings"]:
            self.assertFalse(forbidden_keys & set(item))

    def test_coverage_summary_is_derived_from_candidate_model(self):
        requirements = self.model["requirements"]
        for status in ("covered", "partial", "gap"):
            expected = sum(item["coverage"]["status"] == status for item in requirements)
            self.assertEqual(self.report["summary"][status], expected)
        source_total = self.report["summary"]["source_requirements"]
        classified = sum(self.report["summary"][f"source_{status}"] for status in ("covered", "partial", "gap"))
        self.assertEqual(classified, source_total)
        self.assertGreaterEqual(self.report["summary"]["weighted_design_coverage_pct"], 0)
        self.assertLessEqual(self.report["summary"]["weighted_design_coverage_pct"], 100)

    def test_hygiene_scanner_checks_text_and_office_metadata(self):
        scanner = ROOT / "scripts" / "check_public_artifact_hygiene.py"
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            clean = temp / "clean.md"
            clean.write_text("Public neutral content\n", encoding="utf-8")
            clean_result = subprocess.run(
                ["python3", str(scanner), "--forbidden-term", "PrivateCorp", str(clean)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(clean_result.returncode, 0, clean_result.stdout + clean_result.stderr)

            office = temp / "metadata.xlsx"
            with ZipFile(office, "w") as archive:
                archive.writestr("xl/worksheets/sheet1.xml", "<worksheet>Public neutral</worksheet>")
                archive.writestr("xl/tables/table1.xml", "<table displayName='PrivateCorpRequirements'/>")
            failed_result = subprocess.run(
                ["python3", str(scanner), "--forbidden-term", "PrivateCorp", str(office)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(failed_result.returncode, 1)
            self.assertIn("xl/tables/table1.xml", failed_result.stdout)

    def test_registered_source_uses_related_source_review_state(self):
        intake = json.loads(
            (ROOT / "generated" / "reports" / "source-document-intake-status.json").read_text(encoding="utf-8")
        )
        item = next(entry for entry in intake["documents"] if entry["id"] == "CISO-REQ-SRC-001")
        self.assertEqual(item["review_state"], "candidate_related_source_review_required")
        self.assertEqual(item["similarity_assessment"], "related_source")
        self.assertEqual(item["candidate_replacement_for"], [])

        impact = json.loads(
            (ROOT / "generated" / "reports" / "governance-change-impact.json").read_text(encoding="utf-8")
        )
        impact_item = next(entry for entry in impact["source_impacts"] if entry["id"] == "CISO-REQ-SRC-001")
        self.assertEqual(impact_item["source_state"], "candidate_related_source_review")

    def test_every_harmonized_requirement_has_a_candidate_maturity_assignment(self):
        known = {item["id"] for item in self.model["requirements"]}
        assignments = self.maturity_mapping["mappings"]
        assigned = {item["requirement_id"] for item in assignments}
        self.assertEqual(assigned, known)
        self.assertEqual(len(assignments), len(assigned))
        self.assertTrue(all(item["review_status"] == "human_review_required" for item in assignments))

    def test_maturity_paths_are_cumulative_and_governance_is_separate(self):
        expected_paths = {
            "L1": ["L1", "L2", "L3"],
            "L2": ["L2", "L3"],
            "L3": ["L3"],
            "GOV": ["GOV"],
        }
        for item in self.maturity_mapping["mappings"]:
            self.assertEqual(item["maturity_path"], expected_paths[item["minimum_level"]])
            self.assertEqual(item["governance_overlay"], item["minimum_level"] == "GOV")

    def test_maturity_report_is_derived_and_non_authorizing(self):
        assignments = self.maturity_mapping["mappings"]
        summary = self.maturity_report["summary"]
        self.assertEqual(summary["harmonized_requirements"], len(assignments))
        for level in ("L1", "L2", "L3", "GOV"):
            self.assertEqual(
                summary["minimum_level_counts"][level],
                sum(item["minimum_level"] == level for item in assignments),
            )
            self.assertEqual(
                summary["cumulative_level_counts"][level],
                sum(level in item["maturity_path"] for item in assignments),
            )
        self.assertEqual(summary["human_review_required"], len(assignments))
        self.assertFalse(any(self.maturity_report["decision_boundary"].values()))


class HarmonizedWorkbookExternalOutputTests(unittest.TestCase):
    """Real retained converter with explicit external IO; no source adoption."""
    def workbook(self, path, alias):
        from xml.sax.saxutils import escape
        namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        values = [alias, "SM-6", "TEST-ONLY synthetic artifact integrity shall be verified.", "SHALL"]
        parts = {
            "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
            "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
            "xl/workbook.xml": f'<workbook xmlns="{namespace}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Synthetic" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>',
            "xl/sharedStrings.xml": f'<sst xmlns="{namespace}" count="4" uniqueCount="4">' + ''.join('<si><t>' + escape(value) + '</t></si>' for value in values) + '</sst>',
            "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{namespace}"><sheetData><row r="4">' + ''.join(f'<c r="{column}4" t="s"><v>{index}</v></c>' for index, column in enumerate(("B", "C", "G", "H"))) + '</row></sheetData></worksheet>',
        }
        with ZipFile(path, "x") as archive:
            for name, content in parts.items():
                archive.writestr(name, content.encode("utf-8"))

    def run_converter(self, folder, alias):
        workbook = folder / "synthetic.xlsx"
        self.workbook(workbook, alias)
        outputs = (folder / "mapping.yaml", folder / "report.json", folder / "report.md")
        for output in outputs:
            self.assertTrue(output.is_absolute())
            self.assertFalse(output.is_relative_to(ROOT))
            self.assertFalse(output.exists())
        # These are the retained command's code/model/authority and default IO.
        protected = [
            "scripts/import_harmonized_requirements_workbook.py",
            "model/requirements/harmonized-devsecops-requirements.yaml",
            "model/documents/source-document-register.yaml",
            "model/requirements/governance-requirement-catalog.yaml",
            "model/requirements/requirement-authority-ledger.yaml",
            "model/traceability/standards-to-harmonized-requirements.yaml",
            "generated/reports/harmonized-requirements-coverage.json",
            "generated/reports/harmonized-requirements-coverage.md",
        ]
        snapshot = lambda: {name: ((ROOT / name).read_bytes(), (ROOT / name).stat().st_mode) for name in protected}
        before = snapshot()
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/import_harmonized_requirements_workbook.py"),
             "--input-xlsx", str(workbook), "--requirements-model", str(ROOT / protected[1]),
             "--mapping-output", str(outputs[0]), "--report-json", str(outputs[1]), "--report-md", str(outputs[2])],
            cwd=folder, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(snapshot(), before)
        return result, workbook, outputs

    def test_valid_workbook_three_external_outputs_complete_with_candidate_semantics(self):
        with tempfile.TemporaryDirectory(prefix="axiom-harmonized-output-") as temporary:
            result, workbook, outputs = self.run_converter(Path(temporary), "IEC62443_4_1")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.splitlines(), [f"Wrote {path}" for path in outputs])
            mapping = yaml.safe_load(outputs[0].read_text(encoding="utf-8"))
            report = json.loads(outputs[1].read_text(encoding="utf-8"))
            self.assertTrue(outputs[2].read_text(encoding="utf-8").startswith("# Harmonized Requirements Candidate Coverage"))
            self.assertEqual(mapping["source_workbook_digest"], "sha256:" + hashlib.sha256(workbook.read_bytes()).hexdigest())
            self.assertEqual(mapping["mappings"][0]["harmonized_requirement_ids"], ["HREQ-SC-003"])
            self.assertEqual(mapping["mappings"][0]["review_status"], "human_review_required")
            self.assertEqual(mapping["summary"]["raw_rows"], 1)
            for document in (mapping, report):
                self.assertEqual(document["status"], "candidate")
                self.assertFalse(document["normative"])
            self.assertFalse(mapping["public_source_text_included"])
            self.assertEqual(report["enforcement"], "none")
            self.assertFalse(any(report["decision_boundary"].values()))
            self.assertEqual(report["summary"]["source_requirements"], 1)

    def test_unknown_workbook_alias_refuses_before_any_external_output(self):
        with tempfile.TemporaryDirectory(prefix="axiom-harmonized-output-") as temporary:
            result, _, outputs = self.run_converter(Path(temporary), "TEST-ONLY-UNKNOWN-CLASSIFICATION")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Unclassified source labels", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertTrue(all(not path.exists() for path in outputs))


if __name__ == "__main__":
    unittest.main()
