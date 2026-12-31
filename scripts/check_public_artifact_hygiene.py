#!/usr/bin/env python3
"""Reject configured private terms in public text and Office metadata."""

from __future__ import annotations

import argparse
import codecs
import os
import sys
import zlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile


def decode_text(raw: bytes) -> str:
    if raw.startswith((codecs.BOM_UTF32_BE, codecs.BOM_UTF32_LE)):
        encoding = "utf-32"
    elif raw.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)):
        encoding = "utf-16"
    elif raw.startswith(b"\x00<"):
        encoding = "utf-16-be"
    elif raw.startswith(b"<\x00"):
        encoding = "utf-16-le"
    else:
        encoding = "utf-8-sig"
    text = raw.decode(encoding)
    if "\x00" in text:
        raise ValueError("Unsupported text encoding")
    return text


def file_texts(path: Path):
    if not path.is_file():
        raise ValueError("Expected a regular file")
    if path.suffix.lower() not in {".xlsx", ".docx", ".pptx"}:
        yield str(path), decode_text(path.read_bytes())
        return

    found_xml = False
    with ZipFile(path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            raw = archive.read(member)
            is_xml = member.filename.lower().endswith((".xml", ".rels"))
            try:
                text = decode_text(raw)
            except ValueError:
                if is_xml:
                    raise
                # Office packages may include non-text assets such as images.
                continue
            found_xml |= is_xml and bool(text.strip())
            yield f"{path}:{member.filename}", text
    if not found_xml:
        raise ValueError("Expected Office XML metadata")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--forbidden-term", action="append", default=[])
    args = parser.parse_args()

    env_terms = [term.strip() for term in os.environ.get("PUBLIC_ARTIFACT_FORBIDDEN_TERMS", "").split(",") if term.strip()]
    terms = [term.casefold() for term in args.forbidden_term + env_terms if term]
    if not terms:
        raise SystemExit("No forbidden terms configured")

    def diagnostic_location(location: str) -> str:
        folded = location.casefold()
        if not location.isprintable() or any(term in folded for term in terms):
            return "[redacted]"
        return location

    findings = []
    incomplete = False
    for path in args.paths:
        try:
            for location, text in file_texts(path):
                folded = text.casefold()
                if any(term in folded for term in terms):
                    findings.append(diagnostic_location(location))
        except (OSError, ValueError, BadZipFile, RuntimeError, EOFError, zlib.error):
            print(f"Public artifact hygiene incomplete for {diagnostic_location(str(path))}", file=sys.stderr)
            incomplete = True
    if findings:
        print("Public artifact hygiene failed; forbidden content detected in:")
        for finding in findings:
            print(f"- {finding}")
    if incomplete:
        return 2
    if findings:
        return 1
    print(f"Public artifact hygiene passed for {len(args.paths)} paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
