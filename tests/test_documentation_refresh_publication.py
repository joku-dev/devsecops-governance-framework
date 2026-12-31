"""Synthetic GitHub responses over real Git trees. No live API or remote writes."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import assess_governance_repository_security as security
import publish_documentation_refresh as publisher


class DocumentationPublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = "fixture/project"
        self.git("init", "-q", "-b", "main")
        for name in publisher.DOCUMENTS:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("before\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic merge")
        self.parent = self.git("rev-parse", "HEAD")
        self.branch = "automation/docs-refresh-pr-42-" + self.parent[:12]
        self.ref = "refs/heads/" + self.branch
        self.base = self.git("write-tree")
        for name in publisher.DOCUMENTS:
            (self.root / name).write_text("Vorschlag für " + name + "\n")
        # Independent expected tree from ordinary staging, then restore the index.
        self.git("add", ".")
        self.tree = self.git("write-tree")
        self.git("read-tree", "HEAD")
        self.commit = self.git("commit-tree", self.tree, "-p", self.parent, "-m", "Draft")
        self.preview = dict(sha=self.commit, tree=dict(sha=self.tree), parents=[dict(sha=self.parent)])
        self.pr = dict(number=75, state="open", draft=True,
                       base=dict(repo=dict(full_name=self.repo), ref="main", sha=self.parent),
                       head=dict(repo=dict(full_name=self.repo), ref=self.branch, sha=self.commit))
        self.existing = []
        self.calls = []
        self.repository = "repos/" + self.repo
        self.lookup = "/pulls?state=open&head=fixture%3Aautomation%2Fdocs-refresh-pr-42-" + self.parent[:12]

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", *args], text=True, cwd=self.root).strip()

    def request(self, method, url, payload=None):
        self.assertTrue(url.startswith(self.repository + "/"))
        path = url[len(self.repository):]
        self.calls.append((method, path, payload))
        if method == "GET":
            responses = {
                self.lookup: self.existing,
                "/git/ref/heads/main": dict(object=dict(sha=self.parent)),
                "/git/matching-refs/heads/" + self.branch: [],
                "/git/commits/" + self.commit: self.preview,
                "/pulls/75": self.pr,
                "/git/ref/heads/" + self.branch: dict(object=dict(sha=self.commit)),
            }
            return deepcopy(responses[path])
        self.assertEqual(method, "POST")
        if path == "/git/trees":
            self.assertEqual(payload["base_tree"], self.base)
            self.assertEqual([x["path"] for x in payload["tree"]], list(publisher.DOCUMENTS))
            for item in payload["tree"]:
                self.assertEqual(item, dict(path=item["path"], mode="100644", type="blob",
                                            content="Vorschlag für " + item["path"] + "\n"))
            return dict(sha=self.tree)
        if path == "/git/commits":
            self.assertEqual(payload["parents"], [self.parent])
            self.assertEqual(payload["tree"], self.tree)
            return deepcopy(self.preview)
        if path == "/git/refs":
            self.assertEqual(payload, dict(ref=self.ref, sha=self.commit))
            return dict(ref=self.ref, object=dict(sha=self.commit))
        if path == "/pulls":
            self.assertEqual(payload["base"], "main")
            self.assertEqual(payload["head"], self.branch)
            self.assertIs(payload["draft"], True)
            return deepcopy(self.pr)
        self.assertIn(path, [f"/actions/workflows/{name}/dispatches" for name in publisher.CHECKS])
        return None

    def publish(self, request=None):
        return publisher.publish(self.root, self.repo, "42", self.parent, "passed",
                                 request=request or self.request)

    def test_create_and_reuse_only_identical_draft_then_dispatch_five_checks(self):
        (self.root / "unrelated.txt").write_text("must not be published")
        for retry in (False, True):
            with self.subTest(retry=retry):
                self.calls.clear()
                self.existing = [self.pr] if retry else []
                self.assertEqual(self.publish(), (75, self.commit))
                writes = [(p, v) for method, p, v in self.calls if method == "POST"]
                self.assertEqual([p for p, _ in writes[:-5]], [] if retry else
                                 ["/git/trees", "/git/commits", "/git/refs", "/pulls"])
                self.assertEqual([p for p, _ in writes[-5:]], [
                    f"/actions/workflows/{name}.yml/dispatches" for name in
                    ("governance-ci", "codeql", "governance-repository-security",
                     "consumer-lifecycle-guard", "dependency-review")])
                self.assertEqual([v for _, v in writes[-5:-1]], [dict(ref=self.branch)] * 4)
                self.assertEqual(writes[-1][1], dict(ref="main", inputs=dict(
                    base_ref="main", head_ref=self.branch)))
                self.assertEqual(self.git("rev-parse", "main"), self.parent)
                self.assertEqual(self.git("write-tree"), self.base)

    def test_refuse_different_parent_tree_draft_branch_repo_or_target(self):
        for key, value in [("draft", False), ("state", "closed"), ("base.ref", "release"),
                           ("base.sha", "0" * 40), ("head.ref", "main"),
                           ("head.repo.full_name", "fork/project"),
                           ("base.repo.full_name", "other/project")]:
            with self.subTest(field=key):
                item = deepcopy(self.pr)
                dest = item
                for field in key.split(".")[:-1]:
                    dest = dest[field]
                dest[key.split(".")[-1]] = value
                self.existing = [item]
                with self.assertRaises(ValueError):
                    self.publish()
        self.existing = [self.pr, self.pr]
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.publish()
        self.existing = [self.pr]
        for field, value in [("tree", dict(sha=self.base)), ("parents", [dict(sha="0" * 40)]),
                             ("sha", self.parent)]:
            with patch.dict(self.preview, {field: value}), self.assertRaises(ValueError):
                self.publish()
        self.assertFalse(any(m == "POST" for m, _, _ in self.calls))

    def test_branch_races_or_orphan_never_overwrite_remote(self):
        def orphan(method, url, payload=None):
            if "/matching-refs/" in url:
                return [dict(ref=self.ref)]
            return self.request(method, url, payload)

        with self.assertRaisesRegex(ValueError, "without an open draft"):
            self.publish(orphan)
        self.assertFalse(any(m == "POST" for m, _, _ in self.calls))

        def race(method, url, payload=None):
            if url.endswith("/git/refs"):
                self.assertEqual(payload, dict(ref=self.ref, sha=self.commit))
                raise subprocess.CalledProcessError(1, ["gh", "api"])
            return self.request(method, url, payload)

        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(race)
        self.assertEqual([p for m, p, _ in self.calls if m == "POST"], ["/git/trees", "/git/commits"])

    def test_stop_dispatch_after_head_changes(self):
        self.existing = [self.pr]

        def moved(method, url, payload=None):
            response = self.request(method, url, payload)
            if url.endswith("/pulls/75") and any(m == "POST" for m, _, _ in self.calls):
                response["head"]["sha"] = self.parent
            return response

        with self.assertRaisesRegex(ValueError, "revision changed"):
            self.publish(moved)
        self.assertEqual([p for m, p, _ in self.calls if m == "POST"],
                         ["/actions/workflows/governance-ci.yml/dispatches"])

    def test_reject_invalid_context_symlinks_and_changed_remote(self):
        for number, merge in [("-1", self.parent), ("42\nmain", self.parent), ("42", "main")]:
            with self.assertRaises(ValueError):
                publisher.publish(self.root, self.repo, number, merge, "passed", request=self.request)
        doc = self.root / publisher.DOCUMENTS[0]
        doc.unlink()
        doc.symlink_to(self.root / publisher.DOCUMENTS[1])
        with self.assertRaisesRegex(ValueError, "regular documentation"):
            self.publish()
        self.assertFalse(self.calls)

    def test_refuse_wrong_provider_tree_or_moved_branch_before_dispatch(self):
        for endpoint in ("/git/trees", "/git/ref/heads/main", "/git/ref/heads/" + self.branch):
            with self.subTest(endpoint=endpoint):
                self.calls.clear()

                def changed(method, url, payload=None):
                    result = self.request(method, url, payload)
                    if url.endswith(endpoint):
                        return dict(sha="0" * 40, object=dict(sha="0" * 40))
                    return result

                with self.assertRaises(ValueError):
                    self.publish(changed)
                self.assertFalse(any("dispatches" in p for _, p, _ in self.calls))


class DocumentationWriterAssessmentTests(unittest.TestCase):
    def test_only_reviewed_workflow_and_writer_bytes_are_recognized(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(security, "ROOT", Path(tmp)):
            root = Path(tmp)
            for name in security.DOCUMENTATION_WRITER:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            workflow = security.DOCUMENTATION_WORKFLOW
            result = security.scan_workflows()
            self.assertEqual(result["operational_review_workflows"], [workflow])
            self.assertEqual(result["direct_main_write_workflows"], [])
            for name in security.DOCUMENTATION_WRITER:
                target = root / name
                with self.subTest(name=name):
                    target.write_text(target.read_text() + "\n# unreviewed change\n")
                    self.assertEqual(security.scan_workflows()["direct_main_write_workflows"], [workflow])
                    shutil.copyfile(ROOT / name, target)
            (root / "scripts/publish_documentation_refresh.py").unlink()
            self.assertEqual(security.scan_workflows()["direct_main_write_workflows"], [workflow])
