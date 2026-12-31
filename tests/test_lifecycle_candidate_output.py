"""Synthetic diagnostics only. No live intake, publication, or owner action."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.governance_lifecycle import candidate_output
from lib.governance_lifecycle.contracts import ContractError
from prepare_lifecycle_devsecops_candidates import write_candidates

EXAMPLES = ROOT / "docs/examples/lifecycle-candidates"
AT = "2026-09-13T12:01:00Z"


class CandidateOutputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.report = self.root / "report.json"
        self.context = self.root / "context.json"
        self.output = self.root / "output.json"
        shutil.copyfile(EXAMPLES / "devsecops-report.json", self.report)
        shutil.copyfile(EXAMPLES / "devsecops-context.json", self.context)

    def test_isolated_commands_leave_installation_intact_and_reproduce_both_examples(self):
        install = self.root / "install"
        scripts = install / "scripts"
        scripts.mkdir(parents=True)
        (install / ".axiom-package-manifest.json").write_text("{}")
        (install / "schemas").mkdir()
        for schema in [*(ROOT / "schemas").glob("governance-lifecycle-*.schema.json"),
                       ROOT / "schemas/evidence-trust-record.schema.json"]:
            shutil.copyfile(schema, install / "schemas" / schema.name)
        for path in ["lib/__init__.py", "lib/result_ledger.py",
                     "prepare_lifecycle_devsecops_candidates.py", "prepare_lifecycle_architecture_candidates.py"]:
            (scripts / path).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "scripts" / path, scripts / path)
        shutil.copytree(ROOT / "scripts/lib/governance_lifecycle", scripts / "lib/governance_lifecycle",
                        ignore=shutil.ignore_patterns("__pycache__"))

        def snapshot():
            return {p.relative_to(install): p.read_bytes() for p in install.rglob("*") if p.is_file()}

        before = snapshot()
        for domain in ("devsecops", "architecture"):
            args = [sys.executable, "-I", scripts / f"prepare_lifecycle_{domain}_candidates.py",
                    "--report", EXAMPLES / f"{domain}-report.json", "--context", EXAMPLES / f"{domain}-context.json",
                    "--evaluated-at", AT, "--output"]
            with self.subTest(domain=domain):
                subprocess.run([*args, self.output], check=True, capture_output=True, cwd=self.root, timeout=30)
                self.assertEqual(self.output.read_bytes(), (EXAMPLES / f"{domain}-candidates.json").read_bytes())
                self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
                internal = install / "generated/reports/lifecycle-candidates/result.json"
                refused = subprocess.run([*args, internal], capture_output=True, cwd=self.root, timeout=30)
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn(b"outside the signed installation", refused.stderr)
                self.assertFalse(internal.parent.exists())
                for kind in ("report", "context"):
                    original = self.root / f"{domain}-{kind}.json"
                    shutil.copyfile(EXAMPLES / original.name, original)
                    alias = self.root / f"{kind}-alias.json"
                    os.link(original, alias)
                    linked = list(args)
                    linked[linked.index("--" + kind) + 1] = original
                    refused = subprocess.run([*linked, alias], capture_output=True, cwd=self.root, timeout=30)
                    self.assertNotEqual(refused.returncode, 0)
                    self.assertIn(b"cannot overwrite adapter inputs", refused.stderr)
                    self.assertEqual(original.read_bytes(), (EXAMPLES / original.name).read_bytes())
                    alias.unlink()
                self.assertEqual(snapshot(), before)

    def test_rejects_input_aliases_and_links_to_unrelated_files(self):
        other = self.root / "unrelated.json"
        other.write_bytes(b"untouched")
        for source in (self.report, self.context, other):
            for link in (os.link, os.symlink):
                with self.subTest(source=source.name, link=link.__name__):
                    before = source.read_bytes()
                    link(source, self.output)
                    with self.assertRaises(ContractError):
                        write_candidates(self.report, self.context, self.output, evaluated_at=AT)
                    self.assertEqual(source.read_bytes(), before)
                    self.assertTrue(source.samefile(self.output))
                    self.output.unlink()

    def test_failed_stage_preserves_existing_output_and_removes_partial_file(self):
        self.output.write_bytes(b"previous")
        before = set(self.root.iterdir())
        with patch.object(candidate_output.os, "fsync", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                write_candidates(self.report, self.context, self.output, evaluated_at=AT)
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.assertEqual(set(self.root.iterdir()), before)

    def test_exclusive_capture_preserves_concurrent_result(self):
        link = os.link

        def race(*args, **kwargs):
            self.output.write_bytes(b"other capture")
            return link(*args, **kwargs)

        with patch.object(candidate_output.os, "link", side_effect=race):
            with self.assertRaises(FileExistsError):
                candidate_output.publish(self.output, b"new capture", exclusive=True)
        self.assertEqual(self.output.read_bytes(), b"other capture")
        self.assertFalse(list(self.root.glob(".candidate-*")))

    def test_rechecks_output_after_adapter_returns(self):
        def replace_output(*args, **kwargs):
            os.link(self.report, self.output)
            return {}

        before = self.report.read_bytes()
        with self.assertRaises(ContractError):
            write_candidates(self.report, self.context, self.output, evaluated_at=AT, adapter=replace_output)
        self.assertEqual(self.report.read_bytes(), before)
        self.assertTrue(self.report.samefile(self.output))
