"""Synthetic local feedback, validation references and normative drift probes."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ci import axiom_preview as preview
from ci import axiom_test_plan as ci
from lib.axiom_measurements.core_scope import core_baseline, verify_core


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        for path in preview.SCM_CONTEXT:
            p = self.root / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("before")
        self.base = self.tree()
        (self.root / preview.READER).write_text("after")
        self.target = self.tree()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def tree(self):
        self.git("add", ".")
        return self.git("write-tree")

    def test_t01_t02_focused_and_deterministic(self):
        args = self.root, self.base, self.target, self.base
        result = preview.preview(*args)
        self.assertEqual(preview.preview(*args), result)
        self.assertFalse(result["gate_credit"])
        self.assertIn(preview.SCM_CHECK, result["slice"]["feedback"])
        self.assertFalse(result["slice"]["fallback"])
        self.assertTrue(result["qualification"]["full_matrix"])
        for path in ("docs/operations/agents/efficient-workflow.md", "apps/control-center/src/App.tsx"):
            plan = preview.describe([("M", path, "100644", "100644")])
            self.assertFalse(plan["fallback"])
            self.assertEqual(plan["current_selector"], ci.selection([("M", path)]))
        (self.root / "scripts/axiom_runtime.py").chmod(0o755)
        self.assertTrue(preview.preview(*args)["slice"]["fallback"])
        self.assertTrue(preview.bound(self.root, self.tree(), "scripts/axiom_runtime.py"))
        (self.root / "scripts/axiom_runtime.py").chmod(0o644)
        (self.root / preview.READER).write_text("uncommitted")
        self.assertTrue(preview.preview(*args)["slice"]["shadow"]["full_matrix"])

    def test_t03_t04_ambiguity_expands(self):
        for path in ("schemas/axiom-report.json", "policies/opa/a.rego", "scripts/lib/private_credentials.py",
                     "tests/axiom_runtime/helper.py", "apps/control-center/package-lock.json",
                     ".github/workflows/axiom-runtime.yml", "scripts/package_axiom_runtime.py", "infra/service",
                     "scripts/lib/axiom_runtime/providers.py", "new/unknown"):
            result = preview.describe([("M", path, "100644", "100644")])
            self.assertTrue(result["fallback"], path)
            self.assertTrue(result["shadow"]["full_matrix"])
        for status in ("D", "R100", "T"):
            self.assertTrue(preview.describe([(status, preview.READER, "100644", "100644")])["fallback"])
        for target in (self.base, "--output=file", "0"*40):
            self.assertTrue(preview.preview(self.root, self.base, target, self.base)["slice"]["fallback"])
        (self.root / preview.READER).rename(self.root / "other")
        self.assertTrue(preview.preview(self.root, self.base, self.tree(), self.base)["slice"]["fallback"])

    def test_t05_t12_ci_unchanged_and_no_outputs(self):
        output = self.root / "output"
        env = dict(os.environ, GITHUB_OUTPUT=str(output), GITHUB_EVENT_NAME="pull_request", PR_BASE_SHA=self.base)
        # Compare the real selector before and after the separate preview.
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "synthetic fixture")
        def plan():
            return subprocess.check_output([sys.executable, "-B", ci.__file__, "plan", "--family", "runtime"],
                                           cwd=self.root, env=env)
        old = plan()
        data = output.read_bytes()
        result = subprocess.check_output([sys.executable, "-B", preview.__file__, "--start", self.base,
                                          "--target", self.target, "--pr-base", self.base], cwd=self.root, env=env)
        self.assertFalse(json.loads(result)["gate_credit"])
        self.assertEqual(output.read_bytes(), data)
        self.assertEqual(plan(), old)

    def test_t06_t07_sharing_is_not_execution_or_authority(self):
        log = self.root / "checks.log"
        log.write_text("...\nRan 3 tests in 0.1s\n\nOK\n")
        inputs = dict.fromkeys(("files_modes", "dependencies", "install", "tools", "platform",
                                "configuration", "preconditions", "test_inputs"), "b"*64)
        inputs.update(revision="c"*40, tree=self.target, scope="component", argv=["python", "-m", "unittest"],
                      kind="local_validation", required_checks=["focus"])
        record = dict(identity=deepcopy(inputs), log=str(log), sha256=hashlib.sha256(log.read_bytes()).hexdigest(),
                      exit=0, tests=3, skips=0, at=datetime.now(timezone.utc).isoformat())
        def check(value, expected=inputs, fresh=False):
            return preview.reference(value, expected, impact="identical inputs inspected", fresh_required=fresh)
        good = check(record)
        self.assertEqual(good["action"], "reference_original_only")
        self.assertFalse(good["gate_credit"])
        self.assertEqual(good["original"], record)
        self.assertEqual(check(record, fresh=True)["action"], "recheck")
        for key in inputs:
            other = deepcopy(inputs)
            other[key] = ["focus", "more"] if key == "required_checks" else "d"*64
            self.assertEqual(check(record, other)["action"], "recheck", key)
        for override in (dict(exit=1), dict(skips=1), dict(at=None), dict(at="unknown"), dict(log=None), dict(tests=2)):
            self.assertEqual(check(dict(record, **override))["action"], "recheck")
        log.write_text("failed")
        self.assertEqual(check(record)["action"], "recheck")
        log.unlink()
        self.assertEqual(check(record)["action"], "recheck")

    def test_t08_t09_definition_separate_from_results(self):
        definition = core_baseline(ROOT)
        for keys in (("outcomes", 0, "weight"), ("outcomes", 0, "criteria", 0, "description"),
                     ("gates", 0, "criterion_specs", 0, "in_profiles"),
                     ("scope_decision", "deferred_entrypoints")):
            other = deepcopy(definition)
            part = other
            for key in keys[:-1]:
                part = part[key]
            self.assertIn(keys[-1], part)
            part[keys[-1]] = None
            with self.assertRaises(ValueError):
                verify_core(other)
        verify_core(definition)
