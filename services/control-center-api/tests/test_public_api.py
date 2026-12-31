"""HTTP/contract tests of the public adapter, separate from core validation."""

from __future__ import annotations

import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import httpx

from axiom_control_center.app import create_app
from axiom_control_center.auth_config import AuthSettings
from axiom_control_center.source import CODE_ROOT, INDEXES, SCHEMAS, Settings


REPOSITORY = "joku-dev/ha-CPsWMS"
REPO_URL = f"/api/v1/repositories/{REPOSITORY}"
CONTROL_URL = f"{REPO_URL}/controls/DSCB-L1-REQ-001"
STATUS_DIRECTORIES = (
    "results", "architecture-results", "measured-l1-results", "control-evidence-assurance",
)


def request(app, path: str, method: str = "GET") -> httpx.Response:
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost",
        ) as client:
            return await client.request(method, path)
    return asyncio.run(run())


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value))


class PublicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(Settings(CODE_ROOT), AuthSettings.public())

    def test_real_domain_latest_is_preserved_and_measured_is_report_only(self):
        response = request(self.app, REPO_URL)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        repository = payload["repository"]
        for domain, path in INDEXES.items():
            expected = next(row["latest_result"] for row in read(CODE_ROOT / path)["repositories"]
                            if row["repository_id"] == REPOSITORY)
            actual = dict(repository["official_results"][domain])
            source = actual.pop("source")
            self.assertEqual(actual, expected)
            self.assertEqual(source["sha256"], hashlib.sha256(
                (CODE_ROOT / expected["source_file"]).read_bytes()).hexdigest())
        measured = repository["measured_l1"]
        stored = read(CODE_ROOT / measured["source"]["path"])
        self.assertEqual(measured["controls"], stored["controls"])
        self.assertEqual(measured["run"], stored["run"])
        self.assertEqual(measured["summary"], stored["summary"])
        self.assertEqual(measured["enforcement"], "report-only")
        for key in ("official_compliance_result", "production_approval", "risk_acceptance"):
            self.assertIs(measured[key], False)
        self.assertEqual(len(measured["controls"]), 16)
        self.assertEqual(measured["run"]["attempt"], stored["run"]["attempt"])
        self.assertEqual(payload["meta"]["mode"], "public_snapshot")
        self.assertIs(payload["meta"]["live"], False)
        self.assertIs(payload["meta"]["read_only"], True)

    def test_control_evidence_and_assurance_preserve_exact_context(self):
        response = request(self.app, CONTROL_URL)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        measured = read(CODE_ROOT / payload["assessment"]["source"]["path"])
        control = next(c for c in measured["controls"] if c["control_id"] == "DSCB-L1-REQ-001")
        self.assertEqual(payload["control"], control)
        self.assertEqual(payload["evidence_sources"], [
            {"ref": ref, **measured["sources"][ref]} for ref in control["evidence_refs"]
        ])
        if payload["assurance"] is None:
            # A legitimately newer accepted measurement may not have assurance yet.
            self.assertIsNone(payload["assurance_source"])
            self.assertIsNone(payload["assurance_verified_at"])
        else:
            assurance = read(CODE_ROOT / payload["assurance_source"]["path"])
            self.assertEqual(payload["assurance"], next(
                c for c in assurance["controls"] if c["control_id"] == control["control_id"]))
            self.assertEqual(assurance["run"], payload["assessment"]["run"])
            self.assertEqual(assurance["source_assessment"]["evidence_binding"],
                             payload["assessment"]["evidence_binding"])
            self.assertEqual(payload["assurance_verified_at"], assurance["verified_at"])
            # Historical freshness is copied, never recalculated at HTTP request time.
            self.assertNotEqual(payload["assurance"]["freshness"]["evaluated_at"],
                                payload["meta"]["loaded_at"])
        self.assertTrue(all("url" not in source for source in payload["evidence_sources"]))

    def test_missing_measured_data_is_null_not_pass(self):
        response = request(self.app, "/api/v1/repositories")
        self.assertEqual(response.status_code, 200)
        rows = response.json()["repositories"]
        other = next(row for row in rows if row["repository_id"] == "joku-dev/ai-native-engineering-factory")
        self.assertIsNone(other["measured_l1"])
        self.assertIsNone(other["official_results"]["architecture"])

    def test_no_writes_private_routes_or_file_proxies(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                self.assertEqual(request(self.app, REPO_URL, method).status_code, 405)
        for path in (
            "/api/consumers", "/api/v1/files", "/api/v1/download?path=AGENTS.md",
            "/api/v1/fetch?url=https://example.invalid", "/docs", "/redoc",
            "/api/v1/repositories/unknown/unknown", f"{REPO_URL}/controls/unknown",
            "/api/v1/repositories/%2e%2e/schemas",
        ):
            with self.subTest(path=path):
                self.assertEqual(request(self.app, path).status_code, 404)
        spec = request(self.app, "/api/v1/openapi.json").json()
        data_paths = {path: methods for path, methods in spec["paths"].items()
                      if not path.startswith("/api/v1/auth/")}
        self.assertEqual(len(data_paths), 4)
        self.assertTrue(all(set(methods) == {"get"} for methods in data_paths.values()))
        self.assertEqual(set(spec["paths"]["/api/v1/auth/logout"]), {"post"})


class PublicBundleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for relative in set(INDEXES.values()) | set(SCHEMAS.values()):
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CODE_ROOT / relative, destination)
        for name in STATUS_DIRECTORIES:
            if name in {"measured-l1-results", "control-evidence-assurance"}:
                # Explicit historical fixture: later public intakes cannot change
                # the attempt/assurance scenarios exercised by these mutations.
                folder = self.root / "status" / name / "joku-dev__ha-CPsWMS"
                folder.mkdir(parents=True)
                for attempt in (1, 2):
                    filename = f"run-36997124065-attempt-{attempt}.json"
                    shutil.copyfile(CODE_ROOT / "status" / name / "joku-dev__ha-CPsWMS" / filename,
                                    folder / filename)
            else:
                shutil.copytree(CODE_ROOT / "status" / name, self.root / "status" / name)

    def app(self):
        return create_app(Settings(self.root), AuthSettings.public())

    def measured_path(self):
        return self.root / "status/measured-l1-results/joku-dev__ha-CPsWMS/run-36997124065-attempt-2.json"

    def assurance_path(self):
        return self.root / "status/control-evidence-assurance/joku-dev__ha-CPsWMS/run-36997124065-attempt-2.json"

    def assert_unavailable(self):
        app = self.app()
        for path in ("/api/v1/health", "/api/v1/repositories", CONTROL_URL):
            response = request(app, path)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["detail"]["code"], "public_snapshot_unavailable")
            self.assertNotIn(str(self.root), response.text)

    def test_packaged_data_has_hashes_but_no_unverified_commit_links(self):
        response = request(self.app(), CONTROL_URL)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIsNone(payload["meta"]["source_revision"])
        self.assertIs(payload["meta"]["source_revision_verified"], False)
        for source in (payload["assessment"]["source"], payload["assurance_source"]):
            self.assertIsNone(source["revision"])
            self.assertIsNone(source["url"])
            self.assertEqual(len(source["sha256"]), 64)

    def test_pr_history_does_not_replace_official_latest(self):
        path = self.root / INDEXES["devsecops"]
        data = read(path)
        row = next(row for row in data["repositories"] if row["repository_id"] == REPOSITORY)
        expected = deepcopy(row["latest_result"])
        row["history"].append(dict(expected, generated_at="2099-01-01T00:00:00Z",
                                   pipeline_event="pull_request", branch="diagnostic", status="fail"))
        write(path, data)
        actual = request(self.app(), REPO_URL).json()["repository"]["official_results"]["devsecops"]
        actual.pop("source")
        self.assertEqual(actual, expected)

    def test_tracked_fallback_is_not_official_even_if_history_claims_main_push(self):
        for domain, relative in INDEXES.items():
            path = self.root / relative
            index = read(path)
            row = next(item for item in index["repositories"] if item["repository_id"] == REPOSITORY)
            latest = row["latest_result"]
            source = self.root / latest["source_file"]
            snapshot = read(source)
            snapshot["pipeline"]["event"] = "workflow_dispatch"
            if "pipeline_event" in latest:
                latest["pipeline_event"] = "workflow_dispatch"
            write(source, snapshot)
            write(path, index)
            response = request(self.app(), REPO_URL)
            self.assertEqual(response.status_code, 200)
            result = response.json()["repository"]
            self.assertIsNone(result["official_results"][domain])
            self.assertIsNotNone(result["measured_l1"])

    def test_broken_binding_fails_readiness_instead_of_green_fallback(self):
        path = self.measured_path()
        record = read(path)
        record["sources"]["source/junit.xml"]["sha256"] = "f" * 64
        write(path, record)
        self.assert_unavailable()

    def test_assurance_cannot_bind_to_another_attempt_or_baseline(self):
        path = self.assurance_path()
        record = read(path)
        record["source_assessment"]["source_file"] = (
            "status/measured-l1-results/joku-dev__ha-CPsWMS/run-36997124065-attempt-1.json")
        # Keep the assurance's own stored-content hash coherent to specifically
        # exercise the independent source-binding check.
        from lib.control_evidence_assurance import assurance_binding
        record["assurance_binding"] = assurance_binding(record)
        write(path, record)
        self.assert_unavailable()

    def test_official_result_cannot_be_relabelled_with_another_commit(self):
        path = self.root / INDEXES["devsecops"]
        data = read(path)
        data["repositories"][0]["latest_result"]["commit_id"] = "f" * 40
        write(path, data)
        self.assert_unavailable()

    def test_official_stored_trust_must_satisfy_its_existing_schema(self):
        index = read(self.root / INDEXES["devsecops"])
        latest = next(row["latest_result"] for row in index["repositories"]
                      if row["repository_id"] == REPOSITORY)
        path = self.root / latest["source_file"]
        snapshot = read(path)
        del snapshot["trust"]["model_id"]
        # The compact index projection is unchanged; full Trust schema validation
        # is what detects this malformed stored record.
        write(path, snapshot)
        self.assert_unavailable()

    def test_source_path_escape_is_rejected(self):
        path = self.root / INDEXES["devsecops"]
        data = read(path)
        data["repositories"][0]["latest_result"]["source_file"] = "../../private.json"
        write(path, data)
        self.assert_unavailable()

    def test_symlink_in_public_directory_is_rejected(self):
        path = self.measured_path()
        moved = self.root / "original.json"
        path.rename(moved)
        path.symlink_to(moved)
        self.assert_unavailable()

    def test_unmatched_assurance_is_not_attached_to_selected_latest_measurement(self):
        self.assurance_path().unlink()
        response = request(self.app(), CONTROL_URL)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["assessment"]["run"]["attempt"], 2)
        self.assertIsNone(payload["assurance"])
        self.assertIsNone(payload["assurance_source"])

    def test_newer_attempt_one_without_assurance_is_valid(self):
        measured = read(self.measured_path())
        measured["run"].update(id="99999999999", attempt=1,
                               created_at="2099-01-01T00:00:00Z", updated_at="2099-01-01T00:01:00Z")
        from lib.measured_l1 import binding
        measured["evidence_binding"] = binding(measured)
        path = self.measured_path().parent / "run-99999999999-attempt-1.json"
        write(path, measured)
        response = request(self.app(), CONTROL_URL)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["assessment"]["run"], measured["run"])
        self.assertIsNone(payload["assurance"])
        self.assertIsNone(payload["assurance_source"])

    def test_loaded_snapshot_remains_consistent_until_restart(self):
        app = self.app()
        before = request(app, REPO_URL).json()
        self.measured_path().write_text("invalid JSON after startup")
        self.assertEqual(request(app, REPO_URL).json(), before)
        self.assertEqual(request(app, "/api/v1/health").json()["source_validity"], "validated_at_load")
        self.assert_unavailable()

    def test_schema_failure_is_explicit_unavailable(self):
        path = self.root / INDEXES["architecture"]
        data = read(path)
        del data["repositories"][0]["latest_result"]["trust"]
        write(path, data)
        self.assert_unavailable()

    def test_commit_pins_require_exact_input_bytes_and_ignore_unrelated_files(self):
        if shutil.which("git") is None:
            self.skipTest("git is absent in the explicit Docker bundle")
        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(self.root), *args], stderr=subprocess.DEVNULL,
            ).decode().strip()
        git("init", "-q")
        git("add", "status", "schemas")
        git("-c", "user.name=API Test", "-c", "user.email=api-test@example.invalid",
            "commit", "-qm", "Public fixture")
        revision = git("rev-parse", "HEAD")
        (self.root / "unrelated-local-note.txt").write_text("not an API input")
        payload = request(self.app(), CONTROL_URL).json()
        self.assertEqual(payload["meta"]["source_revision"], revision)
        self.assertIn(f"/blob/{revision}/", payload["assessment"]["source"]["url"])
        # Even a whitespace-only data edit must not be attributed to that commit.
        path = self.root / INDEXES["devsecops"]
        path.write_text(path.read_text() + "\n")
        self.assert_unavailable()


if __name__ == "__main__":
    unittest.main()
