"""Build the report-only demo view from a single control evaluation."""

from collections.abc import Collection


def scenario_summary(name: str, input_file: str, report: dict, expected: Collection[str]) -> dict:
    """Keep control coverage separate from the demo's policy-only verdict."""
    if report.get("input_file") != input_file:
        raise ValueError("demo control report belongs to another input")
    rows = report.get("policy_results")
    if not expected or not isinstance(rows, dict) or set(rows) != set(expected):
        raise ValueError("demo requires the complete policy set")

    policies = {}
    failing = []
    for key in expected:
        row = rows[key]
        messages = row.get("deny_messages") if isinstance(row, dict) else None
        if (
            not isinstance(messages, list)
            or not all(isinstance(message, str) for message in messages)
            or type(row.get("deny_count")) is not int
            or row["deny_count"] != len(messages)
            or row.get("status") != ("fail" if messages else "pass")
        ):
            raise ValueError(f"demo policy evaluation failed or inconsistent for {key}")
        if messages:
            failing.append(key)
        policies[key] = {"pass": not messages, "deny_messages": messages}

    return {
        "scenario": name,
        "input_file": input_file,
        "pass": not failing,
        "failing_policies": failing,
        "policy_results": policies,
        "control_evaluations": report,
    }
