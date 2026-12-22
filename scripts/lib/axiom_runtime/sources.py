"""Format-neutral source intake, adapted from the retained V2 SourceImport contract.

The contract originates in V2 tree 874febe65a9a4a69d19a326eeb15fb0661d14067,
scripts/lib/source_intake.py and source_intake_documents.py. Existing explicit
requirement extraction remains the implementation authority. Parsing never
approves sources or derives effective policy.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import io
import json
from pathlib import Path
import tempfile
from typing import Protocol
import zipfile
import xml.etree.ElementTree as ET

from ..explicit_requirements import extract_explicit_requirements
from ..source_document_text import (ExtractedSourceDocument, SourceLine,
    extract_source_document, line_for_markdown_parser)
from .crypto import canonical_bytes, hash_bytes


MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_REQUIREMENTS = 100000
STATUSES = frozenset(("candidate", "draft", "intake", "review", "approved", "superseded", "retired"))
ORIGINS = frozenset(("author_provided", "repository_assigned", "unverified"))


class SourceError(ValueError):
    """Source is retained as a candidate; no automatic recovery or approval."""


@dataclass(frozen=True)
class SourceReference:
    source_id: str
    source_path: str
    version: str | None = None
    status: str | None = None
    identifier_origin: str = "unverified"


@dataclass(frozen=True)
class ImportedRequirement:
    identifier: str
    statement: str
    locator: str
    position: int
    context: str = ""
    declared_strength: str | None = None
    extraction_row_id: str | None = None
    hierarchy: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedSource:
    format: str
    requirements: tuple[ImportedRequirement, ...]
    warnings: tuple[str, ...] = ()
    structured_json: str | None = None


@dataclass(frozen=True)
class SourceImport:
    source: SourceReference
    source_digest: dict
    adapter_id: str
    parsed: ParsedSource
    source_sha256: str
    derivation_authorized: bool = False
    source_metadata_json: str = "{}"

    def as_dict(self) -> dict:
        # A JSON representation makes tuple dataclasses safe for transport/storage.
        return json.loads(json.dumps(asdict(self), ensure_ascii=False))


class SourceAdapter(Protocol):
    adapter_id: str

    def parse(self, payload: bytes, source: SourceReference) -> ParsedSource: ...


def _label(value, limit=8192):
    return type(value) is str and 0 < len(value) <= limit and not any(ord(c) < 32 for c in value)


class DocumentSourceAdapter:
    adapter_id = "documents-v1"

    def parse(self, payload: bytes, source: SourceReference) -> ParsedSource:
        suffix = Path(source.source_path).suffix.lower()
        if suffix not in (".md", ".markdown", ".txt", ".docx", ".pdf"):
            raise SourceError("source_format_not_supported")
        docx_warnings = set()
        if suffix == ".docx":
            try:
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    entries = archive.infolist()
                    if (len(entries) > 4096 or len({entry.filename for entry in entries}) != len(entries)
                            or sum(entry.file_size for entry in entries) > 32 * 1024 * 1024
                            or any(entry.file_size > 16 * 1024 * 1024 for entry in entries)):
                        raise SourceError("source_docx_expansion_limit")
                    if "word/document.xml" in archive.namelist():
                        document_xml = ET.fromstring(archive.read("word/document.xml"))
                        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                        if any(item.tag == namespace + "hyperlink" for item in document_xml.iter()):
                            docx_warnings.add("docx_hyperlink_targets_not_included_review_required")
                        if any(item.tag == namespace + "instrText" for item in document_xml.iter()):
                            docx_warnings.add("docx_field_codes_not_included_review_required")
                        body = document_xml.find(".//" + namespace + "body")
                        if body is not None and any(block.tag not in {namespace + "p", namespace + "tbl", namespace + "sectPr"}
                                and any(item.text for item in block.iter() if item.tag == namespace + "t") for block in body):
                            docx_warnings.add("docx_non_body_content_not_included_review_required")
                        if any(name.startswith(("word/header", "word/footer", "word/footnotes", "word/endnotes"))
                                and name.endswith(".xml") for name in archive.namelist()):
                            docx_warnings.add("docx_non_body_content_not_included_review_required")
            except ET.ParseError:
                raise SourceError("source_invalid_docx") from None
            except zipfile.BadZipFile as error:
                raise SourceError("source_invalid_docx") from error
        if suffix == ".txt":
            try:
                text = payload.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise SourceError("source_text_utf8_required") from None
            if "\x00" in text:
                raise SourceError("source_text_binary_content_rejected")
            # The existing declaration grammar includes multiline paragraphs,
            # explicit ID headings/lists and ID/Requirement tables. Physical line
            # numbers retain blank gaps, so unrelated prose is not joined across
            # paragraphs. No new SHALL/MUST inference is introduced.
            document = ExtractedSourceDocument("markdown", tuple(
                SourceLine(number, "line:" + str(number), " ".join(line.split()))
                for number, line in enumerate(text.splitlines(), 1) if line.strip()), ())
        else:
            # Existing parsers only accept paths. The controlled private copy
            # contains exactly admitted bytes; the caller's path is never opened.
            with tempfile.TemporaryDirectory(prefix="axiom-source-") as temporary:
                path = Path(temporary) / ("source" + suffix)
                path.write_bytes(payload)
                document = extract_source_document(path)
        headings = {}
        stack = []
        for line in document.lines:
            stripped = line_for_markdown_parser(line).strip()
            if stripped.startswith("#"):
                level = len(stripped) - len(stripped.lstrip("#"))
                stack = stack[:max(level - 1, 0)]
                stack.append(stripped.lstrip("#").strip())
            headings[line.number] = tuple(stack)
        requirements = tuple(ImportedRequirement(item.identifier, item.statement, item.source_line.locator,
            item.source_line.number, item.context, item.strength, item.extraction_row_id,
            headings[item.source_line.number]) for item in extract_explicit_requirements(document))
        return ParsedSource("text" if suffix == ".txt" else document.format, requirements,
                            tuple(sorted(set(document.warnings) | docx_warnings)))


class DocumentSourceAdapterV2:
    """Explicit structural blocks for newly prepared imports, never v1 replay."""
    adapter_id = "documents-v2"

    def parse(self, payload: bytes, source: SourceReference) -> ParsedSource:
        from ..explicit_requirement_blocks_v2 import (
            ExplicitRequirementBlockError, extract_explicit_requirement_blocks_v2,
        )
        formats = {'.md': 'markdown', '.markdown': 'markdown', '.txt': 'text', '.docx': 'docx'}
        format = formats.get(Path(source.source_path).suffix.lower())
        if format is None:
            raise SourceError('source_format_not_supported')
        try:
            blocks = extract_explicit_requirement_blocks_v2(payload, format)
        except ExplicitRequirementBlockError as error:
            raise SourceError(str(error)) from None
        requirements = tuple(ImportedRequirement(item.identifier, item.statement,
            item.source_line.locator, item.source_line.number, item.context,
            item.strength, item.extraction_row_id, item.hierarchy) for item in blocks.requirements)
        structure = {'profile': 'explicit-declaration-blocks-v2',
            'source_parts': [asdict(part) for part in blocks.source_parts],
            'requirements': [{'identifier': item.identifier,
                'declaration_locator': item.source_line.locator,
                'segments': [asdict(segment) for segment in item.segments]}
                for item in blocks.requirements]}
        return ParsedSource(blocks.format, requirements, blocks.warnings,
                            canonical_bytes(structure).decode('utf-8'))


def document_source_adapter(adapter_id):
    """Finite trusted dispatch; source metadata never selects Python modules."""
    if type(adapter_id) is not str:
        raise SourceError('source_adapter_verification_required')
    if adapter_id == DocumentSourceAdapter.adapter_id:
        return DocumentSourceAdapter()
    if adapter_id == DocumentSourceAdapterV2.adapter_id:
        return DocumentSourceAdapterV2()
    raise SourceError('source_adapter_verification_required')


def import_source(source: SourceReference, payload: bytes, adapter: SourceAdapter | None = None,
                  *, source_metadata: dict | None = None) -> SourceImport:
    if (type(source) is not SourceReference or not _label(source.source_id) or not _label(source.source_path)
            or source.version is not None and not _label(source.version)
            or source.status is not None and (type(source.status) is not str or source.status not in STATUSES)
            or type(source.identifier_origin) is not str or source.identifier_origin not in ORIGINS):
        raise SourceError("source_reference_invalid")
    if type(payload) is not bytes or len(payload) > MAX_SOURCE_BYTES:
        raise SourceError("source_payload_limit")
    metadata = {} if source_metadata is None else source_metadata
    if type(metadata) is not dict:
        raise SourceError("source_metadata_invalid")
    for key, expected in (("id", source.source_id), ("source_path", source.source_path),
                          ("version", source.version), ("status", source.status)):
        if key in metadata and metadata[key] != expected:
            raise SourceError("source_registered_reference_changed")
    snapshot = canonical_bytes(metadata).decode("utf-8")
    # Selection is by trusted composition, never by a module name in source metadata.
    selected = DocumentSourceAdapter() if adapter is None else adapter
    if not _label(getattr(selected, "adapter_id", None), 128) or not callable(getattr(selected, "parse", None)):
        raise SourceError("source_explicit_adapter_required")
    parsed = selected.parse(payload, source)
    if (type(parsed) is not ParsedSource or not _label(parsed.format, 128)
            or type(parsed.requirements) is not tuple or len(parsed.requirements) > MAX_REQUIREMENTS
            or type(parsed.warnings) is not tuple or len(parsed.warnings) > 10000
            or any(not _label(item) for item in parsed.warnings)):
        raise SourceError("source_adapter_result_invalid")
    for item in parsed.requirements:
        if (type(item) is not ImportedRequirement or not _label(item.identifier) or not _label(item.locator)
                or type(item.statement) is not str or not item.statement or len(item.statement) > MAX_SOURCE_BYTES
                or type(item.position) is not int or item.position < 1
                or type(item.context) is not str or len(item.context) > 65536
                or item.declared_strength is not None and not _label(item.declared_strength, 128)
                or item.extraction_row_id is not None and not _label(item.extraction_row_id)
                or type(item.hierarchy) is not tuple or len(item.hierarchy) > 1000
                or any(not _label(text) for text in item.hierarchy)):
            raise SourceError("source_requirement_invalid")
    if parsed.structured_json is not None:
        if type(parsed.structured_json) is not str or len(parsed.structured_json.encode()) > MAX_SOURCE_BYTES:
            raise SourceError("source_structured_payload_limit")
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise SourceError("source_duplicate_structured_key")
                result[key] = value
            return result
        def invalid(_):
            raise SourceError("source_nonfinite_structured_value")
        parsed_structure = json.loads(parsed.structured_json, object_pairs_hook=unique, parse_constant=invalid)
        if type(parsed_structure) not in (dict, list):
            raise SourceError("source_structured_object_required")
    return SourceImport(source, hash_bytes(payload).as_dict(), selected.adapter_id, parsed,
                        hashlib.sha256(payload).hexdigest(), source_metadata_json=snapshot)
