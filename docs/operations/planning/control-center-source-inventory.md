# Control Center Source Inventory

## Reviewed baseline

Main commit `6b557fefe295b58272d2271326576ca3a3687197`, reviewed for the first
Control Center increment on 3 December 2026. Pending V2 development branches are
outside this inventory. The documented repository observations are not new consumer
evaluations.

The identity follow-up uses the merged foundation
`7bddab2681723ba9762700fc8fd08db07e5bb286` (PR #446). It leaves the source mapping
below unchanged and adds the access boundary described in the
[identity ADR](control-center-identity-adr.md).

For the complete documented demo/product scope, use the
[feature traceability matrix](#feature-traceability-and-implementation-status)
below, including dynamic governance usage and the compliance audit workspace.

## Source ownership and reuse

| Object or function | Existing source | First-increment treatment |
| --- | --- | --- |
| Official DevSecOps latest result | `status/repository-results-index.json` | Keep index selection; check source structure and binding. |
| Official architecture latest result | `status/architecture-results-index.json` | Preserve its independent run, baseline and result. |
| Original domain records | `status/results/`, `status/architecture-results/` | Bound read-only references; no arbitrary file endpoint. |
| Measured L1 assessment | `status/measured-l1-results/`, `lib.measured_l1` | Existing schema and evidence-binding validation. |
| Control assurance | `status/control-evidence-assurance/`, `lib.control_evidence_assurance` | Validate the record and its source assessment; match full subject context. |
| Selection/projection | `lib.viewer_app.project()` | Reuse as a pure presentation function. |
| Viewer build | `lib.viewer_app.build()` | Excluded: writes generated outputs and includes broader areas. |
| Consolidated/staging assessment | `lib.consolidated_l1`, staging records | Deferred; raw measured L1 remains explicitly labelled. |
| Public document-review projection | Existing redacted Viewer projection | Not included in this API increment. |
| Private Workbench state | Existing local maintainer implementation | Not included and not exposed by the new API. |
| Governance runtime/OPA | Existing core and released baselines | No evaluation or enforcement changes. |

The imported Python modules remain in the existing `scripts/lib` package. The
new API adapter owns only the application contract, bounded input selection and
transport. It does not copy the core control evaluation into TypeScript.

## Presentation boundary

- Official domain results and a measured assessment can refer to different commits
  and runs. The application displays each context separately.
- The stored measurement statuses are `measured`, `partial`, `findings` and `gap`.
  They are not translated into a new official compliance result.
- Assurance requires an exact valid source relation, not merely the same consumer
  name or a more recent verification time.
- Replay refers to the repository's evidence reuse/context checks, not a generic
  promise to re-execute the producing job.
- Historical data remains historical. The API load time does not update source
  timestamps or freshness results.
- Original CI artifacts may expire or require access. A stored hash is not a claim
  that the original artifact was downloaded again or is currently reachable.

## Application API

The new `/api/v1/` contract is implemented in the API package and exposed as
OpenAPI JSON. It contains repository list/detail and selected-control detail
resources, plus health status. The source remains read-only and not live.
Explicit public/OIDC profiles add session/login/logout routes and server-side
repository grants. Protected health omits source metadata. The API has no audit
writes, workflow execution, arbitrary file download or arbitrary network proxy.
Configured OIDC provider calls are part of authentication, not new source intake.

Source references expose a relative path and SHA-256. Git revision links are
provided only if the input bytes are actually verified against that revision.
The lack of Git in an image is an explicit provenance limitation, not an implicit
permission to substitute `main`.

## Remaining work from the handover

| Work package | Implemented scope and remaining acceptance |
| --- | --- |
| WP-CC-00 | Reviewed mainline source map and explicit first contract. |
| WP-CC-01 | Frontend/API application foundation and Compose configuration. |
| WP-CC-02 | Public-snapshot journey plus configurable OIDC login, sessions and exact repository reader grants. Actual enterprise IdP acceptance, private-data review and broader roles remain pending. |
| WP-CC-03 | Persistent audits not started. |
| WP-CC-04 | Real activity events and SSE not started. |
| WP-CC-05 | Additional Dashboard integration remains incremental follow-up. |
| WP-CC-06 | Optional internal HTTPS/local-CA packaging and public-root export are provided. Actual network/client trust, enterprise acceptance and operational recovery remain pending. |

Implementation scope and actual validation results are reported with the delivered
commit/PR. This inventory does not mark Docker execution, browser verification,
enterprise access or production operation as passed without their own results.

## Feature traceability and implementation status

This matrix turns the documented demo functions and agreed product direction into
an implementation checklist: **function → concrete requirement → work package →
acceptance criterion → current status**. `CC-Fxx` identifiers are stable planning
references for the Control Center; they do not introduce normative controls,
change an AXIOM evidence contract or replace the existing `CC-Axx` acceptance
scenarios.

The source is the [Codex handover](AXIOM_Control_Center_Codex_Handover_v0_1.md),
especially sections 3.3, 4, 8–10 and 12–14. Its original planning statements remain
historical; this matrix records the implementation progress separately. The
original mockup files are not attached to that handover, so this is traceability
of the documented functions, not a verified comparison of every historical button
or screen detail.

**Status reference: 3 December 2026.** The foundation is merged in
[PR #446](https://github.com/joku-dev/devsecops-governance-framework/pull/446).
The identity increment is implemented and tested at
[`f7beba7`](https://github.com/joku-dev/devsecops-governance-framework/commit/f7beba7ca0d5c39edc4db1429ecee1586c1e7e77),
in [Draft PR #447](https://github.com/joku-dev/devsecops-governance-framework/pull/447).
The matrix began as a documentation follow-up to that application revision. The
subsequent [internal HTTPS increment](../guides/control-center-internal-https.md)
extends deployment packaging in the same draft. Read the current PR's validation
for that increment; the earlier identity CI run does not verify the new ingress.
Neither increment is claimed as merged or as an accepted enterprise deployment.

| Status | Meaning |
| --- | --- |
| Implemented — public pilot | Available in the merged, read-only public-snapshot journey. The stated scope remains limited to that pilot. |
| Implemented — draft #447 | Code and tests exist in the identity draft; merge and actual enterprise acceptance are separate. |
| Partial | A named part exists; the remaining acceptance described in the row is still open. |
| Planned | Included in the development scope; the corresponding usable application function is not yet implemented. |

An acceptance reference in a row is a target to satisfy, not a declaration that
the whole `CC-Axx` scenario has passed. The status and evidence together determine
what is complete.

### Repository, controls and evidence

| ID / demo function | Concrete requirement | Work package | Acceptance criterion / handover reference | Current status |
| --- | --- | --- | --- | --- |
| **CC-F01 — Repository selection and search** | Select a consumer, filter the list and open its repository context. | WP-CC-02 | Section 4.3: selection, filters and browser navigation preserve the selected repository. | **Implemented — public pilot.** The identity draft additionally filters the list by server-side grants. |
| **CC-F02 — Results and measured controls** | Show official DevSecOps/architecture results separately from measured controls; retain commit, run, attempt and baseline context. | WP-CC-02 | CC-A03–A05, CC-A07: context and official-result selection remain correct; report-only results do not imply pipeline enforcement. | **Implemented — public pilot**, for the selected stored public records. |
| **CC-F03 — Evidence and assurance details** | Open the selected control's bound evidence, hashes, source references and matching assurance; present stored Trust, Replay and Freshness as separate statements. | WP-CC-02 | CC-A03/A04/A06/A08: reject mismatched bindings, preserve a visible Replay failure beside a Governance PASS, and show unavailable evidence explicitly. | **Implemented — public pilot.** No new trust assessment or guarantee that an external artifact is still downloadable. |
| **CC-F04 — Missing data and direct context links** | Distinguish absent, invalid and unavailable data; preserve repository/control context in deep links and browser-back navigation. | WP-CC-02 | CC-A08 and section 4.3: missing data does not become PASS; the selected object is recoverable from its link. | **Implemented — public pilot.** Login return and session-related states are added in draft #447. |

### Dynamic governance usage

| ID / demo function | Concrete requirement | Work package | Acceptance criterion / handover reference | Current status |
| --- | --- | --- | --- | --- |
| **CC-F05 — Which repository is using governance now?** | Distinguish a configured consumer, actually observed governance usage and an officially accepted result; bind activity to a concrete run and observation time. | WP-CC-04 | CC-A01/A02 and section 8.1: registration or an old PASS never establishes current activity; missing observations remain unknown/stale. | **Planned.** The present application serves historical snapshots and has no live run observation. |
| **CC-F06 — Governance version used by a repository** | Show the configured governance reference beside the version actually reported or evidenced by a run, with source attribution. | WP-CC-02 / WP-CC-04 | CC-A09: a configuration/observation difference is visible; no observed version is inferred solely from configuration. | **Partial.** Stored result baselines are shown; configured-versus-observed usage comparison is open. |
| **CC-F07 — Event list and run status changes** | Show observed starts, progress and completion with event/run identity, source and timestamps. | WP-CC-04 | CC-A13 and section 8.3: duplicate or late events cannot create duplicate operations or invalid state regressions. | **Planned.** Demo status changes are not a runtime event source. |
| **CC-F08 — Automatic updates and reconnect** | Connect actual events to the REST state, add SSE updates and reconcile the full state after reconnect; expose source availability. | WP-CC-04 | CC-A02/A12/A13: interruption, replay and reconnect preserve truthful state and provenance. | **Planned.** Manual snapshot reload is available; automatic event delivery is open. |
| **CC-F09 — Pause the display and retain selection** | Pause/resume visual updates while preserving the selected object, keyboard focus and unsaved input. | WP-CC-04 | CC-A14 and section 8.3: the UI labels the paused state and data time; pausing the display does not stop AXIOM execution. | **Planned** for the dynamic workspace. |

### Compliance audit workspace

| ID / demo function | Concrete requirement | Work package | Acceptance criterion / handover reference | Current status |
| --- | --- | --- | --- | --- |
| **CC-F10 — Audit scope and selected review state** | Create an audit with repositories, controls/baselines, period and responsible people; select concrete results, commits, runs, attempts and evidence. | WP-CC-03 | Section 9.1 steps 1–3 and CC-A15: the selected scope and data bindings remain available after restart. | **Planned.** No persistent audit objects exist in the current API. |
| **CC-F11 — Reviewer assessment and notes** | Save a reviewer's assessment, rationale and evidence references with verified identity and a version; retain the original technical result. | WP-CC-03 | CC-A15/A16 and section 9.2: persistence, server-side scope checks and visible concurrent-edit conflicts. | **Planned.** OIDC/reader access in draft #447 is a prerequisite; audit-writing roles remain to be defined. |
| **CC-F12 — Formal audit findings** | Record classified findings and link their controls, evidence and relevant technical findings as distinct objects. | WP-CC-03 | Sections 5.2/9.1: a technical scanner finding and a formal audit finding remain distinguishable and traceable. | **Planned.** Existing technical result data does not constitute an audit finding register. |
| **CC-F13 — Measures, owners, due dates and closure** | Assign actions, record progress and preserve the required review/decision before closing a finding. | WP-CC-03 | CC-A18: marking an action done alone does not close the finding. | **Planned.** |
| **CC-F14 — Audit history and concurrent work** | Record actor, time, object and version for changes to assessments, findings and actions; prevent silent overwrites. | WP-CC-03 | CC-A16 and sections 7.2/9.2: conflicting edits are visible and previous changes remain attributable. | **Planned.** Application login sessions are not a durable audit trail. |
| **CC-F15 — Fixed audit snapshot** | Preserve the audit scope, assessments, findings and exact evidence/control/baseline references as a historical, read-only state. | WP-CC-03 | CC-A17/A20: changing the working audit or `main` cannot change the saved snapshot or redirect its historical evidence. | **Planned.** Existing commit-bound source links alone do not implement an audit snapshot. |
| **CC-F16 — Audit export and retention** | Define the pilot's export and retention scope and export the selected audit state with its evidence references. | WP-CC-03 / WP-CC-06 | Section 9.1 step 7 and section 9.3: an agreed export represents the chosen historical state; retention requirements are explicit. | **Planned; decisions open.** Format, retention period, signatures, external archiving and any special immutability requirement must be agreed for the pilot. |

### Dashboard integration and interaction design

| ID / demo function | Concrete requirement | Work package | Acceptance criterion / handover reference | Current status |
| --- | --- | --- | --- | --- |
| **CC-F17 — Five workspaces and a focused overview** | Organize the product as Overview, Repositories, Audits, Governance and System Operations; prioritize actual needs for action and linked causes. | WP-CC-01 / WP-CC-03 / WP-CC-05 | Section 4.1: each workspace answers its distinct user question; overview items lead to their real source/context. | **Partial.** The repository journey exists; the complete five-workspace product and consolidated overview remain open. |
| **CC-F18 — Staging and consumer security findings** | Integrate measured controls, staging/environment evidence and security findings while preserving their source, scope and counting unit. | WP-CC-02 / WP-CC-05 | CC-A08/A21 and section 4.2: absent or negative evidence stays visible; technical findings do not imply a complete audit finding inventory. | **Partial.** Raw measured L1 controls are present; the consolidated staging overlay and further findings views remain open. |
| **CC-F19 — Governance sources and review lifecycle** | Connect sources, requirements, controls, baselines, mappings and document review through authorized, attributable projections. | WP-CC-05 | CC-A11 and section 4.2: redaction boundaries are preserved; missing runtime/OPA links are shown as gaps. | **Planned** in the Control Center; existing AXIOM capabilities remain their own source. |
| **CC-F20 — Intake, integrations and operational diagnosis** | Show intake health, collection attempts, conflicts, consumer lifecycle and central repository self-security with cause and next permitted step. | WP-CC-05 | Section 4.2 and WP-CC-05 acceptance: distinguish consumer state from central service diagnostics and preserve existing lifecycle authority. | **Planned.** No new operational write action is implied. |
| **CC-F21 — Consistent, accessible interaction** | Use Carbon with AXIOM styling, clear status text, keyboard focus, filters, responsive layouts and context-preserving navigation; use Apple HIG as orientation. | WP-CC-01 / WP-CC-06 | CC-A22 and section 10: verify core journeys with keyboard, enlargement and narrow views; complete the agreed accessibility acceptance. | **Partial.** Carbon and focused interaction/browser checks exist; complete WCAG 2.2 AA acceptance remains open. |

### Identity, remote use and portable operation

| ID / demo function | Concrete requirement | Work package | Acceptance criterion / handover reference | Current status |
| --- | --- | --- | --- | --- |
| **CC-F22 — Login, session and repository permissions** | Authenticate through OIDC, enforce exact repository read grants on repository lists and every repository/control data read, and clear the UI on logout/expiry. | WP-CC-02 | CC-A10: a direct foreign-object request is denied server-side; login/session tests preserve identity boundaries. | **Implemented — draft #447**, with a real test-provider browser flow. Actual enterprise IdP acceptance and broader roles remain open. |
| **CC-F23 — Separate web application and remote AXIOM connection** | Serve the web application through HTTPS and use reviewed server-side adapters for the intended AXIOM data scope. | WP-CC-00 / WP-CC-02 / WP-CC-06 | Sections 6.3/15: accept the actual provider/data integration, HTTPS ingress and authorization; do not expose the local Workbench as an enterprise API. | **Partial.** Separate UI/API and a public-snapshot adapter exist; the real enterprise/remote data connection is not accepted. |
| **CC-F24 — Docker installation, update and recovery** | Package the application independently of secrets and persistent data; document startup, migration, backup/restore and supported platform/network profiles. | WP-CC-01 / WP-CC-03 / WP-CC-06 | CC-A19/A24: container replacement/recovery preserves audit data and references; each promised platform/network profile is actually tested. | **Partial.** Public/OIDC profiles and an optional [internal HTTPS/local-CA profile](../guides/control-center-internal-https.md) with persistent CA storage and public-root export are provided; use the draft's commit-specific validation. Real network/client trust, CA restore rehearsal, audit database migration/recovery, ARM and isolated-network acceptance remain open. |
| **CC-F25 — Independent governance execution** | Keep existing governance enforcement independent of Control Center availability. | WP-CC-06 | CC-A23: a Control Center outage leaves the established policy-enforcement path effective. | **Planned operational acceptance.** The current adapter is read-only; the proxy-outage log test is not an end-to-end governance-continuity test. |

### Evidence and maintenance rules

The implemented portions above are supported by the
[foundation PR](https://github.com/joku-dev/devsecops-governance-framework/pull/446),
[identity PR](https://github.com/joku-dev/devsecops-governance-framework/pull/447),
[Control Center CI at the identity application revision](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/47167084078),
and the [operator guide](../guides/control-center.md). That CI includes the actual
public/OIDC containers and three Chromium identity journeys. It does not establish
live consumer observation, persistent audit storage, enterprise IdP acceptance or
full accessibility conformance.

Keep these rules when developing the next increment:

1. Reference the relevant `CC-Fxx`, work package and existing `CC-Axx` scenario in
   the implementation task/PR; retain IDs when wording is clarified.
2. Update a row only for its implemented and verified scope. Record the commit/PR
   and applicable test or operational acceptance evidence; keep any remainder open.
3. A demo, a planned endpoint or a mock response alone cannot move a row to
   implemented. Event rows need actual observations; audit rows need persistent
   storage and the specified identity/data bindings.
4. Keep this matrix current and link detailed decisions from it. Preserve the
   handover's historical planning context and the authority of existing AXIOM
   contracts.

The later options in handover section 14.2 remain separately scoped: a native
desktop wrapper, workflow/retry actions, automatic remediation, broad graph
exploration, high availability and specially signed/archived audit packages.
They are not silently included in the completed read-only pilot or excluded from
future planning by the matrix.
