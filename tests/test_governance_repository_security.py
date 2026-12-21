from pathlib import Path
import copy
import json
import subprocess
import sys
import unittest
from unittest.mock import patch
import tempfile

import yaml
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from assess_governance_repository_security import (
    active_rulesets,
    assess,
    gh_api,
    render_markdown,
    scan_workflows,
)


class GovernanceRepositorySecurityTests(unittest.TestCase):
    def test_api_error_identifies_the_failed_endpoint(self):
        result = subprocess.CompletedProcess(
            ["gh", "api"], 1, stdout="", stderr="gh: forbidden (HTTP 403)"
        )
        with patch("assess_governance_repository_security.run", return_value=result):
            self.assertEqual(
                gh_api("repos/owner/repo/actions/permissions"),
                (
                    None,
                    "repos/owner/repo/actions/permissions: gh: forbidden (HTTP 403)",
                ),
            )

    def test_only_rules_applicable_to_main_are_observed(self):
        with patch("assess_governance_repository_security.gh_api", return_value=([], None)) as api:
            self.assertEqual(active_rulesets("owner/repo"), ([], []))
            api.assert_called_once_with("repos/owner/repo/rules/branches/main")
        rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}]
        with patch("assess_governance_repository_security.gh_api", return_value=(rules, None)):
            self.assertEqual(active_rulesets("owner/repo"), ([{"rules": rules}], []))
        with patch("assess_governance_repository_security.gh_api", return_value=(None, "denied")):
            self.assertEqual(active_rulesets("owner/repo"), ([], ["denied"]))

    def test_unknown_write_capability_is_not_assumed_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workflows = root / ".github/workflows"
            workflows.mkdir(parents=True)
            (workflows / "unknown.yml").write_text("permissions:\n  contents: write\n")
            (workflows / "review.yml").write_text(
                "permissions:\n  contents: write\nsteps:\n"
                "  - run: python3 scripts/publish_operational_update.py --scope portfolio\n"
            )
            (workflows / "consumer-review.yml").write_text(
                "permissions:\n  contents: write\nsteps:\n"
                "  - run: python3 scripts/publish_consumer_lifecycle.py\n"
            )
            (workflows / "typed-review.yml").write_text(
                "permissions:\n  contents: write\nsteps:\n"
                "  - run: python3 scripts/publish_typed_evidence_assurance_update.py "
                "--scope typed-evidence\n"
            )
            (workflows / "self-security-review.yml").write_text(
                "permissions:\n  contents: write\nsteps:\n"
                "  - run: python3 scripts/publish_self_security_refresh.py\n"
            )
            with patch("assess_governance_repository_security.ROOT", root):
                observation = scan_workflows()
            self.assertEqual(observation["direct_main_write_workflows"], [".github/workflows/unknown.yml"])
            self.assertEqual(
                observation["operational_review_workflows"],
                [
                    ".github/workflows/consumer-review.yml",
                    ".github/workflows/review.yml",
                    ".github/workflows/self-security-review.yml",
                    ".github/workflows/typed-review.yml",
                ],
            )

    @classmethod
    def setUpClass(cls):
        cls.model = yaml.safe_load(
            (ROOT / "model/controls/governance-repository-security.yaml").read_text(encoding="utf-8")
        )
        cls.observation = json.loads(
            (ROOT / "docs/examples/governance-repository-security-observation.example.json").read_text(
                encoding="utf-8"
            )
        )

    def run_assessment(self, observation, *flags, expected=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "input.json").write_text(json.dumps(observation))
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/assess_governance_repository_security.py"),
                 "--observation", "input.json", "--output-json", "out/report.json",
                 "--output-md", "out/report.md", *flags],
                cwd=root, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, expected, result.stderr)
            report = json.loads((root / "out/report.json").read_text())
            markdown = (root / "out/report.md").read_text()
            self.assertEqual(markdown, render_markdown(report))
            self.assertFalse(report["enforcement_change_authorized"])
            self.assertFalse(report["decision_boundary"]["blocks_pull_requests"])
            return report, markdown

    def test_assessment_cli_writes_both_reports_for_secure_input(self):
        report, markdown = self.run_assessment(self.observation)
        self.assertEqual(report["overall_status"], "pass")
        self.assertIn("GRS-009", markdown)

    def test_missing_codeql_reports_a_finding_and_only_explicit_strict_mode_fails(self):
        observation = copy.deepcopy(self.observation)
        observation["security_features"]["codeql_workflow_present"] = False
        report, markdown = self.run_assessment(observation)
        self.assertEqual(report["overall_status"], "findings")
        failures = [item["key"] for item in report["criteria"] if item["status"] == "fail"]
        self.assertEqual(failures, ["code_scanning_configured"])
        self.assertRegex(markdown, r"GRS-009[^\n]*\bfail\b")
        self.assertEqual(self.run_assessment(observation, "--fail-on-findings", expected=1),
                         (report, markdown))

    def test_codeql_analyzes_both_languages_under_the_required_check(self):
        workflow = yaml.load((ROOT / ".github/workflows/codeql.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(workflow["on"]), {"pull_request", "workflow_dispatch", "push", "schedule"})
        self.assertEqual(workflow["on"]["push"]["branches"], ["main"])
        self.assertEqual(workflow["permissions"],
                         {"actions": "read", "contents": "read", "security-events": "write"})
        job = workflow["jobs"]["analyze"]
        self.assertEqual(job["name"], "Analyze Python")
        checkout, init, analyze = job["steps"]
        for entry in (job, checkout, init, analyze):
            self.assertNotIn("continue-on-error", entry)
            self.assertNotIn("if", entry)
        self.assertRegex(checkout["uses"], r"^actions/checkout@[a-f0-9]{40}$")
        self.assertRegex(init["uses"], r"^github/codeql-action/init@[a-f0-9]{40}$")
        self.assertEqual(analyze["uses"], init["uses"].replace("/init@", "/analyze@"))
        languages = {name.strip() for name in init["with"]["languages"].split(",")}
        self.assertEqual(languages, {"python", "javascript-typescript"})

    def test_mutable_codeql_action_fails_pinning_even_with_scanning_present(self):
        path = Path(".github/workflows/codeql.yml")
        text = (ROOT / path).read_text()
        action = "github/codeql-action/analyze"
        pinned = yaml.load(text, Loader=yaml.BaseLoader)["jobs"]["analyze"]["steps"][-1]["uses"]
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / path
            target.parent.mkdir(parents=True)
            with patch("assess_governance_repository_security.ROOT", Path(directory)):
                target.write_text(text)
                self.assertEqual(scan_workflows()["third_party_unpinned_refs"], [])
                target.write_text(text.replace(pinned, action + "@v4"))
                findings = scan_workflows()["third_party_unpinned_refs"]
        self.assertEqual(findings, [{"workflow": str(path), "action": action, "ref": "v4"}])
        observation = copy.deepcopy(self.observation)
        observation["actions"]["third_party_unpinned_refs"] = findings
        results = {item["key"]: item["status"] for item in assess(self.model, observation)["criteria"]}
        self.assertEqual(results["third_party_actions_sha_pinned"], "fail")
        self.assertEqual(results["code_scanning_configured"], "pass")

    def test_read_only_assessment_uploads_the_json_and_summary_report(self):
        path = ROOT / ".github/workflows/governance-repository-security.yml"
        workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(set(workflow["jobs"]), {"governance-repository-security"})
        job = workflow["jobs"]["governance-repository-security"]
        self.assertNotIn("permissions", job)
        steps = job["steps"]
        assessment, upload = steps[-2:]
        self.assertEqual([step for step in steps if "GH_TOKEN" in step.get("env", {})], [assessment])
        self.assertEqual(assessment["env"]["GH_TOKEN"], "${{ github.token }}")
        base = "generated/reports/governance-repository-security"
        self.assertEqual(assessment["run"].splitlines(), [
            "python scripts/assess_governance_repository_security.py",
            f'cat {base}.md >> "$GITHUB_STEP_SUMMARY"',
        ])
        self.assertRegex(upload["uses"], r"^actions/upload-artifact@[a-f0-9]{40}$")
        self.assertEqual(upload["with"]["name"], "governance-repository-security")
        self.assertEqual(upload["with"]["path"].splitlines(), [base + ".json", base + ".md"])
        self.assertNotIn("publish_self_security_refresh", path.read_text())

    def test_model_is_schema_valid_and_report_only(self):
        schema = json.loads(
            (ROOT / "schemas/governance-repository-security-model.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator(schema).validate(self.model)
        self.assertEqual(self.model["enforcement"], "report_only")
        self.assertFalse(self.model["enforcement_change_authorized"])

    def test_secure_observation_passes_without_authorizing_enforcement(self):
        report = assess(self.model, self.observation)
        schema = json.loads(
            (ROOT / "schemas/governance-repository-security-report.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator(schema).validate(report)
        self.assertEqual(report["overall_status"], "pass")
        self.assertEqual(report["summary"]["fail"], 0)
        self.assertEqual(report["schema_version"], "0.2.0")
        self.assertEqual(report["next_steps"], [])
        self.assertFalse(report["enforcement_change_authorized"])

    def test_missing_root_controls_are_visible_findings(self):
        observation = copy.deepcopy(self.observation)
        observation["repository"]["branch_protected"] = False
        observation["repository"]["required_approving_reviews"] = 0
        observation["repository"]["code_owner_review_required"] = False
        observation["repository"]["last_push_approval_required"] = False
        observation["repository"]["required_status_checks"] = []
        observation["actions"]["direct_main_write_workflows"] = [
            ".github/workflows/intake-governance-result.yml"
        ]
        observation["security_features"]["secret_scanning"] = "disabled"
        report = assess(self.model, observation)
        failures = {item["key"] for item in report["criteria"] if item["status"] == "fail"}
        self.assertIn("default_branch_protected", failures)
        self.assertIn("pull_request_review_required", failures)
        self.assertIn("governance_ci_required", failures)
        self.assertIn("automated_main_writes_absent", failures)
        self.assertIn("secret_scanning_enabled", failures)
        self.assertEqual(report["overall_status"], "findings")
        self.assertFalse(report["decision_boundary"]["blocks_pull_requests"])

    def test_findings_include_prioritized_remediation_and_management_markdown(self):
        observation = copy.deepcopy(self.observation)
        observation["repository"]["branch_protected"] = False
        observation["repository"]["required_approving_reviews"] = 0
        observation["repository"]["code_owner_review_required"] = False
        observation["repository"]["last_push_approval_required"] = False
        observation["repository"]["required_status_checks"] = []
        observation["actions"]["direct_main_write_workflows"] = [
            ".github/workflows/intake-governance-result.yml"
        ]
        report = assess(self.model, observation)
        steps = {item["title"]: item for item in report["next_steps"]}
        migration = steps["Migrate automated writes away from direct main pushes"]
        protection = steps["Protect the default branch as the governance authority"]
        self.assertEqual(migration["priority"], "P0")
        self.assertIn("GRS-013", protection["prerequisites"])
        direct_write_finding = next(
            item for item in report["criteria"] if item["id"] == "GRS-013"
        )
        self.assertIn("intake-governance-result.yml", direct_write_finding["detail"])
        markdown = render_markdown(report)
        self.assertIn("## Executive Assessment", markdown)
        self.assertIn("## Open Findings", markdown)
        self.assertIn("## Recommended Next Steps", markdown)
        self.assertIn("## Release And Consumer Impact", markdown)

    def test_isolated_scanning_gap_has_accurate_summary_and_remediation(self):
        observation = copy.deepcopy(self.observation)
        observation["security_features"]["secret_scanning"] = "disabled"
        report = assess(self.model, observation)
        self.assertEqual(report["summary"]["fail"], 1)
        self.assertIn("GRS-006", report["risk_statement"])
        self.assertNotIn("main remains unprotected", report["risk_statement"])
        self.assertNotIn("GRS-001", report["risk_statement"])
        self.assertEqual(len(report["next_steps"]), 1)
        self.assertEqual(report["next_steps"][0]["addresses"], ["GRS-006"])
        self.assertNotIn("No remediation steps", render_markdown(report))


if __name__ == "__main__":
    unittest.main()
