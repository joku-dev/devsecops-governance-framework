# Governance Change Request

## Summary

- Begin the separately deployable AXIOM Control Center inside the existing repository.
- Add a React/TypeScript/Carbon frontend and a bounded Python management API for a first read-only repository → result/control → evidence journey.
- Reuse accepted result selection and existing measured-evidence validators; preserve official results, measured assessments and assurance as distinct records.
- Package the initial public-snapshot/local pilot with Docker Compose and document the remaining authentication, audit persistence and live-event work.

## Change ID

`GCR-2026-187`

## Source Document Intake

Full source-document intake is not required. These are implementation and descriptive planning/operations artifacts, not normative governance inputs. The source register, released baselines, accepted result indexes and protected lifecycle implementation remain unchanged.

## Artifact Intake Classification

| Field | Value |
| --- | --- |
| Artifact name | Control Center foundation and first read-only evidence journey |
| Artifact type | Report-only presentation/API implementation, deployment configuration, tests and descriptive documentation |
| Target path | `apps/control-center/`, `services/control-center-api/`, `deploy/control-center/`, focused tests, `docs/operations/planning/`, `docs/operations/guides/` |
| Owner | AXIOM maintainer; implementation coordinated under the current Control Center request |
| Source Document Intake required? | no |
| Evidence contract impact | none; the new versioned presentation API is not an intake or governance evidence contract |
| Runtime governance impact | none on evaluation/enforcement; read-only presentation of existing public versioned records |
| Release impact | none on baselines; no deployment or production acceptance is implied |
| Validation required | Pinned repository validation, focused API/contract and browser checks, frontend build, strict documentation build; container execution only when an engine is available |

| Question | Answer |
| --- | --- |
| Full source-document intake required? | no |
| New or updated source document? | no |
| Reviewed non-source path | Control Center implementation and descriptive architecture/operations notes |
| Register updated? | no |
| Supersedes existing source? | no |
| Possible duplicate or replacement candidate? | no |
| Similarity assessment | not_relevant |
| Source status | not applicable; these artifacts are not normative source documents |

## Why This Change Is Needed

The current static Viewer contains useful accepted governance information, but the planned operational and audit experience needs a modular application boundary. The first increment establishes a real, inspectable evidence journey instead of expanding the synthetic mockup. The selected base is main commit `6b557fefe295b58272d2271326576ca3a3687197`; pending V2 branches are not silently incorporated.

## Impact Analysis

| Area | Impact |
| --- | --- |
| Policy or directive | none |
| DevSecOps controls and platform model | none |
| Architecture governance and OPA policies | none |
| Schemas and evidence contracts | existing schemas reused; an additive application API is documented independently |
| Viewer, status indexes or intake | existing Viewer and intake remain intact; new read-only projection consumes explicitly selected public records |
| Release package or baseline | none |
| Downstream repositories | no workflow execution, intake or write action |
| Authentication | this increment must not expose private records or claim enterprise OIDC/RBAC readiness |
| Audits and events | persistent audit writes and live event observation remain subsequent increments |

## Replacement Review

- [x] Not a source-document replacement review item.

## Derived Artifacts

The implementation, application contract, Docker configuration, planning handover, ADR and operator guide are the intended artifacts. Generated viewer files and historical accepted results are not hand-edited. Validation-generated incidental changes are inspected and excluded from this change.

## Governance Behavior

- [x] Report-only governance behavior: presentation only; no evaluation, intake or enforcement change.

The public-snapshot pilot does not authenticate an audit reviewer, create normative decisions, run policies, infer live activity, or grant production approval. Missing or invalid source data must not become PASS. Any future protected shared deployment requires authenticated identity and server-side object authorization before protected data is connected.

## Release Decision

- [x] No baseline release required.

The branch is prepared for technical review. It does not replace the running Workbench or authorize application deployment.

## Validation Plan

- Pinned bootstrap and `./scripts/validate_all.sh`.
- Focused management API tests, including invalid sources, exact run/attempt/commit binding, missing data and bounded file access.
- Frontend type checking/build and a real-browser check of the evidence journey when browser tooling is available.
- Strict MkDocs build and `git diff --check`.
- Confirm released packages, source register, accepted indexes and protected lifecycle fingerprints are unchanged.
- Distinguish actual container execution from static configuration validation when Docker is unavailable.

## Reviewer Notes

Review the exact application scope, source ownership, immutable link construction, visible historical timestamps and the separation between measured controls and official domain results. Validate actual API/frontend behavior before marking implementation work complete. Repository role reviews remain declared technical evidence and do not replace independent human approval.
