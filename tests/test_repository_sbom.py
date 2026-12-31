import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import export_repository_sbom as sbom


def valid_document(repository="joku-dev/devsecops-governance-framework"):
    root_id = "SPDXRef-github-repository"
    return {
        "SPDXID": "SPDXRef-DOCUMENT",
        "spdxVersion": "SPDX-2.3",
        "name": f"com.github.{repository}",
        "dataLicense": "CC0-1.0",
        "documentNamespace": "https://spdx.org/spdxdocs/example",
        "creationInfo": {"created": "2026-10-01T00:00:00Z", "creators": ["Tool: GitHub.com-Dependency-Graph"]},
        "packages": [
            {
                "SPDXID": root_id,
                "name": f"com.github.{repository}",
                "versionInfo": "main",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": f"pkg:github/{repository}@main",
                    }
                ],
            },
            {"SPDXID": "SPDXRef-Package", "name": "jsonschema", "versionInfo": "4.26.0"},
        ],
        "relationships": [
            {
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": root_id,
            }
        ],
    }


class RepositorySbomTests(unittest.TestCase):
    def test_accepts_valid_spdx_document(self):
        source = json.dumps({"sbom": valid_document()}).encode()
        result = sbom.validate_spdx(source, "joku-dev/devsecops-governance-framework")
        self.assertEqual(result["spdxVersion"], "SPDX-2.3")
        self.assertEqual(len(result["packages"]), 2)

    def test_rejects_non_spdx_or_unrelated_repository(self):
        document = valid_document()
        document["spdxVersion"] = "CycloneDX-1.6"
        with self.assertRaisesRegex(ValueError, "SPDX version"):
            sbom.validate_spdx(json.dumps(document).encode(), "joku-dev/devsecops-governance-framework")

        document = valid_document("someone/else")
        with self.assertRaisesRegex(ValueError, "identity"):
            sbom.validate_spdx(json.dumps(document).encode(), "joku-dev/devsecops-governance-framework")

    def test_rejects_incomplete_or_empty_component_inventory(self):
        document = valid_document()
        document["packages"] = []
        with self.assertRaisesRegex(ValueError, "no dependency packages"):
            sbom.validate_spdx(json.dumps(document).encode(), "joku-dev/devsecops-governance-framework")

        document = valid_document()
        document["packages"].pop(0)
        with self.assertRaisesRegex(ValueError, "repository root"):
            sbom.validate_spdx(json.dumps(document).encode(), "joku-dev/devsecops-governance-framework")

    def test_download_urls_require_trusted_https_hosts_without_credentials(self):
        for url in (
            "http://example.amazonaws.com/sbom",
            "https://attacker.example/sbom",
            "https://user:password@github.com/sbom",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                sbom.validate_download_url(url)
        sbom.validate_download_url("https://github.s3.amazonaws.com/private/sbom?sig=secret")
        sbom.validate_download_url("https://github.com/private/sbom?sig=secret")
        sbom.validate_download_url("https://dgpproduction.blob.core.windows.net/private/sbom?sig=secret")

    def test_download_url_host_allowlist_does_not_accept_suffix_lookalikes(self):
        for url in (
            "https://github.com.attacker.example/sbom",
            "https://attacker-github.com/sbom",
            "https://githubusercontent.com.attacker.example/sbom",
            "https://blob.core.windows.net.attacker.example/sbom",
            "https://attackerblob.core.windows.net/sbom",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                sbom.validate_download_url(url)

    def test_limited_reader_rejects_oversized_content(self):
        class FakeResponse:
            def __init__(self):
                self.content = b"12345"

            def read(self, size):
                value, self.content = self.content[:size], self.content[size:]
                return value

        with self.assertRaisesRegex(ValueError, "exceeds"):
            sbom.read_limited(FakeResponse(), limit=4)

    def test_generation_refuses_stale_or_non_default_branch_commits(self):
        with patch.object(sbom, "current_default_branch_sha", return_value=("main", "a" * 40)), patch.object(
            sbom, "api_json", side_effect=AssertionError("must not request an SBOM")
        ), patch.dict("os.environ", {"GITHUB_REF": ""}):
            with self.assertRaisesRegex(ValueError, "not the current default-branch HEAD"):
                sbom.generate("joku-dev/devsecops-governance-framework", "b" * 40, "token", sbom.Path("unused"))

        with patch.object(sbom, "current_default_branch_sha", return_value=("main", "a" * 40)), patch.dict(
            "os.environ", {"GITHUB_REF": "refs/heads/topic"}
        ):
            with self.assertRaisesRegex(ValueError, "default branch"):
                sbom.generate("joku-dev/devsecops-governance-framework", "a" * 40, "token", sbom.Path("unused"))

    def test_generation_writes_sbom_and_metadata_only_when_branch_is_stable(self):
        document = valid_document()
        sbom_url = (
            "https://api.github.com/repos/joku-dev/devsecops-governance-framework/"
            "dependency-graph/sbom/fetch-report/12345678-1234-1234-1234-123456789012"
        )
        api_results = [
            (201, {"sbom_url": sbom_url}),
        ]
        with tempfile.TemporaryDirectory() as directory, patch.object(
            sbom, "current_default_branch_sha", side_effect=[("main", "a" * 40), ("main", "a" * 40)]
        ), patch.object(sbom, "api_json", side_effect=api_results), patch.object(
            sbom, "api_redirect", return_value="https://github.s3.amazonaws.com/sbom?token=secret"
        ), patch.object(sbom, "download_sbom", return_value=json.dumps(document).encode()), patch.dict(
            "os.environ", {"GITHUB_REF": "refs/heads/main"}
        ):
            sbom_path, metadata_path = sbom.generate(
                "joku-dev/devsecops-governance-framework", "a" * 40, "token", sbom.Path(directory)
            )
            metadata = json.loads(metadata_path.read_text())
            self.assertEqual(metadata["commit_sha"], "a" * 40)
            self.assertEqual(metadata["package_count"], 2)
            self.assertEqual(json.loads(sbom_path.read_text())["spdxVersion"], "SPDX-2.3")

    def test_generation_fails_if_default_branch_moves_before_artifact_write(self):
        document = valid_document()
        sbom_url = (
            "https://api.github.com/repos/joku-dev/devsecops-governance-framework/"
            "dependency-graph/sbom/fetch-report/12345678-1234-1234-1234-123456789012"
        )
        with tempfile.TemporaryDirectory() as directory, patch.object(
            sbom, "current_default_branch_sha", side_effect=[("main", "a" * 40), ("main", "b" * 40)]
        ), patch.object(sbom, "api_json", return_value=(201, {"sbom_url": sbom_url})), patch.object(
            sbom, "api_redirect", return_value="https://github.s3.amazonaws.com/sbom"
        ), patch.object(sbom, "download_sbom", return_value=json.dumps(document).encode()), patch.dict(
            "os.environ", {"GITHUB_REF": "refs/heads/main"}
        ):
            with self.assertRaisesRegex(RuntimeError, "branch moved"):
                sbom.generate("joku-dev/devsecops-governance-framework", "a" * 40, "token", sbom.Path(directory))
            self.assertEqual(list(sbom.Path(directory).iterdir()), [])


class RepositorySbomWorkflowTests(unittest.TestCase):
    """Exercise the workflow's exporter locally with synthetic GitHub responses."""

    def run_export(self, workspace, *, after_sha, document):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/repository-sbom.yml"
        definition = yaml.load(workflow.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertEqual(definition["on"]["push"]["branches"], ["main"])
        job = definition["jobs"]["generate-sbom"]
        for scope in (definition, job):
            self.assertNotIn("SBOM_OUTPUT_DIR", scope.get("env", {}))
            self.assertNotIn("working-directory", scope.get("defaults", {}).get("run", {}))
        self.assertNotIn("continue-on-error", job)
        self.assertEqual(job["permissions"], {"contents": "read"})
        checkout, generate, upload = job["steps"]
        self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
        self.assertEqual(generate["run"], "python3 scripts/export_repository_sbom.py")
        self.assertNotIn("working-directory", generate)
        self.assertTrue(upload["uses"].startswith("actions/upload-artifact@"))
        # A nonzero exporter exit must stop the handoff under Actions' default success condition.
        for step in (generate, upload):
            self.assertNotIn("if", step)
            self.assertNotIn("continue-on-error", step)
        self.assertEqual(upload["with"]["if-no-files-found"], "error")
        self.assertEqual(upload["with"]["path"], "sbom-output/")
        self.assertEqual(upload["with"]["name"], "repository-sbom-${{ github.sha }}")
        self.assertEqual(generate["env"], {
            "GH_TOKEN": "${{ github.token }}",
            "GITHUB_REPOSITORY": "${{ github.repository }}",
            "GITHUB_SHA": "${{ github.sha }}",
            "GITHUB_REF": "${{ github.ref }}",
        })

        repo = "synthetic/example"
        sha = "a" * 40
        context = {"${{ github.token }}": "synthetic-token", "${{ github.repository }}": repo,
                   "${{ github.sha }}": sha, "${{ github.ref }}": "refs/heads/main"}
        env = {key: context[value] for key, value in generate["env"].items()}
        report_url = f"{sbom.API_ROOT}/repos/{repo}/dependency-graph/sbom/fetch-report/12345678-1234-1234-1234-123456789012"
        responses = [
            (200, {"default_branch": "main"}), (200, {"sha": sha}),
            (201, {"sbom_url": report_url}),
            (200, {"default_branch": "main"}), (200, {"sha": after_sha}),
        ]
        stderr = io.StringIO()
        with (
            contextlib.chdir(workspace),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(stderr),
            patch.dict("os.environ", env, clear=True),
            patch.object(sbom, "api_json", side_effect=responses),
            patch.object(sbom, "api_redirect", return_value="https://github.com/synthetic") as fetch,
            patch.object(sbom, "download_sbom", return_value=json.dumps(document).encode()),
        ):
            result = sbom.main()
        fetch.assert_called_once_with(report_url, "synthetic-token")
        return result, stderr.getvalue(), Path(workspace) / upload["with"]["path"]

    def test_workflow_stages_only_the_matching_document_and_commit_metadata(self):
        document = valid_document("synthetic/example")
        with tempfile.TemporaryDirectory() as workspace:
            code, error, folder = self.run_export(workspace, after_sha="a" * 40, document=document)
            self.assertEqual((code, error), (0, ""))
            self.assertEqual({p.name for p in folder.iterdir()}, {"sbom.spdx.json", "sbom-metadata.json"})
            self.assertEqual(json.loads((folder / "sbom.spdx.json").read_bytes()), document)
            metadata = json.loads((folder / "sbom-metadata.json").read_bytes())
            self.assertEqual(metadata["repository"], "synthetic/example")
            self.assertEqual(metadata["commit_sha"], "a" * 40)
            self.assertEqual(metadata["workflow_ref"], "refs/heads/main")
            self.assertEqual(metadata["document_namespace"], document["documentNamespace"])
            self.assertEqual(metadata["package_count"], len(document["packages"]))

    def test_workflow_stops_without_artifacts_on_branch_drift_or_foreign_document(self):
        for repo, after_sha, message in (
            ("synthetic/example", "b" * 40, "branch moved"),
            ("synthetic/other", "a" * 40, "repository identity"),
        ):
            with self.subTest(repo=repo), tempfile.TemporaryDirectory() as workspace:
                code, error, folder = self.run_export(workspace, after_sha=after_sha, document=valid_document(repo))
                self.assertEqual(code, 1)
                self.assertIn(message, error)
                self.assertFalse(folder.exists())
                self.assertEqual(list(Path(workspace).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
