from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import unittest
import subprocess
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import reconcile_documentation_after_merge as refresh


class DocumentationRefreshTests(unittest.TestCase):
    def test_read_only_schedule_and_exact_push_context(self):
        path = Path(refresh.__file__).resolve().parents[1] / ".github/workflows/documentation-refresh.yml"
        workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(workflow["on"]), {"push", "workflow_dispatch", "schedule"})
        self.assertEqual(workflow["on"]["push"]["branches"], ["main"])
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        jobs = workflow["jobs"]
        scheduled = jobs["check-inventory"]
        self.assertEqual(scheduled["if"], "github.event_name == 'schedule'")
        self.assertNotIn("permissions", scheduled)
        self.assertIn("--check-inventory", scheduled["steps"][-1]["run"])
        lookup = jobs["resolve"]
        self.assertEqual(lookup["permissions"], {"contents": "read", "pull-requests": "read"})
        self.assertIn("github.event_name != 'schedule'", lookup["if"])
        self.assertIn("refs/heads/main", lookup["if"])
        prepare = jobs["prepare-documentation-pr"]
        self.assertEqual(prepare["needs"], "resolve")
        env = next(step for step in prepare["steps"] if step.get("id") == "context")["env"]
        self.assertEqual(env["EVENT_BASE_SHA"], "${{ github.event.before }}")
        self.assertEqual(env["EVENT_MERGE_SHA"], "${{ github.event.after }}")
        for field in ("commits", "changed_files", "number", "title", "body"):
            self.assertIn("${{ fromJSON(needs.resolve.outputs.pr || '{}')." + field + " }}", env.values())

    def test_inventory_detects_renames_and_preserves_history(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git = self._repo(root)
            inv = root / "inventory.md"
            (root / "scripts/lib").mkdir(parents=True)
            (root / "scripts/lib/a.py").touch()
            git("add", "scripts")
            with patch.object(refresh, "ROOT", root), patch.object(refresh, "INVENTORY", inv):
                self.assertEqual(refresh.inventory_command(True), 1)
                self.assertEqual(inv.read_text(), "Existing content\n")
                self.assertEqual(refresh.inventory_command(False), 0)
                self.assertEqual(refresh.inventory_command(True), 0)
                git("mv", "scripts/lib/a.py", "scripts/lib/b.py")
                self.assertEqual(refresh.inventory_command(True), 1)
                self.assertTrue(inv.read_text().startswith("Existing content\n"))
                self.assertIn("scripts/lib/a.py", inv.read_text())

    def test_summary_extracts_and_sanitizes_bullets(self) -> None:
        body = """## Summary
- Add `scripts/new_feature.py` for [bounded processing](https://example.test).
- <b>Keep</b> this human reviewed.

## Change Type
- Documentation-only
"""
        self.assertEqual(
            refresh.clean_summary(body, "fallback"),
            ["Add scripts/new_feature.py for bounded processing.", "Keep this human reviewed."],
        )

    def test_fallback_title_is_one_bounded_plain_text_line(self) -> None:
        self.assertEqual(refresh.clean_summary("", "<img>Feature\ncontinued `literal`"), ["Feature continued `literal`"])

    def test_functional_scope_ignores_document_only_files(self) -> None:
        paths = [
            "README.md", "docs/guide.md", "generated/reports/report.md",
            "scripts/new_feature.py", ".github/workflows/new.yml", "model/controls/example.yaml",
        ]
        self.assertEqual(
            refresh.functional(paths),
            ["scripts/new_feature.py", ".github/workflows/new.yml", "model/controls/example.yaml"],
        )

    def test_replace_block_is_idempotent(self) -> None:
        first = refresh.replace_block("Header\n", "TEST", "Initial")
        second = refresh.replace_block(first, "TEST", "Updated")
        self.assertEqual(second.count("<!-- TEST:start -->"), 1)
        self.assertIn("Updated", second)
        self.assertNotIn("Initial", second)

    def test_render_updates_all_document_surfaces_for_functional_merge(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme, catalog, inventory, audit = (root / name for name in ("README.md", "catalog.md", "inventory.md", "audit.md"))
            for file in (readme, catalog, inventory):
                file.write_text("Existing content\n", encoding="utf-8")
            args = argparse.Namespace(
                base="base", merge="0123456789abcdef", pr=42, title="Add feature",
                body="## Summary\n- Add bounded feature processing.\n",
                docs_build_status="passed",
            )
            with (
                patch.object(refresh, "README", readme),
                patch.object(refresh, "CATALOG", catalog),
                patch.object(refresh, "INVENTORY", inventory),
                patch.object(refresh, "AUDIT", audit),
                patch.object(refresh, "changed_paths", return_value=["scripts/new_feature.py", "docs/guide.md"]),
                patch.object(refresh, "link_audit", return_value=[]),
            ):
                self.assertTrue(refresh.render(args))
            for file in (readme, catalog, inventory, audit):
                self.assertIn("PR #42", file.read_text(encoding="utf-8"))
            self.assertIn("scripts/new_feature.py", inventory.read_text(encoding="utf-8"))
            self.assertIn("mkdocs build --strict", audit.read_text(encoding="utf-8"))

    def test_render_skips_documentation_only_merge(self) -> None:
        args = argparse.Namespace(base="base", merge="merge", pr=3, title="Fix typo", body="", docs_build_status="")
        with patch.object(refresh, "changed_paths", return_value=["README.md", "docs/guide.md"]):
            self.assertFalse(refresh.render(args))

    def test_link_audit_reports_missing_local_targets_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "docs/page.md"
            source.parent.mkdir()
            source.write_text(
                "<picture><img src='photo.png'></picture> [explicit](/picture) </LICENSE>\n"
                "[present](../README.md) [missing](missing.md) [web](https://example.test)\n",
                encoding="utf-8",
            )
            (root / "README.md").write_text("home\n", encoding="utf-8")
            with (
                patch.object(refresh, "ROOT", root),
                patch.object(refresh.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "docs/page.md\0", "")),
            ):
                self.assertEqual(refresh.link_audit(), [
                    ("docs/page.md", "/LICENSE"), ("docs/page.md", "/picture"), ("docs/page.md", "missing.md")
                ])

    def _render_git_range(self, root, base, merge):
        files = [root / name for name in ("README.md", "catalog.md", "inventory.md", "audit.md")]
        args = argparse.Namespace(base=base, merge=merge, pr=42, title="Update runtime",
                                  body="## Summary\n- Keep C:\\runtime\\1 intact.", docs_build_status="passed")
        with patch.multiple(refresh, ROOT=root, README=files[0], CATALOG=files[1],
                            INVENTORY=files[2], AUDIT=files[3]):
            return refresh.render(args)

    def _repo(self, root):
        def git(*args):
            return subprocess.check_output(["git", "-c", "commit.gpgsign=false",
                "-c", "user.name=Documentation Fixture", "-c", "user.email=fixture@example.invalid",
                *args], cwd=root, text=True).strip()

        git("init", "--quiet")
        for path in ("README.md", "catalog.md", "inventory.md"):
            (root / path).write_text("Existing content\n", encoding="utf-8")
        git("add", ".")
        git("commit", "--quiet", "-m", "Synthetic documentation baseline")
        return git

    def _context(self, root, base, tip, commits, *, files=1, expect_success=True):
        workflow = Path(refresh.__file__).resolve().parents[1] / ".github/workflows/documentation-refresh.yml"
        steps = yaml.load(workflow.read_text(), Loader=yaml.BaseLoader)["jobs"]["prepare-documentation-pr"]["steps"]
        step = next(s for s in steps if s.get("id") == "context")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "outputs"
            env = dict(os.environ, GITHUB_OUTPUT=str(output), EVENT_NAME="push",
                       EVENT_BASE_SHA=base, EVENT_MERGE_SHA=tip, EVENT_PR_NUMBER="42",
                       EVENT_PR_COMMITS=str(commits), EVENT_CHANGED_FILES=str(files),
                       EVENT_PR_TITLE="Synthetic", EVENT_PR_BODY="Synthetic")
            command = step["run"].replace("/tmp/merged-pr-body.md", '"$GITHUB_OUTPUT.body"')
            result = subprocess.run(["bash", "-eo", "pipefail", "-c", command], cwd=root,
                                    env=env, text=True, capture_output=True, timeout=15)
            if not expect_success:
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(output.exists())
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("needs.resolve.outputs.pr", step["env"]["EVENT_PR_COMMITS"])
            self.assertIn("needs.resolve.outputs.pr", step["env"]["EVENT_CHANGED_FILES"])
            return dict(line.split("=", 1) for line in output.read_text().splitlines())

    def test_automatic_range_keeps_earlier_rebased_implementation_and_squash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = self._repo(root)
            base = git("rev-parse", "HEAD")
            (root / "scripts").mkdir()
            (root / "scripts/feature.py").write_text("# Synthetic\n")
            git("add", "scripts")
            git("commit", "-qm", "Synthetic feature")
            first = git("rev-parse", "HEAD")
            (root / "README.md").write_text("Synthetic follow-up\n")
            git("commit", "-qam", "Synthetic guide")
            tip = git("rev-parse", "HEAD")
            for end in (first, tip):
                with self.subTest(end=end):
                    ctx = self._context(root, base, end, 2, files=1 if end == first else 2)
                    self.assertEqual((ctx["base"], ctx["merge"]), (base, end))
                    with patch.object(refresh, "ROOT", root):
                        paths = refresh.changed_paths(ctx["base"], ctx["merge"])
                    self.assertEqual(refresh.functional(paths), ["scripts/feature.py"])
            self.assertEqual(self._context(root, first, tip, 1)["base"], first)
            self._context(root, first, tip, 2, files=2, expect_success=False)
            merge = git("commit-tree", "HEAD^{tree}", "-p", first, "-p", tip, "-m", "Synthetic merge")
            git("update-ref", "HEAD", merge)
            self._context(root, base, merge, 2, expect_success=False)
            self.assertEqual(self._context(root, first, merge, 2)["base"], first)

    def test_automatic_range_rejects_missing_stale_and_unrelated_event_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = self._repo(root)
            base = git("rev-parse", "HEAD")
            for n in range(2):
                git("commit", "-q", "--allow-empty", "-m", f"Synthetic {n}")
            tip = git("rev-parse", "HEAD")
            other = git("commit-tree", "HEAD^{tree}", "-m", "Unrelated")
            for start, end, count in (("", tip, 2), (tip, tip, 2), (base, tip, 3),
                                      (base, tip, "2\nx=1"), (base, "HEAD", 2),
                                      (other, tip, 2), (base, other, 1)):
                with self.subTest(start=start, end=end, count=count):
                    self._context(root, start, end, count, files=0, expect_success=False)

    def test_git_range_refreshes_api_and_deployment_changes_individually(self):
        for path in ("services/control-center-api/axiom_control_center/runtime_api.py",
                     "infra/ansible/activate.yml", "config/portable-operations.json",
                     "requirements-deployment.lock"):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                git = self._repo(root)
                base = git("rev-parse", "HEAD")
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text("synthetic\n", encoding="utf-8")
                git("add", ".")
                git("commit", "--quiet", "-m", "Synthetic functional change")
                head = git("rev-parse", "HEAD")
                for _ in range(2):
                    self.assertTrue(self._render_git_range(root, base, head))
                for name in ("README.md", "catalog.md", "inventory.md", "audit.md"):
                    value = (root / name).read_text(encoding="utf-8")
                    self.assertEqual(value.count("PR #42"), 1)
                    self.assertIn(head[:12], value)
                self.assertIn(path, (root / "inventory.md").read_text(encoding="utf-8"))
                self.assertIn(r"C:\runtime\1", (root / "README.md").read_text(encoding="utf-8"))

    def test_git_range_retains_removal_when_moved_to_docs_and_unicode_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git = self._repo(root)
            (root / "scripts").mkdir()
            (root / "scripts/Überblick.py").write_text("synthetic\n", encoding="utf-8")
            git("add", ".")
            git("commit", "--quiet", "-m", "Synthetic helper")
            base = git("rev-parse", "HEAD")
            (root / "docs").mkdir()
            git("mv", "scripts/Überblick.py", "docs/guide.md")
            git("commit", "--quiet", "-m", "Move out of implementation")
            self.assertTrue(self._render_git_range(root, base, git("rev-parse", "HEAD")))
            text = (root / "inventory.md").read_text(encoding="utf-8")
            self.assertIn("scripts/Überblick.py", text)
            self.assertNotIn("docs/guide.md", text)

    def test_git_range_skips_api_documentation_without_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git = self._repo(root)
            base = git("rev-parse", "HEAD")
            page = root / "services/control-center-api/README.md"
            page.parent.mkdir(parents=True)
            page.write_text("Guide\n", encoding="utf-8")
            git("add", ".")
            git("commit", "--quiet", "-m", "Synthetic explanation")
            self.assertFalse(self._render_git_range(root, base, git("rev-parse", "HEAD")))
            self.assertEqual(git("status", "--porcelain"), "")

    def test_malformed_inventory_markers_leave_all_surfaces_untouched(self):
        for markers in ("<!-- DOCS_REFRESH_INVENTORY:start -->",
                        "<!-- DOCS_REFRESH_INVENTORY:end --><!-- DOCS_REFRESH_INVENTORY:start -->",
                        "<!-- DOCS_REFRESH_INVENTORY:start -->" * 2 + "<!-- DOCS_REFRESH_INVENTORY:end -->"):
            with self.subTest(markers=markers), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                self._repo(root)
                (root / "inventory.md").write_text(markers, encoding="utf-8")
                with patch.object(refresh, "changed_paths", return_value=["scripts/entry.py"]):
                    with self.assertRaisesRegex(ValueError, "DOCS_REFRESH_INVENTORY"):
                        self._render_git_range(root, "base", "merge")
                self.assertEqual((root / "README.md").read_bytes(), b"Existing content\n")
                self.assertEqual((root / "catalog.md").read_bytes(), b"Existing content\n")
                self.assertEqual((root / "inventory.md").read_text(encoding="utf-8"), markers)
                self.assertFalse((root / "audit.md").exists())

    def test_workflow_command_reports_required_only_for_implementation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            git = self._repo(root)
            for relative in ("scripts/reconcile_documentation_after_merge.py",
                             "scripts/lib/documentation_reconciliation.py"):
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(refresh.__file__).resolve().parents[1] / relative, root / relative)
            docs = root / "docs/operations/guides"
            docs.mkdir(parents=True)
            for name in ("repository-function-catalog.md", "repository-technical-function-inventory.md"):
                (docs / name).write_text("Human text\n", encoding="utf-8")
            git("add", ".")
            git("commit", "--quiet", "-m", "Synthetic workflow context")
            for filename, required in (("docs/Übersicht.md", False), ("services/api/server.py", True)):
                base = git("rev-parse", "HEAD")
                (root / filename).parent.mkdir(exist_ok=True, parents=True)
                (root / filename).write_text("[Missing](missing.md)\n", encoding="utf-8")
                git("add", filename)
                git("commit", "--quiet", "-m", "Synthetic PR")
                head = git("rev-parse", "HEAD")
                output = root / "step.txt"
                command = [sys.executable, "-B", "scripts/reconcile_documentation_after_merge.py",
                           "--base", base, "--merge", head, "--pr", "42", "--title", "Test",
                           "--github-output", str(output)]
                subprocess.run(command, cwd=root, check=True, capture_output=True)
                self.assertEqual(output.read_text(), f"required={str(required).lower()}\n")
                output.unlink()
                audit = root / "generated/reports/documentation-refresh-audit.md"
                if not required:
                    self.assertFalse(audit.exists())
                    self.assertEqual(git("status", "--porcelain"), "")
                    continue
                subprocess.run([*command, "--docs-build-status", "passed"], cwd=root,
                               check=True, capture_output=True)
                self.assertIn("docs/Übersicht.md", audit.read_text(encoding="utf-8"))
                self.assertIn("mkdocs build --strict\x60: passed", audit.read_text(encoding="utf-8"))
                self.assertIn(filename, audit.read_text(encoding="utf-8"))
                for doc in docs.glob("*.md"):
                    value = doc.read_text(encoding="utf-8")
                    self.assertTrue(value.startswith("Human text\n"))
                    self.assertEqual(value.count("PR #42"), 1)

    def test_reserved_markers_in_proposal_rejected_and_strange_paths_stay_one_line(self):
        with self.assertRaisesRegex(ValueError, "DOCS_REFRESH_INVENTORY"):
            refresh.replace_block("Header", "DOCS_REFRESH_INVENTORY", "<!-- DOCS_REFRESH_INVENTORY:end -->")
        proposal = refresh.prepare_proposal(["scripts/a\x60b\nc.py"], number=5,
                                            revision="a" * 40, title="Example", body="")
        self.assertEqual(proposal.inventory, "- \x60\x60scripts/a\x60b\\nc.py\x60\x60")


if __name__ == "__main__":
    unittest.main()
