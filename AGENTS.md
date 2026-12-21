# Agent Instructions

## Current Lifecycle Pilot

As of 13 September 2026, PRs #92/#93 publish the personally accepted manual
GRS-002 report-only pilot for this repository/main only. Use
`docs/operations/status/governance-lifecycle-current-state.md` and
`status/governance-lifecycle-live.json` for its effective state. Preserve all
files fingerprinted in `model/governance/lifecycle/operating-acceptance/00000001.json`;
editing them invalidates effective acceptance and needs a versioned follow-up.
Personal action consent, other consumers, live waivers and releases remain separate.
The complete capability and technical inventories are in
`docs/operations/guides/repository-function-catalog.md` and
`docs/operations/guides/repository-technical-function-inventory.md`.

## Purpose

This file gives Codex and other AI agents the minimum operating context for this repository.

This repository is a governance-as-code engine. Treat it as a controlled governance system, not as a generic documentation repository.

## Repository Mission

The repository translates governance source documents into:

- structured DevSecOps control models
- structured architecture runtime governance models
- OPA policy-as-code
- JSON schemas
- released baselines
- generated reports
- downstream result intake indexes
- a static governance status viewer

The current demo target is `joku-dev/ha-CPsWMS`.

## Source Of Truth

Prefer these sources when changing behavior:

| Area | Primary files |
|---|---|
| Foundation and direction | `docs/foundation/01_VISION.md`, `docs/foundation/02_CONSTITUTION.md`, `docs/foundation/03_ARCHITECTURE_PRINCIPLES.md`, `docs/foundation/04_REFERENCE_ARCHITECTURE.md`, `docs/foundation/05_CURRENT_DIRECTION.md`, `docs/foundation/07_AI_CONTEXT.md` |
| Source documents | `docs/governance/source-documents/` |
| New artifact intake | `docs/operations/processes/new-artifact-intake-process.md` |
| Source document intake | `model/documents/source-document-register.yaml`, `docs/governance/governance-change-lifecycle.md`, `docs/operations/processes/source-document-intake-review-operating-model.md` |
| Role and review routing | `docs/governance/governance-roles-and-agent-profiles.md` |
| Model-neutral agent contracts | `.agents/roles/`, `.agents/routing/governance-agent-routing.yaml`, `.agents/skills/` |
| Codex agent adapters | `.codex/agents/`, `.github/codex/prompts/`, `docs/operations/agents/agent-system-usage.md` |
| Agent routing harness | `tests/agent_harness/`, `docs/operations/agents/agent-harness-usage.md` |
| DevSecOps controls | `model/controls/` |
| Platform mapping | `model/platform/`, `model/traceability/` |
| Architecture governance | `architecture/` |
| OPA policies | `policies/opa/` |
| Schemas | `schemas/` |
| Result indexes | `status/` |
| Release packages | `releases/` and `docs/releases/` |
| Viewer | `generated/viewer/app/index.html` (primary) and `generated/viewer/status-viewer.html` (technical fallback) |
| AI navigation | `docs/ai-index.md` |

Generated reports under `generated/` should normally be updated by scripts, not by manual editing, except for narrowly scoped timestamp cleanup after validation noise.

Foundation documents provide architectural and strategic guardrails. They do not replace approved policy, directive, standards, released baselines, source-document registers, or recorded governance decisions.

## Current Released Baselines

| Domain | Baseline |
|---|---|
| DevSecOps L1 | `l1-baseline-v1.1.3` |
| Architecture L1 | `architecture-baseline-l1-v0.1.0` |

Do not silently change released baseline packages or tags. If a baseline changes, create an explicit new release or release-candidate flow.

## Historical Demo Reference And Current Sources

The retained 19 September `ha-CPsWMS` mainline reference state is:

| Domain | Status | Baseline | Run |
|---|---|---|---|
| DevSecOps | `pass` | `l1-baseline-v1.1.3` | `35428988040` |
| Architecture | `PASS` | `architecture-baseline-l1-v0.1.0` | `35428987695` |

The separate measured-evidence run `35428987714`, attempt 1, is report-only. It
records typed vulnerability and SBOM evidence, a measured assessment of all 16
L1 controls, and per-control assurance. The exact same commit and run passed 19
staging runtime checks and supplies separate evidence for L1-013/014/016; neither
record is an official compliance result or production approval.

Do not treat those dated runs as the latest state. Read accepted domain indexes
under `status/` and `docs/operations/status/current-governance-platform-state.md`
before describing current results. At source revision `46b33429` (3 October),
the separate consumer pilot projection records `finding_state: closed`, three
receipts and four actions. The newly captured ha-CPsWMS SBOM snapshot for run
`36997124065`, attempt 2, records `provenance_verified`; historical snapshots
retain their original Trust level. Use the Closed-Loop reading map in
`docs/operations/evidence/governance-lifecycle-overview.md` to distinguish scopes.

Use `docs/demos/demo-end-to-end-governance.md` as the primary demo runbook.

## Accountable Agent Reviews

For cross-domain or governance-behavior changes, prepare a revision-bound review
plan with `scripts/dispatch_governance_agents.py --plan-output` and follow
`docs/operations/agents/how-to-run-agent-review.md`. The shared execution contract
is `.agents/review-protocol.yaml`; each role declares its `skill` explicitly.

Selection does not mean execution. Identify role-lens work by one coordinator,
actual subagents and human reviews accurately. Use read-only role reviews by
default. Delegated implementation requires explicit authorization and disjoint
file ownership; do not start parallel writers from routing alone. Repo Steward
synthesizes the specialist reviews last. Recorded results and validation outcomes
are declared evidence and do not replace independent human approval.

Keep private review plans/results outside the checkout. Regenerate a plan after
source, index, HEAD or contract changes. A small explanatory edit may use the
ordinary focused review without creating a full packet.

## Required Validation

Before committing governance behavior, schemas, generated reports, viewer data, or docs that describe current results, run:

```bash
./scripts/bootstrap_validation_env.sh
./scripts/validate_all.sh
```

The bootstrap is idempotent. The complete validation command uses the pinned
Python dependencies and OPA version declared by the repository. Its expanded
validation sequence is:

```bash
opa check policies/opa
python3 scripts/validate_runtime_governance.py
python3 scripts/validate_governance_repo.py
python3 -m unittest discover -s tests
```

The unit test suite includes the local agent harness under `tests/agent_harness/`. It validates deterministic role routing and safety invariants without live Codex or LLM calls.

Governance-agent behavior is model-neutral first: update `.agents/roles/`, `.agents/routing/`, and `.agents/skills/` before updating Codex-specific adapters under `.codex/agents/`.

For very small documentation-only changes, the same validation is still preferred because docs and generated indexes are tightly connected in this repo.

## Commit And Push Practice

The maintainer preference is:

1. Make one coherent change.
2. Validate it.
3. Commit it.
4. Push it.
5. Report the commit hash.

Keep commits focused. Do not mix unrelated generated output, local OS files, and source changes.

## Files To Avoid Committing

Never add local OS or editor artifacts, especially:

```text
.DS_Store
docs/.DS_Store
docs/governance/.DS_Store
```

If they are present as untracked files, leave them alone unless explicitly asked to remove them.

## Report-Only Versus Blocking

New consumer demos must explicitly remain report-only unless a scoped change
authorizes blocking. The ha-CPsWMS DevSecOps integration
was moved to report-only by the maintainer's 13 December 2026 decision
(GCR-2026-232). Its architecture evaluation remains report-only. The expired
legacy blocking-risk record is retained as historical evidence. See
`docs/operations/status/blocking-mode-alignment.md`.

- Report-only means findings are visible in reports, artifacts, indexes and the viewer.
- Blocking means the workflow fails on findings.

DevSecOps supports manual mode selection. Architecture is currently demonstrated as report-only and can be hardened later by enabling fail-on-findings in consuming workflows.

## Safe Change Rules

- Do not rewrite source document history casually.
- Do not modify released baseline packages unless creating an intentional release update.
- Do not change OPA enforcement behavior without updating docs and tests.
- Do not change schemas without validating existing examples and generated results.
- Do not edit status indexes by hand when an intake or generator script should be used.
- Do not delete historical status results unless explicitly requested.
- Preserve source-document lineage when adding new governance artifacts.
- New source documents that may duplicate or replace existing sources should be registered as `candidate` first. Do not derive controls, markers, policies or baselines from a candidate until review confirms the decision.
- Classify new artifacts with `docs/operations/processes/new-artifact-intake-process.md` before choosing a target path or deriving behavior from them.

## Useful Starting Points

Read these first for most future work:

```text
docs/ai-index.md
docs/official-entrypoints.md
docs/foundation/01_VISION.md
docs/foundation/02_CONSTITUTION.md
docs/foundation/07_AI_CONTEXT.md
docs/governance/governance-change-lifecycle.md
docs/governance/governance-roles-and-agent-profiles.md
docs/operations/processes/new-artifact-intake-process.md
docs/operations/processes/source-document-intake-review-operating-model.md
docs/demos/demo-end-to-end-governance.md
docs/operations/evidence/governance-result-intake-and-viewer-usage.md
docs/releases/index.md
generated/reports/source-lineage-report.md
generated/reports/governance-change-impact.md
generated/reports/architecture-source-replacement-assessment.md
generated/reports/source-document-intake-status.md
generated/reports/source-document-intake-review-briefs.md
generated/reports/source-document-requirement-delta.md
```
