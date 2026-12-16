"""Synthetic GitHub responses only. No account, network or personal approval."""
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lib.governance_lifecycle import ha_github as gh
from lib.governance_lifecycle.adapter import json_bytes
from lib.governance_lifecycle.contracts import ContractError, validate_record
from prepare_lifecycle_architecture_candidates import prepare_ha


class DirectCheckoutTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "diagnostic.json"
        self.commit = "1" * 40
        self.workflow = b"SYNTHETIC direct checkout"
        pin = patch.object(gh, "WORKFLOW_SHA256", sha256(self.workflow).hexdigest())
        pin.start()
        self.addCleanup(pin.stop)
        self.at = "2026-12-16T10:00:00Z"
        repo = {"id": gh.REPOSITORY_ID, "full_name": gh.REPOSITORY}
        self.run = dict(id=11, run_attempt=1, head_sha=self.commit, head_branch="main", event="push",
                        status="completed", conclusion="success", run_started_at=self.at, updated_at=self.at,
                        workflow_id=gh.WORKFLOW_ID, name=gh.NAME, path=gh.WORKFLOW,
                        referenced_workflows=[], repository=repo, head_repository=dict(repo))
        self.job = dict(id=22, head_sha=self.commit, head_branch="main", run_id=11, run_attempt=1,
                        name=gh.NAME, status="completed", conclusion="success", started_at=self.at,
                        completed_at=self.at, steps=[dict(name=name, conclusion="success", started_at=self.at, completed_at=self.at) for name in (
                            "Checkout application repository", "Checkout governance repository",
                            "Collect architecture governance input", "Generate architecture governance report",
                            "Upload architecture governance evidence")])
        self.artifact = dict(id=33, name=gh.ARTIFACT, created_at=self.at, expires_at="2026-12-17T10:00:00Z",
                             expired=False, workflow_run=dict(id=11, repository_id=repo["id"],
                             head_repository_id=repo["id"], head_sha=self.commit, head_branch="main"))
        self.report = json.loads((ROOT / "docs/examples/lifecycle-candidates/architecture-report.json").read_bytes())
        self.report["target"].update(release_id=self.commit)
        fields = {k + "_evidence": {"exists": True} for k in (
            "compatibility", "security", "deployment", "runtime", "review", "exception", "feedback")}
        self.data = dict(release_candidate=True, target_repository=dict(self.report["target"]),
                         architecture=dict(**fields, exceptions=[], solution_baseline={"exists": True},
                         release_compatibility_declaration=dict(exists=True, baseline_version="synthetic", approved=True),
                         marker_assessments=[dict(id=k, score=4) for k in ("B5", "P11")]))
        self.root = "repos/" + gh.REPOSITORY
        self.base = "repos/" + gh.GOVERNANCE
        self.path = self.root + "/actions/runs/11"
        self.urls = {
            self.root + "/branches/main": {"commit": {"sha": self.commit}},
            self.path: self.run,
            self.path + "/jobs?per_page=100": {"total_count": 1, "jobs": [self.job]},
            self.path + "/artifacts?per_page=100": {"total_count": 1, "artifacts": [self.artifact]},
            self.root + "/contents/" + gh.WORKFLOW + "?ref=" + self.commit: self.workflow,
            self.base + "/git/ref/tags/" + gh.TAG: {"ref": "refs/tags/" + gh.TAG,
                                                     "object": {"type": "tag", "sha": gh.TAG_OBJECT}},
            self.base + "/git/tags/" + gh.TAG_OBJECT: {"sha": gh.TAG_OBJECT, "tag": gh.TAG,
                                                      "object": {"type": "commit", "sha": gh.REVISION}},
        }
        self.calls = []
        self.pack()

    def pack(self, extra=None):
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("architecture-release-input.json", json_bytes(self.data))
            archive.writestr("architecture-governance-report.json", json_bytes(self.report))
            archive.writestr("architecture-governance-report.md", b"SYNTHETIC")
            if extra:
                archive.writestr(extra, b"extra")
        raw = data.getvalue()
        digest = sha256(raw).hexdigest()
        self.artifact.update(size_in_bytes=len(raw), digest="sha256:" + digest)
        self.urls[self.root + "/actions/artifacts/33/zip"] = raw
        lines = ["SYNTHETIC confidential log", "Syncing repository: " + gh.REPOSITORY,
                 "[command]/usr/bin/git log -1 --format=%H", self.commit,
                 "Syncing repository: " + gh.GOVERNANCE, "[command]/usr/bin/git log -1 --format=%H", gh.REVISION,
                 "SHA256 digest of uploaded artifact zip is " + digest,
                 "Artifact architecture-governance-evidence.zip successfully finalized. Artifact ID 33",
                 f"Artifact download URL: https://github.com/{gh.REPOSITORY}/actions/runs/11/artifacts/33"]
        self.log = self.root + "/actions/jobs/22/logs"
        self.urls[self.log] = "".join(self.at + " " + line + "\n" for line in lines).encode()

    def fetch(self, path, *, raw=False):
        self.assertEqual(raw, "/contents/" in path)
        self.calls.append(path)
        v = self.urls[path]
        return v if isinstance(v, bytes) else json_bytes(v)

    def verify(self, **kw):
        return prepare_ha(11, self.output, fetch=kw.get("fetch", self.fetch), clock=lambda: self.at)

    def test_synthetic_archive_preserves_findings_and_never_grants_authority(self):
        result = self.verify()
        self.assertEqual(set(self.calls), set(self.urls))
        self.assertEqual(result["counts"]["findings"], 2)
        self.assertTrue(result["source"]["context"]["synthetic"])
        value = json.loads(self.output.read_bytes())
        self.assertEqual(value["diagnostic"], result)
        self.assertNotIn(b"confidential log", self.output.read_bytes())
        for data in (value, result):
            self.assertEqual((data["trust_status"], data["acceptance_status"], data["enforcement"],
                              data["official_state"]), ("unverified", "not_evaluated", "report_only", False))
            with self.assertRaises(ContractError):
                validate_record(data)
        with self.assertRaises(FileExistsError):
            self.verify()
        self.assertEqual(json.loads(self.output.read_bytes()), value)

    def test_rejects_foreign_or_incomplete_producer_and_artifact(self):
        cases = [(self.run["head_repository"], "id", 1), (self.run, "run_attempt", True),
                 (self.run, "event", "pull_request"), (self.run, "referenced_workflows", [{}]),
                 (self.run, "workflow_id", 99), (self.job, "run_attempt", 2),
                 (self.job["steps"][1], "conclusion", "skipped"), (self.job, "run_id", 18),
                 (self.artifact["workflow_run"], "head_sha", "2" * 40),
                 (self.artifact, "created_at", "2026-12-16T09:00:00Z"),
                 (self.artifact, "expired", True), (self.artifact, "expires_at", self.at),
                 (self.artifact, "digest", "sha256:" + "0" * 64),
                 (self.urls[self.path + "/artifacts?per_page=100"], "total_count", 2),
                 (self.urls[self.base + "/git/tags/" + gh.TAG_OBJECT]["object"], "sha", self.commit),
                 (self.urls, self.root + "/contents/" + gh.WORKFLOW + "?ref=" + self.commit, b"changed")]
        for row, key, bad in cases:
            with self.subTest(key=key), patch.dict(row, {key: bad}), self.assertRaises(ContractError):
                self.verify()
            self.assertFalse(self.output.exists())

    def test_rejects_changed_provider_pages_at_readback(self):
        for key in (self.path, self.path + "/jobs?per_page=100", self.path + "/artifacts?per_page=100",
                    self.root + "/branches/main"):
            self.calls.clear()

            def change(path, **kw):
                raw = self.fetch(path, **kw)
                return raw.replace(self.commit.encode(), b"2" * 40) if path == key and self.calls.count(key) == 2 else raw

            with self.subTest(key=key), self.assertRaisesRegex(ContractError, "changed during"):
                self.verify(fetch=change)
            self.assertFalse(self.output.exists())

    def test_rejects_ambiguous_or_mismatched_log(self):
        raw = self.urls[self.log]
        for changed in (raw * 2, raw.replace(gh.REVISION.encode(), b"f" * 40),
                        raw.replace(b"Artifact ID 33", b"Artifact ID 34"), raw.replace(b"/runs/11/", b"/runs/12/")):
            with patch.dict(self.urls, {self.log: changed}), self.assertRaises(ContractError):
                self.verify()
            self.assertFalse(self.output.exists())

    def test_rejects_wrong_input_extra_member_and_opa_conflict(self):
        self.pack("extra.txt")
        with self.assertRaisesRegex(ContractError, "inventory"):
            self.verify()
        with patch.dict(self.data["target_repository"], {"release_id": "2" * 40}):
            self.pack()
            with self.assertRaisesRegex(ContractError, "target"):
                self.verify()
        self.data["architecture"]["runtime_evidence"]["exists"] = False
        self.pack()
        with self.assertRaisesRegex(ContractError, "OPA decision"):
            self.verify()
        self.assertFalse(self.output.exists())

    def test_no_output_on_interruption_or_forbidden_destination(self):
        def interrupt(path, **kw):
            if path == self.log:
                raise TimeoutError()
            return self.fetch(path, **kw)

        with self.assertRaises(TimeoutError):
            self.verify(fetch=interrupt)
        self.assertFalse(self.output.exists())
        self.output = ROOT / "status/forbidden-ha-diagnostic.json"
        with self.assertRaisesRegex(ContractError, "diagnostic output"):
            self.verify()
        self.assertFalse(self.output.exists())

    def test_gh_reader_limits_and_reaps_real_subprocesses(self):
        popen = subprocess.Popen
        children = []

        def start(command, **kwargs):
            self.assertEqual(command, ["gh", "api", "--hostname", "github.com", "--method", "GET",
                                       "repos/synthetic/test", "-H", "Accept: application/vnd.github.raw+json"])
            child = popen([sys.executable, "-I", "-B", "-c", script], **kwargs)
            children.append(child)
            return child

        with patch.object(gh, "MAX_BYTES", 32), patch.object(gh.subprocess, "Popen", side_effect=start):
            script = "import os; os.write(1, b'x' * 32)"
            self.assertEqual(gh.github_get("repos/synthetic/test", raw=True), b"x" * 32)
            for script, error, timeout in [
                ("import os,time; os.write(1, b'x' * 33); time.sleep(20)", ContractError, 5),
                ("import time; time.sleep(20)", TimeoutError, 0.3),
                ("import os,time; os.close(1); time.sleep(20)", TimeoutError, 0.3),
                ("import os; os.write(1, b'partial'); raise SystemExit(1)", ContractError, 5),
            ]:
                with self.subTest(script=script), self.assertRaises(error):
                    gh.github_get("repos/synthetic/test", raw=True, timeout=timeout)
                self.assertIsNotNone(children[-1].returncode)
                self.assertTrue(children[-1].stdout.closed)
        self.assertEqual(len(children), 5)

    def test_cli_rejects_mixed_authority_before_network(self):
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/prepare_lifecycle_architecture_candidates.py"),
                               "--ha-github-run", "11", "--context", "invented.json", "--output", str(self.output)],
                              capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"derives context", proc.stderr)
        self.assertFalse(self.output.exists())
