"""Verify direct-checkout inputs against local pins and derive diagnostic gate candidates."""
from hashlib import sha256
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from jsonschema import Draft202012Validator

from lib.axiom_runtime.ci_artifacts import verified_members
from .adapter import strict_json
from .architecture_candidates import adapt_architecture
from .contracts import FORMAT_CHECKER, ROOT, require

SCHEMA_SHA256 = "02154f5147784504f54324b3e9f7d48482c9f3699ac69d311d9bc618fd7f4882"
POLICY_SHA256 = "7fd4dbfeb08aea67600b7e083363cfdff1dc93d2e0d457c90d6ca2b0b1a44fda"


def _pinned(path, digest):
    data = (ROOT / path).read_bytes()
    require(sha256(data).hexdigest() == digest, "Local architecture file differs from producer revision")
    return data


def prepare_archive(archive, context, *, evaluated_at):
    members = dict(verified_members(archive))
    require(set(members) == {"architecture-release-input.json", "architecture-governance-report.json",
                             "architecture-governance-report.md"}, "Architecture artifact inventory differs")
    raw = members["architecture-governance-report.json"]
    original = members["architecture-release-input.json"]
    data, report = strict_json(original), strict_json(raw)
    schema = _pinned("schemas/architecture-release-candidate.schema.json", SCHEMA_SHA256)
    Draft202012Validator(strict_json(schema), format_checker=FORMAT_CHECKER).validate(data)
    require(data["release_candidate"] is True and data["architecture"]["exceptions"] == [],
            "Expected release input without exceptions")
    require(data["target_repository"] == report["target"]
            and report["target"]["release_id"] == context["commit_id"]
            and len(report["target"]["commit"]) >= 7, "Input and report target differ")
    candidates = adapt_architecture(raw, dict(context, report_sha256=sha256(raw).hexdigest()),
                                    evaluated_at=evaluated_at)
    gate = next(row for row in candidates["candidates"] if row["subject"]["rule_id"] == "operation_readiness")
    policy = _pinned("policies/opa/architecture_operation_readiness.rego", POLICY_SHA256)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "policy.rego"
        path.write_bytes(policy)
        result = subprocess.run(["opa", "eval", "--format=json", "--data", str(path), "--stdin-input",
                                 "data.architecture.operation_readiness.deny"],
                                input=original, capture_output=True, check=True, timeout=30)
    denies = strict_json(result.stdout)["result"][0]["expressions"][0]["value"]
    require(type(denies) is list and sorted(denies) == sorted(gate["source_messages"]),
            "Operation readiness differs from pinned OPA decision")
    return candidates, {"input_sha256": sha256(original).hexdigest(), "operation_policy_sha256": POLICY_SHA256,
                        "schema_sha256": SCHEMA_SHA256, "rechecked_gate": "operation_readiness"}
