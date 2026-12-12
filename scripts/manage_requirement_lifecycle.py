#!/usr/bin/env python3
"""Guide source-document and native Git requirements through the governed lifecycle."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.requirement_lifecycle import (
    activate_case, analyze_statement, build_native_case, build_source_case, digest,
    parse_native_requirement, shortlist_candidates,
    record_decision, render_requirement_markdown, load_yaml as _load_yaml,
)
from lib.requirement_publication import Publication

CATALOG_PATH = ROOT / "model/requirements/governance-requirement-catalog.yaml"
LEDGER_PATH = ROOT / "model/requirements/requirement-authority-ledger.yaml"
REGISTER_PATH = ROOT / "model/documents/source-document-register.yaml"
CASE_ROOT = ROOT / "model/requirements/lifecycle-cases"
DOC_ROOT = ROOT / "docs/governance/requirements"
PUBLICATION_ROOT = ROOT / "docs/publishing/governance-requirement-catalog"
_publication = None


def load_yaml(path):
    if _publication is not None:
        _publication.observe(path)
    return _load_yaml(path)


def write_json(path, value):
    _publication.put(path, (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode())


def write_yaml(path, value):
    _publication.put(path, yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=120).encode())


def case_path(case_id: str) -> Path:
    if not isinstance(case_id, str) or not re.fullmatch(r'RLC-[A-Z0-9-]+', case_id):
        raise ValueError('invalid lifecycle case identifier')
    return checked_file((CASE_ROOT / f'{case_id}.json').relative_to(ROOT).as_posix(), required=False)


def checked_file(relative: str, *, required=True) -> Path:
    """Resolve repository inputs without following source/decision symlinks."""
    name = Path(relative)
    if name.is_absolute() or '..' in name.parts or not name.parts:
        raise ValueError('lifecycle input must be a repository-relative path')
    path = ROOT / name
    if any((ROOT / Path(*name.parts[:i])).is_symlink() for i in range(1, len(name.parts) + 1)):
        raise ValueError('lifecycle input must not follow symlinks')
    if required and not path.is_file():
        raise ValueError('lifecycle input file is missing')
    if _publication is not None:
        _publication.observe(path)
    return path


def decision_file(relative: str) -> Path:
    path = checked_file(relative)
    if not path.is_relative_to(ROOT / 'docs/governance/change-requests'):
        raise ValueError('decision must reference an existing governance change request')
    return path


def load_case(case_id: str) -> dict:
    return json.loads(case_path(case_id).read_text(encoding="utf-8"))


def source_entry(source_id: str) -> dict:
    register = load_yaml(checked_file(REGISTER_PATH.relative_to(ROOT).as_posix()))
    matches = [item for item in register['documents'] if item['id'] == source_id]
    if len(matches) != 1:
        raise ValueError(f'unknown or ambiguous registered source: {source_id}')
    source = matches[0]
    if source["status"] != "approved":
        raise ValueError(f"source must be approved before migration: {source_id}")
    return source


def validate_case_source(case: dict) -> None:
    """Recheck current source admission before recording/activating decisions.

    Git/OS access and human owner identity remain the operator's authority
    boundary. This does not authenticate the CLI's actor/role strings.
    """
    bound = case['source']
    source_path = checked_file(bound['source_path'])
    if digest(source_path) != bound['source_sha256']:
        raise ValueError('lifecycle source changed since intake')
    decision_file(bound['decision_ref'])
    if case['intake_type'] == 'source_document':
        source = source_entry(bound['source_id'])
        if source['source_path'] != bound['source_path'] or source['owner'] != bound['owner']:
            raise ValueError('registered source path or owner changed since intake')
        ledger = load_yaml(checked_file(LEDGER_PATH.relative_to(ROOT).as_posix()))
        matches = [item for item in ledger['sources'] if item['source_id'] == bound['source_id']]
        if len(matches) != 1:
            raise ValueError('authority ledger source is missing or ambiguous')
        row = matches[0]
        if (row['source_path'] != bound['source_path'] or row['owner'] != bound['owner']
                or row['document_sha256'] != bound['source_sha256']
                or row['source_version'] != source['version']
                or row['authority_mode'] not in {'external_authoritative', 'migration_in_progress', 'git_authoritative'}):
            raise ValueError('authority ledger source binding changed since intake')
    elif case['intake_type'] == 'native_git':
        if not source_path.is_relative_to(DOC_ROOT / 'native-sources'):
            raise ValueError('native source must stay under its controlled source directory')
        native = parse_native_requirement(source_path)
        if (native['id'] != bound['source_id'] or native['owner'] != bound['owner']
                or native['decision_ref'] != bound['decision_ref']):
            raise ValueError('native source binding changed since intake')
    else:
        raise ValueError('unsupported lifecycle intake type')


def import_source(args) -> None:
    source = source_entry(args.source_id)
    source_path = checked_file(source['source_path'])
    catalog = load_yaml(CATALOG_PATH)
    ledger = load_yaml(LEDGER_PATH)
    if any(item["source_id"] == source["id"] for item in ledger["sources"]):
        raise ValueError(f"authority ledger already contains {source['id']}")
    if case_path(args.case_id).exists():
        raise ValueError(f"lifecycle case already exists: {args.case_id}")
    case = build_source_case(case_id=args.case_id, source=source, source_path=source_path, catalog=catalog)
    write_json(case_path(args.case_id), case)
    total = len(case["proposals"])
    ledger["sources"].append({
        "source_id": source["id"],
        "source_version": source["version"],
        "source_path": source["source_path"],
        "document_sha256": digest(source_path),
        "authority_mode": "migration_in_progress",
        "owner": source["owner"],
        "decision_ref": "docs/governance/change-requests/GCR-2026-143-hybrid-requirement-lifecycle.md",
        "effective_from": "2026-10-09",
        "catalog_release": None,
        "coverage": {"total": total, "analyzed": total, "decided": 0, "effective": 0, "unresolved": total},
    })
    write_yaml(LEDGER_PATH, ledger)
    print(f"Created {case_path(args.case_id).relative_to(ROOT)} with {total} proposals")


def start_native(args) -> None:
    source_path = checked_file(args.source_path)
    if not source_path.is_file():
        raise ValueError("native source path must exist before the case is created")
    if not source_path.resolve().is_relative_to((DOC_ROOT / "native-sources").resolve()):
        raise ValueError("native source must stay under docs/governance/requirements/native-sources/")
    if case_path(args.case_id).exists():
        raise ValueError(f"lifecycle case already exists: {args.case_id}")
    native = parse_native_requirement(source_path)
    decision_file(native['decision_ref'])
    case = build_native_case(
        case_id=args.case_id, source_id=native["id"], source_path=Path(args.source_path), source_file=source_path,
        owner=native["owner"], domain=native["domain"], title=native["title"], statement=native["statement"],
        strength=native["normative_strength"], decision_ref=native["decision_ref"], catalog=load_yaml(CATALOG_PATH),
    )
    write_json(case_path(args.case_id), case)
    print(f"Created {case_path(args.case_id).relative_to(ROOT)}")


def decide(args) -> None:
    case = load_case(args.case_id)
    validate_case_source(case)
    decision_file(args.decision_ref or case['source']['decision_ref'])
    target_revision = None
    if args.disposition == 'approve' and (args.target or '').startswith('GRQ-'):
        catalog = load_yaml(CATALOG_PATH)
        matches = [item for item in catalog['requirements'] if item['id'] == args.target]
        if len(matches) != 1 or matches[0]['active_revision'] is None:
            raise ValueError('canonical decision target is unknown or inactive')
        target_revision = matches[0]['active_revision']
    record_decision(
        case, proposal_id=args.proposal_id, disposition=args.disposition,
        classification=args.classification, target_requirement_id=args.target,
        decided_by=args.decided_by, decision_role=args.decision_role,
        rationale=args.rationale, authorized_derivations=args.authorized_derivation,
        runtime_enforcement=args.runtime_enforcement, decision_ref=args.decision_ref,
        target_requirement_revision=target_revision,
    )
    write_json(case_path(args.case_id), case)
    refresh_ledger(case)
    print(f"Recorded decision for {args.proposal_id}")


def reanalyze_all(_) -> None:
    catalog = load_yaml(CATALOG_PATH)
    paths = sorted(CASE_ROOT.glob("*.json"))
    for path in paths:
        _publication.observe(path)
    cases = [(path, json.loads(path.read_text(encoding="utf-8"))) for path in paths]
    corpus = [
        (proposal["proposal_id"], proposal["statement"])
        for _, case in cases for proposal in case["proposals"]
    ]
    analyzed, preserved = 0, 0
    for path, case in cases:
        if any(item['activation'] is not None and item['decision'] is None for item in case['proposals']):
            raise ValueError('activated proposal requires a recorded decision')
        if any(item['decision'] is None for item in case['proposals']):
            validate_case_source(case)
        changed = False
        for proposal in case["proposals"]:
            if proposal['decision'] is not None:
                preserved += 1
                continue
            candidates = shortlist_candidates(
                proposal["statement"], [item for item in corpus if item[0] != proposal["proposal_id"]]
            )
            analysis = analyze_statement(proposal['statement'], catalog, candidates)
            changed |= proposal['analysis'] != analysis
            proposal['analysis'] = analysis
            analyzed += 1
        if changed:
            write_json(path, case)
    print(f'Reanalyzed {analyzed} undecided proposals; preserved {preserved} decided proposals '
          f'across {len(cases)} lifecycle cases')


def activate(args) -> None:
    case = load_case(args.case_id)
    validate_case_source(case)
    for proposal in case['proposals']:
        if (not args.proposal_id or proposal['proposal_id'] in args.proposal_id) and proposal['decision']:
            decision_file(proposal['decision']['decision_ref'])
    catalog = load_yaml(CATALOG_PATH)
    activate_case(
        case, catalog, effective_from=args.effective_from, commit=args.commit,
        proposal_ids=args.proposal_id or None,
    )
    write_json(case_path(args.case_id), case)
    write_yaml(CATALOG_PATH, catalog)
    refresh_ledger(case)
    sync_publication(catalog)
    scope = ", ".join(args.proposal_id) if args.proposal_id else "complete case"
    print(f"Activated {args.case_id}: {scope}")


def publication_requirement_markdown(requirement: dict) -> str:
    revision = next(item for item in requirement["revisions"] if item["revision"] == requirement["active_revision"])
    strength = {"MUST": "required", "REQUIREMENT": "required", "SHOULD": "recommended", "MAY": "informative"}[revision["normative_strength"]]
    supersedes = next((item["target"].split("@rev", 1)[0] for item in revision["relationships"] if item["type"] == "supersedes"), None)
    metadata = {
        "id": requirement["id"], "title": revision["title"], "status": "effective",
        "normative_level": strength, "owner": revision["owner"], "effective_from": revision["effective_from"],
        "source_ids": revision["source_refs"], "control_ids": [], "evidence_types": ["requirement-lifecycle-decision"],
        "supersedes": supersedes,
    }
    return "---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n" + revision["statement"] + "\n"


def sync_publication(catalog: dict) -> None:
    requirements_root = PUBLICATION_ROOT / "requirements"
    chapter = PUBLICATION_ROOT / "chapters/01-authority.md"
    _publication.put(chapter, (
        "# Governance Requirement Catalog\n\nThis publication is generated from the active revisions in "
        "`model/requirements/governance-requirement-catalog.yaml`. The Requirement Authority Ledger determines the normative "
        "representation for every migrating source. Catalog revisions are authoritative only for their recorded active scope.\n"
    ).encode('utf-8'))
    sections = [{"path": "chapters/01-authority.md", "kind": "chapter"}]
    active_ids = set()
    for requirement in sorted(catalog["requirements"], key=lambda item: item["id"]):
        if requirement["active_revision"] is None:
            continue
        active_ids.add(requirement["id"])
        canonical = DOC_ROOT / requirement["id"] / f"v{requirement['active_revision']:04d}.md"
        _publication.observe(canonical)
        if not canonical.exists():
            _publication.put(canonical, render_requirement_markdown(requirement).encode('utf-8'))
        elif canonical.read_text(encoding='utf-8') != render_requirement_markdown(requirement):
            raise ValueError('immutable requirement projection differs from catalog')
        publication = requirements_root / f"{requirement['id']}.md"
        _publication.put(publication, publication_requirement_markdown(requirement).encode('utf-8'))
        sections.append({"path": f"requirements/{requirement['id']}.md", "kind": "requirement"})
    for stale in requirements_root.glob("GRQ-*.md"):
        if stale.stem not in active_ids:
            _publication.put(stale, None)
    manifest = {
        "schema_version": 1, "id": "GOVERNANCE-REQUIREMENT-CATALOG", "version": catalog["version"],
        "title": "Governance Requirement Catalog", "language": "de-DE", "status": "approved",
        "publication_class": "normative", "source_of_truth": "canonical_requirement_catalog",
        "outputs": ["html", "docx", "pdf"], "sections": sections,
    }
    write_yaml(PUBLICATION_ROOT / "publication.yaml", manifest)


def generate_publication(_) -> None:
    sync_publication(load_yaml(CATALOG_PATH))
    print(f"Synchronized {PUBLICATION_ROOT.relative_to(ROOT)}")


def refresh_ledger(case: dict, *, persist=True) -> dict | None:
    if case["intake_type"] != "source_document":
        return
    ledger = load_yaml(LEDGER_PATH)
    entry = next((item for item in ledger["sources"] if item["source_id"] == case["source"]["source_id"]), None)
    if entry is None:
        raise ValueError(f"authority ledger entry missing for {case['source']['source_id']}")
    decided = sum(item["decision"] is not None for item in case["proposals"])
    proposal_activations = {}
    for path in CASE_ROOT.glob("*.json"):
        _publication.observe(path)
        other = json.loads(path.read_text(encoding="utf-8"))
        if other['case_id'] == case['case_id']:
            other = case
        proposal_activations.update({item["proposal_id"]: item["activation"] for item in other["proposals"]})
    def is_effective(item: dict) -> bool:
        if item["activation"] is not None:
            return True
        decision = item["decision"]
        if decision is None:
            return False
        if decision["disposition"] == "reject":
            return True
        if decision["classification"] == "duplicate":
            target = decision["target_requirement_id"] or ""
            return target.startswith("GRQ-") or proposal_activations.get(target) is not None
        return False
    effective = sum(is_effective(item) for item in case["proposals"])
    entry["coverage"].update(decided=decided, effective=effective, unresolved=len(case["proposals"]) - decided)
    if persist:
        write_yaml(LEDGER_PATH, ledger)
    return ledger


def complete_migration(args) -> None:
    case = load_case(args.case_id)
    validate_case_source(case)
    if case['intake_type'] != 'source_document':
        raise ValueError('only a source-document migration can change ledger authority')
    decision_file(args.decision_ref)
    ledger = refresh_ledger(case, persist=False)
    entry = next((item for item in ledger["sources"] if item["source_id"] == case["source"]["source_id"]), None)
    if case["status"] != "activated" or entry["coverage"]["unresolved"] != 0:
        raise ValueError("migration can complete only after all decisions and activation")
    if entry["coverage"]["effective"] != entry["coverage"]["total"]:
        raise ValueError("migration coverage is incomplete")
    expected_release = f"requirement-catalog-v{load_yaml(CATALOG_PATH)['version']}"
    if args.catalog_release != expected_release:
        raise ValueError(f"catalog release must be {expected_release}")
    entry["authority_mode"] = "git_authoritative"
    entry["catalog_release"] = args.catalog_release
    entry["effective_from"] = args.effective_from
    entry["decision_ref"] = args.decision_ref
    write_yaml(LEDGER_PATH, ledger)
    print(f"Completed migration for {entry['source_id']}")


def report(_) -> None:
    catalog = load_yaml(CATALOG_PATH)
    ledger = load_yaml(LEDGER_PATH)
    cases = sorted(CASE_ROOT.glob("*.json")) if CASE_ROOT.exists() else []
    print(f"Authority sources: {len(ledger['sources'])}")
    print(f"Lifecycle cases: {len(cases)}")
    print(f"Canonical requirements: {len(catalog['requirements'])}")
    classification_counts = {}
    open_decisions = 0
    for path in cases:
        case = json.loads(path.read_text(encoding="utf-8"))
        for proposal in case["proposals"]:
            key = proposal["analysis"]["suggested_classification"]
            classification_counts[key] = classification_counts.get(key, 0) + 1
            open_decisions += proposal["decision"] is None
    print(f"Open human decisions: {open_decisions}")
    if classification_counts:
        print("Analysis suggestions: " + ", ".join(f"{key}={classification_counts[key]}" for key in sorted(classification_counts)))
    for item in ledger["sources"]:
        coverage = item["coverage"]
        print(f"- {item['source_id']}: {item['authority_mode']} · {coverage['decided']}/{coverage['total']} decided")


def next_decision(args) -> None:
    case = load_case(args.case_id)
    proposal = next((item for item in case["proposals"] if item["decision"] is None), None)
    if proposal is None:
        print(f"{args.case_id} has no open decisions")
        return
    analysis = proposal["analysis"]
    print(f"Case: {args.case_id}")
    print(f"Proposal: {proposal['proposal_id']} ({proposal['source_requirement_id']})")
    print(f"Title: {proposal['title']}")
    print(f"Strength/domain: {proposal['normative_strength']} / {proposal['domain']}")
    print(f"Statement: {proposal['statement']}")
    print(f"Suggestion: {analysis['suggested_classification']} ({analysis['confidence']:.4f}, {analysis['method']})")
    print("Candidates:")
    for candidate in analysis["candidate_matches"]:
        print(f"- {candidate['requirement_id']}: {candidate['similarity']:.4f}")
    print("Human decision required: duplicate | new | extend | change | supersede | conflict")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    source = commands.add_parser("import-source")
    source.add_argument("--case-id", required=True)
    source.add_argument("--source-id", required=True)
    source.set_defaults(handler=import_source)
    native = commands.add_parser("start-native")
    native.add_argument("--case-id", required=True)
    native.add_argument("--source-path", required=True)
    native.set_defaults(handler=start_native)
    decision = commands.add_parser("decide")
    for name in ("case-id", "proposal-id", "decided-by", "decision-role", "rationale"):
        decision.add_argument(f"--{name}", required=True)
    decision.add_argument("--disposition", choices=["approve", "reject"], required=True)
    decision.add_argument("--classification", choices=["duplicate", "new", "extend", "change", "supersede", "conflict"], required=True)
    decision.add_argument("--target")
    decision.add_argument("--decision-ref", help="Versioned decision record; defaults to the lifecycle case reference")
    decision.add_argument("--authorized-derivation", action="append", default=[])
    decision.add_argument("--runtime-enforcement", choices=["none", "report_only", "blocking"], default="none")
    decision.set_defaults(handler=decide)
    reanalyze = commands.add_parser("reanalyze-all")
    reanalyze.set_defaults(handler=reanalyze_all)
    activation = commands.add_parser("activate")
    activation.add_argument("--case-id", required=True)
    activation.add_argument("--effective-from", required=True)
    activation.add_argument("--commit", required=True)
    activation.add_argument("--proposal-id", action="append", default=[],
                            help="Activate only the named approved proposal; repeat for a batch")
    activation.set_defaults(handler=activate)
    completion = commands.add_parser("complete-migration")
    for name in ("case-id", "catalog-release", "effective-from", "decision-ref"):
        completion.add_argument(f"--{name}", required=True)
    completion.set_defaults(handler=complete_migration)
    status = commands.add_parser("report")
    status.set_defaults(handler=report)
    next_item = commands.add_parser("next-decision")
    next_item.add_argument("--case-id", required=True)
    next_item.set_defaults(handler=next_decision)
    publication = commands.add_parser("generate-publication")
    publication.set_defaults(handler=generate_publication)
    commands.add_parser('recover-publication', help='Restore a prepared publication or verify a committed one')
    return root


def main() -> int:
    global _publication
    try:
        args = parser().parse_args()
        with Publication(ROOT) as publication:
            _publication = publication
            if args.command == 'recover-publication':
                print(f'Requirement publication: {publication.recover()}')
            else:
                publication.require_clean()
                buffered = StringIO()
                with redirect_stdout(buffered):
                    args.handler(args)
                publication.commit()
                print(buffered.getvalue(), end='')
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Requirement lifecycle failed: {exc}", file=sys.stderr)
        return 1
    finally:
        _publication = None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
