#!/usr/bin/env python3
"""Generate a Markdown report for automation coverage."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, ValidationError
import json
import yaml


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "generated" / "html" / "automation_report.md"


def load_yaml(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


TYPES = ('blocking_gate', 'warning_gate', 'evidence_check', 'review_check')
MATURITIES = ('immediate', 'tool_integration_required', 'future')
CHECK_TYPES = ('presence', 'linkage', 'threshold', 'configuration', 'approval', 'review', 'integrity', 'provenance')
UNKNOWN = 'not_recorded'


def classification(item, field):
    return item.get('automation', {}).get(field, UNKNOWN)


def validate_automation(item, *, required=False):
    if 'automation' not in item:
        if required: raise ValueError('Governance requirement lacks automation classification')
        return
    automation = item['automation']
    if not isinstance(automation, dict): raise ValueError('Automation classification must be an object')
    for field, allowed in (('type', TYPES), ('maturity', MATURITIES), ('check_type', CHECK_TYPES)):
        if automation.get(field) not in allowed: raise ValueError('Invalid or incomplete automation '+field)
    if 'verification_requirement' in item and not isinstance(item['verification_requirement'], str):
        raise ValueError('Invalid verification requirement')


def load_inputs():
    controls, governance, identities = [], [], set()
    schema = json.loads((ROOT / 'schemas/control.schema.json').read_text(encoding='utf-8'))
    paths = sorted((ROOT / 'model/controls').glob('dscb-*.yaml'))
    required = {'dscb-l1.yaml', 'dscb-l2.yaml', 'dscb-l3.yaml', 'dscb-gov.yaml'}
    if {path.name for path in paths} != required:
        raise ValueError('Canonical model/controls inventory is incomplete or contains unexpected models')
    for path in paths:
        data = load_yaml(path)
        Draft202012Validator(schema).validate(data)
        for requirement in data['requirements']:
            if requirement['id'] in identities: raise ValueError('Duplicate control identity: '+requirement['id'])
            if not requirement['id'].startswith('DSCB-'+data['level']+'-REQ-'):
                raise ValueError('Control identity does not match model level')
            identities.add(requirement['id']); validate_automation(requirement)
            controls.append({**requirement, 'level': data['level']})
    if not controls: raise ValueError('Canonical model/controls inventory is empty')
    governance_ids = set()
    for path in (ROOT / 'governance/policy-requirements.yaml', ROOT / 'governance/directive-requirements.yaml'):
        data = load_yaml(path)
        if (not isinstance(data, dict) or data.get('source_document') not in ('DevSecOps Policy', 'DevSecOps Directive')
                or not isinstance(data.get('requirements'), list) or not data['requirements']):
            raise ValueError('Invalid or empty governance requirement source')
        for item in data['requirements']:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id'] or item['id'] in governance_ids:
                raise ValueError('Invalid or duplicate governance requirement identity')
            governance_ids.add(item['id']); validate_automation(item, required=True)
            governance.append({**item, 'source_document': data['source_document']})
    return controls, governance


def cell(value):
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def main() -> int:
    try:
        controls, governance = load_inputs()
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError, ValidationError) as error:
        print('Automation report input invalid: '+str(error), file=sys.stderr)
        return 1

    by_type = Counter(classification(item, "type") for item in controls)
    by_maturity = Counter(classification(item, "maturity") for item in controls)
    by_check_type = Counter(classification(item, "check_type") for item in controls)
    by_level = defaultdict(Counter)
    for item in controls:
        by_level[item["level"]][classification(item, "type")] += 1

    automation_supported = sum(
        1 for item in controls if classification(item, "type") in {"blocking_gate", "warning_gate", "evidence_check"}
    )
    blocking = by_type["blocking_gate"]

    lines = [
        "# Automation Coverage Report",
        "",
        "## Summary",
        "",
        f"- Total controls: {len(controls)}",
        f"- Controls with recorded classification: {len(controls)-by_type[UNKNOWN]}",
        f"- Controls without recorded classification: {by_type[UNKNOWN]}",
        f"- Recorded blocking-gate classifications: {blocking}",
        f"- Automation-supported requirements: {automation_supported}",
        f"- Review-led requirements: {by_type['review_check']}",
        f"- Recorded automation-supported coverage: {automation_supported / len(controls):.1%} of all controls; unclassified controls remain unknown.",
        f"- Recorded blocking-gate coverage: {blocking / len(controls):.1%}",
        "",
        "Recorded classifications do not authorize blocking, source adoption, baseline changes or release approval.",
        "",
        "## By Automation Type",
        "",
        "| Type | Count |",
        "|---|---:|",
    ]
    for key in (*TYPES, UNKNOWN):
        lines.append(f"| `{key}` | {by_type[key]} |")

    lines.extend([
        "",
        "## By Maturity",
        "",
        "| Maturity | Count |",
        "|---|---:|",
    ])
    for key in (*MATURITIES, UNKNOWN):
        lines.append(f"| `{key}` | {by_maturity[key]} |")

    lines.extend([
        "",
        "## By Check Type",
        "",
        "| Check Type | Count |",
        "|---|---:|",
    ])
    for key in (*CHECK_TYPES, UNKNOWN):
        lines.append(f"| `{key}` | {by_check_type[key]} |")

    lines.extend([
        "",
        "## By Level",
        "",
        "| Level | Blocking Gate | Warning Gate | Evidence Check | Review Check | Not Recorded |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for level in ["L1", "L2", "L3", "GOV"]:
        counts = by_level[level]
        lines.append(
            f"| {level} | {counts['blocking_gate']} | {counts['warning_gate']} | {counts['evidence_check']} | {counts['review_check']} | {counts[UNKNOWN]} |"
        )

    lines.extend([
        "",
        "## Governance Requirements",
        "",
        f"- Policy requirements: {sum(1 for item in governance if item['source_document'] == 'DevSecOps Policy')}",
        f"- Directive requirements: {sum(1 for item in governance if item['source_document'] == 'DevSecOps Directive')}",
        f"- Total Policy/Directive requirements: {len(governance)}",
        "",
        "| Source | Blocking Gate | Evidence Check | Review Check | Warning Gate |",
        "|---|---:|---:|---:|---:|",
    ])
    for source in ["DevSecOps Policy", "DevSecOps Directive"]:
        counts = Counter(classification(item, "type") for item in governance if item["source_document"] == source)
        lines.append(
            f"| {source} | {counts['blocking_gate']} | {counts['evidence_check']} | {counts['review_check']} | {counts['warning_gate']} |"
        )

    lines.extend([
        "",
        "## Requirement Classification",
        "",
        "| ID | Level | Title | Type | Maturity |",
        "|---|---|---|---|---|",
    ])
    for item in sorted(controls, key=lambda x: x["id"]):
        lines.append(
            f"| `{item['id']}` | {item['level']} | {cell(item['title'])} | `{classification(item, 'type')}` | `{classification(item, 'maturity')}` |"
        )

    lines.extend([
        "",
        "## Verification Requirements",
        "",
        "| ID | Check Type | Verification Requirement |",
        "|---|---|---|",
    ])
    for item in sorted(controls, key=lambda x: x["id"]):
        lines.append(
            f"| `{item['id']}` | `{classification(item, 'check_type')}` | {cell(item.get('verification_requirement', ''))} |"
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
