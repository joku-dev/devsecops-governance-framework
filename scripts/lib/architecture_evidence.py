"""Shared checks for recorded architecture evidence, independent of CI transport."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from lib.governance_lifecycle.adapter import strict_json
from lib.governance_lifecycle.architecture_candidates import GATE_IDS


SCHEMA = Path(__file__).resolve().parents[2] / "schemas/architecture-release-candidate.schema.json"


@dataclass(frozen=True)
class ArchitectureBundle:
    release_path: Path
    report_path: Path
    release: dict
    report: dict


def _architecture_file(root: Path, name: str) -> Path:
    paths = list(root.rglob(name))
    if len(paths) != 1 or paths[0].is_symlink() or not paths[0].is_file():
        raise ValueError(f"Expected exactly one regular {name} in the architecture bundle")
    return paths[0]


def _read_architecture_file(path: Path) -> dict:
    try:
        value = strict_json(path.read_bytes())
    except ValueError as exc:
        raise ValueError(f"Invalid or ambiguous JSON in {path.name}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def read_architecture_bundle(root: Path) -> ArchitectureBundle:
    """Resolve the same two inputs for preflight, local intake and GitHub custody."""
    release = _architecture_file(root, "architecture-release-input.json")
    report = _architecture_file(root, "architecture-governance-report.json")
    return ArchitectureBundle(release, report, _read_architecture_file(release), _read_architecture_file(report))


def architecture_summary(release_input: dict, report: dict) -> dict:
    """Reconcile the current four-gate report without evaluating policies or granting Trust."""
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    if not Draft202012Validator(schema).is_valid(release_input):
        raise ValueError("Invalid architecture release input")
    target = report.get("target")
    expected = release_input.get("target_repository", {})
    if not isinstance(target, dict) or json.dumps(target, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Architecture report and release input targets differ")

    gates = report.get("gates")
    if not isinstance(gates, list) or len(gates) != len(GATE_IDS):
        raise ValueError("Expected the four architecture gates")
    remaining = set(GATE_IDS)
    with_findings = finding_count = 0
    for gate in gates:
        if not isinstance(gate, dict) or not isinstance(gate.get("id"), str) or gate["id"] not in remaining:
            raise ValueError("Unknown or duplicate architecture gate")
        remaining.remove(gate["id"])
        findings = gate.get("findings")
        if not isinstance(findings, list) or any(not isinstance(item, str) or not item.strip() for item in findings):
            raise ValueError("Invalid architecture gate findings")
        if gate.get("status") != ("findings" if findings else "pass"):
            raise ValueError("Architecture gate status contradicts findings")
        with_findings += bool(findings)
        finding_count += len(findings)

    counts = dict(gate_count=len(gates), passed=len(gates) - with_findings,
                  with_findings=with_findings, finding_count=finding_count)
    summary = report.get("summary")
    if not isinstance(summary, dict) or any(
        type(summary.get(key)) is not int or summary[key] != count for key, count in counts.items()
    ):
        raise ValueError("Architecture summary differs from gate results")
    return summary
