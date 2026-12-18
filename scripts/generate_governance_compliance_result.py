#!/usr/bin/env python3
"""Generate an extended governance compliance result artifact."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

from control_evaluation import POLICY_QUERIES, generate_control_evaluation_report, render_control_evaluation_markdown

ROOT = Path(__file__).resolve().parents[1]
UNIT_COMMAND = "python3 -m unittest discover -s tests"

EXPECTED_ARTIFACTS = {
    "traceability_matrix": "generated/xlsx/traceability_matrix.csv",
    "document_control_matrix": "generated/xlsx/document_control_matrix.csv",
    "open_gap_report": "generated/xlsx/open_gap_report.csv",
    "status_viewer": "generated/viewer/status-viewer.html",
    "policy_render": "generated/documents/devsecops-pol-001.html",
    "directive_render": "generated/documents/devsecops-dir-001.html",
    "control_evaluation_report_json": "generated/control-evaluation-report.json",
    "control_evaluation_report_markdown": "generated/control-evaluation-report.md",
}


def run(cmd: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def command_status(cmd: list[str]) -> tuple[str, str]:
    result = run(cmd)
    status = "pass" if result.returncode == 0 else "fail"
    details = result.stdout.strip() or result.stderr.strip()
    return status, details


def unit_test_execution(skip: bool) -> dict:
    """Report observed execution, never turn omitted or partial tests into pass.

    TextTestRunner writes its terminal summary to stderr. Test stdout and raw
    diagnostics are not evidence of that summary and never enter this record.
    """
    record = {"status": "skipped", "command": UNIT_COMMAND,
              "scope": "governance_repository", "executed": False,
              "exit_code": None, "summary": None, "reason": "unit_tests_skipped"}
    if skip:
        return record
    result = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    record.update(executed=True, exit_code=result.returncode)
    stderr = result.stderr or ""
    raw = stderr[-65536:].replace("\r\n", "\n")
    if len(stderr) > 65536:
        raw = raw.partition("\n")[2]
    pattern = (r"(?m)^Ran ([0-9]{1,7}) tests? in [0-9]{1,7}(?:\.[0-9]{1,7})?s\n\n"
               r"(OK|FAILED|NO TESTS RAN)(?: \(([^\r\n()]{1,160})\))?\s*\Z")
    match = re.search(pattern, raw)
    if match:
        summary = {"tests": int(match[1]), "reported_status": match[2],
                   "failures": 0, "errors": 0, "skipped": 0,
                   "expected_failures": 0, "unexpected_successes": 0}
        allowed = {"failures": "failures", "errors": "errors", "skipped": "skipped",
                   "expected failures": "expected_failures", "unexpected successes": "unexpected_successes"}
        seen = set()
        for field in match[3].split(", ") if match[3] else []:
            key, _, count = field.partition("=")
            if key not in allowed or key in seen or not re.fullmatch(r"[0-9]{1,7}", count):
                break
            seen.add(key)
            summary[allowed[key]] = int(count)
        else:
            if all(value <= 1000000 for value in summary.values() if type(value) is int):
                record["summary"] = summary
    summary = record["summary"]
    if result.returncode != 0:
        record.update(status="fail", reason="unit_tests_failed")
    elif summary is None:
        record.update(status="incomplete", reason="unit_tests_summary_unavailable")
    elif summary["reported_status"] != "OK" or any(summary[k] for k in ("failures", "errors", "unexpected_successes")):
        record.update(status="fail", reason="unit_tests_result_inconsistent")
    elif summary["tests"] == 0:
        record.update(status="incomplete", reason="unit_tests_no_cases")
    elif summary["skipped"] or summary["expected_failures"]:
        record.update(status="incomplete", reason="unit_tests_incomplete")
    else:
        record.update(status="pass", reason="unit_tests_passed")
    return record


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def evaluate_policy(input_path: Path, query: str) -> dict:
    result = run(
        [
            "opa",
            "eval",
            "-f",
            "json",
            "-d",
            str(ROOT / "policies" / "opa"),
            "-i",
            str(input_path),
            query,
        ]
    )
    if result.returncode != 0:
        return {"status": "fail", "deny_count": -1}
    payload = json.loads(result.stdout)
    denies = payload["result"][0]["expressions"][0]["value"]
    return {
        "status": "pass" if len(denies) == 0 else "fail",
        "deny_count": len(denies),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-repo", default=str(ROOT))
    parser.add_argument("--input-file", default=str(ROOT / "policies" / "example-input.release-candidate.json"))
    parser.add_argument("--output-file", required=True)
    parser.add_argument("--skip-unit-tests", action="store_true",
                        help="Do not execute the nested suite; emit skipped and a non-passing result (exit 1).")
    args = parser.parse_args()

    target_repo = Path(args.target_repo).resolve()
    input_path = Path(args.input_file).resolve()
    output_path = Path(args.output_file)
    if not output_path.is_absolute():
        output_path = Path.cwd() / output_path
    control_report_json_path = output_path.with_name("control-evaluation-report.json")
    control_report_markdown_path = output_path.with_name("control-evaluation-report.md")

    integration_result = run(
        [
            "python3",
            str(ROOT / "scripts" / "check_repo_governance_integration.py"),
            "--target-repo",
            str(target_repo),
        ]
    )
    checks = []
    response_valid = False
    try:
        parsed = json.loads(integration_result.stdout)
    except (TypeError, ValueError):
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("checks"), list) and parsed["checks"]:
        rows = parsed["checks"]
        response_valid = all(isinstance(row, dict)
            and all(isinstance(row.get(key), str) and row[key].strip() for key in ("check_id", "description"))
            and row.get("status") in ("pass", "fail")
            and isinstance(row.get("details", ""), str) for row in rows)
        if response_valid:
            response_valid = (len({row["check_id"] for row in rows}) == len(rows)
                and parsed.get("status") == ("pass" if all(row["status"] == "pass" for row in rows) else "fail"))
        if response_valid:
            checks = rows
    if integration_result.returncode != 0 or not response_valid:
        reason = (f"integration_command_failed: exit_code={integration_result.returncode}"
                  if integration_result.returncode != 0 else "integration_result_invalid")
        checks.append({"check_id": "governance_integration_execution",
                       "description": "Integration scanner execution and response are valid.",
                       "status": "fail", "details": reason})

    validator_status, _ = command_status(["python3", str(ROOT / "scripts" / "validate_governance_repo.py")])
    unit_tests = unit_test_execution(args.skip_unit_tests)
    opa_status, _ = command_status(["opa", "check", str(ROOT / "policies" / "opa")])

    policy_evaluations = []
    for policy_id, query in POLICY_QUERIES.items():
        evaluation = evaluate_policy(input_path, query)
        policy_evaluations.append(
            {
                "policy_id": policy_id,
                "status": evaluation["status"],
                "deny_count": evaluation["deny_count"],
            }
        )

    control_report = generate_control_evaluation_report(input_path)
    control_report_json_path.write_text(json.dumps(control_report, indent=2) + "\n", encoding="utf-8")
    control_report_markdown_path.write_text(render_control_evaluation_markdown(control_report), encoding="utf-8")

    artifacts = []
    for artifact_id, relpath in EXPECTED_ARTIFACTS.items():
        path = ROOT / relpath
        if artifact_id == "control_evaluation_report_json":
            path = control_report_json_path
            relpath = display_path(control_report_json_path)
        elif artifact_id == "control_evaluation_report_markdown":
            path = control_report_markdown_path
            relpath = display_path(control_report_markdown_path)
        artifacts.append(
            {
                "artifact_id": artifact_id,
                "path": relpath,
                "status": "present" if path.exists() else "missing",
            }
        )

    overall_pass = (
        validator_status == "pass"
        and unit_tests["status"] == "pass"
        and opa_status == "pass"
        and all(check["status"] == "pass" for check in checks)
        and all(item["status"] == "pass" for item in policy_evaluations)
        and control_report["summary"]["fail"] == 0
    )

    result = {
        "schema_version": "2.0.0",
        "governance_repo": ROOT.name,
        "target_repo": target_repo.name,
        "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "status": "pass" if overall_pass else "fail",
        "checks": checks,
        "execution": {
            "validator": {
                "status": validator_status,
                "command": "python3 scripts/validate_governance_repo.py",
            },
            "unit_tests": unit_tests,
            "opa_check": {
                "status": opa_status,
                "command": "opa check policies/opa",
            },
        },
        "policy_evaluations": policy_evaluations,
        "control_evaluations": control_report,
        "artifacts": artifacts,
    }

    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output_path}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
