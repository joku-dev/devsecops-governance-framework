from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from publish_self_security_refresh import (
    ALLOWED_PATHS,
    BRANCH,
    CHECK_WORKFLOWS,
    blocking_api_errors,
    materially_equal,
    publish,
    validate_viewer_projection,
)


def report(observed_at: str, status: str = "findings") -> dict:
    return {
        "observed_at": observed_at,
        "overall_status": status,
        "summary": {"pass": 13, "fail": 3},
        "observation": {"observed_at": observed_at, "repository": {"protected": True}},
    }


class SelfSecurityRefreshPublicationTests(unittest.TestCase):
    def setUp(self):
        outputs = patch.dict(os.environ, {"GITHUB_OUTPUT": "", "GITHUB_STEP_SUMMARY": ""})
        outputs.start()
        self.addCleanup(outputs.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "checkout"
        self.remote = Path(self.temp.name) / "remote.git"
        subprocess.run(["git", "init", "--bare", str(self.remote)], check=True, capture_output=True)
        self.root.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.write_json("generated/reports/governance-repository-security.json", report("2026-09-17T00:00:00Z"))
        self.write("generated/reports/governance-repository-security.md", "old\n")
        self.write_json("generated/viewer/app/data.json", {"security": "old"})
        self.write("model/control.yaml", "normative: unchanged\n")
        self.git("add", ".")
        self.git("commit", "-m", "Baseline")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-u", "origin", "main")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()
        self.calls = []
        self.open_pr = None

    def git(self, *args, check=True):
        return subprocess.run(["git", *args], cwd=self.root, text=True, capture_output=True, check=check)

    def write(self, path, value):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)

    def write_json(self, path, value):
        self.write(path, json.dumps(value, indent=2) + "\n")

    def api(self, method, endpoint, payload=None):
        self.calls.append((method, endpoint, payload))
        if method == "GET":
            return [self.open_pr] if self.open_pr else []
        if method == "POST" and endpoint.endswith("/pulls"):
            self.open_pr = {"number": 7, "html_url": "https://github.com/owner/repo/pull/7"}
            return self.open_pr
        if method == "PATCH":
            return self.open_pr
        return {}

    def publish(self, run_id="123"):
        return publish(
            self.root,
            repository="owner/repo",
            run_id=run_id,
            attempt="1",
            api=self.api,
        )

    def regenerate(self, *, observed_at, status):
        self.write_json("generated/reports/governance-repository-security.json", report(observed_at, status))
        self.write("generated/reports/governance-repository-security.md", f"{status} at {observed_at}\n")
        self.write_json("generated/viewer/app/data.json", {"security": status, "observed_at": observed_at})

    def test_timestamp_only_change_opens_no_pr(self):
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="findings")
        self.assertIsNone(self.publish())
        self.assertEqual([call for call in self.calls if call[0] != "GET"], [])
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").stdout.split()[0], self.base)

    def test_material_change_opens_bounded_pr_and_dispatches_every_required_check(self):
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="pass")
        self.publish()
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").stdout.split()[0], self.base)
        changed = self.git("diff", "--name-only", self.base, "HEAD").stdout.splitlines()
        self.assertEqual(set(changed), ALLOWED_PATHS)
        create = next(call for call in self.calls if call[0] == "POST" and call[1].endswith("/pulls"))
        self.assertEqual(create[2]["head"], BRANCH)
        dispatches = [call for call in self.calls if "/dispatches" in call[1]]
        self.assertEqual(len(dispatches), len(CHECK_WORKFLOWS))
        self.assertEqual(
            CHECK_WORKFLOWS,
            (
                "governance-ci.yml",
                "codeql.yml",
                "governance-repository-security.yml",
                "dependency-review.yml",
                "consumer-lifecycle-guard.yml",
            ),
        )
        dependency = next(call for call in dispatches if "dependency-review.yml" in call[1])
        self.assertEqual(dependency[2]["inputs"], {"base_ref": "main", "head_ref": BRANCH})

    def test_second_material_change_updates_same_pr_without_force_or_main_write(self):
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="pass")
        self.publish("123")
        first_head = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("switch", "main")
        self.regenerate(observed_at="2026-09-19T00:00:00Z", status="findings-again")
        self.publish("124")
        second_head = self.git("rev-parse", "HEAD").stdout.strip()
        self.assertNotEqual(first_head, second_head)
        self.assertEqual(self.git("merge-base", "--is-ancestor", first_head, second_head).returncode, 0)
        self.assertEqual(len([call for call in self.calls if call[1].endswith("/pulls")]), 1)
        self.assertEqual(len([call for call in self.calls if call[0] == "PATCH"]), 1)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").stdout.split()[0], self.base)

    def test_normative_change_is_rejected(self):
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="pass")
        self.write("model/control.yaml", "normative: changed\n")
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            self.publish()

    def test_open_pr_without_remote_branch_fails_closed(self):
        self.open_pr = {"number": 7, "html_url": "https://github.com/owner/repo/pull/7"}
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="pass")
        with self.assertRaisesRegex(ValueError, "no remote branch"):
            self.publish()

    def test_api_errors_fail_closed_before_versioned_publication(self):
        self.regenerate(observed_at="2026-09-18T00:00:00Z", status="pass")
        path = self.root / "generated/reports/governance-repository-security.json"
        current = json.loads(path.read_text())
        current["observation"]["api_errors"] = ["administrative setting unavailable"]
        self.write_json("generated/reports/governance-repository-security.json", current)
        with self.assertRaisesRegex(ValueError, "observation is incomplete"):
            self.publish()
        self.assertFalse(any(call[0] in {"POST", "PATCH"} for call in self.calls))

    def test_legacy_protection_404_requires_confirmed_ruleset_protection(self):
        current = report("2026-09-18T00:00:00Z", "pass")
        current["observation"]["repository"]["branch_protected"] = True
        current["observation"]["api_errors"] = [
            "repos/owner/repo/branches/main/protection: "
            "gh: Branch not protected (HTTP 404)"
        ]
        self.assertEqual(blocking_api_errors(current), [])
        current["observation"]["repository"]["protected"] = False
        current["observation"]["repository"]["branch_protected"] = False
        self.assertEqual(len(blocking_api_errors(current)), 1)

    def test_time_is_the_only_ignored_report_field(self):
        old = report("2026-09-17T00:00:00Z")
        new = report("2026-09-18T00:00:00Z")
        self.assertTrue(materially_equal(old, new))
        new["summary"]["fail"] = 2
        self.assertFalse(materially_equal(old, new))


class SelfSecurityRefreshWorkflowTests(unittest.TestCase):
    def test_refresh_requires_viewer_and_validation_before_publication(self):
        path = ROOT / ".github/workflows/refresh-governance-repository-security.yml"
        job = yaml.load(path.read_text(), Loader=yaml.BaseLoader)["jobs"]["refresh"]
        viewer, validate, publish = job["steps"][-3:]
        self.assertEqual(viewer["run"], "python3 scripts/generate_status_viewer.py")
        self.assertEqual(validate["run"].splitlines(), [
            "python3 scripts/validate_governance_repo.py",
            "python3 -m unittest tests.test_governance_repository_security tests.test_self_security_refresh_publication",
        ])
        self.assertEqual(publish["run"], "python3 scripts/publish_self_security_refresh.py")
        for step in job["steps"]:
            self.assertNotIn("continue-on-error", step)
            self.assertNotIn("if", step)
        self.assertEqual(path.read_text().count("scripts/publish_self_security_refresh.py"), 1)

    def test_refresh_is_trusted_main_only_and_never_merges(self):
        path = ROOT / ".github/workflows/refresh-governance-repository-security.yml"
        text = path.read_text()
        workflow = yaml.load(text, Loader=yaml.BaseLoader)
        self.assertEqual(workflow["jobs"]["refresh"]["if"], "github.ref == 'refs/heads/main'")
        self.assertEqual(workflow["jobs"]["refresh"]["steps"][0]["with"]["ref"], "main")
        self.assertIn("scripts/publish_self_security_refresh.py", text)
        self.assertIn(
            "open-policy-agent/setup-opa@b2b258e089860efaadaaf71bf6e3aecb4a3eeff1",
            text,
        )
        self.assertIn("secrets.GH_SELF_SECURITY_READ_TOKEN || github.token", text)
        self.assertNotIn("secrets.GH_RESULT_INTAKE_TOKEN", text)
        self.assertEqual(
            workflow["jobs"]["refresh"]["steps"][2]["with"]["version"],
            "1.18.2",
        )
        self.assertNotIn("gh pr merge", text)
        self.assertNotIn("git push", text)
        self.assertEqual(workflow["permissions"]["pull-requests"], "write")
        self.assertEqual(workflow["permissions"]["actions"], "write")

    def test_viewer_projection_validation_uses_the_generated_report(self):
        report = {
            "repository_id": "owner/repo",
            "observed_at": "2026-09-18T00:00:00Z",
            "profile_version": "0.3.0",
            "enforcement": "report_only",
            "overall_status": "findings",
            "summary": {"criteria": 1, "pass": 0, "fail": 1},
            "risk_statement": "review required",
            "criteria": [{"id": "GRS-001", "status": "fail"}],
            "next_steps": [],
            "decision_boundary": {"blocks_pull_requests": False},
        }
        projected_keys = (
            "repository_id",
            "observed_at",
            "profile_version",
            "enforcement",
            "overall_status",
            "summary",
            "risk_statement",
            "criteria",
            "next_steps",
            "decision_boundary",
        )
        projection = {key: report[key] for key in projected_keys} | {
            "source_file": "generated/reports/governance-repository-security.json"
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_for_root(
                root,
                "generated/reports/governance-repository-security.json",
                report,
            )
            self.write_for_root(
                root,
                "generated/viewer/app/data.json",
                {"repository_security": projection},
            )
            validate_viewer_projection(root)
            projection["summary"] = {"criteria": 1, "pass": 1, "fail": 0}
            self.write_for_root(
                root,
                "generated/viewer/app/data.json",
                {"repository_security": projection},
            )
            with self.assertRaisesRegex(ValueError, "does not match"):
                validate_viewer_projection(root)

    @staticmethod
    def write_for_root(root, path, value):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value))

    def test_daily_schedule_has_one_writer_and_read_only_assessment_stays_event_driven(self):
        refresh = yaml.load(
            (ROOT / ".github/workflows/refresh-governance-repository-security.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        assessment = yaml.load(
            (ROOT / ".github/workflows/governance-repository-security.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(refresh["on"]["schedule"][0]["cron"], "31 4 * * *")
        self.assertNotIn("schedule", assessment["on"])
        self.assertIn("pull_request", assessment["on"])
        self.assertIn("push", assessment["on"])
        self.assertIn("workflow_dispatch", assessment["on"])

    def test_dependency_review_supports_dispatched_automation_branches(self):
        workflow = yaml.load(
            (ROOT / ".github/workflows/dependency-review.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertIn("workflow_dispatch", workflow["on"])
        steps = workflow["jobs"]["dependency-review"]["steps"]
        detector = next(step for step in steps if step.get("id") == "dependency-scope")
        self.assertIn("resolve_commit()", detector["run"])
        self.assertIn("refs/remotes/origin/$input_ref", detector["run"])
        self.assertIn('git diff --quiet "$BASE_COMMIT" "$HEAD_COMMIT"', detector["run"])
        action = next(
            step for step in steps
            if "actions/dependency-review-action@" in step.get("uses", "")
        )
        self.assertEqual(
            action["if"], "steps.dependency-scope.outputs.changed == 'true'"
        )
        self.assertIn("inputs.base_ref", detector["env"]["BASE_REF"])
        self.assertEqual(action["with"]["base-ref"], "${{ steps.dependency-scope.outputs.base_sha }}")
        self.assertIn("inputs.head_ref", detector["env"]["HEAD_REF"])
        self.assertEqual(action["with"]["head-ref"], "${{ steps.dependency-scope.outputs.head_sha }}")

    def test_documentation_refresh_exposes_token_only_to_isolated_publisher(self):
        workflow = yaml.load(
            (ROOT / ".github/workflows/documentation-refresh.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        steps = workflow["jobs"]["prepare-documentation-pr"]["steps"]
        publisher = steps[-1]
        self.assertEqual(publisher["run"].strip(), "python3 -I scripts/publish_documentation_refresh.py")
        self.assertEqual(steps[0]["with"]["persist-credentials"], "false")
        self.assertEqual(steps[0]["with"]["ref"], "main")
        self.assertFalse(any("git push" in step.get("run", "") for step in steps))
        self.assertEqual([step for step in steps if "GH_TOKEN" in step.get("env", {})], [publisher])

    def test_codeql_can_read_private_repository_workflow_metadata(self):
        workflow = yaml.load(
            (ROOT / ".github/workflows/codeql.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(workflow["permissions"]["actions"], "read")
        self.assertEqual(workflow["permissions"]["contents"], "read")
        self.assertEqual(workflow["permissions"]["security-events"], "write")


if __name__ == "__main__":
    unittest.main()
