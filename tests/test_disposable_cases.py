"""SYNTHETIC processes and test results. No VM, provider, credentials or deployment."""
import ast
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

from tests import disposable_cases as workers


ROOT = Path(__file__).resolve().parents[1]
VARIABLE = 'AXIOM_TEST_INDEPENDENT_CASES'
FIXTURE = r"""
import os
from pathlib import Path
import unittest
from tests.disposable_cases import load_tests

class Synthetic(unittest.TestCase):
    def run(self, result=None):
        if os.environ["SYNTHETIC_MODE"] == "incomplete" and self.id().endswith("test_probe"):
            result.startTest(self)
            result.stopTest(self)
            return result
        return super().run(result)

    def setUp(self):
        self.log = Path(os.environ["SYNTHETIC_EVENTS"])
        self.event("setup")
        self.addCleanup(self.event, "cleanup")

    def event(self, stage):
        with self.log.open("a") as out:
            out.write(f"{self.id()} {stage} {os.getpid()}\n")

    def test_control(self):
        self.event("body")

    def test_probe(self):
        self.event("body")
        mode = os.environ["SYNTHETIC_MODE"]
        if mode == "crash":
            os._exit(17)
        if mode == "skip":
            self.skipTest("SYNTHETIC skipped")
        if mode == "error":
            raise ValueError("SYNTHETIC error")
        if mode == "cleanup":
            self.addCleanup(self.fail, "SYNTHETIC cleanup")
        with self.subTest(kind=mode):
            self.assertNotEqual(mode, "failure", "SYNTHETIC failure")
"""


class DisposableCasesTests(unittest.TestCase):
    def invoke(self, mode, enabled=True):
        with tempfile.TemporaryDirectory(prefix="SYNTHETIC-cases-") as work:
            folder = Path(work)
            (folder / "test_disposable_probe.py").write_text(FIXTURE)
            log = folder / "events"
            env = dict(os.environ, SYNTHETIC_EVENTS=str(log), SYNTHETIC_MODE=mode,
                       AXIOM_TEST_INDEPENDENT_CASES="1" if enabled else "0")
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover",
                                     "-s", work, "-v"], cwd=ROOT, env=env, text=True,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode == 0, mode == "success", result.stderr)
            self.assertIn("Ran 2 tests", result.stderr)
            if mode not in ("crash", "incomplete"):
                rows = [line.split() for line in log.read_text().splitlines()]
                self.assertEqual(Counter((name, phase) for name, phase, _ in rows), Counter(
                    (f"test_disposable_probe.Synthetic.test_{case}", phase)
                    for case in ("probe", "control") for phase in ("setup", "body", "cleanup")))
            return result.stderr

    def test_serial_and_parallel_each_execute_both_cases_once_with_cleanup(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.assertIn("\nOK\n", self.invoke("success", enabled))

    def test_non_success_or_lost_worker_cannot_be_green(self):
        for mode, expected in (("failure", "SYNTHETIC failure"), ("error", "SYNTHETIC error"),
                               ("cleanup", "SYNTHETIC cleanup"), ("skip", "Expected one completed"),
                               ("incomplete", "Expected one completed"), ("crash", "BrokenProcessPool")):
            with self.subTest(mode=mode):
                output = self.invoke(mode)
                self.assertIn("FAILED", output)
                self.assertIn(expected, output)

    def test_wrong_selection_duplicate_or_wrong_return_cannot_count(self):
        with self.assertRaisesRegex(RuntimeError, "selection differs"):
            workers.run_case("test_SYNTHETIC_does_not_exist.Missing.test_nothing")
        case = self.__class__("test_non_success_or_lost_worker_cannot_be_green")
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            workers.IndependentCases([case, case]).run(unittest.TestResult())
        other = self.__class__("test_serial_and_parallel_each_execute_both_cases_once_with_cleanup")
        with patch.object(workers, "ProcessPoolExecutor") as executor:
            executor.return_value.__enter__.return_value.submit.return_value.result.return_value = "wrong"
            result = workers.IndependentCases([case, other]).run(unittest.TestResult())
            self.assertFalse(result.wasSuccessful())
            self.assertEqual(len(result.errors), 2)

    def test_filtered_discovery_can_leave_an_opted_in_module_empty(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests",
             "-p", "test_native_manual_joined_result.py", "-k", "NoTestHasThisName"],
            cwd=ROOT, env=dict(os.environ, AXIOM_TEST_INDEPENDENT_CASES="1"),
            text=True, capture_output=True, timeout=30)
        # Python 3.12+ uses exit 5 for a completely empty discovery run.
        self.assertIn(result.returncode, (0, 5), result.stderr)
        self.assertIn("Ran 0 tests", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_capacity_runner_imports_fixtures_without_repository_on_path(self):
        script = ROOT / "tests/capacity/run_portable_intake.py"
        with tempfile.TemporaryDirectory(prefix="SYNTHETIC-import-") as work:
            result = subprocess.run([sys.executable, "-I", "-B", str(script), "--help"],
                                    cwd=work, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--repositories", result.stdout)

    def test_only_discovery_with_explicit_opt_in_uses_workers(self):
        suite = unittest.TestSuite([self])
        with patch.dict(os.environ, {VARIABLE: "1"}):
            self.assertIs(workers.load_tests(None, suite, None), suite)
            chosen = workers.load_tests(None, suite, "test*.py")
            self.assertIsInstance(chosen, workers.IndependentCases)
            self.assertEqual(list(workers.cases(chosen)), [self])
        for setting in ("", "0", "true"):
            with patch.dict(os.environ, {VARIABLE: setting}):
                self.assertIs(workers.load_tests(None, suite, "test*.py"), suite)

    def test_disposable_controller_only_requests_workers_for_local_candidate_validation(self):
        controller = ast.parse((ROOT / "tests/integration/run_vm_deployment.py").read_text())
        flags = [ast.literal_eval(value) for node in ast.walk(controller) if isinstance(node, ast.Dict)
                 for key, value in zip(node.keys, node.values)
                 if isinstance(key, ast.Constant) and key.value == "vm_disposable_test_workers"]
        self.assertEqual(flags, [True])
        tasks = yaml.safe_load((ROOT / "infra/ansible/prepare.yml").read_text())
        target, = [task for task in tasks if VARIABLE in task.get("environment", {})]
        self.assertEqual(target["name"], "Validate the prepared candidate using its exact toolchain")
        self.assertIn("subprocess.run(['./scripts/validate_all.sh']", target["ansible.builtin.command"]["argv"][-1])
        self.assertEqual(target["environment"][VARIABLE],
                         "{{ '1' if (vm_disposable_test_workers | default(false)) is sameas true "
                         "and ansible_connection == 'local' else '0' }}")
