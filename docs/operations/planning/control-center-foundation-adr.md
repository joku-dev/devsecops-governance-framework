# Control Center Foundation ADR

## Status and scope

Implementation candidate, 3 December 2026. Related change:
[GCR-2026-187](../../governance/change-requests/GCR-2026-187-control-center-foundation.md).

The foundation was subsequently merged in PR #446 at
`7bddab2681723ba9762700fc8fd08db07e5bb286`. The follow-up
[identity ADR](control-center-identity-adr.md) adds explicit public/OIDC profiles
and repository authorization; statements below describe the foundation's scope.

The maintainer requested the first implementation in the existing AXIOM repository.
This decision records a technical application boundary. It does not approve new
governance sources, change released controls, accept scanner findings, activate a
consumer workflow or deploy a service.

## Context

The selected mainline base is `6b557fefe295b58272d2271326576ca3a3687197`.
The existing public Viewer uses generated presentation data. Its underlying
accepted indexes, measured-control snapshots and assurance records already provide
the data for a small real repository-to-evidence journey.

The broader design includes dynamic operation, persistent audits and remote
authenticated use. Building every planned screen with synthetic data would not
establish those capabilities. This increment therefore implements one complete
read-only journey with existing public records.

## Decisions

### Keep one repository with independent application components

Use a separate frontend package under `apps/control-center/`, an API package under
`services/control-center-api/` and deployment files under `deploy/control-center/`.
The frontend has its own dependency lock and build. Root Workbench/Viewer test
dependencies and the existing applications retain their own entrypoints.

The application can be packaged separately even though source changes are reviewed
together. Pending AXIOM V2 branches are not incorporated into this mainline-based
increment. The adapter boundary is intended to make later migration explicit.

### React, TypeScript, Vite and Carbon

Use the actual Carbon React library for an accessible starting point and consistent
tables, controls and navigation. Build static frontend assets with Vite and serve
them through a webserver. This is an application implementation, not the earlier
handwritten Carbon-inspired mockup. Application-level accessibility still requires
verification.

### Python management API around existing projections

Use FastAPI and Pydantic for a bounded versioned application API. Reuse
`lib.viewer_app.project()` for official index selection and measured-control
projection. Do not call `viewer_app.build()`: it writes generated Viewer outputs
and includes additional areas outside this increment.

Reuse measured L1 and assurance validation, including assurance source validation.
Expose stored official DevSecOps and architecture results separately from the
measured L1 assessment. Assurance is shown only when the subject and source binding
match the selected assessment. The first slice does not include the consolidated
staging overlay, repository self-security or document-review internals.

The initial API is a presentation contract. It is not a new governance result intake
contract and cannot promote a result, change a baseline or create an audit decision.

### Explicit public-snapshot pilot

The initial mode is `public_snapshot`, read-only and not live. It serves the
explicitly selected public records from this repository. It makes no provider calls,
does not proxy arbitrary paths or URLs, and exposes no write operation.

Compose publishes its web entrypoint on loopback by default. Native development
commands also bind to loopback. The initial pilot is not an enterprise deployment
profile. Before attaching protected data or sharing a protected application, add
OIDC, server-side object authorization and the appropriate HTTPS/session boundary.
The local Workbench access model is not reused as enterprise authentication.

### Be precise about source identity

The API exposes historical record timestamps independently of its load time.
Loading the snapshot does not refresh evidence and is not a new evaluation.

Where the selected local input bytes can be verified against a Git commit, source
references may point at that commit. Otherwise the revision and source URL remain
null; a content hash can still identify the bytes. A configured environment string
alone must not turn into a claim that data belongs to a particular commit.

The initial Docker image can operate without Git. It therefore reports unverified
source revision explicitly, retains source hashes, and does not invent historical
Git links. A future signed/provenance-bound snapshot bundle is separate work.

### Small, independently packaged runtime

Provide a frontend/webserver image and a Python API image with the explicitly
needed public data and schema directories. Avoid including the complete repository,
private Workbench state, Git credentials or development dependencies in runtime
images. The webserver forwards `/api/` to the internal API service.

The first journey has no persistent user writes and needs no new database.
PostgreSQL belongs in the first persistent audit increment. Live events and SSE
also remain separate work: an open HTTP connection is not proof of active
Governance usage.

## Alternatives considered

| Alternative | Assessment |
| --- | --- |
| Separate repository immediately | Adds package/API version coordination before the first boundary is proven; revisit for ownership or access requirements. |
| Extend the existing dependency-free Viewer in place | Useful for incremental static presentation, but it mixes the new application's dependencies and release boundary with the existing Viewer. |
| Expose the local Workbench as the management API | Its local maintainer profile does not supply the intended enterprise identity and authorization boundary. |
| Copy accepted data into frontend fixtures | Helpful for isolated tests; unsuitable as the real application source or as evidence of a live connection. |
| Build every planned workspace now | Delays proving the data contract and invites empty or simulated product functionality. |

## Consequences and follow-up

- The first artifact is a narrow working application, not the full Control Center.
- Input validation and source ownership stay visible; positive presentation defaults
  are not allowed for missing or invalid records.
- The UI shows only its implemented repository journey. Audit and system-operation
  workspaces are added when their actual functionality exists.
- A complete protected pilot requires OIDC and authorization before protected data
  is connected.
- Persistent audits need migrations, reviewer identity, conflict handling, durable
  snapshots and backup/restore.
- Dynamic activity requires actual provider/collector observations and defined
  retry/reconnect semantics.
- Docker configuration, actual image builds and actual container runs are separate
  verification claims; document which checks the execution environment supports.

## References

- [Development handover](AXIOM_Control_Center_Codex_Handover_v0_1.md)
- [First source inventory](control-center-source-inventory.md)
- [Operator guide](../guides/control-center.md)
- [Existing Viewer](../guides/governance-viewer-app.md)
- [Workbench ADR](governance-review-workbench-adr.md)
