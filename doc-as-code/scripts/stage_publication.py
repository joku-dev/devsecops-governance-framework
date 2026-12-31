"""Verify the pilot exports for review or attach the verified bytes to a fresh site."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import build_publication as build


STEM = "doc-as-code-pilot-001"
INDEX = "requirements-index.json"
PROVENANCE = "publication-provenance.json"
STYLE = "doc-as-code.css"
LINKS = {f"{STEM}.html": "HTML", f"{STEM}.docx": "Word", f"{STEM}.pdf": "PDF",
         INDEX: "Requirements", PROVENANCE: "Provenance"}
PAGE = Path("publishing/doc-as-code-pilot/index.html")
BUNDLE = Path("downloads/doc-as-code")
MARKER = '<aside aria-label="Publication downloads">'


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key}")
        result[key] = value
    return result


def _same(actual, expected, label):
    def canonical(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)
    if canonical(actual) != canonical(expected):
        raise ValueError(f"publication mismatch in {label}")


def _file(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"expected a regular, unaliased file at {path}")
    return path.read_bytes()


def _checkout(inputs):
    """Pin reads to the checkout commit, including the synthetic PR merge if present."""
    def git(*args):
        return subprocess.check_output(["git", "-C", str(build.ROOT), *args])
    revision = git("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    for path, digest in inputs.items():
        name = path.relative_to(build.ROOT).as_posix()
        committed = git("cat-file", "blob", f"{revision}:{name}")
        _same(hashlib.sha256(committed).hexdigest(), digest, name)
    return revision


def verify_exports(directory):
    """Check the closed six-file set produced by the pinned CI build before handoff."""
    if directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError("linked export directory")
    _same(sorted(p.name for p in directory.iterdir()), sorted([*LINKS, STYLE]), "export set")
    files = {name: _file(directory / name) for name in (*LINKS, STYLE)}
    provenance = json.loads(files[PROVENANCE], object_pairs_hook=_unique)
    if not isinstance(provenance, dict):
        raise ValueError("expected a provenance object")
    inputs = {}
    manifest, sections = build.load_publication(build.DEFAULT_MANIFEST, inputs=inputs)
    toolchain = build.load_toolchain(inputs)
    style = build.input_bytes(build.DEFAULT_CSS, inputs)
    build.input_bytes(build.PDF_PATH_FILTER, inputs)
    implementation = Path(build.__file__).resolve()
    build.input_bytes(implementation, inputs)

    def relative(path):
        return path.relative_to(build.ROOT).as_posix()

    def record(path):
        return {"path": relative(path), "sha256": inputs[path]}

    sources = []
    for section in sections:
        item = dict(record(section["path"]), kind=section["kind"])
        if section["kind"] == "requirement":
            item["requirement_id"] = section["metadata"]["id"]
        sources.append(item)
    expected = {
        "schema_version": 2, "git_revision": _checkout(inputs),
        "document_id": manifest["id"], "document_version": manifest["version"],
        "document_status": manifest["status"], "classification": manifest["publication_class"],
        "source_of_truth": manifest["source_of_truth"], "title": manifest["title"],
        "language": manifest["language"], "sources": sources,
        "manifest_path": relative(build.DEFAULT_MANIFEST), "manifest_sha256": inputs[build.DEFAULT_MANIFEST],
        "build_inputs": [record(p) for p in inputs],
        "pdf_filters": [record(build.PDF_PATH_FILTER)],
        "stylesheet_path": relative(build.DEFAULT_CSS), "stylesheet_sha256": inputs[build.DEFAULT_CSS],
        "renderer": {"name": "Pandoc", "version": toolchain["PANDOC_VERSION"],
                     "archive_sha256": toolchain["PANDOC_ARCHIVE_SHA256"], "archive_hash_verified": True},
        "outputs": {name: {"sha256": hashlib.sha256(files[name]).hexdigest()}
                    for name in LINKS if name != PROVENANCE},
    }
    _same(sorted(provenance), sorted([*expected, "pdf_engine", "docx_navigation"]), "provenance fields")
    navigation = provenance["docx_navigation"]
    engine = provenance["pdf_engine"]
    if not isinstance(navigation, dict) or not isinstance(engine, dict):
        raise ValueError("invalid tool metadata")
    for field in ("heading_links", "short_tables_kept_together"):
        if type(navigation.get(field)) is not int or navigation[field] < 0:
            raise ValueError("invalid navigation count")
    if not isinstance(engine.get("version"), str) or not engine["version"].strip():
        raise ValueError("invalid PDF engine version")
    expected["pdf_engine"] = {"name": toolchain["PDF_ENGINE"], "version": engine["version"]}
    expected["docx_navigation"] = {
        "profile": "linked-headings-no-page-numbers-v1", "heading_links": navigation["heading_links"],
        "short_tables_kept_together": navigation["short_tables_kept_together"],
        "desktop_field_refresh_required": False, "implementation_path": relative(implementation),
        "implementation_sha256": inputs[implementation],
    }
    for key, value in expected.items():
        _same(provenance.get(key), value, key)
    if files[STYLE] != style:
        raise ValueError("stylesheet bytes differ")
    _same(json.loads(files[INDEX], object_pairs_hook=_unique),
          build.requirement_index(manifest, sections, inputs), INDEX)
    return files


def stage_site(directory, site):
    """Install verified downloads once. Never merge with stale downloads."""
    files = verify_exports(directory)
    page, destination = site / PAGE, site / BUNDLE
    for folder in (site, page.parent.parent, page.parent, destination.parent):
        if folder.is_symlink():
            raise ValueError(f"linked site path {folder}")
    if destination.exists() or destination.is_symlink():
        raise ValueError("download destination already exists")
    html = _file(page).decode("utf-8")
    if html.count("</body>") != 1 or MARKER in html:
        raise ValueError("expected one unmodified pilot page")
    links = " · ".join(f'<a href="../../{BUNDLE.as_posix()}/{name}">{label}</a>'
                       for name, label in LINKS.items())
    aside = f"{MARKER}<strong>Downloads:</strong> {links}</aside>"
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=site) as temporary:
        root = Path(temporary)
        replacement = root / "index.html"
        replacement.write_text(html.replace("</body>", aside + "</body>"), encoding="utf-8")
        shutil.copymode(page, replacement)
        payload = root / "exports"
        payload.mkdir()
        for name, data in files.items():
            (payload / name).write_bytes(data)
        payload.rename(destination)
        try:
            os.replace(replacement, page)
        except OSError:
            destination.rename(payload)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("preview", "site"))
    args = parser.parse_args()
    try:
        if args.target == "site":
            stage_site(build.DEFAULT_OUTPUT, build.ROOT / "site")
        else:
            verify_exports(build.DEFAULT_OUTPUT)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Publication handoff failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified the pilot publication for {args.target}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
