#!/usr/bin/env python3
"""Validate the hybrid requirement authority, catalog and lifecycle cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
import yaml

from lib.requirement_lifecycle import parse_native_requirement
from lib.requirement_publication import Publication
from lib import requirement_owner as owner_approval
from lib.requirement_artifacts import superseded_entries
from lib import requirement_derivation as derivation


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "model/requirements/governance-requirement-catalog.yaml"
LEDGER = ROOT / "model/requirements/requirement-authority-ledger.yaml"
CASES = ROOT / "model/requirements/lifecycle-cases"
PUBLICATION = ROOT / "docs/publishing/governance-requirement-catalog/publication.yaml"
ARTIFACT_REGISTER = ROOT / "model/requirements/requirement-to-artifact-register.yaml"
POLICY_REVIEW_ROOT = ROOT / "docs/governance/review-packets"
DERIVED_PREFIXES = ("model/controls/", "model/platform/", "architecture/", "policies/opa/")


def read(path: Path):
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def validate_schema(path: Path, schema_name: str, errors: list[str]) -> None:
    schema = read(ROOT / "schemas" / schema_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for issue in sorted(validator.iter_errors(read(path)), key=lambda item: list(item.absolute_path)):
        location = ".".join(str(part) for part in issue.absolute_path) or "<root>"
        errors.append(f"{path.relative_to(ROOT)} at {location}: {issue.message}")


def validate_instance(instance: dict, schema_name: str, label: str, errors: list[str]) -> None:
    validator = Draft202012Validator(read(ROOT / "schemas" / schema_name), format_checker=FormatChecker())
    for issue in sorted(validator.iter_errors(instance), key=lambda item: list(item.absolute_path)):
        location = ".".join(str(part) for part in issue.absolute_path) or "<root>"
        errors.append(f"{label} at {location}: {issue.message}")


def git_value(base_ref: str, path: Path):
    relative = path.relative_to(ROOT).as_posix()
    completed = subprocess.run(["git", "show", f"{base_ref}:{relative}"], cwd=ROOT, capture_output=True, text=True)
    if completed.returncode:
        return None
    return json.loads(completed.stdout) if path.suffix == ".json" else yaml.safe_load(completed.stdout)


def git_path_exists(base_ref: str, path: str) -> bool:
    completed = subprocess.run(["git", "cat-file", "-e", f"{base_ref}:{path}"], cwd=ROOT, capture_output=True)
    return completed.returncode == 0


def validate_immutable_history(base_ref: str, catalog: dict, case_paths: list[Path], errors: list[str]) -> None:
    previous_register = git_value(base_ref, ARTIFACT_REGISTER)
    if previous_register:
        current_rows = read(ARTIFACT_REGISTER)['entries']
        for old in previous_register['entries']:
            matches = [row for row in current_rows if row['id'] == old['id']]
            if len(matches) != 1 or matches[0] != old:
                errors.append(f"immutable artifact mapping changed or deleted: {old['id']}")
    previous_catalog = git_value(base_ref, CATALOG)
    if previous_catalog:
        current_by_id = {item["id"]: item for item in catalog["requirements"]}
        for old in previous_catalog["requirements"]:
            current = current_by_id.get(old["id"])
            if current is None:
                errors.append(f"previous requirement deleted: {old['id']}")
            elif current["revisions"][:len(old["revisions"])] != old["revisions"]:
                errors.append(f"immutable requirement revision changed: {old['id']}")
    for path in case_paths:
        old = git_value(base_ref, path)
        if old is None:
            continue
        current = read(path)
        if old["source"] != current["source"] or len(old["proposals"]) != len(current["proposals"]):
            errors.append(f"immutable lifecycle intake changed: {current['case_id']}")
            continue
        for before, after in zip(old["proposals"], current["proposals"]):
            for field in ("proposal_id", "source_requirement_id", "title", "statement", "normative_strength", "domain"):
                if before[field] != after[field]:
                    errors.append(f"immutable proposal field changed: {before['proposal_id']}.{field}")
            if before["decision"] is not None and before["decision"] != after["decision"]:
                errors.append(f"recorded decision changed: {before['proposal_id']}")
            if before["decision"] is not None and before["analysis"] != after["analysis"]:
                errors.append(f"analysis changed after decision: {before['proposal_id']}")
            if before["activation"] is not None and before["activation"] != after["activation"]:
                errors.append(f"recorded activation changed: {before['proposal_id']}")
    reviews = subprocess.run(['git', 'ls-tree', '-r', '--name-only', base_ref, '--',
                              'docs/governance/review-packets'],
                             cwd=ROOT, capture_output=True, text=True)
    for name in reviews.stdout.splitlines():
        path = ROOT / name
        if path.name != 'review.json' or not path.parent.name.startswith('OPA-'):
            continue
        old = git_value(base_ref, path)
        if old and old['status'] == 'decided' and old.get('decision') is not None:
            if not path.is_file() or path.is_symlink() or read(path) != old:
                errors.append(f'immutable decided policy review changed or deleted: {name}')
    for prefix in ('model/requirements/owner-authorities', 'model/requirements/owner-approvals', derivation.RECEIPTS):
        previous = subprocess.run(['git', 'ls-tree', '-r', '--name-only', base_ref, '--', prefix],
                                  cwd=ROOT, capture_output=True, text=True)
        for name in previous.stdout.splitlines():
            old = subprocess.run(['git', 'show', base_ref + ':' + name], cwd=ROOT, capture_output=True)
            path = ROOT / name
            if old.returncode or not path.is_file() or path.is_symlink() or path.read_bytes() != old.stdout:
                errors.append(f'immutable owner authority/receipt changed: {name}')


def validate_owner_records(errors):
    guard = Publication(ROOT, read_only=True)
    def owner_read(path):
        path = guard.path(path)
        with path.open('rb') as stream:
            raw = stream.read(owner_approval.MAX_PAYLOAD + 1)
        if len(raw) > owner_approval.MAX_PAYLOAD:
            raise ValueError('owner input exceeds 8 MiB')
        return raw
    try:
        validate_schema(ROOT / owner_approval.AUTHORITY_CONFIG, 'requirement-owner-config.schema.json', errors)
        owner_approval.authority(ROOT, owner_read)
        for path in (ROOT / 'model/requirements/owner-authorities').glob('*.json'):
            validate_schema(path, 'requirement-owner-authority.schema.json', errors)
            profile = owner_approval.authority(ROOT, owner_read, reference=path.relative_to(ROOT).as_posix())
            reference = profile['profile']['assignment_ref']
            if not guard.path(reference).is_relative_to(ROOT / 'docs/governance/change-requests'):
                raise ValueError('owner assignment reference outside governance decisions')
            owner_read(ROOT / reference)
        for path in (ROOT / owner_approval.RECEIPT_ROOT).glob('*.json'):
            validate_schema(path, 'requirement-owner-approval.schema.json', errors)
            receipt = owner_approval.strict_json(owner_read(path))
            name = owner_approval.verify_receipt(ROOT, owner_read, receipt)
            if path != ROOT / name:
                raise ValueError('owner receipt filename/content identity mismatch')
        for path in (ROOT / derivation.RECEIPTS).glob('*.json'):
            receipt = owner_approval.strict_json(owner_read(path))
            name = derivation.verify_receipt(ROOT, owner_read, receipt)
            if path != ROOT / name:
                raise ValueError('derivation receipt filename/content identity mismatch')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f'owner authority/approval invalid: {exc}')


def changed_paths(base_ref: str) -> set[str]:
    completed = subprocess.run(
        ["git", "diff", "--name-only", f"{base_ref}...HEAD"], cwd=ROOT, capture_output=True, text=True,
    )
    if completed.returncode:
        completed = subprocess.run(
            ["git", "diff", "--name-only", base_ref], cwd=ROOT, capture_output=True, text=True,
        )
    return set(completed.stdout.splitlines()) if completed.returncode == 0 else set()


def validate_decision_target(decision: dict, requirements: dict, label: str, errors: list[str]) -> None:
    """Check optional exact target bindings without invalidating old decisions.

    A historical decision may point to a revision which is no longer active.
    Fresh activation rechecks active_revision in the common lifecycle service.
    """
    if 'target_requirement_revision' not in decision:
        return
    identity = decision.get('target_requirement_id')
    target = requirements.get(identity) if type(identity) is str else None
    revision = decision['target_requirement_revision']
    if (decision.get('disposition') != 'approve' or decision.get('classification') == 'new'
            or type(revision) is not int or revision < 1 or target is None
            or sum(r['revision'] == revision for r in target['revisions']) != 1):
        errors.append(f'{label} has an invalid exact decision target revision')


def validate_artifact_register(register: dict, catalog: dict, ledger: dict, base_ref: str | None,
                               errors: list[str], source_map: dict[str, str] | None = None) -> None:
    retired = superseded_entries(register['entries'], errors)
    recorded = {f"{r['id']}@rev{v['revision']}": v
                for r in catalog['requirements'] for v in r['revisions']}
    active: dict[str, dict] = {}
    for requirement in catalog["requirements"]:
        revision = next(
            (item for item in requirement["revisions"] if item["revision"] == requirement["active_revision"]), None,
        )
        if revision and revision["status"] == "effective":
            active[f"{requirement['id']}@rev{revision['revision']}"] = revision
    effective_entries: dict[str, list[dict]] = {}
    for entry in register["entries"]:
        historical = entry['id'] in retired
        revision = (recorded if historical else active).get(entry["requirement_ref"])
        if revision is None:
            errors.append(f"{entry['id']} references an unknown or inactive requirement revision")
            continue
        if historical and revision['status'] not in {'effective', 'superseded', 'retired'}:
            errors.append(f"{entry['id']} history does not reference a recorded effective requirement revision")
        artifact = entry["artifact"]
        if artifact["type"] not in revision["authorized_derivations"]:
            errors.append(f"{entry['id']} uses unauthorized artifact type {artifact['type']}")
        if entry["enforcement"] != revision["runtime_enforcement"]:
            errors.append(f"{entry['id']} enforcement differs from its exact requirement revision")
        path = ROOT / artifact["path"]
        if not path.is_file():
            errors.append(f"{entry['id']} artifact is missing: {artifact['path']}")
        elif not historical and hashlib.sha256(path.read_bytes()).hexdigest() != artifact["sha256"]:
            errors.append(f"{entry['id']} artifact hash changed: {artifact['path']}")
        decision_ref = ROOT / entry["decision"]["decision_ref"]
        if not decision_ref.is_file():
            errors.append(f"{entry['id']} decision reference is missing")
        if entry["decision"]["status"] == "effective":
            if entry["decision"]["equivalence"] != "equivalent":
                errors.append(f"{entry['id']} is effective without confirmed equivalence")
            if not historical:
                effective_entries.setdefault(artifact["path"], []).append(entry)
    git_sources = {item["source_id"] for item in ledger["sources"] if item["authority_mode"] == "git_authoritative"}
    source_map = source_map or {}
    for entry in register["entries"]:
        if entry['id'] in retired:
            continue
        entry_sources = {source_map.get(ref, ref) for ref in entry["source_requirement_refs"]}
        if git_sources.intersection(entry_sources) and entry["decision"]["kind"] != "derivation":
            errors.append(f"{entry['id']} retains legacy adoption after source became git_authoritative")
    if not base_ref:
        return
    changes = changed_paths(base_ref)
    for path in sorted(changes):
        if path.startswith("releases/") and git_path_exists(base_ref, path):
            errors.append(f"published release artifact changed: {path}")
        if path.startswith(DERIVED_PREFIXES):
            current = ROOT / path
            if current.is_file() and path not in effective_entries:
                errors.append(f"new or changed normative artifact requires an effective GRQ mapping: {path}")


def validate_policy_reviews(catalog: dict, artifact_register: dict, errors: list[str], *, pending_derivation=()) -> None:
    retired = superseded_entries(artifact_register['entries'], errors)
    recorded = {f"{r['id']}@rev{v['revision']}": v
                for r in catalog['requirements'] for v in r['revisions']}
    active = {
        f"{requirement['id']}@rev{requirement['active_revision']}": next(
            item for item in requirement["revisions"] if item["revision"] == requirement["active_revision"]
        )
        for requirement in catalog["requirements"] if requirement["active_revision"] is not None
    }
    for path in sorted(POLICY_REVIEW_ROOT.glob("OPA-*/review.json")):
        validate_schema(path, "requirement-policy-equivalence-review.schema.json", errors)
        review = read(path)
        if review.get('owner_approval_required', False) and review['review_id'] not in pending_derivation:
            try:
                guard = Publication(ROOT, read_only=True)
                def approval_read(p):
                    p = guard.path(p)
                    if not p.is_file() or p.stat().st_size > owner_approval.MAX_PAYLOAD:
                        raise ValueError('derivation evidence file invalid or too large')
                    return p.read_bytes()
                errors.extend(derivation.authorization_errors(ROOT,path.relative_to(ROOT).as_posix(),
                    review,artifact_register,catalog,approval_read))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{review['review_id']} derivation approval invalid: {exc}")
        decision = review.get('decision')
        decided = review['status'] == 'decided' and decision is not None
        mappings = review.get("mappings", [])
        pairs = set()
        for mapping in mappings:
            pair = (mapping["requirement_ref"], mapping["policy_path"])
            if pair in pairs:
                errors.append(f"{review['review_id']} contains duplicate mapping {pair}")
            pairs.add(pair)
            approved = decided and mapping['requirement_ref'] in decision['approved']
            matching = [row for row in artifact_register['entries']
                        if approved and row['requirement_ref'] == mapping['requirement_ref']
                        and row['artifact']['path'] == mapping['policy_path']
                        and row['artifact']['type'] == 'policies'
                        and row['artifact']['sha256'] == mapping['policy_sha256']
                        and row['decision']['decision_ref'] == decision['decision_ref']
                        and row['decision']['status'] == 'effective'
                        and row['decision']['equivalence'] == 'equivalent']
            historical = decided and (not approved or bool(matching)
                                      and all(row['id'] in retired for row in matching))
            if approved and not matching:
                errors.append(f"{review['review_id']} approval lacks an exact recorded policy mapping")
            revision = (recorded if historical else active).get(mapping["requirement_ref"])
            if revision is None:
                errors.append(f"{review['review_id']} references inactive requirement {mapping['requirement_ref']}")
            elif "policies" not in revision["authorized_derivations"]:
                errors.append(f"{mapping['requirement_ref']} does not authorize policy derivation")
            policy = ROOT / mapping["policy_path"]
            if not policy.is_file():
                errors.append(f"{review['review_id']} policy is missing: {mapping['policy_path']}")
            elif not historical and hashlib.sha256(policy.read_bytes()).hexdigest() != mapping["policy_sha256"]:
                errors.append(f"{review['review_id']} policy hash changed: {mapping['policy_path']}")
        counts = {name: sum(item["assessment"] == name for item in mappings) for name in ("equivalent", "partial", "not_equivalent")}
        summary = review["summary"]
        if summary["mapping_count"] != len(mappings) or any(summary[name] != value for name, value in counts.items()):
            errors.append(f"{review['review_id']} summary does not match its mappings")
        if summary["policy_file_count"] != len({item["policy_path"] for item in mappings}):
            errors.append(f"{review['review_id']} policy file count is incorrect")
        decision = review.get("decision")
        if review["status"] == "decided" and decision:
            decision_ref = ROOT / decision["decision_ref"]
            if not decision_ref.is_file():
                errors.append(f"{review['review_id']} decision reference is missing")
            dispositions = decision["approved"] + decision["withheld"] + decision["rejected"] + decision["correction_required"]
            refs = [item["requirement_ref"] for item in mappings]
            if len(dispositions) != len(set(dispositions)) or set(dispositions) != set(refs):
                errors.append(f"{review['review_id']} decision does not disposition every mapping exactly once")
            assessment = {item["requirement_ref"]: item["assessment"] for item in mappings}
            if any(assessment.get(ref) != "equivalent" for ref in decision["approved"]):
                errors.append(f"{review['review_id']} approves a mapping not assessed equivalent")
            effective_rows = [entry for entry in artifact_register["entries"]
                if entry["decision"]["status"] == "effective"
                and entry["artifact"]["type"] == "policies"
                and entry["decision"]["decision_ref"] == decision["decision_ref"]
            ]
            effective = {entry['requirement_ref'] for entry in effective_rows}
            if effective != set(decision["approved"]) or summary["effective_register_entries"] != len(effective_rows):
                errors.append(f"{review['review_id']} effective register entries do not match its approvals")


def validate_pra_reviews(errors: list[str]) -> None:
    for path in sorted(POLICY_REVIEW_ROOT.glob("PRA-*/review.json")):
        validate_schema(path, "pra-requirement-platform-review.schema.json", errors)
        review = read(path)
        source_path = ROOT / review["source"]["source_path"]
        if not source_path.is_file():
            errors.append(f"{review['review_id']} source is missing")
        elif hashlib.sha256(source_path.read_bytes()).hexdigest() != review["source"]["source_sha256"]:
            errors.append(f"{review['review_id']} source hash changed")
        ids = [row["source_requirement_id"] for row in review["requirements"]]
        if len(ids) != len(set(ids)):
            errors.append(f"{review['review_id']} contains duplicate source requirements")
        if review["status"] == "review_required" and any(
            row["requirement_decision"] is not None or row["platform_equivalence_decision"] is not None
            for row in review["requirements"]
        ):
            errors.append(f"{review['review_id']} records decisions while review is still required")


def _main(*, pending_derivation=()) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref")
    args = parser.parse_args()
    errors: list[str] = []
    validate_owner_records(errors)
    validate_schema(CATALOG, "governance-requirement-catalog.schema.json", errors)
    validate_schema(LEDGER, "requirement-authority-ledger.schema.json", errors)
    validate_schema(ARTIFACT_REGISTER, "requirement-artifact-register.schema.json", errors)
    case_paths = sorted(CASES.glob("*.json")) if CASES.exists() else []
    for path in case_paths:
        validate_schema(path, "requirement-lifecycle-case.schema.json", errors)
        if read(path).get('case_id') != path.stem:
            errors.append(f'lifecycle case filename and identity differ: {path.name}')

    catalog = read(CATALOG)
    ledger = read(LEDGER)
    artifact_register = read(ARTIFACT_REGISTER)
    validate_policy_reviews(catalog, artifact_register, errors, pending_derivation=pending_derivation)
    validate_pra_reviews(errors)
    ids = [item["id"] for item in catalog["requirements"]]
    if len(ids) != len(set(ids)):
        errors.append("canonical requirement IDs must be unique")
    expected_next = max([int(item.split("-")[-1]) for item in ids], default=0) + 1
    if catalog["next_sequence"] != expected_next:
        errors.append("catalog next_sequence does not follow the highest allocated ID")
    known = set(ids)
    requirements_by_id = {item['id']:item for item in catalog['requirements']}
    source_refs = set()
    for requirement in catalog["requirements"]:
        revision_numbers = [item["revision"] for item in requirement["revisions"]]
        if revision_numbers != list(range(1, len(revision_numbers) + 1)):
            errors.append(f"{requirement['id']} revisions must be contiguous and ordered")
        active = next((item for item in requirement["revisions"] if item["revision"] == requirement["active_revision"]), None)
        if active is None or active["status"] != "effective":
            errors.append(f"{requirement['id']} active revision must exist and be effective")
        for revision in requirement["revisions"]:
            for source_ref in revision["source_refs"]:
                source_refs.add(source_ref)
            for relation in revision["relationships"]:
                relation_id = relation["target"].split("@rev", 1)[0]
                if relation_id.startswith("GRQ-") and relation_id not in known:
                    errors.append(f"{requirement['id']} references unknown requirement {relation['target']}")
            if revision["runtime_enforcement"] == "blocking":
                errors.append(f"{requirement['id']} activates blocking without a separate enforcement contract")

    ledger_ids = [item["source_id"] for item in ledger["sources"]]
    if len(ledger_ids) != len(set(ledger_ids)):
        errors.append("authority ledger source IDs must be unique")
    for source in ledger["sources"]:
        path = ROOT / source["source_path"]
        if not path.is_file():
            errors.append(f"authority source missing: {source['source_path']}")
        else:
            import hashlib
            if hashlib.sha256(path.read_bytes()).hexdigest() != source["document_sha256"]:
                errors.append(f"authority source hash changed: {source['source_id']}")
        coverage = source["coverage"]
        if coverage["unresolved"] != coverage["total"] - coverage["decided"]:
            errors.append(f"authority coverage arithmetic invalid: {source['source_id']}")
        if coverage["effective"] > coverage["decided"] or coverage["decided"] > coverage["total"]:
            errors.append(f"authority coverage ordering invalid: {source['source_id']}")
        if source["authority_mode"] == "git_authoritative":
            if coverage["unresolved"] != 0 or coverage["effective"] == 0 or not source["catalog_release"]:
                errors.append(f"git-authoritative source is incomplete: {source['source_id']}")

    activated_refs = set()
    source_map = {}
    proposal_ids = {
        proposal["proposal_id"]
        for path in case_paths for proposal in read(path)["proposals"]
    }
    proposal_activations = {
        proposal["proposal_id"]: proposal["activation"]
        for path in case_paths for proposal in read(path)["proposals"]
    }
    for path in case_paths:
        case = read(path)
        source_map.update({item["source_requirement_id"]: case["source"]["source_id"] for item in case["proposals"]})
        source_path = ROOT / case["source"]["source_path"]
        if not source_path.is_file():
            errors.append(f"lifecycle source missing: {case['source']['source_path']}")
        else:
            import hashlib
            if hashlib.sha256(source_path.read_bytes()).hexdigest() != case["source"]["source_sha256"]:
                errors.append(f"lifecycle source hash changed: {case['case_id']}")
            if 'extraction' in case['source']:
                try:
                    from lib.requirement_lifecycle import validate_case_extraction
                    validate_case_extraction(case, source_path)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    errors.append(f"lifecycle structural extraction invalid: {case['case_id']}: {exc}")
        decision_ref = ROOT / case["source"]["decision_ref"]
        if not decision_ref.is_file() or not decision_ref.resolve().is_relative_to((ROOT / "docs/governance/change-requests").resolve()):
            errors.append(f"lifecycle decision reference is invalid: {case['case_id']}")
        if case["intake_type"] == "native_git" and source_path.is_file():
            try:
                validate_instance(parse_native_requirement(source_path), "native-requirement-source.schema.json", case["case_id"], errors)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                errors.append(f"{case['case_id']} native source invalid: {exc}")
        for proposal in case["proposals"]:
            decision = proposal["decision"]
            if decision:
                validate_decision_target(decision, requirements_by_id, proposal['proposal_id'], errors)
                proposal_decision_ref = ROOT / decision["decision_ref"]
                if not proposal_decision_ref.is_file() or not proposal_decision_ref.resolve().is_relative_to(
                    (ROOT / "docs/governance/change-requests").resolve()
                ):
                    errors.append(f"{proposal['proposal_id']} decision reference is invalid")
            if decision and decision["disposition"] == "approve" and decision["classification"] != "new":
                target = decision["target_requirement_id"]
                valid_targets = known | proposal_ids if decision["classification"] == "duplicate" else known
                if target not in valid_targets:
                    errors.append(f"{proposal['proposal_id']} has invalid decision target {target}")
                if decision["classification"] == "duplicate" and target in proposal_ids and proposal_activations[target] is None:
                    errors.append(f"{proposal['proposal_id']} duplicate target is not canonically activated: {target}")
            activation = proposal["activation"]
            if activation:
                activated_refs.add(proposal["source_requirement_id"])
                if activation["requirement_id"] not in known:
                    errors.append(f"{case['case_id']} activates unknown requirement")
            if proposal["decision"] is None and activation is not None:
                errors.append(f"{proposal['proposal_id']} activated without decision")
        if case["status"] == "activated" and any(item["decision"] is None for item in case["proposals"]):
            errors.append(f"{case['case_id']} activated with open decisions")
    if not activated_refs.issubset(source_refs):
        errors.append("activated proposal source references are missing from the canonical catalog")
    if args.base_ref:
        validate_immutable_history(args.base_ref, catalog, case_paths, errors)
    validate_artifact_register(artifact_register, catalog, ledger, args.base_ref, errors, source_map)
    if not PUBLICATION.is_file():
        errors.append("canonical catalog publication manifest is missing")
    else:
        publication = read(PUBLICATION)
        published = {Path(item["path"]).stem for item in publication["sections"] if item["kind"] == "requirement"}
        active_ids = {item["id"] for item in catalog["requirements"] if item["active_revision"] is not None}
        if published != active_ids:
            errors.append("canonical catalog publication does not match active catalog requirements")

    if errors:
        print("Requirement lifecycle validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("Requirement lifecycle validation passed")
    print(f"- authority sources: {len(ledger['sources'])}")
    print(f"- lifecycle cases: {len(case_paths)}")
    print(f"- canonical requirements: {len(catalog['requirements'])}")
    return 0


def main() -> int:
    try:
        publication = Publication(ROOT)
        publication.path(publication.state / 'lock')
        if publication.state.exists():
            with Publication(ROOT, read_only=True) as reader:
                reader.require_clean()
                return _main()
        # Fresh/immutable exports have no authoring state. Validation must stay
        # read-only there. If a first writer starts meanwhile, refuse this read.
        result = _main()
        if publication.state.exists():
            raise ValueError('publication state appeared during validation; run validation again')
        return result
    except (OSError, ValueError) as exc:
        print(f'Requirement lifecycle validation refused: {exc}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
