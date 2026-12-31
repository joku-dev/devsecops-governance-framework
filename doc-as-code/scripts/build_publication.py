#!/usr/bin/env python3
"""Validate and build governed HTML, DOCX and PDF from a publication manifest."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date, datetime
from html import escape
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.dom import minidom
from zipfile import ZipFile

from jsonschema import Draft202012Validator, FormatChecker
import yaml


ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "doc-as-code"
TOOLCHAIN = COMPONENT / "toolchain.env"
DEFAULT_MANIFEST = ROOT / "docs/publishing/doc-as-code-pilot/publication.yaml"
PUBLICATION_SCHEMA = COMPONENT / "schemas/publication.schema.json"
REQUIREMENT_SCHEMA = COMPONENT / "schemas/requirement.schema.json"
DEFAULT_CSS = COMPONENT / "styles/publication.css"
PDF_PATH_FILTER = COMPONENT / "filters/pdf-inline-paths.lua"
DEFAULT_OUTPUT = ROOT / "build/doc-as-code"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def prepare_docx_navigation(path: Path, language: str) -> dict:
    """Populate generated navigation without requiring a desktop field refresh.

    This operates only on the freshly generated Pandoc document. All other ZIP
    members retain their bytes. Page numbers are deliberately absent: layout is
    reader-dependent; the links target actual heading bookmarks instead.
    """
    namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) > 1024 or len({i.filename for i in infos}) != len(infos)
                or sum(i.file_size for i in infos) > 64 * 1024 * 1024):
            raise ValueError("generated DOCX exceeds navigation processing bounds")
        payload = {i.filename: archive.read(i) for i in infos}
    document = minidom.parseString(payload["word/document.xml"])
    styles = minidom.parseString(payload["word/styles.xml"])
    if document.doctype or styles.doctype:
        raise ValueError("generated DOCX must not contain a document type")

    def elements(node, name):
        return list(node.getElementsByTagNameNS(namespace, name))

    def make(dom, tag, **attributes):
        node = dom.createElementNS(namespace, "w:" + tag)
        for key, value in attributes.items():
            node.setAttributeNS(namespace, "w:" + key, str(value))
        return node

    def text(node):
        return "".join(c.data for t in elements(node, "t") for c in t.childNodes
                       if c.nodeType == c.TEXT_NODE)

    def paragraph_property(paragraph, name, value):
        properties = next((p for p in paragraph.childNodes
                           if p.namespaceURI == namespace and p.localName == "pPr"), None)
        if properties is None:
            properties = make(document, "pPr")
            paragraph.insertBefore(properties, paragraph.firstChild)
        for old in elements(properties, name):
            old.parentNode.removeChild(old)
        # CT_PPr is a sequence: these four properties precede spacing,
        # indentation and the remaining paragraph controls.
        prefix = ("pStyle", "keepNext", "keepLines", "pageBreakBefore")
        preceding = set(prefix[:prefix.index(name)])
        position = next((node for node in properties.childNodes if node.nodeType == node.ELEMENT_NODE
                         and (node.namespaceURI != namespace or node.localName not in preceding)), None)
        properties.insertBefore(make(document, name, val=value), position)

    headings = []
    for paragraph in elements(document, "p"):
        style = elements(paragraph, "pStyle")
        match = re.fullmatch(r"Heading([1-3])", style[0].getAttributeNS(namespace, "val")) if style else None
        if match and text(paragraph).strip():
            headings.append((paragraph, int(match[1]), text(paragraph)))
    contents = [node for node in elements(document, "sdt")
                if any(g.getAttributeNS(namespace, "val") == "Table of Contents"
                       for g in elements(node, "docPartGallery"))]
    if len(contents) != 1:
        raise ValueError("generated DOCX requires exactly one Pandoc contents placeholder")
    existing = elements(document, "bookmarkStart")
    names = {node.getAttributeNS(namespace, "name") for node in existing}
    identifier = max((int(node.getAttributeNS(namespace, "id")) for node in existing), default=-1) + 1
    marker = contents[0]
    parent = marker.parentNode
    title = make(document, "p")
    paragraph_property(title, "pStyle", "TOCHeading")
    run = make(document, "r"); label = make(document, "t")
    label.appendChild(document.createTextNode("Inhaltsverzeichnis" if language.lower().startswith("de") else "Contents"))
    run.appendChild(label); title.appendChild(run)
    if headings:
        parent.insertBefore(title, marker)
    for index, (heading, level, label) in enumerate(headings, 1):
        anchor = "AXIOMContents" + str(index)
        while anchor in names:
            anchor += "x"
        names.add(anchor)
        start = make(document, "bookmarkStart", id=identifier, name=anchor)
        # A bookmark is inserted after pPr, without replacing existing anchors.
        position = next((n for n in heading.childNodes
                         if not (n.namespaceURI == namespace and n.localName == "pPr")), None)
        heading.insertBefore(start, position)
        heading.appendChild(make(document, "bookmarkEnd", id=identifier)); identifier += 1
        paragraph = make(document, "p")
        paragraph_property(paragraph, "pStyle", "AXIOMContents" + str(level))
        link = make(document, "hyperlink", anchor=anchor, history="1")
        run = make(document, "r"); value = make(document, "t")
        value.setAttribute("xml:space", "preserve")
        value.appendChild(document.createTextNode(label)); run.appendChild(value)
        link.appendChild(run); paragraph.appendChild(link)
        parent.insertBefore(paragraph, marker)
    parent.removeChild(marker)
    if headings:
        paragraph_property(headings[0][0], "pageBreakBefore", "1")
    existing_styles = {node.getAttributeNS(namespace, "styleId") for node in elements(styles, "style")}
    for level in range(1, 4):
        name = "AXIOMContents" + str(level)
        if name in existing_styles:
            raise ValueError("generated DOCX contents style already exists")
        style = make(styles, "style", type="paragraph", styleId=name)
        style.appendChild(make(styles, "name", val=name))
        style.appendChild(make(styles, "basedOn", val="Normal"))
        properties = make(styles, "pPr")
        properties.appendChild(make(styles, "keepNext", val="0"))
        properties.appendChild(make(styles, "keepLines", val="1"))
        properties.appendChild(make(styles, "spacing", after="30", line="240", lineRule="auto"))
        properties.appendChild(make(styles, "ind", left=(level - 1) * 240))
        style.appendChild(properties)
        font = make(styles, "rPr"); font.appendChild(make(styles, "sz", val="22"))
        style.appendChild(font); styles.documentElement.appendChild(style)
    kept_tables = 0
    for table in elements(document, "tbl"):
        ancestor = table.parentNode
        nested = False
        while ancestor:
            nested |= ancestor.namespaceURI == namespace and ancestor.localName == "tbl"
            ancestor = ancestor.parentNode
        rows = [n for n in table.childNodes if n.namespaceURI == namespace and n.localName == "tr"]
        if nested or not rows or len(rows) > 6 or len(text(table)) > 1500 or elements(table, "tbl"):
            continue
        for index, row in enumerate(rows):
            properties = next((n for n in row.childNodes if n.namespaceURI == namespace and n.localName == "trPr"), None)
            if properties is None:
                properties = make(document, "trPr"); row.insertBefore(properties, row.firstChild)
            if not elements(properties, "cantSplit"):
                properties.appendChild(make(document, "cantSplit"))
            for paragraph in elements(row, "p"):
                paragraph_property(paragraph, "keepNext", "1" if index < len(rows) - 1 else "0")
        kept_tables += 1
    payload["word/document.xml"] = document.toxml(encoding="UTF-8")
    payload["word/styles.xml"] = styles.toxml(encoding="UTF-8")
    with tempfile.TemporaryDirectory(prefix="docx-navigation-", dir=path.parent) as temporary:
        candidate = Path(temporary) / path.name
        with ZipFile(candidate, "w") as archive:
            for info in infos:
                archive.writestr(info, payload[info.filename])
        candidate.replace(path)
    return {"profile": "linked-headings-no-page-numbers-v1", "heading_links": len(headings),
            "short_tables_kept_together": kept_tables, "desktop_field_refresh_required": False}


def input_bytes(path: Path, inputs: dict[Path, str] | None = None) -> bytes:
    """Hash the same bytes consumed by the parser, rather than a later reread."""
    content = path.read_bytes()
    if inputs is not None:
        digest = hashlib.sha256(content).hexdigest()
        if path in inputs and inputs[path] != digest:
            raise ValueError(f"publication input changed while reading: {path}")
        inputs[path] = digest
    return content


def read_yaml(path: Path, inputs: dict[Path, str] | None = None) -> dict:
    value = yaml.safe_load(input_bytes(path, inputs).decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.relative_to(ROOT)} must contain a YAML mapping")
    return value


def parse_frontmatter(path: Path, inputs: dict[Path, str] | None = None) -> tuple[dict, str]:
    content = input_bytes(path, inputs).decode("utf-8")
    match = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", content, re.DOTALL)
    if not match:
        raise ValueError(f"{path.relative_to(ROOT)} must start with YAML frontmatter")
    metadata = yaml.safe_load(match.group(1))
    if not isinstance(metadata, dict):
        raise ValueError(f"{path.relative_to(ROOT)} frontmatter must be a YAML mapping")
    return metadata, content[match.end():].lstrip()


def validate_schema(instance: dict, schema_path: Path, label: str,
                    inputs: dict[Path, str] | None = None) -> None:
    schema = json.loads(input_bytes(schema_path, inputs).decode("utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.absolute_path))
    if errors:
        details = []
        for error in errors:
            location = ".".join(str(part) for part in error.absolute_path) or "<root>"
            details.append(f"{location}: {error.message}")
        raise ValueError(f"{label} failed schema validation: {'; '.join(details)}")


def json_safe(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def load_publication(manifest_path: Path, *, inputs: dict[Path, str] | None = None) -> tuple[dict, list[dict]]:
    manifest_path = manifest_path.resolve()
    publishing_root = (ROOT / "docs/publishing").resolve()
    if not manifest_path.is_relative_to(publishing_root) or manifest_path.name != "publication.yaml":
        raise ValueError("publication manifest must be named publication.yaml under docs/publishing/")
    if not manifest_path.is_file():
        raise ValueError(f"publication manifest not found: {manifest_path}")
    manifest = json_safe(read_yaml(manifest_path, inputs))
    validate_schema(manifest, PUBLICATION_SCHEMA, manifest_path.relative_to(ROOT).as_posix(), inputs)

    publication_root = manifest_path.parent
    seen_paths: set[Path] = set()
    requirement_ids: set[str] = set()
    sections: list[dict] = []
    for position, declaration in enumerate(manifest["sections"], start=1):
        path = (publication_root / declaration["path"]).resolve()
        if not path.is_relative_to(publication_root):
            raise ValueError(f"section {position} escapes the publication directory")
        if path in seen_paths:
            raise ValueError(f"section path is declared more than once: {declaration['path']}")
        seen_paths.add(path)
        if path.suffix.lower() != ".md" or not path.is_file():
            raise ValueError(f"section is not an existing Markdown file: {declaration['path']}")
        entry = {"position": position, "kind": declaration["kind"], "path": path}
        if declaration["kind"] == "requirement":
            requirements_root = (publication_root / "requirements").resolve()
            if not path.is_relative_to(requirements_root):
                raise ValueError(f"requirement section must stay under requirements/: {declaration['path']}")
            metadata, body = parse_frontmatter(path, inputs)
            metadata = json_safe(metadata)
            validate_schema(metadata, REQUIREMENT_SCHEMA, path.relative_to(ROOT).as_posix(), inputs)
            if metadata["id"] in requirement_ids:
                raise ValueError(f"duplicate requirement id: {metadata['id']}")
            requirement_ids.add(metadata["id"])
            entry.update({"metadata": metadata, "body": body})
        else:
            content = input_bytes(path, inputs).decode("utf-8")
            if content.startswith("---"):
                raise ValueError(f"chapter must not define separate frontmatter: {declaration['path']}")
            entry["body"] = content.strip() + "\n"
        sections.append(entry)
    return manifest, sections


def assembled_markdown(manifest: dict, sections: list[dict]) -> str:
    metadata = {
        "title": manifest["title"],
        "lang": manifest["language"],
        "date": manifest["version"],
        "document-id": manifest["id"],
    }
    parts = ["---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False).strip() + "\n---\n"]
    for section in sections:
        if section["kind"] == "requirement":
            requirement = section["metadata"]
            parts.append(
                f"# {requirement['id']}: {requirement['title']}\n\n"
                f"| Merkmal | Wert |\n|---|---|\n"
                f"| Status | {requirement['status']} |\n"
                f"| Normativer Grad | {requirement['normative_level']} |\n"
                f"| Verantwortlich | {requirement['owner']} |\n"
                f"| Gültig ab | {requirement['effective_from']} |\n\n"
                f"{section['body'].strip()}\n"
            )
        else:
            parts.append(section["body"].strip() + "\n")
    return "\n\n".join(parts).rstrip() + "\n"


def requirement_index(manifest: dict, sections: list[dict], inputs: dict[Path, str] | None = None) -> dict:
    requirements = []
    for section in sections:
        if section["kind"] != "requirement":
            continue
        metadata = section["metadata"]
        requirements.append({
            **metadata,
            "position": section["position"],
            "path": section["path"].relative_to(ROOT).as_posix(),
            "sha256": inputs[section["path"]] if inputs is not None else sha256(section["path"]),
        })
    return {
        "schema_version": 1,
        "publication_id": manifest["id"],
        "publication_version": manifest["version"],
        "requirements": requirements,
    }


def load_toolchain(inputs: dict[Path, str] | None = None) -> dict[str, str]:
    values = {}
    for line in input_bytes(TOOLCHAIN, inputs).decode("utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, raw_value = stripped.partition("=")
        if not separator or not key.isidentifier() or not raw_value:
            raise ValueError(f"invalid toolchain setting: {line}")
        parsed_value = shlex.split(raw_value)
        value = " ".join(parsed_value)
        if not value:
            raise ValueError(f"invalid toolchain setting: {line}")
        values[key] = value
    required = {"PANDOC_VERSION", "PANDOC_ARCHIVE_URL", "PANDOC_ARCHIVE_NAME", "PANDOC_ARCHIVE_SHA256", "PDF_ENGINE", "PDF_MAIN_FONT", "PDF_MARGIN", "PDF_PACKAGES"}
    missing = sorted(required - values.keys())
    if missing:
        raise ValueError(f"toolchain configuration is missing: {', '.join(missing)}")
    return values


def run(command: list[str]) -> str:
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(command)}\n{detail}")
    return completed.stdout.strip()


def publication_output_path(output: Path) -> Path:
    """Resolve aliases of the repository, without following links below it."""
    output = output.absolute()
    if ".." in output.parts:
        raise ValueError("generated publication outputs must stay under build/")
    for ancestor in reversed((output, *output.parents)):
        try:
            same_root = ancestor.samefile(ROOT)
        except OSError:
            continue
        if same_root:
            relative = output.relative_to(ancestor)
            if relative.parts and relative.parts[0] == "build":
                return ROOT / relative
            break
    raise ValueError("generated publication outputs must stay under build/")


@contextmanager
def output_directory(output: Path, *, create: bool = True):
    """Keep every destination lookup anchored to directories opened without links."""
    output = publication_output_path(output)
    build_root = ROOT / "build"
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(ROOT, flags)
    try:
        for part in ("build", *output.relative_to(build_root).parts):
            if create:
                try:
                    os.mkdir(part, dir_fd=descriptor)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def check_destinations(descriptor: int, names: list[str]) -> None:
    for name in names:
        try:
            info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"publication output must be a regular file, not a link: {name}")


def check_inputs(inputs: dict[Path, str]) -> None:
    for path, digest in inputs.items():
        if sha256(path) != digest:
            raise ValueError(f"publication input changed during build: {path}")


def publish_products(descriptor: int, output: Path, products: list[Path], inputs: dict[Path, str]) -> None:
    """Stage complete files on the destination filesystem, then replace entries.

    Directory descriptors prevent a swapped path from redirecting writes. The
    file set is not a crash-atomic transaction; provenance is replaced last.
    """
    staged = []
    try:
        check_destinations(descriptor, [path.name for path in products])
        for product in products:
            name = "." + product.name + "." + os.urandom(16).hex()
            handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o644, dir_fd=descriptor)
            staged.append((name, product.name))
            with os.fdopen(handle, "wb") as target, product.open("rb") as source:
                shutil.copyfileobj(source, target)
        check_inputs(inputs)
        with output_directory(output, create=False) as current:
            expected, observed = os.fstat(descriptor), os.fstat(current)
            if (expected.st_dev, expected.st_ino) != (observed.st_dev, observed.st_ino):
                raise ValueError("publication output directory changed during build")
        check_destinations(descriptor, [path.name for path in products])
        for source, target in staged:
            os.replace(source, target, src_dir_fd=descriptor, dst_dir_fd=descriptor)
    finally:
        for source, _ in staged:
            try:
                os.unlink(source, dir_fd=descriptor)
            except FileNotFoundError:
                pass


def validate_pdf(path: Path) -> None:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF readback requires the locked Python validation dependencies") from exc
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted or not reader.pages:
                raise ValueError("PDF must be unencrypted and contain pages")
            # Traverse page/content objects; a header or EOF marker alone does
            # not establish a readable publication. This is not visual QA.
            has_text = False
            for page in reader.pages:
                has_text |= bool((page.extract_text() or "").strip())
            if not has_text:
                raise ValueError("PDF publication contains no readable text")
    except Exception as exc:
        raise ValueError("generated publication PDF failed readback") from exc


def build(manifest_path: Path, css: Path, output: Path, pandoc_archive: Path | None) -> list[Path]:
    manifest_path = manifest_path.resolve()
    css = css.resolve()
    output = publication_output_path(output)
    if not css.is_relative_to(ROOT) or not css.is_file():
        raise ValueError("publication CSS must be an existing file inside the repository")
    inputs: dict[Path, str] = {}
    manifest, sections = load_publication(manifest_path, inputs=inputs)
    toolchain = load_toolchain(inputs)
    css_bytes = input_bytes(css, inputs)
    filter_bytes = input_bytes(PDF_PATH_FILTER, inputs)
    implementation = Path(__file__).resolve()
    input_bytes(implementation, inputs)
    pandoc = shutil.which("pandoc")
    if not pandoc:
        raise RuntimeError("Pandoc is required; install the pinned version 3.12")
    version_output = run([pandoc, "--version"]).splitlines()[0]
    version_match = re.search(r"\bpandoc\s+(\d+\.\d+)", version_output)
    if not version_match or version_match.group(1) != toolchain["PANDOC_VERSION"]:
        raise RuntimeError(f"expected Pandoc {toolchain['PANDOC_VERSION']}, found: {version_output}")
    archive_hash = None
    if pandoc_archive is not None:
        pandoc_archive = pandoc_archive.resolve()
        if not pandoc_archive.is_file():
            raise ValueError(f"Pandoc archive not found: {pandoc_archive}")
        archive_hash = sha256(pandoc_archive)
        if archive_hash != toolchain["PANDOC_ARCHIVE_SHA256"]:
            raise RuntimeError("Pandoc archive hash does not match the configured release")
        inputs[pandoc_archive] = archive_hash
    pdf_engine = shutil.which(toolchain["PDF_ENGINE"])
    if not pdf_engine:
        raise RuntimeError(f"{toolchain['PDF_ENGINE']} is required to create the PDF export")
    pdf_engine_version = run([pdf_engine, "--version"]).splitlines()[0]

    stem = re.sub(r"[^a-z0-9]+", "-", manifest["id"].lower()).strip("-")
    names = [f"{stem}.html", f"{stem}.docx", f"{stem}.pdf", "requirements-index.json",
             "doc-as-code.css", "publication-provenance.json"]
    with output_directory(output) as descriptor, tempfile.TemporaryDirectory(prefix="doc-as-code-") as temporary:
        check_destinations(descriptor, names)
        candidate = Path(temporary)
        html_path, docx_path, pdf_path, index_path, css_copy, provenance_path = [candidate / name for name in names]
        css_copy.write_bytes(css_bytes)
        index_path.write_text(json.dumps(requirement_index(manifest, sections, inputs), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        assembled = candidate / "publication.md"
        assembled.write_text(assembled_markdown(manifest, sections), encoding="utf-8")
        pdf_filter = candidate / "pdf-inline-paths.lua"
        pdf_filter.write_bytes(filter_bytes)
        resource_paths = [manifest_path.parent, ROOT]
        common = [
            pandoc, str(assembled), "--from=gfm+yaml_metadata_block", "--standalone", "--toc",
            f"--resource-path={':'.join(str(path) for path in resource_paths)}",
        ]
        run(common + [f"--css={css_copy.name}", "--to=html5", "-o", str(html_path)])
        run(common + ["--to=docx", "-o", str(docx_path)])
        docx_navigation = prepare_docx_navigation(docx_path, manifest["language"])
        run(common + [
            f"--lua-filter={pdf_filter}", f"--pdf-engine={pdf_engine}",
            f"--variable=mainfont:{toolchain['PDF_MAIN_FONT']}",
            f"--variable=geometry:margin={toolchain['PDF_MARGIN']}",
            "--to=pdf", "-o", str(pdf_path),
        ])
        validate_pdf(pdf_path)
        html_content = html_path.read_text(encoding="utf-8")
        download_links = (
            '<nav class="publication-downloads" aria-label="Publication downloads">'
            '<strong>Download this publication:</strong> '
            f'<a href="{escape(docx_path.name)}">Word (.docx)</a> · '
            f'<a href="{escape(pdf_path.name)}">PDF</a> · '
            '<a href="requirements-index.json">Requirements index</a> · '
            '<a href="publication-provenance.json">Build provenance</a></nav>'
        )
        if "</body>" not in html_content:
            raise RuntimeError("Pandoc standalone HTML has no closing body element")
        html_path.write_text(html_content.replace("</body>", download_links + "</body>"), encoding="utf-8")
        try:
            revision = run(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
        except RuntimeError:
            revision = "unavailable"
        products = [html_path, docx_path, pdf_path, index_path]
        source_records = []
        for section in sections:
            record = {"kind": section["kind"], "path": section["path"].relative_to(ROOT).as_posix(),
                      "sha256": inputs[section["path"]]}
            if section["kind"] == "requirement":
                record["requirement_id"] = section["metadata"]["id"]
            source_records.append(record)
        provenance = {
            "schema_version": 2, "document_id": manifest["id"], "document_version": manifest["version"],
            "title": manifest["title"], "classification": manifest["publication_class"],
            "source_of_truth": manifest["source_of_truth"], "language": manifest["language"],
            "document_status": manifest["status"], "manifest_path": manifest_path.relative_to(ROOT).as_posix(),
            "manifest_sha256": inputs[manifest_path], "sources": source_records,
            "stylesheet_path": css.relative_to(ROOT).as_posix(), "stylesheet_sha256": inputs[css],
            "pdf_filters": [{"path": PDF_PATH_FILTER.relative_to(ROOT).as_posix(), "sha256": inputs[PDF_PATH_FILTER]}],
            "docx_navigation": {**docx_navigation, "implementation_path": implementation.relative_to(ROOT).as_posix(),
                                "implementation_sha256": inputs[implementation]},
            "build_inputs": [{"path": path.relative_to(ROOT).as_posix(), "sha256": digest}
                             for path, digest in inputs.items() if path.is_relative_to(ROOT)],
            "git_revision": revision,
            "renderer": {"name": "Pandoc", "version": toolchain["PANDOC_VERSION"],
                         "archive_sha256": archive_hash, "archive_hash_verified": archive_hash is not None},
            "pdf_engine": {"name": toolchain["PDF_ENGINE"], "version": pdf_engine_version},
            "outputs": {path.name: {"sha256": sha256(path)} for path in products},
        }
        provenance_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        publish_products(descriptor, output, [*products, css_copy, provenance_path], inputs)
    return [output / name for name in (*names[:4], names[-1])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--css", type=Path, default=DEFAULT_CSS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="generated output under build/")
    parser.add_argument("--pandoc-archive", type=Path, help="verify and record the release archive used in CI")
    parser.add_argument("--validate-only", action="store_true", help="validate manifest and sources without rendering")
    args = parser.parse_args()
    manifest = args.manifest if args.manifest.is_absolute() else ROOT / args.manifest
    output = args.output if args.output.is_absolute() else ROOT / args.output
    try:
        if args.validate_only:
            publication, sections = load_publication(manifest)
            count = sum(section["kind"] == "requirement" for section in sections)
            print(f"Validated {publication['id']} with {len(sections)} sections and {count} requirements")
        else:
            for path in build(manifest, args.css, output, args.pandoc_archive):
                print(f"Wrote {path.relative_to(ROOT)}")
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"Publication build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
