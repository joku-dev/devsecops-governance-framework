#!/usr/bin/env python3
"""Generate a combined architecture and DevSecOps governance report."""

from argparse import ArgumentParser
from pathlib import Path
import json
import math
import sys


class InvalidReport(ValueError):
    """The supplied domain reports cannot support a combined result."""


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidReport(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def invalid_number(value: str):
    raise InvalidReport(f"invalid JSON numeric constant: {value}")


def finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise InvalidReport("JSON number exceeds the finite numeric range")
    return number


def same_path(first: Path, second: Path) -> bool:
    return first == second or (first.exists() and second.exists() and first.samefile(second))


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=invalid_number, parse_float=finite_float)


def findings_for(gate: dict, domain: str) -> list[str]:
    if not isinstance(gate, dict) or not isinstance(gate.get("id"), str) or not gate["id"].strip():
        raise InvalidReport(f"{domain}: a gate with an explicit identifier is required")
    findings = gate.get("findings")
    if not isinstance(findings, list) or any(not isinstance(item, str) or not item.strip() for item in findings):
        raise InvalidReport(f"{domain}: explicit string findings are required")
    expected = "findings" if findings else "pass"
    if gate.get("status") != expected:
        raise InvalidReport(f"{domain}: gate status contradicts its findings")
    return findings


def check_summary(report: dict, expected: dict, domain: str) -> None:
    summary = report.get("summary")
    if not isinstance(summary, dict) or any(type(summary.get(key)) is not int or summary[key] != value for key, value in expected.items()):
        raise InvalidReport(f"{domain}: missing or inconsistent result summary")


def matching_target(architecture_report: dict, devsecops_report: dict) -> dict:
    targets = []
    for domain, report in (("architecture", architecture_report), ("devsecops", devsecops_report)):
        target = report.get("target")
        if not isinstance(target, dict) or any(not isinstance(target.get(key), str) or not target[key].strip() for key in ("path", "commit")):
            raise InvalidReport(f"{domain}: explicit repository path and commit are required")
        if "release_id" in target and (not isinstance(target["release_id"], str) or not target["release_id"].strip()):
            raise InvalidReport(f"{domain}: invalid release identifier")
        targets.append(target)
    if any(targets[0].get(key) != targets[1].get(key) for key in ("path", "commit", "release_id")):
        raise InvalidReport("domain reports refer to different repository, commit or release contexts")
    return targets[0]


def architecture_summary(report: dict) -> tuple[str, int, list[str]]:
    if not isinstance(report, dict) or not isinstance(report.get("gates"), list) or not report["gates"]:
        raise InvalidReport("architecture: a nonempty gate result list is required")
    findings = []
    identifiers = set()
    passed = 0
    for gate in report["gates"]:
        gate_findings = findings_for(gate, "architecture")
        if gate["id"] in identifiers:
            raise InvalidReport("architecture: duplicate gate identifier")
        identifiers.add(gate["id"])
        if "title" in gate and (not isinstance(gate["title"], str) or not gate["title"].strip()):
            raise InvalidReport("architecture: invalid gate title")
        passed += not gate_findings
        for finding in gate_findings:
            findings.append(f"{gate.get('title', gate.get('id'))}: {finding}")
    check_summary(report, {"gate_count": len(identifiers), "passed": passed,
                          "with_findings": len(identifiers) - passed, "finding_count": len(findings)}, "architecture")
    status = "PASS" if not findings else "FINDINGS"
    return status, len(findings), findings


def devsecops_summary(report: dict) -> tuple[str, int, list[str]]:
    if not isinstance(report, dict):
        raise InvalidReport("devsecops: an object report is required")
    findings = findings_for(report.get("gate"), "devsecops")
    check_summary(report, {"finding_count": len(findings)}, "devsecops")
    status = "PASS" if not findings else "FINDINGS"
    return status, len(findings), findings


def render_markdown(architecture_report: dict, devsecops_report: dict, architecture_md: str, devsecops_md: str) -> str:
    architecture_status, architecture_findings_count, architecture_findings = architecture_summary(architecture_report)
    devsecops_status, devsecops_findings_count, devsecops_findings = devsecops_summary(devsecops_report)
    overall_status = "PASS" if architecture_status == "PASS" and devsecops_status == "PASS" else "FINDINGS"

    target = matching_target(architecture_report, devsecops_report)

    lines = [
        "# End-to-End Governance Report",
        "",
        "## Target",
        "",
        f"- Repository: `{target.get('path', 'unknown')}`",
        f"- Commit: `{target.get('commit', 'unknown')}`",
        f"- Release ID: `{target.get('release_id', 'unknown')}`",
        "",
        "## Overall Result",
        "",
        "| Domain | Status | Findings | Detail report |",
        "|---|---:|---:|---|",
        f"| Architecture Runtime Governance | {architecture_status} | {architecture_findings_count} | `{architecture_md}` |",
        f"| DevSecOps Governance | {devsecops_status} | {devsecops_findings_count} | `{devsecops_md}` |",
        f"| **Overall** | **{overall_status}** | **{architecture_findings_count + devsecops_findings_count}** | |",
        "",
        "## Interpretation",
        "",
    ]

    if overall_status == "PASS":
        lines.extend(
            [
                "Both supplied domain reports contain no gate findings for their matching repository, commit and release context.",
                "",
                "This summary records the supplied policy results. Evidence provenance, governance acceptance and production authorization require their own checks.",
            ]
        )
    else:
        lines.extend(
            [
                "The target repository still has governance findings. The findings are actionable gaps, not generic quality comments.",
                "",
                "A finding should be closed by adding or improving evidence, approving a controlled exception, or changing the implementation so that the policy condition is satisfied.",
            ]
        )

    lines.extend(["", "## Architecture Findings", ""])
    if architecture_findings:
        for finding in architecture_findings:
            lines.append(f"- {finding}")
    else:
        lines.append("No architecture findings.")

    lines.extend(["", "## DevSecOps Findings", ""])
    if devsecops_findings:
        for finding in devsecops_findings:
            lines.append(f"- {finding}")
    else:
        lines.append("No DevSecOps findings.")

    lines.extend(
        [
            "",
            "## Evidence Model",
            "",
            "The report uses two evidence layers:",
            "",
            "- `.governance/architecture/*.json` for architecture baseline, compatibility, security, resilience, operation and feedback evidence.",
            "- `.governance/devsecops/release-evidence.json` for DevSecOps release evidence such as SBOM, vulnerability scan, artifact integrity, dependency source approval and pipeline security gate evidence.",
            "",
            "The governance repository turns those files into policy inputs, evaluates OPA policies and produces human-readable reports.",
        ]
    )

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = ArgumentParser(description="Generate combined end-to-end governance report.")
    parser.add_argument("--architecture-json", required=True, help="Architecture governance report JSON")
    parser.add_argument("--devsecops-json", required=True, help="DevSecOps governance report JSON")
    parser.add_argument("--output-json", required=True, help="Combined JSON output")
    parser.add_argument("--output-md", required=True, help="Combined Markdown output")
    parser.add_argument("--architecture-md-ref", default="ha-cpswms-architecture-governance-report.md")
    parser.add_argument("--devsecops-md-ref", default="ha-cpswms-devsecops-governance-report.md")
    args = parser.parse_args()

    try:
        architecture_report = load_json(Path(args.architecture_json))
        devsecops_report = load_json(Path(args.devsecops_json))
        architecture_status, architecture_findings_count, architecture_findings = architecture_summary(architecture_report)
        devsecops_status, devsecops_findings_count, devsecops_findings = devsecops_summary(devsecops_report)
        target = matching_target(architecture_report, devsecops_report)
        markdown = render_markdown(architecture_report, devsecops_report, args.architecture_md_ref, args.devsecops_md_ref)
        inputs = {Path(args.architecture_json).resolve(), Path(args.devsecops_json).resolve()}
        outputs = (Path(args.output_json).resolve(), Path(args.output_md).resolve())
        if same_path(*outputs) or any(same_path(source, output) for source in inputs for output in outputs):
            raise InvalidReport("report outputs must be distinct from each other and the domain inputs")
    except (OSError, ValueError) as error:
        print(f"Invalid governance report input: {error}", file=sys.stderr)
        return 2
    overall_status = "pass" if architecture_status == "PASS" and devsecops_status == "PASS" else "findings"

    combined = {
        "target": target,
        "overall_status": overall_status,
        "domains": {
            "architecture": {
                "status": architecture_status.lower(),
                "finding_count": architecture_findings_count,
                "findings": architecture_findings,
            },
            "devsecops": {
                "status": devsecops_status.lower(),
                "finding_count": devsecops_findings_count,
                "findings": devsecops_findings,
            },
        },
        "summary": {
            "finding_count": architecture_findings_count + devsecops_findings_count,
        },
    }

    output_json = Path(args.output_json)
    output_md = Path(args.output_md)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(combined, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    output_md.write_text(
        markdown,
        encoding="utf-8",
    )

    print(f"Generated {output_json}")
    print(f"Generated {output_md}")
    print(f"- overall_status: {overall_status}")
    print(f"- findings: {combined['summary']['finding_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
