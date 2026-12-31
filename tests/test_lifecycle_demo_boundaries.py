"""Only synthetic histories and disposable output paths."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.governance_lifecycle.contracts import ContractError
from run_governance_lifecycle_closure_demo import run_closure_demo
from run_governance_lifecycle_exception_demo import run_exception_demo
import validate_governance_lifecycle_contracts as contracts
from validate_governance_lifecycle_ledger import validate_exceptions, validate_pilot


class DemoBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_conflicting_outputs_fail_before_either_history_starts(self):
        ledger = self.root / "ledger"
        index = self.root / "result"
        report = self.root / "report"
        for demo in (run_closure_demo, run_exception_demo):
            for target in (index, index / "nested", ledger / "report"):
                with self.subTest(demo=demo.__name__, target=target):
                    with self.assertRaises(ContractError):
                        demo(ledger, index, target)
                    self.assertFalse(ledger.exists())
                    self.assertFalse(index.exists())
            index.write_bytes(b"untouched")
            for link in (os.link, os.symlink):
                link(index, report)
                with self.assertRaises(ContractError):
                    demo(ledger, index, report)
                self.assertFalse(ledger.exists())
                self.assertEqual(index.read_bytes(), b"untouched")
                report.unlink()
            index.unlink()

    def test_case_and_unicode_aliases_fail_before_writing(self):
        ledger = self.root / "History"
        index = self.root / "résult.json"
        for target in (self.root / "RÉSULT.JSON", self.root / "re\u0301sult.json",
                       self.root / "history" / "report.md", self.root / "RÉsult.json" / "report"):
            with self.subTest(target=target):
                with self.assertRaises(ContractError):
                    run_exception_demo(ledger, index, target)
                self.assertEqual(list(self.root.iterdir()), [])
        index.write_bytes(b"untouched")
        with self.assertRaises(ContractError):
            run_closure_demo(ledger, index, self.root / "RÉSULT.JSON")
        self.assertEqual(index.read_bytes(), b"untouched")
        self.assertFalse(ledger.exists())

    def test_contract_reader_refuses_duplicate_members_before_projection(self):
        model = Path("model/governance/lifecycle/synthetic-grs002-profile.json")
        (self.root / model).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / model, self.root / model)
        examples = self.root / "docs/examples/governance-lifecycle"
        examples.mkdir(parents=True)
        (examples / "duplicate.json").write_text('{"record_id":"first","record_id":"second"}')
        with patch.object(contracts, "ROOT", self.root):
            with self.assertRaisesRegex(ContractError, "Duplicate JSON member"):
                contracts.load_examples()

    def test_replay_validates_both_reports_and_rejects_modified_views(self):
        for suffix, key, report, validate in (
            ("closure", "closure", "pilot", validate_pilot),
            ("exceptions", "exception", "exceptions", validate_exceptions),
        ):
            with self.subTest(scenario=suffix):
                root = self.root / suffix
                ledger = Path("governance/lifecycle/synthetic-" + suffix)
                shutil.copytree(ROOT / ledger, root / ledger)
                view = Path(f"generated/reports/governance-lifecycle-{report}.md")
                for path in (Path("model/governance/lifecycle/synthetic-grs002-profile.json"),
                             Path(f"status/governance-lifecycle-{key}-index.json"), view):
                    (root / path).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / path, root / path)
                self.assertTrue(validate(root)["findings"])
                with (root / view).open("a") as out:
                    out.write("changed")
                with self.assertRaisesRegex(ContractError, "report differs"):
                    validate(root)
