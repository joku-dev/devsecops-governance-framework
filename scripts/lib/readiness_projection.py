"""Classify recorded modes for reports without activating enforcement.

Vocabulary: docs/operations/processes/operational-governance-enforcement-options.md.
Unknown values remain unknown; each report retains its own assessment scope.
"""

RECORDED_GOVERNANCE_MODES = frozenset((
    "readiness", "report-only", "warn-on-error", "block-on-error", "waiver-required", "disabled",
))


def recorded_mode(value) -> str:
    return value if isinstance(value, str) and value in RECORDED_GOVERNANCE_MODES else "unknown"
