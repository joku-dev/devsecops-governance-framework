# AI Index

Read root `AGENTS.md`, check task/branch/HEAD and choose the relevant row.
Load additional domains when their inputs, shared helpers, contracts or outputs
are affected; uncertain impact means broader inspection. This is a reading map,
not another status ledger. Other topics and history remain in the
[on-demand catalog](ai-reference-index.md).

| Task | Start with | Expand when affected |
| --- | --- | --- |
| Runtime/database/worker/recovery | [V2.1 entry](operations/planning/axiom-v2.1-entry.md), [native assurance](operations/guides/native-assurance-proofs.md) | Runtime code, relevant schemas/configuration/locks/shared tests, [operating profile](operations/guides/axiom-v2.1-local-operating-profile.md), [update/recovery](operations/guides/portable-vm-update-and-recovery.md) |
| UI/API | [Control Center](operations/guides/control-center.md), [identity](operations/guides/control-center-identity.md) | API/DTOs, repository/session boundaries, [HTTPS](operations/guides/control-center-internal-https.md), affected projections/tests; public snapshot and protected runtime are different scopes |
| Policy/models | [roles](governance/governance-roles-and-agent-profiles.md), [lifecycle](governance/governance-change-lifecycle.md) | Controls/platform/traceability, architecture, OPA, schemas, examples and released-baseline boundaries |
| Source Intake | [artifact classification](operations/processes/new-artifact-intake-process.md), [source review](operations/processes/source-document-intake-review-operating-model.md) | Source register, [dependency map](operations/guides/source-document-dependency-map.md), original/canonical adapters, review authority, lineage, downstream assessments |
| Release/packaging/CI | [release model](releases/release-and-migration-model.md), [platforms](operations/guides/axiom-v2-runtime-platforms.md) | Selected workflow/installer, exact source/archive identities, locks, migrations/restore, [Linux installation](operations/guides/linux-vm-installation.md), tag integrity and reusable consumers |
| Agent workflow/review/usage | [efficient workflow](operations/agents/efficient-workflow.md), [review procedure](operations/agents/how-to-run-agent-review.md) | Neutral roles/routing/skills/execution contracts, [tool reference](operations/agents/agent-review-tooling-reference.md), [measurement](operations/agents/axiom-v2.1-measurement.md) |
| Operations/demo | [handbook](operations/guides/governance-repository-operations-handbook.md), [current platform](operations/status/current-governance-platform-state.md) | Accepted domain indexes, [lifecycle scopes](operations/evidence/governance-lifecycle-overview.md), [demo runbook](demos/demo-end-to-end-governance.md) |

For strategic/architectural changes, load the applicable
[foundation documents](ai-reference-index.md#foundation-documents). They do not
replace approved policy, sources, baselines or decisions.

## Measurement and history

The [V2.1 entry](operations/planning/axiom-v2.1-entry.md) links the canonical Goal
and private dated measurement pointers. Use the existing `axiom_measurements.py
usage-report` through the [measurement guide](operations/agents/axiom-v2.1-measurement.md).
Calls outside the declared recorder boundary remain unmeasured.
The [6 July usage snapshot](operations/agents/agent-usage-snapshot-2026-07-06.md)
is historical; its legacy `latest` filename does not make it today's consumption.
Preserve it rather than changing dates to imply new observations.
