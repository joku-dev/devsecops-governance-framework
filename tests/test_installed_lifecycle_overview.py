"""Synthetic installation layout. Signed-package qualification is a separate run."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CUT = "2026-09-14T00:10:00Z"
OVERVIEW = "status/governance-lifecycle-overview.json"
REPORT = "generated/reports/governance-lifecycle-overview.md"
VIEWER = "generated/viewer/governance-lifecycle-viewer.html"


def snapshot(folder):
    return {p.relative_to(folder): sha256(p.read_bytes()).digest()
            for p in folder.rglob("*") if p.is_file()}


class InstalledOverviewTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="SYNTHETIC-overview-")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name).resolve()
        self.install = self.work / "installation"
        self.temp = self.work / "temp"
        self.temp.mkdir()
        for pattern in (
            "scripts/lib/governance_lifecycle/*.py", "scripts/lib/result_ledger.py",
            "scripts/*governance_lifecycle*.py", "scripts/templates/governance-lifecycle-viewer.html",
            "schemas/governance-lifecycle-*.schema.json", "schemas/evidence-trust-record.schema.json",
            "schemas/governance-repository-security-report.schema.json", "schemas/waiver.schema.json",
            "tests/fixtures/governance-lifecycle/resources/*.json", "tests/fixtures/governance-lifecycle/clg02-index.json",
            "docs/examples/governance-lifecycle/observation-fail.json",
            "model/governance/lifecycle/synthetic-*-profile.json", OVERVIEW, REPORT,
        ):
            for original in ROOT.glob(pattern):
                target = self.install / original.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, target)
        self.marker = self.install / ".axiom-package-manifest.json"
        self.marker.write_text('{"synthetic_fixture":true}')
        self.index = self.work / "overview.json"
        self.report = self.work / "report.md"
        self.viewer = self.work / "readonly.html"

    def invoke(self, command, *args, error=None):
        before = snapshot(self.install)
        script = self.install / "scripts" / f"generate_governance_lifecycle_{command}.py"
        result = subprocess.run([sys.executable, "-I", script, *args], cwd=self.work, timeout=60,
                                capture_output=True, text=True, env={**os.environ, "TMPDIR": str(self.temp)})
        self.assertEqual(snapshot(self.install), before)
        self.assertEqual(list(self.temp.iterdir()), [])
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def overview(self, cutoff=CUT, error=None):
        self.invoke("overview", "--as-of", cutoff, "--output", self.index, "--report", self.report, error=error)

    def test_isolated_overview_reproduces_three_separate_report_only_scenarios(self):
        self.overview()
        self.assertEqual(self.index.read_bytes(), (ROOT / OVERVIEW).read_bytes())
        self.assertEqual(self.report.read_bytes(), (ROOT / REPORT).read_bytes())
        data = json.loads(self.index.read_bytes())
        self.assertFalse(data["official_state"])
        self.assertEqual(data["enforcement"], "report_only")
        self.assertEqual([x["metrics"]["records"]["transactions"] for x in data["scenarios"]], [9, 9, 9])

    def test_earlier_cutoff_projects_history_instead_of_copying_the_snapshot(self):
        self.overview("2026-09-13T09:00:00Z")
        data = json.loads(self.index.read_bytes())
        self.assertEqual(data["as_of"], "2026-09-13T09:00:00Z")
        self.assertEqual([x["events"] for x in data["scenarios"]], [[], [], []])

    def test_viewer_is_rendered_from_verified_scenarios_without_an_installed_html_copy(self):
        self.assertFalse((self.install / VIEWER).exists())
        self.invoke("viewer", "--output", self.viewer)
        self.assertEqual(self.viewer.read_bytes(), (ROOT / VIEWER).read_bytes())

    def test_no_default_output_or_link_can_change_the_installation(self):
        self.invoke("overview", "--as-of", CUT, error="outside the signed installation")
        self.invoke("viewer", error="outside the signed installation")
        self.viewer.symlink_to(self.install / OVERVIEW)
        self.invoke("viewer", "--output", self.viewer, error="without aliases")
        os.link(self.install / REPORT, self.report)
        self.overview(error="without aliases")
        self.assertFalse(self.index.exists())

    def test_mixed_history_and_missing_checkout_never_trigger_reconstruction(self):
        history = self.install / "governance/lifecycle"
        history.mkdir(parents=True)
        self.overview(error="history-free package")
        self.invoke("viewer", "--output", self.viewer, error="history-free package")
        self.marker.unlink()
        self.overview(error="scenario ledger is missing")
        self.invoke("viewer", "--output", self.viewer, error="scenario ledger is missing")
        self.assertFalse(self.viewer.exists())
        self.assertFalse(self.index.exists())

    def test_changed_projection_blocks_earlier_export_and_preserves_destinations(self):
        path = self.install / OVERVIEW
        data = json.loads(path.read_bytes())
        data["official_state"] = 0
        path.write_text(json.dumps(data))
        self.index.write_bytes(b"untouched")
        self.report.write_bytes(b"untouched")
        self.overview("2026-09-13T09:00:00Z", error="overview differs")
        self.assertEqual(self.index.read_bytes(), b"untouched")
        self.assertEqual(self.report.read_bytes(), b"untouched")

    def test_missing_demo_input_preserves_viewer_and_cleans_up(self):
        (self.install / "schemas/waiver.schema.json").unlink()
        self.viewer.write_bytes(b"untouched")
        self.invoke("viewer", "--output", self.viewer, error="waiver.schema.json")
        self.assertEqual(self.viewer.read_bytes(), b"untouched")

    def test_identical_export_names_are_rejected_before_projection(self):
        self.report = self.index.with_name("OVERVIEW.JSON")
        self.overview(error="must be separate")
        self.assertFalse(self.index.exists())
        self.assertFalse(self.report.exists())

    def test_stale_report_stops_viewer_before_writing(self):
        (self.install / REPORT).write_text("stale")
        self.viewer.write_bytes(b"untouched")
        self.invoke("viewer", "--output", self.viewer, error="overview report differs")
        self.assertEqual(self.viewer.read_bytes(), b"untouched")


# Only disposable deployment qualification opts into independent processes.
if __name__ != "__main__":
    from tests.disposable_cases import load_tests
