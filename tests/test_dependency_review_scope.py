"""Execute the CI-006 detector against local synthetic commits, without GitHub."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class DependencyReviewScopeTests(unittest.TestCase):
    def setUp(self):
        workflow = yaml.load(
            (ROOT / ".github/workflows/dependency-review.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        steps = workflow["jobs"]["dependency-review"]["steps"]
        self.script = next(step["run"] for step in steps if step.get("id") == "dependency-scope")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name) / "repo"
        self.repo.mkdir()
        self.output = self.repo.parent / "output"
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": folder.name,
            "TMPDIR": folder.name,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GITHUB_OUTPUT": str(self.output),
        }
        self.git("init", "--template=", "-q")
        self.git("config", "user.name", "SYNTHETIC CI")
        self.git("config", "user.email", "test@example.invalid")
        self.base = self.commit("README.md")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True
        ).strip()

    def commit(self, name):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("SYNTHETIC\n")
        self.git("add", "--", name)
        self.git("commit", "-qm", "SYNTHETIC fixture")
        return self.git("rev-parse", "HEAD")

    def detect(self, base, head, *, success=True):
        self.output.write_text("")
        result = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", self.script],
            cwd=self.repo,
            env=dict(self.env, BASE_REF=base, HEAD_REF=head),
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return self.output.read_text().splitlines()

    def test_lockfile_alone_requires_review_on_addition_and_deletion(self):
        for name in ("requirements-validation.lock", "services/control-center-api/requirements-runtime.lock",
                     "doc-as-code/requirements.lock"):
            with self.subTest(path=name):
                before = self.git("rev-parse", "HEAD")
                after = self.commit(name)
                for base, head in ((before, after), (after, before)):
                    self.assertEqual(self.detect(base, head), [
                        "changed=true", f"base_sha={base}", f"head_sha={head}",
                    ])

    def test_remote_branch_selection_retains_the_exact_compared_commits(self):
        head = self.commit("requirements.txt")
        self.git("update-ref", "refs/remotes/origin/automation/topic", head)
        outputs = self.detect(self.base, "automation/topic")
        self.git("update-ref", "refs/remotes/origin/automation/topic", self.base)
        self.assertEqual(outputs, ["changed=true", f"base_sha={self.base}", f"head_sha={head}"])

    def test_documentation_only_skips_review_and_unresolved_refs_fail_closed(self):
        doc = self.commit("docs/requirements.lock.md")
        self.assertEqual(self.detect(self.base, doc), ["changed=false"])
        for base, head in (("missing", doc), (self.base, "missing")):
            with self.subTest(base=base, head=head):
                self.assertEqual(self.detect(base, head, success=False), [])
