"""Synthetic CI handoff. No external publication, network or real renderer."""
from pathlib import Path
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "doc-as-code/scripts/stage_publication.py"
DOC = "docs/publishing/doc-as-code-pilot"
PROOF = "publication-provenance.json"


class PublicationHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="SYNTHETIC-publication-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        cls.fixture = base / "checkout"
        for name in ("doc-as-code", DOC):
            shutil.copytree(ROOT / name, cls.fixture / name, ignore=shutil.ignore_patterns("__pycache__"))
        renderer = runpy.run_path(str(ROOT / "doc-as-code/tests/check_publication_boundaries.py"))["RENDERER"]
        for name in ("pandoc", "xelatex"):
            tool = base / name
            tool.write_text(renderer)
            tool.chmod(0o700)
        archive = base / "SYNTHETIC.tar.gz"
        archive.write_bytes(b"SYNTHETIC archive")
        settings = cls.fixture / "doc-as-code/toolchain.env"
        settings.write_text(re.sub(r"(?m)^PANDOC_ARCHIVE_SHA256=.*$",
                                   "PANDOC_ARCHIVE_SHA256=" + hashlib.sha256(archive.read_bytes()).hexdigest(),
                                   settings.read_text()))
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SYNTHETIC_"))}
        cls.env.update(PATH=str(base) + os.pathsep + os.environ["PATH"], GIT_CONFIG_GLOBAL=os.devnull,
                       GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=Fixture",
                     "-c", "user.email=synthetic@example.invalid", "commit", "-qm", "SYNTHETIC inputs"]):
            subprocess.run(["git", *args], cwd=cls.fixture, env=cls.env, check=True, timeout=20)
        # PDF validation has a separate pinned toolchain and its own boundary suite.
        bootstrap = (
            "import sys; sys.path.insert(0,'doc-as-code/scripts'); import build_publication as b; "
            "b.validate_pdf=lambda path: None; raise SystemExit(b.main())"
        )
        subprocess.run([sys.executable, "-B", "-c", bootstrap, "--pandoc-archive", str(archive)],
                       cwd=cls.fixture, env=cls.env, check=True, capture_output=True, timeout=30)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="SYNTHETIC-site-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "checkout"
        shutil.copytree(self.fixture, self.root)
        self.exports = self.root / "build/doc-as-code"
        self.proof = self.exports / PROOF
        self.downloads = self.root / "site/downloads/doc-as-code"
        self.page = self.root / "site/publishing/doc-as-code-pilot/index.html"
        self.page.parent.mkdir(parents=True)
        self.page.write_text("<html><body>SYNTHETIC</body></html>")

    def invoke(self, mode, error=None):
        result = subprocess.run([sys.executable, "-B", SCRIPT, mode], cwd=self.root, env=self.env,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, int(error is not None), result.stderr)
        if error:
            self.assertIn(error, result.stderr)

    def test_preview_keeps_all_six_products_and_site_unchanged(self):
        before = {p.name: p.read_bytes() for p in self.exports.iterdir()}
        self.invoke("preview")
        self.assertEqual(len(before), 6)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.exports.iterdir()})
        self.assertFalse(self.downloads.exists())
        self.assertEqual(self.page.read_text(), "<html><body>SYNTHETIC</body></html>")

    def test_site_contains_the_checked_bytes_and_five_resolving_downloads(self):
        self.invoke("site")
        self.assertEqual({p.name: p.read_bytes() for p in self.downloads.iterdir()},
                         {p.name: p.read_bytes() for p in self.exports.iterdir()})
        links = re.findall(r'href="([^"]+)"', self.page.read_text())
        self.assertEqual(len(links), 5)
        self.assertEqual({(self.page.parent / link).resolve() for link in links},
                         {p.resolve() for p in self.downloads.iterdir() if p.suffix != ".css"})
        self.invoke("site", "destination already exists")

    def test_wrong_revision_inputs_and_duplicate_metadata_stop_preview(self):
        data = json.loads(self.proof.read_bytes())
        for field, value in (("git_revision", "0" * 40), ("sources", []), ("build_inputs", []),
                             ("renderer", {}), ("schema_version", True), ("pdf_engine", None),
                             ("docx_navigation", {"heading_links": -1}), ("extra", "unexpected")):
            with self.subTest(field=field):
                self.proof.write_text(json.dumps({**data, field: value}))
                self.invoke("preview", {"pdf_engine": "tool metadata", "extra": "provenance fields",
                                        "docx_navigation": "navigation count"}.get(field, field))
        self.proof.write_text('{"outputs": {}, "outputs": {}}')
        self.invoke("preview", "duplicate JSON member")

    def test_dirty_source_is_rejected_even_with_matching_metadata(self):
        path = self.root / "doc-as-code/styles/publication.css"
        path.write_bytes(b"/* SYNTHETIC replacement */")
        (self.exports / "doc-as-code.css").write_bytes(path.read_bytes())
        data = json.loads(self.proof.read_bytes())
        data["stylesheet_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        for row in data["build_inputs"]:
            if row["path"] == "doc-as-code/styles/publication.css":
                row["sha256"] = data["stylesheet_sha256"]
        self.proof.write_text(json.dumps(data))
        self.invoke("preview", "doc-as-code/styles/publication.css")

    def test_rehashed_wrong_requirement_index_cannot_reach_site(self):
        index = self.exports / "requirements-index.json"
        index.write_text("{}")
        data = json.loads(self.proof.read_bytes())
        data["outputs"][index.name]["sha256"] = hashlib.sha256(index.read_bytes()).hexdigest()
        self.proof.write_text(json.dumps(data))
        self.invoke("site", index.name)
        self.assertFalse(self.downloads.exists())

    def test_mutated_export_missing_product_and_extra_file_stop_both_routes(self):
        path = next(self.exports.glob("*.pdf"))
        original = path.read_bytes()
        for mode in ("preview", "site"):
            path.write_bytes(b"SYNTHETIC changed")
            self.invoke(mode, "outputs")
            path.unlink()
            self.invoke(mode, "export set")
            path.write_bytes(original)
            extra = self.exports / "unreviewed.md"
            extra.touch()
            self.invoke(mode, "export set")
            extra.unlink()
        self.assertFalse(self.downloads.exists())

    def test_linked_inputs_and_destination_are_refused(self):
        extra = self.root / "outside"
        extra.mkdir()
        (self.root / "site/downloads").symlink_to(extra, target_is_directory=True)
        self.invoke("site", "linked site path")
        self.assertEqual(list(extra.iterdir()), [])
        moved = self.proof.rename(extra / PROOF)
        self.proof.symlink_to(moved)
        self.invoke("preview", "unaliased file")

    def test_invalid_page_and_stale_bundle_are_preserved(self):
        for html in ("<body>", "</body></body>", '<aside aria-label="Publication downloads"></aside></body>'):
            self.page.write_text(html)
            self.invoke("site", "unmodified pilot page")
            self.assertFalse(self.downloads.exists())
            self.assertEqual(self.page.read_text(), html)
        self.downloads.mkdir(parents=True)
        stale = self.downloads / "stale"
        stale.write_bytes(b"retain")
        self.invoke("site", "destination already exists")
        self.assertEqual(stale.read_bytes(), b"retain")

    def test_workflows_verify_before_upload_and_keep_publication_guards(self):
        def workflow(name):
            return yaml.safe_load((ROOT / ".github/workflows" / name).read_bytes())
        review = workflow("doc-as-code-preview.yml")
        pages = workflow("publish-docs.yml")
        self.assertEqual(review["permissions"], {"contents": "read"})
        self.assertIn("repository.private == false", pages["jobs"]["publish-docs"]["if"])
        for flow, mode in ((review, "preview"), (pages, "site")):
            job, = flow["jobs"].values()
            steps = job["steps"]
            build, = [i for i, step in enumerate(steps) if step.get("uses") == "./doc-as-code"]
            check, = [i for i, step in enumerate(steps) if
                      ("python3 " + SCRIPT + " " + mode) in step.get("run", "").splitlines()]
            upload, = [i for i, step in enumerate(steps) if step.get("uses", "").startswith("actions/upload-")]
            self.assertLess(build, check)
            self.assertLess(check, upload)
            self.assertNotIn("continue-on-error", steps[check])
            self.assertNotIn("if", steps[check])
            if mode == "site":
                self.assertIn("experiments/state_binding/CONFIDENTIAL", steps[1]["run"])
                self.assertIn("mkdocs build --strict", steps[check]["run"])
                self.assertEqual(steps[upload]["with"]["path"], "site")
            else:
                self.assertEqual(steps[upload]["with"]["path"], "build/doc-as-code/")
                self.assertIn("summarize_requirement_changes.py", steps[check + 1]["run"])
