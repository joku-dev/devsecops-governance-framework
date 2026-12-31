#!/usr/bin/env python3
"""Render governance documents from repository-managed sources."""

from __future__ import annotations

from html import escape
from pathlib import Path
import argparse
import os
import re
import shutil
import stat
import subprocess
import tempfile
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

import yaml


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "model"
CATALOG_PATH = MODEL / "documents" / "governance-documents.yaml"
RENDERING_PATH = MODEL / "documents" / "governance-document-rendering.yaml"
OUT_DIR = ROOT / "generated" / "documents"
DOCX_TIMEOUT_SECONDS = 120


def load_yaml(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def markdown_to_html(markdown: str) -> str:
    lines = markdown.splitlines()
    html = []
    in_list = False
    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            if in_list:
                html.append("</ul>")
                in_list = False
            continue
        if stripped.startswith("### "):
            if in_list:
                html.append("</ul>")
                in_list = False
            html.append(f"<h3>{escape(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            if in_list:
                html.append("</ul>")
                in_list = False
            html.append(f"<h2>{escape(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            if in_list:
                html.append("</ul>")
                in_list = False
            html.append(f"<h1>{escape(stripped[2:])}</h1>")
        elif stripped.startswith("- "):
            if not in_list:
                html.append("<ul>")
                in_list = True
            html.append(f"<li>{escape(stripped[2:])}</li>")
        else:
            if in_list:
                html.append("</ul>")
                in_list = False
            paragraph = (
                escape(stripped)
                .replace("**", "")
                .replace("`", "")
            )
            html.append(f"<p>{paragraph}</p>")
    if in_list:
        html.append("</ul>")
    return "\n".join(html)


def build_front_matter(document: dict, profile: dict) -> str:
    return "\n".join(
        [
            f"# {document['title']}",
            "",
            f"Document ID: `{document['id']}`",
            f"Document Type: `{document['type']}`",
            f"Status: `{document['status']}`",
            f"Document Number: `{profile['document_number']}`",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| Prepared by | {profile['prepared_by']} |",
            f"| Approved by | {profile['approved_by']} |",
            f"| Endorsed by | {profile['endorsed_by'] or '-'} |",
            f"| Authorized by | {profile['authorized_by']} |",
            f"| Area of application | {profile['area_of_application']} |",
            "",
            "## Record of Revisions",
            "",
            "| Version | Brief description of change | Date |",
            "| --- | --- | --- |",
            f"| {profile['version']} | {profile['revision_description']} | {profile['revision_date']} |",
            "",
            f"Purpose: {profiled_purpose(document)}",
            "",
        ]
    )


def profiled_purpose(document: dict) -> str:
    return document.get("purpose", "")


def build_rendered_markdown(document: dict, profile: dict, source_markdown: str) -> str:
    front_matter = build_front_matter(document, profile)
    tail = "\n".join(
        [
            "",
            "## Entry Into Force",
            "",
            profile["entry_into_force"],
            "",
            "## Repository Source",
            "",
            f"Rendered from `{document['repository_path']}` using `scripts/render_governance_documents.py`.",
            "",
        ]
    )
    # Pandoc requires a paragraph boundary before ATX headings; a single
    # newline merges the source title/footer heading into the previous text.
    return front_matter.rstrip() + "\n\n" + source_markdown.strip() + "\n\n" + tail.lstrip()


def build_html(document: dict, rendered_markdown: str) -> str:
    body = markdown_to_html(rendered_markdown)
    title = escape(document["title"])
    return "\n".join(
        [
            "<!doctype html>",
            "<html lang=\"en\">",
            "<head>",
            "  <meta charset=\"utf-8\">",
            f"  <title>{title}</title>",
            "  <style>",
            "    body { font-family: Arial, sans-serif; margin: 40px auto; max-width: 900px; line-height: 1.6; color: #222; }",
            "    h1, h2, h3 { color: #0d2b45; }",
            "    table { border-collapse: collapse; width: 100%; margin: 1rem 0; }",
            "    th, td { border: 1px solid #ccc; padding: 8px; text-align: left; vertical-align: top; }",
            "    code { background: #f4f4f4; padding: 0.1rem 0.3rem; }",
            "  </style>",
            "</head>",
            "<body>",
            body,
            "</body>",
            "</html>",
        ]
    )


def maybe_render_docx(markdown_path: Path, docx_path: Path, *, required=False, document_id=None) -> bool:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        if required:
            raise ValueError("DOCX export requires available Pandoc; existing outputs are preserved")
        return False
    try:
        result = subprocess.run(
            [pandoc, str(markdown_path), "-o", str(docx_path)],
            capture_output=True, text=True, check=False, timeout=DOCX_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Pandoc DOCX conversion timed out") from error
    if result.returncode:
        raise ValueError(f"Pandoc DOCX conversion failed with exit {result.returncode}")
    try:
        with ZipFile(docx_path) as archive:
            if len(archive.infolist()) > 4096 or sum(p.file_size for p in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("package exceeds the readback bound")
            if len(set(archive.namelist())) != len(archive.namelist()):
                raise ValueError("duplicate package members")
            if archive.testzip() is not None:
                raise ValueError("corrupt package member")
            types = ET.fromstring(archive.read("[Content_Types].xml"))
            relationships = ET.fromstring(archive.read("_rels/.rels"))
            root = ET.fromstring(archive.read("word/document.xml"))
        if not any(node.get("PartName") == "/word/document.xml"
                and node.get("ContentType") == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
                for node in types.findall("{http://schemas.openxmlformats.org/package/2006/content-types}Override")):
            raise ValueError("Word document content type is missing")
        if not any(node.get("Type") == "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
                and node.get("Target") in ("word/document.xml", "/word/document.xml") and node.get("TargetMode") != "External"
                for node in relationships.findall("{http://schemas.openxmlformats.org/package/2006/relationships}Relationship")):
            raise ValueError("package document relationship is missing")
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        text = "".join(root.itertext())
        if (root.tag != namespace + "document" or root.find(namespace + "body") is None
                or not document_id or document_id not in text):
            raise ValueError("document identity or body is missing")
    except (OSError, KeyError, BadZipFile, ET.ParseError, ValueError) as error:
        raise ValueError("DOCX readback failed: " + str(error)[:200]) from error
    return True


def render_document(document: dict, profile: dict, *, output_dir=None, require_docx=False) -> dict:
    source_path = ROOT / document["repository_path"]
    source_markdown = source_path.read_text(encoding="utf-8")
    rendered_markdown = build_rendered_markdown(document, profile, source_markdown)

    stem = document["id"].lower()
    output_dir = Path(output_dir) if output_dir is not None else OUT_DIR
    md_path = output_dir / f"{stem}.rendered.md"
    html_path = output_dir / f"{stem}.html"
    docx_path = output_dir / f"{stem}.docx"

    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(rendered_markdown, encoding="utf-8")
    html_path.write_text(build_html(document, rendered_markdown), encoding="utf-8")
    docx_created = maybe_render_docx(md_path, docx_path, required=require_docx, document_id=document["id"])

    return {
        "id": document["id"],
        "markdown": md_path,
        "html": html_path,
        "docx": docx_path if docx_created else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--document-id", action="append", dest="document_ids")
    parser.add_argument("--require-docx", action="store_true", help="Refuse missing Pandoc or any failed DOCX export")
    args = parser.parse_args()

    try:
        catalog = load_yaml(CATALOG_PATH)["documents"]
        profiles = load_yaml(RENDERING_PATH)["render_profiles"]
        selected = [doc for doc in catalog if doc["type"] in {"policy", "directive"}]
        identities = [doc["id"] for doc in selected]
        if (any(not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", identity)
                for identity in identities) or len({identity.lower() for identity in identities}) != len(identities)):
            raise ValueError("document identities must be unique safe output names")
        if args.document_ids:
            wanted = set(args.document_ids)
            unknown = wanted - set(identities)
            if unknown:
                raise ValueError("unknown or unsupported document IDs: " + ", ".join(sorted(unknown)))
            selected = [doc for doc in selected if doc["id"] in wanted]
        if not selected:
            raise ValueError("no policy or directive documents selected")

        # Prepare and read back the whole selected batch before replacing any
        # existing output. Individual promotion uses ordinary filesystem replace;
        # this is not a multi-file crash-atomic publication protocol.
        OUT_DIR.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".axiom-document-render-", dir=OUT_DIR.parent) as folder:
            rendered = []
            for document in selected:
                previous_docx = OUT_DIR / (document["id"].lower() + ".docx")
                rendered.append(render_document(document, profiles[document["id"]], output_dir=folder,
                    require_docx=args.require_docx or previous_docx.exists()))
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            for item in rendered:
                for key in ("markdown", "html", "docx"):
                    if item[key] is not None:
                        target = OUT_DIR / item[key].name
                        if target.is_file() and not target.is_symlink():
                            # Replacing a staging file must preserve the prior
                            # output's access permissions, independently of umask.
                            item[key].chmod(stat.S_IMODE(target.stat().st_mode) & 0o777)
                        os.replace(item[key], target)
                        item[key] = target
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))

    for item in rendered:
        print(f"Wrote {item['markdown'].relative_to(ROOT)}")
        print(f"Wrote {item['html'].relative_to(ROOT)}")
        if item["docx"] is not None:
            print(f"Wrote {item['docx'].relative_to(ROOT)}")
        else:
            print(f"Skipped DOCX for {item['id']} because pandoc is not available")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
