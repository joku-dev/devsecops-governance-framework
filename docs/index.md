# DevSecOps Governance Framework

**AXIOM V2.1 · 31. Dezember 2026** · [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450) ist als [`86cd3d95`](https://github.com/joku-dev/devsecops-governance-framework/commit/86cd3d95df3a0ff9e64d371032a77999be33f256) in `main` integriert. Die technische Integration lässt Betriebsabnahme, reale IdP-Anbindung und Freigabe für eine konkrete Umgebung offen. Das [Repository-Release v0.3.0](https://github.com/joku-dev/devsecops-governance-framework/releases/tag/v0.3.0-public-adoption) wurde am 21. Dezember veröffentlicht.

[Installation und Betrieb](operations/guides/axiom-v2.1-betrieb.md) · [Control Center bedienen](operations/guides/axiom-v2.1-bedienung.md) · [Architektur](governance/architecture/governance-as-code-system-architecture.md#axiom-v21) · [Funktionskatalog](operations/guides/repository-function-catalog.md) · [Technisches Inventar](operations/guides/repository-technical-function-inventory.md)

## Bisherige Workbench und Viewer

[Implementierung und VM-Betrieb am 15. November 2026](operations/status/repository-documentation-reconciliation-2026-11-15.md).
[Workbench](operations/guides/governance-review-workbench.md),
[Mac und Linux-VM parallel](operations/guides/linux-vm-installation.md),
[Portabilität und offene Abnahmen](operations/planning/platform-portability-acceptance.md).

[Governance Workspace öffnen](https://joku-dev.github.io/devsecops-governance-framework/generated/viewer/app/index.html) · [Bedienung und Datenherkunft](operations/guides/governance-viewer-app.md)

## Governance und Nachweise

Der [GitHub-Lifecycle-Pilot](operations/status/governance-lifecycle-current-state.md)
ist seit der persönlichen LD-07-Abnahme und den geprüften Merges #92/#93 am
13. September 2026 aktiv, manuell und report-only.

The [v0.3.0 adoption/operations statement](releases/v0.3.0-public-adoption.md)
accompanies the published repository release. The [release index](releases/index.md) records the
dated publication readback and distinguishes release tags from consumer pins.
The merged portable runtime is not a newly published baseline.

Current accepted governance results and measured ha-CPsWMS mainline and staging
evidence from 19 September 2026 are recorded in the
[current platform state](operations/status/current-governance-platform-state.md).

For current pilot and central operations, start with the
[operations handbook](operations/guides/governance-repository-operations-handbook.md).
It links the [daily report](operations/status/daily-governance-operations.md),
[access maintenance](operations/security/github-access-and-token-maintenance.md),
and [backup and recovery](operations/processes/governance-repository-backup-and-recovery.md).
Dated reference runs and released documentation remain historical evidence.

This documentation space is the entry point for the public DevSecOps Governance Framework: reusable DevSecOps and architecture governance baselines, machine-readable evidence, released baselines, onboarding guidance, and CI/CD platform integration.

Application repositories can consume this framework from CI/CD without copying the governance logic into every project.

## Role-Based Paths

- Start with `lesekompass.md` if you are new and want the shortest route through the repository.
- Start with `paths/index.md` if you want a guided route by role.
- New readers should use `paths/beginner-path.md`.
- Operators should use `paths/operator-path.md`.
- Auditors should use `paths/auditor-path.md`.
- Maintainers should use `paths/maintainer-path.md`.

## Start Here

- If you want a quick reading compass for new team members, read `lesekompass.md`.
- If you want the official entrypoint overview, read `official-entrypoints.md`.
- If you are reviewing the public adoption state, begin with `onboarding/external-review-brief.md`.
- If you want to try it in an application repository, begin with `onboarding/public-repo-quickstart.md`.
- If you want a validated neutral example, read `onboarding/validated-demo-consumer.md`.
- If you want the operational flow, read `operations/guides/beginner-step-by-step-operations-guide.md`.
- If you want the downstream evidence contract, read `operations/evidence/governance-evidence-contract.md`.
- If you want to change upstream governance documents safely, read `operations/guides/how-to-update-baseline-input-documents.md`.
- If you want the evidence contract evolution rules, read `operations/evidence/governance-evidence-schema-versioning.md`.
- If you want the formal waiver standard, read `operations/processes/waiver-management-standard.md`.
- If you want to record downstream runs and understand the viewer, read `operations/evidence/governance-result-intake-and-viewer-usage.md`.
- If you want the current overall situation, read `operations/status/current-governance-platform-state.md`.
- If you want to inspect the interactive status, evidence and findings, open the [Governance Workspace](https://joku-dev.github.io/devsecops-governance-framework/generated/viewer/app/index.html).
- If you want the measured ha-CPsWMS L1 evidence and its assurance limits, read `operations/evidence/l1-measured-evidence-ha-cpswms.md`.
- If you want a concrete rollout retrospective, read `operations/status/ha-cpswms-governance-lessons-learned.md`.
- If you want the documentation publishing flow, read `operations/guides/mkdocs-and-github-pages-step-by-step.md`.
- If you want the governance logic, read `governance/policy-directive-baseline-verification-and-governance-as-code-explained.md`.
- If you want the current technical system architecture, read `governance/architecture/governance-as-code-system-architecture.md`.
- If you want the platform relationship, read `platform/control-baseline-and-platform-architecture-relationship-explained.md`.
- If you want the release gate checklist, read `releases/release-publication-checklist.md`.
- If you want the control automation status and prioritization, read `controls/index.md`.
- If you want the CI/CD adapter strategy, read `operations/adapters/cicd-platform-adapter-strategy.md`.

## Documentation Areas

- `governance/` explains Policy, Directive, source-of-truth, and governance operating model.
- `onboarding/` explains how application repositories consume this baseline.
- `operations/` explains validation, generation, and day-to-day usage.
- `operations/` also explains change control, evidence evolution, and result intake.
- `platform/` explains how platform architecture implements baseline controls.
- `pipeline-baseline/` contains reusable CI/CD baseline guidance and related release-facing workflow documentation.
- `operations/adapters/cicd-platform-adapter-strategy.md` explains how the governance core can be used from GitHub Actions, Bamboo/Bitbucket, Jenkins, and GitLab CI.
- `releases/` contains published baseline package documentation.
- `.github/` contains collaboration guardrails such as workflow automation, PR structure, and ownership rules.

## Repository Model

- `model/` is the machine-readable governance source of truth.
- `generated/` contains rendered documents, reports, and the static status viewer.
- `policies/opa/` contains executable policy rules for automated checks.
- `.github/workflows/` contains repo validation and reusable pipeline workflow automation.
