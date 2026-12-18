"""Typed projection checks for the three synthetic lifecycle histories."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_governance_repo import validate_lifecycle_index_types


class LifecycleIndexTypeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for ledger in ("synthetic", "synthetic-closure", "synthetic-exceptions"):
            path = Path("governance/lifecycle") / ledger
            shutil.copytree(ROOT / path, self.root / path)
        profile = Path("model/governance/lifecycle/synthetic-grs002-profile.json")
        (self.root / profile).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / profile, self.root / profile)
        (self.root / "status").mkdir()
        self.paths = []
        for name in ("synthetic", "closure", "exception"):
            path = Path("status") / f"governance-lifecycle-{name}-index.json"
            self.paths.append(self.root / path)
            shutil.copyfile(ROOT / path, self.root / path)

    def test_accepts_reordered_equivalent_indexes(self):
        for path in self.paths:
            value = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(reversed(value.items())), separators=(",", ":")))
        errors = []
        validate_lifecycle_index_types(errors, self.root)
        self.assertEqual(errors, [])

    def test_rejects_equal_python_values_with_different_json_types(self):
        first, second, third = [json.loads(p.read_bytes()) for p in self.paths]
        self.assertEqual(first["counts"]["conflicts"], 1)
        first["counts"]["conflicts"] = True
        second["counts"]["transactions"] = float(second["counts"]["transactions"])
        self.assertIs(third["official_state"], False)
        third["official_state"] = 0
        for path, obj in zip(self.paths, (first, second, third)):
            self.assertEqual(obj, json.loads(path.read_bytes()))
            path.write_text(json.dumps(obj))
        errors = []
        validate_lifecycle_index_types(errors, self.root)
        self.assertEqual(errors, [f"{p.name}: JSON types differ from the ledger projection" for p in self.paths])

    def test_rejects_missing_duplicate_and_stale_index(self):
        first, second, third = self.paths
        first.unlink()
        second.write_text('{"official_state":false,' + second.read_text().lstrip()[1:])
        value = json.loads(third.read_bytes())
        value["as_of"] = "2026-09-01T00:00:00Z"
        third.write_text(json.dumps(value))
        errors = []
        validate_lifecycle_index_types(errors, self.root)
        self.assertEqual([e.split(":")[0] for e in errors], [p.name for p in self.paths])
