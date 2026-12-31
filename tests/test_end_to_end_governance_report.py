"""Real CLI checks using explicitly synthetic domain reports; no acceptance."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/generate_end_to_end_governance_report.py"


def synthetic_pair():
    target = {"path": "SYNTHETIC/repository", "commit": "synthetic-revision", "release_id": "SYNTHETIC-release"}
    architecture = {"target": {**target, "detected_services": 1}, "gates": [
        {"id": "SYNTHETIC-architecture", "title": "Synthetic Architecture", "status": "pass", "findings": []}],
        "summary": {"gate_count": 1, "passed": 1, "with_findings": 0, "finding_count": 0}}
    devsecops = {"target": target, "gate": {"id": "SYNTHETIC-devsecops", "status": "pass", "findings": []},
                 "summary": {"finding_count": 0}}
    return architecture, devsecops


class EndToEndGovernanceReportTests(unittest.TestCase):
    def run_cli(self, folder, architecture, devsecops, *, raw_architecture=None):
        a = folder / "architecture.json"
        d = folder / "devsecops.json"
        a.write_text(json.dumps(architecture) if raw_architecture is None else raw_architecture)
        d.write_text(json.dumps(devsecops))
        output = folder / "outputs/combined.json"
        markdown = folder / "outputs/combined.md"
        result = subprocess.run([sys.executable, str(SCRIPT), "--architecture-json", str(a),
            "--devsecops-json", str(d), "--output-json", str(output), "--output-md", str(markdown)],
            capture_output=True, text=True, timeout=30)
        return result, output, markdown

    def test_empty_original_counterprobe_refuses_without_creating_outputs(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            result, output, markdown = self.run_cli(folder, {}, {})
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("Invalid governance report input", result.stderr)
            self.assertFalse(output.parent.exists())
            self.assertFalse(markdown.exists())

    def test_valid_supplied_pass_and_optional_metadata_are_preserved(self):
        for release_present in (True, False):
            with self.subTest(release_present=release_present), tempfile.TemporaryDirectory() as name:
                a, d = synthetic_pair()
                if not release_present:
                    a["target"].pop("release_id")
                    d["target"].pop("release_id")
                result, output, markdown = self.run_cli(Path(name), a, d)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(output.read_text())
                self.assertEqual(payload["target"], a["target"])
                self.assertEqual(payload["overall_status"], "pass")
                self.assertEqual(payload["summary"]["finding_count"], 0)
                self.assertIn("Both supplied domain reports", markdown.read_text())
                self.assertNotIn("required evidence is present", markdown.read_text())

    def test_findings_remain_report_only_and_dominate_the_combination(self):
        for failing in ("architecture", "devsecops", "both"):
            with self.subTest(failing=failing), tempfile.TemporaryDirectory() as name:
                a, d = synthetic_pair()
                if failing in ("architecture", "both"):
                    a["gates"][0].update(status="findings", findings=["SYNTHETIC architecture gap"])
                    a["summary"].update(passed=0, with_findings=1, finding_count=1)
                if failing in ("devsecops", "both"):
                    d["gate"].update(status="findings", findings=["SYNTHETIC DevSecOps gap"])
                    d["summary"]["finding_count"] = 1
                result, output, _ = self.run_cli(Path(name), a, d)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(output.read_text())
                self.assertEqual(payload["overall_status"], "findings")
                self.assertEqual(payload["summary"]["finding_count"], 2 if failing == "both" else 1)

    def test_missing_malformed_and_contradictory_domain_results_refuse(self):
        changes = [
            ("architecture", lambda a: a.pop("gates")),
            ("architecture", lambda a: a.update(gates=[])),
            ("architecture", lambda a: a.update(gates={})),
            ("architecture", lambda a: a["gates"][0].pop("findings")),
            ("architecture", lambda a: a["gates"][0].update(findings="not a list")),
            ("architecture", lambda a: a["gates"][0].update(findings=[False])),
            ("architecture", lambda a: a["gates"][0].update(findings=[""])),
            ("architecture", lambda a: a["gates"][0].update(status="unknown")),
            ("architecture", lambda a: a["gates"][0].update(status="findings")),
            ("architecture", lambda a: a["gates"].append(deepcopy(a["gates"][0]))),
            ("architecture", lambda a: a.pop("summary")),
            ("architecture", lambda a: a["summary"].update(passed=True)),
            ("architecture", lambda a: a["summary"].update(finding_count=1)),
            ("devsecops", lambda d: d.pop("gate")),
            ("devsecops", lambda d: d.update(gate=None)),
            ("devsecops", lambda d: d["gate"].pop("findings")),
            ("devsecops", lambda d: d["gate"].update(findings=["SYNTHETIC gap"])),
            ("devsecops", lambda d: d["gate"].update(status="findings")),
            ("devsecops", lambda d: d.pop("summary")),
            ("devsecops", lambda d: d["summary"].update(finding_count=True)),
        ]
        for index, (domain, change) in enumerate(changes):
            with self.subTest(index=index, domain=domain), tempfile.TemporaryDirectory() as name:
                a, d = synthetic_pair()
                change(a if domain == "architecture" else d)
                result, output, markdown = self.run_cli(Path(name), a, d)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertFalse(output.parent.exists())
                self.assertFalse(markdown.exists())

    def test_mismatched_target_and_missing_identity_cannot_join(self):
        for field in ("path", "commit", "release_id"):
            for mode in ("different", "missing"):
                with self.subTest(field=field, mode=mode), tempfile.TemporaryDirectory() as name:
                    a, d = synthetic_pair()
                    if mode == "different":
                        d["target"][field] = "SYNTHETIC-other"
                    else:
                        d["target"].pop(field)
                    result, output, _ = self.run_cli(Path(name), a, d)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertFalse(output.parent.exists())

    def test_invalid_input_never_overwrites_existing_output_pair(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "outputs").mkdir()
            output = folder / "outputs/combined.json"
            markdown = folder / "outputs/combined.md"
            output.write_bytes(b"SYNTHETIC prior JSON bytes")
            markdown.write_bytes(b"SYNTHETIC prior Markdown bytes")
            result, _, _ = self.run_cli(folder, {}, {})
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_bytes(), b"SYNTHETIC prior JSON bytes")
            self.assertEqual(markdown.read_bytes(), b"SYNTHETIC prior Markdown bytes")

    def test_duplicate_json_keys_and_nonfinite_constants_refuse(self):
        a, d = synthetic_pair()
        raw = json.dumps(a)
        cases = [raw[:-1] + ', "gates": []}', raw[:-1] + ', "unrelated": NaN}', "[]", "null", "{"]
        with_numeric_metadata = deepcopy(a)
        with_numeric_metadata["target"]["synthetic_numeric"] = None
        for number in ("1e999", "-1e999"):
            cases.append(json.dumps(with_numeric_metadata).replace('"synthetic_numeric": null', '"synthetic_numeric": ' + number))
        for text in cases:
            with self.subTest(text=text[:40]), tempfile.TemporaryDirectory() as name:
                result, output, _ = self.run_cli(Path(name), a, d, raw_architecture=text)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(output.parent.exists())

    def test_output_aliases_cannot_overwrite_inputs_or_each_other(self):
        for alias in ("same-output", "input-path", "input-hardlink"):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as name:
                folder = Path(name)
                a, d = synthetic_pair()
                source = folder / "architecture.json"
                source.write_text(json.dumps(a))
                other = folder / "devsecops.json"
                other.write_text(json.dumps(d))
                before = source.read_bytes()
                output = folder / "output.json"
                markdown = output if alias == "same-output" else source
                if alias == "input-hardlink":
                    markdown = folder / "alias.md"
                    markdown.hardlink_to(source)
                result = subprocess.run([sys.executable, str(SCRIPT), "--architecture-json", str(source),
                    "--devsecops-json", str(other), "--output-json", str(output), "--output-md", str(markdown)],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(source.read_bytes(), before)
                self.assertFalse(output.exists())

    def test_existing_demo_contract_keeps_identical_combined_json(self):
        a = json.loads((ROOT / "generated/demo/ha-cpswms-architecture-governance-report.json").read_text())
        d = json.loads((ROOT / "generated/demo/ha-cpswms-devsecops-governance-report.json").read_text())
        expected = json.loads((ROOT / "generated/demo/ha-cpswms-end-to-end-governance-report.json").read_text())
        with tempfile.TemporaryDirectory() as name:
            result, output, _ = self.run_cli(Path(name), a, d)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(output.read_text()), expected)


if __name__ == "__main__":
    unittest.main()
