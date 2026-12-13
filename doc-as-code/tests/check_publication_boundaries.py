"""Actual CLI failure boundaries with explicitly SYNTHETIC renderer processes.

These fixtures test publication handling, not real Pandoc or visual fidelity.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
FAMILIES = ("doc-as-code-pilot", "governance-requirement-catalog")
RENDERER = r'''#!PYTHON
# SYNTHETIC renderer; format/fault fixture, never real Pandoc evidence.
import html, os, sys
from pathlib import Path
from zipfile import ZipFile
mode = os.environ.get("SYNTHETIC_MODE", "normal")
if "--version" in sys.argv:
    print("pandoc 3.12"); raise SystemExit(0)
kind = next(arg[5:] for arg in sys.argv if arg.startswith("--to="))
out = Path(sys.argv[sys.argv.index("-o") + 1])
if mode == "fail_" + kind:
    print("SYNTHETIC renderer failure", file=sys.stderr); raise SystemExit(7)
if kind == "html5":
    out.write_text("<html><body>" + html.escape(Path(sys.argv[1]).read_text()) + "</body></html>")
    if mode == "drift":
        target = Path(os.environ["SYNTHETIC_DRIFT_PATH"])
        target.write_bytes(target.read_bytes() + b"\nSYNTHETIC changed after assembly\n")
    if mode == "late_symlink":
        target = Path(os.environ["SYNTHETIC_OUTPUT"])/"publication-provenance.json"
        target.unlink(); target.symlink_to(os.environ["SYNTHETIC_SENTINEL"])
    if mode == "late_directory":
        target = Path(os.environ["SYNTHETIC_OUTPUT"])
        target.rename(target.with_name("SYNTHETIC-old-output"))
        target.symlink_to(os.environ["SYNTHETIC_SENTINEL"], target_is_directory=True)
elif kind == "docx":
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    toc = '<w:sdt><w:sdtPr><w:docPartObj><w:docPartGallery w:val="Table of Contents"/></w:docPartObj></w:sdtPr><w:sdtContent/></w:sdt>'
    with ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="'+w+'"><w:body>'+toc+'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>SYNTHETIC</w:t></w:r></w:p></w:body></w:document>')
        archive.writestr("word/styles.xml", '<w:styles xmlns:w="'+w+'"/>')
elif kind == "pdf":
    if mode == "no_pdf": raise SystemExit(0)
    if mode == "invalid_pdf": out.write_bytes(b"SYNTHETIC not a PDF"); raise SystemExit(0)
    if mode == "truncated_pdf": out.write_bytes(b"%PDF-1.7\nSYNTHETIC broken PDF\n%%EOF\n"); raise SystemExit(0)
    text = b"BT /F1 12 Tf 10 100 Td (SYNTHETIC output) Tj ET" if mode != "blank_pdf" else b""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "+str(len(text)).encode()+b" >>\nstream\n"+text+b"\nendstream"]
    value = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"); offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(value)); value.extend(str(number).encode()+b" 0 obj\n"+body+b"\nendobj\n")
    start = len(value); value.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]: value.extend(f"{offset:010d} 00000 n \n".encode())
    value.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(start).encode()+b"\n%%EOF\n")
    out.write_bytes(value)
'''.replace("PYTHON", sys.executable)


def hashes(directory):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.iterdir() if p.is_file()}


class DocAsCodeBuildBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="publication-SYNTHETIC-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.counter = 0

    def fixture(self, family):
        self.counter += 1
        case = self.base / str(self.counter)
        root = case / "repo"
        shutil.copytree(ROOT / "doc-as-code", root / "doc-as-code", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "docs/publishing" / family, root / "docs/publishing" / family)
        manifest = root / "docs/publishing" / family / "publication.yaml"
        value = yaml.safe_load(manifest.read_text())
        output = root / "build/output"
        output.mkdir(parents=True)
        stem = value["id"].lower()
        names = [stem + suffix for suffix in (".html", ".docx", ".pdf")]
        names += ["requirements-index.json", "doc-as-code.css", "publication-provenance.json"]
        for name in names:
            (output / name).write_bytes(b"SYNTHETIC old output: " + name.encode())
        tools = case / "bin"
        tools.mkdir()
        (tools / "pandoc").write_text(RENDERER)
        (tools / "xelatex").write_text("#!" + sys.executable + '\nprint("SYNTHETIC xelatex")\n')
        for path in tools.iterdir(): path.chmod(0o700)
        env = {**os.environ, "PATH": str(tools) + os.pathsep + os.environ.get("PATH", ""),
               "PYTHONDONTWRITEBYTECODE": "1", "SYNTHETIC_MODE": "normal"}
        command = [sys.executable, "-B", str(root / "doc-as-code/scripts/build_publication.py"),
                   "--manifest", str(manifest), "--output", str(output)]
        return root, manifest, value, output, names, env, command

    def execute(self, command, root, env):
        return subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=30)

    def test_both_manifests_publish_fresh_readable_formats_and_exact_consumed_hashes(self):
        for family in FAMILIES:
            with self.subTest(family=family):
                root, manifest, value, output, names, env, command = self.fixture(family)
                done = self.execute(command, root, env)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(set(p.name for p in output.iterdir()), set(names))
                provenance = json.loads((output / "publication-provenance.json").read_text())
                index = json.loads((output / "requirements-index.json").read_text())
                for item in provenance["build_inputs"]:
                    self.assertEqual(hashlib.sha256((root / item["path"]).read_bytes()).hexdigest(), item["sha256"])
                required = {"doc-as-code/toolchain.env", "doc-as-code/schemas/publication.schema.json",
                            "doc-as-code/schemas/requirement.schema.json"}
                self.assertTrue(required <= {item["path"] for item in provenance["build_inputs"]})
                self.assertEqual({p["path"]: p["sha256"] for p in index["requirements"]},
                                 {p["path"]: p["sha256"] for p in provenance["sources"] if p["kind"] == "requirement"})
                for name, record in provenance["outputs"].items():
                    self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), record["sha256"])
                self.assertIn("Publication downloads", (output / names[0]).read_text())

    def test_all_destination_file_symlinks_refuse_without_touching_external_bytes(self):
        for family in FAMILIES:
            for position in range(6):
                with self.subTest(family=family, position=position):
                    root, _, _, output, names, env, command = self.fixture(family)
                    sentinel = root.parent / "SYNTHETIC-EXTERNAL"
                    sentinel.write_bytes(b"SYNTHETIC preserve external user bytes")
                    target = output / names[position]
                    target.unlink(); target.symlink_to(sentinel)
                    before = hashes(output)
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(before, hashes(output))
                    self.assertTrue(target.is_symlink())
                    self.assertEqual(sentinel.read_bytes(), b"SYNTHETIC preserve external user bytes")

    def test_repository_path_alias_is_allowed_without_resolving_build_children(self):
        for family in FAMILIES:
            with self.subTest(family=family):
                root, _, _, output, _, env, command = self.fixture(family)
                alias = root.parent / "SYNTHETIC-repository-alias"
                alias.symlink_to(root, target_is_directory=True)
                command[command.index("--output") + 1] = str(alias / "build/output")
                done = self.execute(command, root, env)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads((output / "publication-provenance.json").read_text())["schema_version"], 2)

    def test_directory_replaced_during_render_does_not_redirect_or_promote_outputs(self):
        for family in FAMILIES:
            with self.subTest(family=family):
                root, _, _, output, _, env, command = self.fixture(family)
                outside = root.parent / "SYNTHETIC-external-directory"
                outside.mkdir()
                (outside / "sentinel").write_bytes(b"SYNTHETIC preserve directory")
                before, external = hashes(output), hashes(outside)
                env.update(SYNTHETIC_MODE="late_directory", SYNTHETIC_OUTPUT=str(output), SYNTHETIC_SENTINEL=str(outside))
                done = self.execute(command, root, env)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(before, hashes(output.with_name("SYNTHETIC-old-output")))
                self.assertEqual(external, hashes(outside))

    def test_build_root_and_nested_directory_symlinks_refuse(self):
        for family in FAMILIES:
            for ancestor in ("build", "output"):
                with self.subTest(family=family, ancestor=ancestor):
                    root, _, _, output, _, env, command = self.fixture(family)
                    target = root / "build" if ancestor == "build" else output
                    outside = root.parent / "SYNTHETIC-EXTERNAL-DIR"
                    shutil.move(str(target), str(outside))
                    target.symlink_to(outside, target_is_directory=True)
                    before = hashes(outside / "output" if ancestor == "build" else outside)
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(before, hashes(outside / "output" if ancestor == "build" else outside))

    def test_invalid_missing_and_blank_new_pdf_cannot_relabel_stale_outputs(self):
        for family in FAMILIES:
            for mode in ("invalid_pdf", "truncated_pdf", "no_pdf", "blank_pdf"):
                with self.subTest(family=family, mode=mode):
                    root, _, _, output, _, env, command = self.fixture(family)
                    before = hashes(output)
                    env["SYNTHETIC_MODE"] = mode
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(before, hashes(output))
                    self.assertFalse(any(path.name.startswith(".") for path in output.iterdir()))

    def test_renderer_failures_preserve_complete_previous_publication(self):
        for family in FAMILIES:
            for mode in ("fail_html5", "fail_docx", "fail_pdf"):
                with self.subTest(family=family, mode=mode):
                    root, _, _, output, _, env, command = self.fixture(family)
                    before = hashes(output)
                    env["SYNTHETIC_MODE"] = mode
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(before, hashes(output))

    def test_drift_of_every_consumed_input_class_refuses_false_provenance(self):
        for family in FAMILIES:
            for changed in ("section", "manifest", "css", "filter", "toolchain", "publication_schema", "requirement_schema", "implementation"):
                with self.subTest(family=family, changed=changed):
                    root, manifest, value, output, _, env, command = self.fixture(family)
                    paths = {"section": manifest.parent / value["sections"][0]["path"], "manifest": manifest,
                             "css": root / "doc-as-code/styles/publication.css",
                             "filter": root / "doc-as-code/filters/pdf-inline-paths.lua",
                             "toolchain": root / "doc-as-code/toolchain.env",
                             "publication_schema": root / "doc-as-code/schemas/publication.schema.json",
                             "requirement_schema": root / "doc-as-code/schemas/requirement.schema.json",
                             "implementation": root / "doc-as-code/scripts/build_publication.py"}
                    before = hashes(output)
                    env.update(SYNTHETIC_MODE="drift", SYNTHETIC_DRIFT_PATH=str(paths[changed]))
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn("input changed", done.stderr)
                    self.assertEqual(before, hashes(output))

    def test_late_destination_symlink_is_refused_before_any_promotion(self):
        for family in FAMILIES:
            with self.subTest(family=family):
                root, _, _, output, names, env, command = self.fixture(family)
                sentinel = root.parent / "SYNTHETIC-EXTERNAL"
                sentinel.write_bytes(b"SYNTHETIC preserve external bytes")
                before = hashes(output)
                env.update(SYNTHETIC_MODE="late_symlink", SYNTHETIC_OUTPUT=str(output), SYNTHETIC_SENTINEL=str(sentinel))
                done = self.execute(command, root, env)
                self.assertNotEqual(done.returncode, 0)
                self.assertTrue((output / "publication-provenance.json").is_symlink())
                for name in names[:-1]:
                    self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), before[name])
                self.assertEqual(sentinel.read_bytes(), b"SYNTHETIC preserve external bytes")

    def test_external_css_and_external_output_refuse_before_output_changes(self):
        for family in FAMILIES:
            for mode in ("css", "output"):
                with self.subTest(family=family, mode=mode):
                    root, _, _, output, _, env, command = self.fixture(family)
                    before = hashes(output)
                    outside = root.parent / "SYNTHETIC-EXTERNAL"
                    if mode == "css":
                        outside.write_bytes(b"SYNTHETIC external CSS")
                        command += ["--css", str(outside)]
                    else:
                        command[command.index("--output") + 1] = str(outside)
                    done = self.execute(command, root, env)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(before, hashes(output))
                    if mode == "output": self.assertFalse(outside.exists())


if __name__ == "__main__":
    unittest.main()
