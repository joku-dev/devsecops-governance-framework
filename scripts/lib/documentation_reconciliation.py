"""Prepare documentation proposals from repository-relative changes without provider access."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

FUNCTIONAL_ROOTS = (
    "scripts/", ".github/workflows/", "policies/opa/", "architecture/", "model/",
    "apps/", "schemas/", "pipeline-baseline/", "examples/", "adoption-package/",
    ".agents/", ".codex/",
)

# These trees also contain operator guides and test fixtures.
OPERATING_ROOTS = ("services/", "infra/", "config/")


def functional(paths: list[str]) -> list[str]:
    def implementation(path: str) -> bool:
        if path.startswith(FUNCTIONAL_ROOTS):
            return True
        if path.startswith(OPERATING_ROOTS):
            return not (path.lower().endswith((".md", ".rst")) or "/tests/" in path
                        or path.rsplit("/", 1)[-1] == ".gitignore")
        return bool(re.fullmatch(r"requirements-[^/]+\.(?:lock|txt)", path))

    return [path for path in paths if implementation(path)]


def clean_summary(body: str, title: str) -> list[str]:
    """Extract plain text bullets from the merged PR's Summary section."""
    match = re.search(r"(?ims)^##\s+Summary\s*\n(.*?)(?=^##\s+|\Z)", body or "")
    lines = match.group(1).splitlines() if match else []
    bullets = []
    for line in lines:
        line = line.strip()
        if not re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)", line):
            continue
        value = re.sub(r"^(?:[-*+]\s+|\d+[.)]\s+)", "", line)
        value = re.sub(r"`([^`]+)`", r"\1", value)
        value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
        value = html.unescape(re.sub(r"<[^>]*>", "", value)).strip()
        if value and value != "-" and not value.startswith("<!--"):
            bullets.append(value[:240])
        if len(bullets) == 5:
            break
    safe_title = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", title)).strip()
    return bullets or [safe_title[:240]]


def replace_block(text: str, name: str, content: str) -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    block = f"{start}\n{content.rstrip()}\n{end}"
    if start in content or end in content:
        raise ValueError(f"Reserved documentation markers for {name}")
    if start not in text and end not in text:
        return text.rstrip() + "\n\n" + block + "\n"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError(f"Invalid documentation markers for {name}")
    # Literal slicing keeps PR text and repository paths out of regex replacements.
    return text[:text.index(start)] + block + text[text.index(end) + len(end):]


def code_span(path: str) -> str:
    """Keep each Git path on one inventory line, including embedded backticks."""
    value = path.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    fence = "`" * (1 + max((len(run) for run in re.findall(r"`+", value)), default=0))
    pad = " " if value.startswith(("`", " ")) or value.endswith(("`", " ")) else ""
    return fence + pad + value + pad + fence


@dataclass(frozen=True)
class DocumentationProposal:
    heading: str
    inventory: str
    readme_entry: str
    catalog_entry: str
    inventory_entry: str


def prepare_proposal(paths: list[str], *, number: int, revision: str,
                     title: str, body: str) -> DocumentationProposal | None:
    affected = functional(paths)
    if not affected:
        return None
    summary = clean_summary(body, title)
    safe_title = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", title)).strip()
    safe_title = html.escape(safe_title.replace("`", "'")[:240], quote=False)
    heading = f"PR #{number}: {safe_title} (`{revision[:12]}`)"
    details = "\n".join(f"- {html.escape(item, quote=False)}" for item in summary)
    path_list = "\n".join(f"- {code_span(path)}" for path in affected)

    readme_entry = f"## {heading}\n\n{details}\n"
    catalog_entry = (
        f"### {heading}\n\n{details}\n\n"
        "Die fachliche Zuordnung und Auswirkungen auf bestehende Funktionsbereiche "
        "sind vor dem Merge dieses Dokumentations-PRs redaktionell zu prüfen.\n"
    )
    inventory_entry = f"### {heading}\n\n{path_list}\n"

    return DocumentationProposal(heading, path_list, readme_entry, catalog_entry, inventory_entry)
