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
| WP-CC-06 | Operational acceptance, protected deployment and recovery checks remain pending. |

Implementation scope and actual validation results are reported with the delivered
commit/PR. This inventory does not mark Docker execution, browser verification,
enterprise access or production operation as passed without their own results.
