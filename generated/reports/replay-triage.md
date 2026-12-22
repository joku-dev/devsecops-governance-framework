# Replay Triage Report

Generated from latest stored snapshot time: `2026-10-02T19:56:16Z`

## Summary

- Assessments: 64
- Stored replay failures: 9
- Failures under current report-only interpretation: 7
- Superseded legacy assessments: 2
- Official latest findings: 0

No historical snapshot, latest-result pointer, Trust level, or enforcement behavior is changed.

## Official Latest Assessments

| Domain | Repository | Run | Recorded | Current interpretation | Classification | Action |
|---|---|---:|---|---|---|---|
| `devsecops` | `joku-dev/ai-native-engineering-factory` | `34503074356` | `pass` | `pass` | `cross_repository_reuse` | `investigate_cross_repository_provenance` |
| `architecture` | `joku-dev/governance-framework-demo-consumer` | `34778861076` | `pass` | `pass` | `new_evidence` | `none` |
| `devsecops` | `joku-dev/governance-framework-demo-consumer` | `34778861276` | `pass` | `pass` | `deterministic_report_reuse` | `none` |
| `typed_evidence (vulnerability_scan)` | `joku-dev/governance-framework-demo-consumer` | `34778861276` | `pass` | `pass` | `new_evidence` | `none` |
| `architecture` | `joku-dev/ha-CPsWMS` | `36997124090` | `pass` | `pass` | `new_evidence` | `none` |
| `devsecops` | `joku-dev/ha-CPsWMS` | `36997125273` | `pass` | `pass` | `new_evidence` | `none` |
| `typed_evidence (sbom)` | `joku-dev/ha-CPsWMS` | `36997124065` | `pass` | `pass` | `new_evidence` | `none` |
| `typed_evidence (vulnerability_scan)` | `joku-dev/ha-CPsWMS` | `36997124065` | `pass` | `pass` | `compatible_reuse` | `none` |

## Classification Counts

| Classification | Count |
|---|---:|
| `compatible_reuse` | 12 |
| `cross_commit_reuse` | 7 |
| `cross_repository_reuse` | 2 |
| `deterministic_report_reuse` | 6 |
| `legacy_assessment_superseded` | 2 |
| `new_evidence` | 35 |
