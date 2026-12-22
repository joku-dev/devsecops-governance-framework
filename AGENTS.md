# Agent Instructions

## Binding core

This controlled governance-as-code system translates source documents into models,
OPA policy, schemas, released baselines, reports, result indexes and a viewer.
The current demo consumer is `joku-dev/ha-CPsWMS`.

1. Check task, branch, HEAD and local changes. Preserve user work and other
   agents' edits, including unrelated untracked files. Respect an explicit pause;
   a passing subset does not complete a larger task.
2. Choose the relevant task row in [the AI index](docs/ai-index.md). Load other
   domains and history when their dependencies are affected or impact is unclear.
   Foundation documents are guardrails, not substitutes for approved sources,
   directives, standards, baselines, registers or recorded decisions.
3. The 13 September personally accepted manual GRS-002 report-only pilot covers
   this repository/main only. Its effective state is
   `docs/operations/status/governance-lifecycle-current-state.md` and
   `status/governance-lifecycle-live.json`. Preserve all files fingerprinted in
   `model/governance/lifecycle/operating-acceptance/00000001.json`: editing one
   invalidates effective acceptance and needs a versioned follow-up. Personal
   action consent, other consumers, live waivers and releases remain separate.
4. Never silently change released packages or tags. Current released baselines
   are `l1-baseline-v1.1.3` and `architecture-baseline-l1-v0.1.0`. Changes require
   an explicit new release or release-candidate flow. Preserve source lineage,
   source-document history and historical status results.
5. Classify new artifacts with `docs/operations/processes/new-artifact-intake-process.md`
   before choosing a target path or deriving behavior.
   Register possible duplicate/replacement sources as `candidate` in
   `model/documents/source-document-register.yaml`; derive no controls, markers,
   policies or baselines before source review confirms the decision.
6. Update docs/tests with OPA enforcement changes; validate changed schemas
   against existing examples and results. Generate reports under `generated/`
   and indexes under `status/` with their scripts. Never edit status indexes by
   hand; narrow timestamp-noise cleanup applies only to generated reports.
   Delete historical results only on explicit request.
7. New consumer demos stay report-only unless a scoped change authorizes blocking.
   ha-CPsWMS DevSecOps and architecture are report-only; GCR-2026-232 records the
   13 December change and the old blocking risk stays historical. Report-only
   publishes findings; blocking fails workflows on findings. Manual DevSecOps mode
   selection and later architecture hardening grant no activation authority. Read
   `docs/operations/status/blocking-mode-alignment.md` when changing modes.
8. For current results inspect accepted domain indexes under `status/` and
   `docs/operations/status/current-governance-platform-state.md`. Dated demo runs
   are historical; use the Closed-Loop map in
   `docs/operations/evidence/governance-lifecycle-overview.md` to distinguish
   producer, measured-evidence and consumer scopes. Never infer Trust or production
   approval across those scopes.

## Review, validation and delivery

- Cross-domain or governance-behavior changes need a private revision-bound plan
  from `scripts/dispatch_governance_agents.py --plan-output`, following
  `.agents/review-protocol.yaml` and `docs/operations/agents/how-to-run-agent-review.md`.
  Keep plans/results outside the checkout. Small explanatory edits may use ordinary
  focused review. Selection is not execution or independent human approval.
- Preserve all required role perspectives and independent review requirements.
  Identify one coordinator's `role_lens`, actual subagents and human reviews
  accurately. Reviews default to read-only. Delegated implementation needs explicit
  authorization and disjoint ownership; agents share a checkout and preserve others'
  edits. Repo Steward synthesizes specialists last. Agent/validation declarations
  do not replace human source, blocking, release or protected-PR approval.
- Regenerate plans after HEAD, index, source or contract changes. Carry an unchanged
  finding/execution only with its original source, scope and an inspected impact
  assessment: inheritance is not a fresh review/rerun. Missing baselines, uncertain
  dependencies, shared contracts or test helpers require broader inspection. Final
  integrated commits retain their required final review. Use the
  [short handoff and common evidence format](docs/operations/agents/efficient-workflow.md).
- Before committing governance behavior, schemas, generated reports, viewer data
  or docs describing current results, run **both** `./scripts/bootstrap_validation_env.sh`
  and `./scripts/validate_all.sh`. The pinned sequence includes `opa check policies/opa`,
  `validate_runtime_governance.py`, `validate_governance_repo.py` and
  `python3 -m unittest discover -s tests`, including the deterministic agent harness.
  Prefer it for small docs changes too. Share applicable original logs through
  `--validation-results`; an additional reviewer alone does not require reruns.
- Update model-neutral `.agents/roles/`, `.agents/routing/`, `.agents/skills/` before
  Codex adapters `.codex/agents/` when agent behavior changes.
- Maintainer practice: one coherent change, validate, commit, push, report hash.
  Keep unrelated generated noise out. Never commit `.DS_Store`, editor/cache
  artifacts, private review data or credentials. Leave unrelated files alone.

## Task references

Choose Runtime, UI, Policy, Source Intake or Release in [docs/ai-index.md](docs/ai-index.md).
[AI working rules](docs/operations/ai-working-rules.md) expand the operating rules.
The [function catalog](docs/operations/guides/repository-function-catalog.md) and
[technical inventory](docs/operations/guides/repository-technical-function-inventory.md)
cover the full system. Use `docs/demos/demo-end-to-end-governance.md` for demos.
The [on-demand catalog](docs/ai-reference-index.md) retains the detailed reading map;
its dated reports are not a parallel live status authority.
