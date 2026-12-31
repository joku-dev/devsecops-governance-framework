# Automation Coverage Report

## Summary

- Total controls: 46
- Controls with recorded classification: 5
- Controls without recorded classification: 41
- Recorded blocking-gate classifications: 2
- Automation-supported requirements: 4
- Review-led requirements: 1
- Recorded automation-supported coverage: 8.7% of all controls; unclassified controls remain unknown.
- Recorded blocking-gate coverage: 4.3%

Recorded classifications do not authorize blocking, source adoption, baseline changes or release approval.

## By Automation Type

| Type | Count |
|---|---:|
| `blocking_gate` | 2 |
| `warning_gate` | 0 |
| `evidence_check` | 2 |
| `review_check` | 1 |
| `not_recorded` | 41 |

## By Maturity

| Maturity | Count |
|---|---:|
| `immediate` | 4 |
| `tool_integration_required` | 1 |
| `future` | 0 |
| `not_recorded` | 41 |

## By Check Type

| Check Type | Count |
|---|---:|
| `presence` | 1 |
| `linkage` | 1 |
| `threshold` | 0 |
| `configuration` | 0 |
| `approval` | 2 |
| `review` | 1 |
| `integrity` | 0 |
| `provenance` | 0 |
| `not_recorded` | 41 |

## By Level

| Level | Blocking Gate | Warning Gate | Evidence Check | Review Check | Not Recorded |
|---|---:|---:|---:|---:|---:|
| L1 | 0 | 0 | 0 | 0 | 16 |
| L2 | 0 | 0 | 0 | 0 | 14 |
| L3 | 0 | 0 | 0 | 0 | 11 |
| GOV | 2 | 0 | 2 | 1 | 0 |

## Governance Requirements

- Policy requirements: 21
- Directive requirements: 22
- Total Policy/Directive requirements: 43

| Source | Blocking Gate | Evidence Check | Review Check | Warning Gate |
|---|---:|---:|---:|---:|
| DevSecOps Policy | 5 | 15 | 1 | 0 |
| DevSecOps Directive | 3 | 18 | 1 | 0 |

## Requirement Classification

| ID | Level | Title | Type | Maturity |
|---|---|---|---|---|
| `DSCB-GOV-REQ-001` | GOV | Applicability | `evidence_check` | `immediate` |
| `DSCB-GOV-REQ-002` | GOV | Compliance Verification | `review_check` | `tool_integration_required` |
| `DSCB-GOV-REQ-003` | GOV | Compliance Verification | `blocking_gate` | `immediate` |
| `DSCB-GOV-REQ-004` | GOV | Deviations | `evidence_check` | `immediate` |
| `DSCB-GOV-REQ-005` | GOV | Deviations | `blocking_gate` | `immediate` |
| `DSCB-L1-REQ-001` | L1 | Traceability | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-002` | L1 | Source Code Integrity | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-003` | L1 | Source Code Integrity | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-004` | L1 | Secure Coding Practices | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-005` | L1 | Software Supply Chain Transparency | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-006` | L1 | Software Supply Chain Transparency | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-007` | L1 | Controlled Build Process | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-008` | L1 | Controlled Build Process | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-009` | L1 | Vulnerability Identification | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-010` | L1 | Vulnerability Identification | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-011` | L1 | Artifact Integrity | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-012` | L1 | Artifact Integrity | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-013` | L1 | Release Authorization | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-014` | L1 | Release Authorization | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-015` | L1 | Pipeline Evidence Generation | `not_recorded` | `not_recorded` |
| `DSCB-L1-REQ-016` | L1 | Operational Traceability | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-001` | L2 | Secure Development Environments | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-002` | L2 | Secure Development Environments | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-003` | L2 | DevSecOps Platform Access Control | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-004` | L2 | DevSecOps Platform Access Control | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-005` | L2 | Dependency Source Control | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-006` | L2 | Dependency Source Control | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-007` | L2 | Artifact Signing | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-008` | L2 | Artifact Signing | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-009` | L2 | Infrastructure as Code | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-010` | L2 | Infrastructure as Code | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-011` | L2 | Pipeline Security Gates | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-012` | L2 | Pipeline Security Gates | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-013` | L2 | Security Monitoring | `not_recorded` | `not_recorded` |
| `DSCB-L2-REQ-014` | L2 | Security Monitoring | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-001` | L3 | Deterministic Builds | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-002` | L3 | Deterministic Builds | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-003` | L3 | Build Environment Isolation | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-004` | L3 | Build Environment Isolation | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-005` | L3 | Dependency Provenance | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-006` | L3 | Dependency Provenance | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-007` | L3 | Trusted Artifact Signing | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-008` | L3 | Trusted Artifact Signing | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-009` | L3 | End-to-End Traceability | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-010` | L3 | Runtime Integrity Verification | `not_recorded` | `not_recorded` |
| `DSCB-L3-REQ-011` | L3 | Continuous Compliance Evidence | `not_recorded` | `not_recorded` |

## Verification Requirements

| ID | Check Type | Verification Requirement |
|---|---|---|
| `DSCB-GOV-REQ-001` | `presence` | Program governance records SHALL identify the applicable Control Baseline level for each program. |
| `DSCB-GOV-REQ-002` | `review` | Compliance verification evidence SHALL include maturity assessment, audit, architecture review, or program lifecycle review records as applicable. |
| `DSCB-GOV-REQ-003` | `approval` | Non-compliance records SHALL reference an approved waiver before a release, deployment, or governance decision is accepted. |
| `DSCB-GOV-REQ-004` | `linkage` | Deviation records SHALL reference the defined waiver process and waiver registry entry. |
| `DSCB-GOV-REQ-005` | `approval` | Each deviation SHALL provide machine-readable waiver evidence containing justification, documentation reference, risk classification, and expiry date. |
| `DSCB-L1-REQ-001` | `not_recorded` |  |
| `DSCB-L1-REQ-002` | `not_recorded` |  |
| `DSCB-L1-REQ-003` | `not_recorded` |  |
| `DSCB-L1-REQ-004` | `not_recorded` |  |
| `DSCB-L1-REQ-005` | `not_recorded` |  |
| `DSCB-L1-REQ-006` | `not_recorded` |  |
| `DSCB-L1-REQ-007` | `not_recorded` |  |
| `DSCB-L1-REQ-008` | `not_recorded` |  |
| `DSCB-L1-REQ-009` | `not_recorded` |  |
| `DSCB-L1-REQ-010` | `not_recorded` |  |
| `DSCB-L1-REQ-011` | `not_recorded` |  |
| `DSCB-L1-REQ-012` | `not_recorded` |  |
| `DSCB-L1-REQ-013` | `not_recorded` |  |
| `DSCB-L1-REQ-014` | `not_recorded` |  |
| `DSCB-L1-REQ-015` | `not_recorded` |  |
| `DSCB-L1-REQ-016` | `not_recorded` |  |
| `DSCB-L2-REQ-001` | `not_recorded` |  |
| `DSCB-L2-REQ-002` | `not_recorded` |  |
| `DSCB-L2-REQ-003` | `not_recorded` |  |
| `DSCB-L2-REQ-004` | `not_recorded` |  |
| `DSCB-L2-REQ-005` | `not_recorded` |  |
| `DSCB-L2-REQ-006` | `not_recorded` |  |
| `DSCB-L2-REQ-007` | `not_recorded` |  |
| `DSCB-L2-REQ-008` | `not_recorded` |  |
| `DSCB-L2-REQ-009` | `not_recorded` |  |
| `DSCB-L2-REQ-010` | `not_recorded` |  |
| `DSCB-L2-REQ-011` | `not_recorded` |  |
| `DSCB-L2-REQ-012` | `not_recorded` |  |
| `DSCB-L2-REQ-013` | `not_recorded` |  |
| `DSCB-L2-REQ-014` | `not_recorded` |  |
| `DSCB-L3-REQ-001` | `not_recorded` |  |
| `DSCB-L3-REQ-002` | `not_recorded` |  |
| `DSCB-L3-REQ-003` | `not_recorded` |  |
| `DSCB-L3-REQ-004` | `not_recorded` |  |
| `DSCB-L3-REQ-005` | `not_recorded` |  |
| `DSCB-L3-REQ-006` | `not_recorded` |  |
| `DSCB-L3-REQ-007` | `not_recorded` |  |
| `DSCB-L3-REQ-008` | `not_recorded` |  |
| `DSCB-L3-REQ-009` | `not_recorded` |  |
| `DSCB-L3-REQ-010` | `not_recorded` |  |
| `DSCB-L3-REQ-011` | `not_recorded` |  |
