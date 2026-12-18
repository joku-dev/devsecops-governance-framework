# Governance Change Request

## Summary

- Continue the merged Control Center foundation with configurable OIDC identity and server-side repository authorization.
- Add a browser-facing session boundary around the existing read-only public-snapshot journey.
- Keep the explicit local public profile and introduce a separate fail-closed identity profile, deployment configuration and meaningful authentication/authorization checks.

## Change ID

`GCR-2026-188`

## Source Document Intake

Full source-document intake is not required. These are application implementation, test, deployment and descriptive operations artifacts. They do not introduce a normative governance source, change accepted controls or alter evidence assessment semantics.

## Artifact Intake Classification

| Field | Value |
| --- | --- |
| Artifact name | Control Center identity and repository authorization |
| Artifact type | Application implementation, application access configuration, tests, CI and descriptive documentation |
| Target path | `services/control-center-api/`, `apps/control-center/`, `deploy/control-center/`, `.github/workflows/control-center.yml`, `docs/operations/planning/`, `docs/operations/guides/` |
| Owner | AXIOM maintainer; implementation under the approved Control Center development request |
| Source Document Intake required? | no |
| Evidence contract impact | none; additive application identity/session contract only |
| Runtime governance impact | none on governance evaluation or enforcement; unauthorized application reads are rejected |
| Release impact | no baseline release; application implementation increment for review |
| Validation required | OIDC/session/CSRF and repository authorization tests, existing source-binding regressions, frontend build/integration, actual container/browser checks where available, pinned full repository validation and strict docs |

| Question | Answer |
| --- | --- |
| New or updated source document? | no |
| Source register updated? | no |
| Supersedes existing source? | no |
| Possible duplicate or replacement candidate? | no |
| Similarity assessment | not_relevant |
| Source status | not applicable to these application artifacts |

## Why This Change Is Needed

PR #446 established a real public repository-to-evidence journey and was merged at `7bddab2681723ba9762700fc8fd08db07e5bb286`. WP-CC-02 requires verified identity and server-side object authorization before protected shared access is introduced. The maintainer requested the next planned implementation step after that merge.

## Impact Analysis

| Area | Impact |
| --- | --- |
| Normative policy, controls, architecture and OPA | none |
| Evidence schemas, accepted indexes and stored assessments | unchanged |
| Management API | additive login/session/logout contract; authenticated profile guards list, repository and control reads |
| Frontend | login, account/session states and authorization-aware data lifecycle |
| Deployment | explicit identity configuration and secret-file boundary; no embedded credentials or automatic connection to an enterprise IdP |
| CI and tests | focused identity, session, cross-repository denial and end-to-end checks |
| Existing Viewer and Workbench | unchanged |
| Baselines and historical release artifacts | unchanged; prior historical release-integrity finding is not repaired or cleared by this increment |
| Audit persistence and operational actions | deferred to subsequent work packages |

## Intended Application Boundary

- Use a configured enterprise OIDC provider; do not introduce a new enterprise identity authority.
- Keep provider tokens out of browser storage and frontend bundles.
- Authenticate an identity and authorize repository scope separately; deny access by default.
- Apply the same repository decision to collection, detail and control/evidence paths.
- Preserve official results, measured report-only assessments and their historical source/assurance bindings.
- Make login errors, expired sessions, denied access and public mode distinguishable.
- Fail closed when the identity profile is invalid; do not silently fall back to anonymous access.
- Keep test identity infrastructure and generated test credentials outside runtime images and real deployments.

The initial identity increment still reads the selected public AXIOM records. It does not claim that a real enterprise IdP, protected private dataset or production deployment has been accepted. Short-lived application sessions are separate from the durable audit records planned for WP-CC-03.

## Replacement Review

- [x] Not a source-document replacement review item.

## Governance Behavior

- [x] Report-only governance semantics preserved; application authorization is enforced independently.

## Release Decision

- [x] No baseline release required.

## Validation Plan

- Check a real signed OIDC token path, callback state/nonce/PKCE and replay boundaries, session lifetime/logout and CSRF.
- Exercise anonymous reads, scoped lists, direct foreign repository/control requests, unknown principals and deny-by-default behavior.
- Preserve source-binding and official-result regressions from the foundation.
- Verify frontend session transitions, cache clearing and stale asynchronous response handling.
- Build and exercise the packaged application; distinguish local test-provider evidence from an enterprise IdP acceptance.
- Run the pinned repository validation, strict documentation build and whitespace/hygiene checks.
- Prepare revision-bound specialist reviews; keep independent human approval and deployment authority separate.

## Reviewer Notes

Review the actual trust boundary, configured issuer/client/redirect handling, token validation, cookie/session lifecycle, object authorization, configuration/secret separation and failure behavior. Existing release-integrity findings remain visible in the review evidence. Do not infer readiness from the mere existence of a login screen or from mocked successful authentication.
