#!/usr/bin/env python3
"""Guide source-document and native Git requirements through the governed lifecycle."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from io import StringIO
from copy import deepcopy
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    # Installed scripts must leave the signed file set intact.
    sys.dont_write_bytecode = True

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.requirement_lifecycle import (
    activate_case, analyze_statement, build_native_case, build_source_case, digest,
    parse_native_requirement, shortlist_candidates,
    record_decision, render_requirement_markdown, load_yaml as _load_yaml,
    validate_case_extraction,
)
from lib.explicit_requirements import extract_explicit_requirements, is_requirement_id
from lib.source_document_text import extract_source_document
from lib.requirement_publication import Publication
from lib import requirement_owner as owner_approval
from lib.requirement_derivation import Derivation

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
    case = owner_approval.strict_json(case_path(case_id).read_bytes())
    if type(case) is not dict or case.get('case_id') != case_id:
        raise ValueError('lifecycle case filename and identity differ')
    return case


def source_entry(source_id: str) -> dict:
    register = load_yaml(checked_file(REGISTER_PATH.relative_to(ROOT).as_posix()))
    matches = [item for item in register['documents'] if item['id'] == source_id]
    if len(matches) != 1:
        raise ValueError(f'unknown or ambiguous registered source: {source_id}')
    source = matches[0]
    if source["status"] != "approved":
        raise ValueError(f"source must be approved before migration: {source_id}")
    return source


def validate_case_source(case: dict) -> dict:
    """Recheck current source admission before recording/activating decisions.

    Git/OS access protects the trusted configuration. Actor/role strings alone
    prove no identity; mutating commands separately verify signed owner actions.
    """
    bound = case['source']
    source_path = checked_file(bound['source_path'])
    if digest(source_path) != bound['source_sha256']:
        raise ValueError('lifecycle source changed since intake')
    validate_case_extraction(case, source_path)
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
        return source
    elif case['intake_type'] == 'native_git':
        if not source_path.is_relative_to(DOC_ROOT / 'native-sources'):
            raise ValueError('native source must stay under its controlled source directory')
        native = parse_native_requirement(source_path)
        if (native['id'] != bound['source_id'] or native['owner'] != bound['owner']
                or native['decision_ref'] != bound['decision_ref']):
            raise ValueError('native source binding changed since intake')
        return native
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
    case = build_source_case(case_id=args.case_id, source=source, source_path=source_path,
                             catalog=catalog, source_adapter=args.source_adapter)
    write_json(case_path(args.case_id), case)
    total = len(case["proposals"])
    ledger["sources"].append({
        "source_id": source["id"],
        "source_version": source["version"],
        "source_path": source["source_path"],
        "document_sha256": case['source']['source_sha256'],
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


def owner_read(path):
    path = checked_file(Path(path).relative_to(ROOT).as_posix())
    with path.open('rb') as stream:
        raw = stream.read(owner_approval.MAX_PAYLOAD + 1)
    if len(raw) > owner_approval.MAX_PAYLOAD:
        raise ValueError('owner input exceeds 8 MiB')
    return raw


def action_plan(case, catalog, actor, purpose, request, effect, proposal_ids, extra_refs=()):
    policy = owner_approval.authority(ROOT, owner_read)
    decision_file(policy['profile']['assignment_ref'])
    selected = [p for p in case['proposals'] if p['proposal_id'] in proposal_ids]
    refs = {case['source']['decision_ref'], policy['profile']['assignment_ref'], *extra_refs}
    refs.update(p['decision']['decision_ref'] for p in selected if p['decision'])
    decisions = [p['decision'] for p in selected if p['decision']]
    if purpose == 'decide':
        decisions.append(request['decision'])
    target_ids = {d['target_requirement_id'] for d in decisions if d['disposition'] == 'approve'
                  and d['target_requirement_id'] and not d['target_requirement_id'].startswith('GRQ-')}
    proposal_targets = []
    for target_id in sorted(target_ids):
        matches = []
        for path in CASE_ROOT.glob('*.json'):
            other = owner_approval.strict_json(owner_read(path))
            if (any(p['proposal_id'] == target_id for p in other['proposals'])
                    and 'extraction' in other['source']):
                # Retained target content must match its recorded V2 parser.
                # Its historical approval is not today's source admission.
                validate_case_extraction(other, checked_file(other['source']['source_path']))
            matches.extend({'case_id': other['case_id'], 'source': other['source'], 'proposal': p}
                           for p in other['proposals'] if p['proposal_id'] == target_id)
        if len(matches) != 1:
            raise ValueError('owner approval proposal target is missing or ambiguous')
        proposal_targets.extend(matches)
    admission = None
    if case['intake_type'] == 'source_document':
        admission = {'register': source_entry(case['source']['source_id']),
            'ledger': next(r for r in load_yaml(LEDGER_PATH)['sources'] if r['source_id'] == case['source']['source_id'])}
    context = {'case_id': case['case_id'], 'case_sha256': owner_approval.sha(case),
        'source': case['source'], 'admission': admission, 'proposals': selected, 'proposal_targets': proposal_targets,
        'catalog': catalog,
        'decision_refs': {n: digest(decision_file(n)) for n in sorted(refs)}}
    plan = owner_approval.payload(policy, case['source']['owner'], actor, purpose, context, request, effect)
    schema = owner_approval.strict_json(owner_read(ROOT / 'schemas/requirement-owner-approval.schema.json'))
    error = next(Draft202012Validator(schema['properties']['payload'], format_checker=FormatChecker()).iter_errors(plan), None)
    if error is not None:
        raise ValueError(f'owner action does not match approval schema at {error.json_path}')
    return policy, plan


def emit_plan(plan):
    print(owner_approval.canonical(plan).decode(), end='')


def authorize_action(args, policy, plan):
    path = Path(args.owner_signature)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('owner signature must be a regular file')
        signature = stream.read(owner_approval.MAX_SIGNATURE + 1)
    receipt = owner_approval.verify(policy, plan, signature)
    target = ROOT / owner_approval.receipt_name(receipt)
    _publication.observe(target)
    data = owner_approval.canonical(receipt)
    if target.exists() and target.read_bytes() != data:
        raise ValueError('immutable owner receipt differs')
    _publication.put(target, data)


def decision_state(args):
    case = load_case(args.case_id)
    validate_case_source(case)
    decision_file(args.decision_ref or case['source']['decision_ref'])
    catalog = load_yaml(CATALOG_PATH)
    target_revision = None
    if args.disposition == 'approve' and (args.target or '').startswith('GRQ-'):
        matches = [item for item in catalog['requirements'] if item['id'] == args.target]
        if len(matches) != 1 or matches[0]['active_revision'] is None:
            raise ValueError('canonical decision target is unknown or inactive')
        target_revision = matches[0]['active_revision']
    staged = deepcopy(case)
    record_decision(
        staged, proposal_id=args.proposal_id, disposition=args.disposition,
        classification=args.classification, target_requirement_id=args.target,
        decided_by=args.decided_by, decision_role=args.decision_role,
        rationale=args.rationale, authorized_derivations=args.authorized_derivation,
        runtime_enforcement=args.runtime_enforcement, decision_ref=args.decision_ref,
        target_requirement_revision=target_revision,
    )
    decision = next(p['decision'] for p in staged['proposals'] if p['proposal_id'] == args.proposal_id)
    semantic = {k: v for k, v in decision.items() if k != 'decided_at'}
    policy, plan = action_plan(case, catalog, args.decided_by, 'decide',
        {'proposal_id': args.proposal_id, 'decision': semantic}, {}, [args.proposal_id], [decision['decision_ref']])
    return staged, policy, plan


def prepare_decision(args):
    _, _, plan = decision_state(args)
    emit_plan(plan)


def decide(args) -> None:
    case, policy, plan = decision_state(args)
    authorize_action(args, policy, plan)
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


def activation_state(args):
    case = load_case(args.case_id)
    validate_case_source(case)
    for proposal in case['proposals']:
        if (not args.proposal_id or proposal['proposal_id'] in args.proposal_id) and proposal['decision']:
            decision_file(proposal['decision']['decision_ref'])
    catalog = load_yaml(CATALOG_PATH)
    staged, staged_catalog = deepcopy(case), deepcopy(catalog)
    activate_case(
        staged, staged_catalog, effective_from=args.effective_from, commit=args.commit,
        proposal_ids=args.proposal_id or None,
    )
    selected = sorted(set(args.proposal_id or [p['proposal_id'] for p in case['proposals']]))
    ledger = refresh_ledger(staged, persist=False)
    policy, plan = action_plan(case, catalog, args.owner, 'activate',
        {'proposal_ids': selected, 'effective_from': args.effective_from, 'commit': args.commit},
        {'case_sha256': owner_approval.sha(staged), 'catalog_sha256': owner_approval.sha(staged_catalog),
         'ledger_sha256': owner_approval.sha(ledger)}, selected)
    return staged, staged_catalog, ledger, policy, plan


def prepare_activation(args):
    *_, plan = activation_state(args)
    emit_plan(plan)


def activate(args) -> None:
    case, catalog, ledger, policy, plan = activation_state(args)
    authorize_action(args, policy, plan)
    write_json(case_path(args.case_id), case)
    write_yaml(CATALOG_PATH, catalog)
    if ledger is not None:
        write_yaml(LEDGER_PATH, ledger)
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


def completion_state(args):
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
    catalog = load_yaml(CATALOG_PATH)
    expected_release = f"requirement-catalog-v{catalog['version']}"
    if args.catalog_release != expected_release:
        raise ValueError(f"catalog release must be {expected_release}")
    entry["authority_mode"] = "git_authoritative"
    entry["catalog_release"] = args.catalog_release
    entry["effective_from"] = args.effective_from
    entry["decision_ref"] = args.decision_ref
    policy, plan = action_plan(case, catalog, args.owner, 'complete_migration',
        {'catalog_release': args.catalog_release, 'effective_from': args.effective_from, 'decision_ref': args.decision_ref},
        {'ledger_sha256': owner_approval.sha(ledger)}, [p['proposal_id'] for p in case['proposals']], [args.decision_ref])
    return ledger, policy, plan


def prepare_completion(args):
    _, _, plan = completion_state(args)
    emit_plan(plan)


def complete_migration(args) -> None:
    ledger, policy, plan = completion_state(args)
    authorize_action(args, policy, plan)
    write_yaml(LEDGER_PATH, ledger)
    print(f"Completed migration for {plan['context']['source']['source_id']}")


def report(_) -> None:
    catalog = load_yaml(CATALOG_PATH)
    ledger = load_yaml(LEDGER_PATH)
    cases = sorted(CASE_ROOT.glob("*.json")) if CASE_ROOT.exists() else []
    print(f"Authority sources: {len(ledger['sources'])}")
    print(f"Lifecycle cases: {len(cases)}")
    print(f"Canonical requirements: {len(catalog['requirements'])}")
    classification_counts = {}
    open_decisions = 0
    legacy_locators = 0
    for path in cases:
        _publication.observe(path)
        case = json.loads(path.read_text(encoding="utf-8"))
        for proposal in case["proposals"]:
            key = proposal["analysis"]["suggested_classification"]
            classification_counts[key] = classification_counts.get(key, 0) + 1
            if proposal["decision"] is None:
                open_decisions += 1
                if case['intake_type'] == 'source_document' and not is_requirement_id(proposal['source_requirement_id']):
                    legacy_locators += 1
    print(f"Open human decisions: {open_decisions}")
    print(f"Open historical locators requiring source review: {legacy_locators}")
    if classification_counts:
        print("Stored analysis across all proposals (including historical rows and decisions): " + ", ".join(f"{key}={classification_counts[key]}" for key in sorted(classification_counts)))
    for item in ledger["sources"]:
        coverage = item["coverage"]
        print(f"- {item['source_id']}: {item['authority_mode']} · {coverage['decided']}/{coverage['total']} decided")


def review_queue(case):
    """Compare open proposals with the admitted source without changing the case."""
    admitted = validate_case_source(case)
    source = case['source']
    declarations = defaultdict(list)
    warnings = []
    metadata = {}
    if case['intake_type'] == 'source_document':
        metadata = {'source_version': admitted['version'], 'register_status': admitted['status']}
    if case['intake_type'] == 'native_git':
        method = 'native_git'
        declaration_count = None
    elif 'extraction' in source:
        # validate_case_source already checked the complete documents-v2 projection.
        method = 'documents-v2'
        declaration_count = len(case['proposals'])
        warnings = source['extraction']['warnings']
    else:
        method = 'documents-v1'
        document = extract_source_document(checked_file(source['source_path']))
        warnings = list(document.warnings)
        for declaration in extract_explicit_requirements(document):
            declarations[declaration.identifier].append(declaration)
        declaration_count = sum(map(len, declarations.values()))

    counts = Counter(p['source_requirement_id'] for p in case['proposals'])
    rows = []
    for proposal in case['proposals']:
        if proposal['decision'] is not None:
            continue
        identifier = proposal['source_requirement_id']
        locator = None
        if counts[identifier] != 1:
            basis = 'ambiguous_identifier'
        elif method == 'native_git':
            if (identifier != admitted['id'] or any(proposal[k] != admitted[k] for k in
                    ('title', 'statement', 'domain', 'normative_strength'))):
                raise ValueError('native proposal differs from its source')
            basis = 'native_git'
        elif proposal['domain'] != admitted['governance_domains'][0]:
            basis = 'domain_mismatch'
        elif method == 'documents-v2':
            basis = method
        elif not is_requirement_id(identifier):
            basis = 'legacy_locator'
        elif len(declarations[identifier]) > 1:
            basis = 'ambiguous_identifier'
        elif not declarations[identifier]:
            basis = 'no_declaration'
        else:
            declaration = declarations[identifier][0]
            locator = declaration.source_line.locator
            matches = (declaration.statement == proposal['statement']
                       and (declaration.strength or 'REQUIREMENT') == proposal['normative_strength']
                       and (declaration.context or identifier) == proposal['title'])
            basis = 'documents-v1' if matches else 'declaration_mismatch'
        row = {k: proposal[k] for k in ('proposal_id', 'source_requirement_id', 'title',
                                        'statement', 'normative_strength', 'domain')}
        row.update(source_basis=basis, locator=locator)
        if basis in ('native_git', 'documents-v1', 'documents-v2'):
            row['stored_analysis'] = proposal['analysis']
        rows.append(row)
    return {'case_id': case['case_id'], 'source': source, 'warnings': warnings,
            'review_method': method, 'declaration_count': declaration_count, **metadata,
            'decision_support_only': True, 'open_proposals': rows}


def next_decision(args) -> None:
    case = load_case(args.case_id)
    if not args.queue_json and all(p['decision'] is not None for p in case['proposals']):
        print(f"{args.case_id} has no open decisions")
        return
    queue = review_queue(case)
    if args.queue_json:
        print(json.dumps(queue, ensure_ascii=False, indent=2))
        return
    proposal = queue['open_proposals'][0]
    source = queue['source']
    print(f"Case: {args.case_id}")
    print(f"Source: {source['source_path']} (SHA-256 {source['source_sha256']})")
    print(f"Owner group: {source['owner']}")
    print(f"Review method: {queue['review_method']}")
    if queue['declaration_count'] is not None:
        print(f"Register: {source['source_id']} version {queue['source_version']} ({queue['register_status']})")
        print(f"Explicit declarations in source: {queue['declaration_count']}")
    print(f"Proposal: {proposal['proposal_id']} ({proposal['source_requirement_id']})")
    print(f"Source basis: {proposal['source_basis']}")
    if proposal['locator']:
        print(f"Location: {proposal['locator']}")
    for warning in queue['warnings']:
        print(f"Source warning: {warning}")
    print(f"Title: {proposal['title']}")
    print(f"Strength/domain: {proposal['normative_strength']} / {proposal['domain']}")
    print(f"Statement: {proposal['statement']}")
    if 'stored_analysis' not in proposal:
        print("Source review required. No unique matching declaration was established.")
        print("The proposal remains open. Review the original source before deciding.")
        return
    analysis = proposal['stored_analysis']
    print(f"Stored suggestion: {analysis['suggested_classification']} ({analysis['confidence']:.4f}, {analysis['method']})")
    print("Candidates:")
    for candidate in analysis["candidate_matches"]:
        print(f"- {candidate['requirement_id']}: {candidate['similarity']:.4f}")
    print("Human decision required: duplicate | new | extend | change | supersede | conflict")


def policy_derivation(args):
    prepared = Derivation(ROOT, _publication, validate_case_source)
    plans = prepared.prepare(args.manifest, args.owner)
    if args.command == 'prepare-policy-derivation':
        if args.group not in plans:
            raise ValueError('choose one affected owner group: ' + ', '.join(sorted(plans)))
        emit_plan(plans[args.group])
    else:
        prepared.apply(args.owner_signature)
        print('Published signed policy derivation ' + prepared.bundle['manifest']['review_id'])


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    source = commands.add_parser("import-source")
    source.add_argument("--case-id", required=True)
    source.add_argument("--source-id", required=True)
    source.add_argument('--source-adapter', choices=['documents-v1', 'documents-v2'],
                        default='documents-v1', help='Explicit parsing contract for this new case; existing cases stay unchanged')
    source.set_defaults(handler=import_source)
    native = commands.add_parser("start-native")
    native.add_argument("--case-id", required=True)
    native.add_argument("--source-path", required=True)
    native.set_defaults(handler=start_native)
    for action, handler in (('prepare-decision', prepare_decision), ('decide', decide)):
        decision = commands.add_parser(action)
        for name in ("case-id", "proposal-id", "decided-by", "decision-role", "rationale"):
            decision.add_argument(f"--{name}", required=True)
        decision.add_argument("--disposition", choices=["approve", "reject"], required=True)
        decision.add_argument("--classification", choices=["duplicate", "new", "extend", "change", "supersede", "conflict"], required=True)
        decision.add_argument("--target")
        decision.add_argument("--decision-ref", help="Versioned decision record; defaults to the lifecycle case reference")
        decision.add_argument("--authorized-derivation", action="append", default=[])
        decision.add_argument("--runtime-enforcement", choices=["none", "report_only", "blocking"], default="none")
        if action == 'decide':
            decision.add_argument('--owner-signature', required=True)
        decision.set_defaults(handler=handler)
    reanalyze = commands.add_parser("reanalyze-all")
    reanalyze.set_defaults(handler=reanalyze_all)
    for action, handler in (('prepare-activation', prepare_activation), ('activate', activate)):
        activation = commands.add_parser(action)
        for name in ('case-id', 'effective-from', 'commit', 'owner'):
            activation.add_argument('--' + name, required=True)
        activation.add_argument("--proposal-id", action="append", default=[],
                                help="Activate only the named approved proposal; repeat for a batch")
        if action == 'activate':
            activation.add_argument('--owner-signature', required=True)
        activation.set_defaults(handler=handler)
    for action, handler in (('prepare-completion', prepare_completion), ('complete-migration', complete_migration)):
        completion = commands.add_parser(action)
        for name in ("case-id", "catalog-release", "effective-from", "decision-ref", 'owner'):
            completion.add_argument(f"--{name}", required=True)
        if action == 'complete-migration':
            completion.add_argument('--owner-signature', required=True)
        completion.set_defaults(handler=handler)
    status = commands.add_parser("report")
    status.set_defaults(handler=report)
    next_item = commands.add_parser("next-decision")
    next_item.add_argument("--case-id", required=True)
    next_item.add_argument('--queue-json', action='store_true',
                           help='Show all open proposals and their source basis as read-only JSON')
    next_item.set_defaults(handler=next_decision)
    publication = commands.add_parser("generate-publication")
    publication.set_defaults(handler=generate_publication)
    for action in ('prepare-policy-derivation', 'derive-policies'):
        derivation = commands.add_parser(action)
        derivation.add_argument('--manifest', required=True)
        derivation.add_argument('--owner', action='append', required=True, help='Repeat group=assigned-actor for every affected owner group')
        if action == 'prepare-policy-derivation':
            derivation.add_argument('--group', required=True)
        else:
            derivation.add_argument('--owner-signature', action='append', required=True, help='Repeat group=signature-file for every affected group')
        derivation.set_defaults(handler=policy_derivation)
    commands.add_parser('recover-publication', help='Restore a prepared publication or verify a committed one')
    return root


def main() -> int:
    global _publication
    try:
        args = parser().parse_args()
        read_only = args.command in {
            'report', 'next-decision', 'prepare-decision', 'prepare-activation',
            'prepare-completion', 'prepare-policy-derivation',
        }
        publication = Publication(ROOT, read_only=read_only)
        buffered = StringIO()
        with publication.read_snapshot() if read_only else publication:
            _publication = publication
            if args.command == 'recover-publication':
                print(f'Requirement publication: {publication.recover()}')
                return 0
            if not read_only:
                publication.require_clean()
            with redirect_stdout(buffered):
                args.handler(args)
            if not read_only:
                publication.commit()
        print(buffered.getvalue(), end='')
    except (OSError, ValueError, KeyError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        print(f"Requirement lifecycle failed: {exc}", file=sys.stderr)
        return 1
    finally:
        _publication = None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
