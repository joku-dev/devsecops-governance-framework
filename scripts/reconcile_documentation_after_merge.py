#!/usr/bin/env python3
"""Prepare a human-reviewed documentation update for a merged functional PR."""

from __future__ import annotations

import argparse
import html
import sys
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

if __package__:
    from .lib.documentation_reconciliation import clean_summary, functional, prepare_proposal, replace_block
else:
    from lib.documentation_reconciliation import clean_summary, functional, prepare_proposal, replace_block


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
CATALOG = ROOT / "docs/operations/guides/repository-function-catalog.md"
INVENTORY = ROOT / "docs/operations/guides/repository-technical-function-inventory.md"
AUDIT = ROOT / "generated/reports/documentation-refresh-audit.md"
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)|<((?:\.\.?/|/)[^>]+)>")


def changed_paths(base: str, merge: str) -> list[str]:
    # Report both sides of moves. A move out of an implementation tree
    # must still report the removed implementation, regardless of Git config.
    result = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", "--end-of-options", base, merge, "--"],
        cwd=ROOT, check=True, capture_output=True,
    )
    return sorted({name.decode("utf-8") for name in result.stdout.split(b"\0") if name})


def link_audit() -> list[tuple[str, str]]:
    broken: list[tuple[str, str]] = []
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout.split("\0")
    for source in filter(None, tracked):
        source_path = ROOT / source
        try:
            content = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        # An HTML end tag such as </picture> resembles an angle-bracket
        # root path. Explicit Markdown destinations always remain links.
        tags = {name.lower() for name in re.findall(r"<([A-Za-z][\w-]*)(?=[\s>])", content)}
        for match in MARKDOWN_LINK.finditer(content):
            if match.group(2) and match.group(2)[1:].lower() in tags:
                continue
            target = (match.group(1) or match.group(2)).strip()
            target = target.split(" ", 1)[0].strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            decoded = unquote(parsed.path)
            candidate = (source_path.parent / decoded).resolve() if not decoded.startswith("/") else (ROOT / decoded.lstrip("/")).resolve()
            if not candidate.exists():
                broken.append((source, target))
    return sorted(set(broken))


def render(args: argparse.Namespace) -> bool:
    paths = changed_paths(args.base, args.merge)
    proposal = prepare_proposal(paths, number=args.pr, revision=args.merge, title=args.title, body=args.body)
    if proposal is None:
        return False

    sections = (
        (README, "DOCS_REFRESH_LATEST", proposal.readme_entry),
        (CATALOG, "DOCS_REFRESH_CATALOG", proposal.catalog_entry),
        (INVENTORY, "DOCS_REFRESH_INVENTORY", proposal.inventory_entry),
    )
    # Validate all existing sections before changing any of the three files.
    updates = [(file, replace_block(file.read_text(encoding="utf-8"), marker, entry))
               for file, marker, entry in sections]
    for file, content in updates:
        file.write_text(content, encoding="utf-8")

    broken = link_audit()
    audit_status = "keine lokalen Markdown-Zielpfade fehlen" if not broken else f"{len(broken)} fehlende lokale Markdown-Zielpfade"
    build_status = args.docs_build_status or "nicht ausgeführt"
    lines = [
        "# Dokumentationsabgleich nach Merge", "",
        f"Auslöser: {proposal.heading}", "",
        "## Ergebnis", "",
        f"- Lokale Markdown-Linkprüfung: {audit_status}.",
        f"- `mkdocs build --strict`: {build_status}.",
        "- Der PR-Inhalt stammt aus der PR-Zusammenfassung und den geänderten Pfaden; "
        "fachliche Bedeutung und Querverweise benötigen menschliche Prüfung.", "",
        "## Betroffene Implementierungspfade", "", proposal.inventory, "",
        "## Fehlende lokale Markdown-Ziele", "",
    ]
    if broken:
        lines.extend(f"- `{source}` → `{target}`" for source, target in broken)
    else:
        lines.append("Keine gefunden.")
    lines += ["", "## Redaktionelle Prüfpunkte", "", "- README-Einstieg und Funktionsumfang aktualisieren.",
              "- Funktion fachlich im Katalog dem passenden Bereich zuordnen und Eingaben, Ablauf, Ergebnisse sowie Grenzen beschreiben.",
              "- Technische Inventareinträge und Navigations-/Querverweise ergänzen.",
              "- Prüfen, ob Foundation, Governance-, Demo-, Release- oder Consumer-Dokumentation betroffen ist.", ""]
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    AUDIT.write_text("\n".join(lines), encoding="utf-8")
    return True


def inventory_snapshot(root: Path) -> str:
    """Match the historical inventory scope, including nested script paths."""
    groups = {
        "Python": ["scripts/*.py"],
        "Shell": ["scripts/*.sh"],
        "Web": ["scripts/*." + ext for ext in ("mjs", "js", "html", "css")],
        "Workflows": [".github/workflows/*.yml", ".github/workflows/*.yaml"],
        "OPA": ["policies/opa/*.rego"],
    }
    sections = []
    total = 0
    for name, patterns in groups.items():
        raw = subprocess.check_output(["git", "ls-files", "-z", "--", *patterns], cwd=root)
        paths = [path.decode("utf-8") for path in raw.split(b"\0") if path]
        total += len(paths)
        sections.append(f"<details><summary>{name} · {len(paths)}</summary>\n"
                        "<pre>" + "\n".join(html.escape(path) for path in paths) + "</pre>\n</details>")
    return f"**{total} Dateien**\n\n" + "\n\n".join(sections)


def inventory_command(check: bool) -> int:
    text = INVENTORY.read_text(encoding="utf-8")
    updated = replace_block(text, "TRACKED_INVENTORY", inventory_snapshot(ROOT))
    if check and text != updated:
        print("Inventory drift. Review the diff after --update-inventory.")
        return 1
    if not check:
        INVENTORY.write_text(updated, encoding="utf-8")
    return 0


def main() -> int:
    if sys.argv[1:] in (["--check-inventory"], ["--update-inventory"]):
        return inventory_command(sys.argv[1] == "--check-inventory")
    parser = argparse.ArgumentParser(description=__doc__, epilog="Standalone: --check-inventory or --update-inventory")
    parser.add_argument("--base", required=True, help="base SHA of the merged PR")
    parser.add_argument("--merge", required=True, help="merge commit SHA")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", default="")
    parser.add_argument("--body-file", type=Path)
    parser.add_argument("--docs-build-status", default="")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    if args.body_file:
        args.body = args.body_file.read_text(encoding="utf-8")
    required = render(args)
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            output.write(f"required={'true' if required else 'false'}\n")
    print("documentation refresh required" if required else "no functional implementation paths changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
