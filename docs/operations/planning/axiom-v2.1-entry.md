# AXIOM V2.1 — compact entry

**AXIOM V2.1 · 31. Dezember 2026** · [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450) ist als [`86cd3d95`](https://github.com/joku-dev/devsecops-governance-framework/commit/86cd3d95df3a0ff9e64d371032a77999be33f256) in `main` integriert. Die technische Integration lässt Betriebsabnahme, reale IdP-Anbindung und Freigabe für eine konkrete Umgebung offen. Das [Repository-Release v0.3.0](https://github.com/joku-dev/devsecops-governance-framework/releases/tag/v0.3.0-public-adoption) wurde am 21. Dezember veröffentlicht.

[Installation und Betrieb](../guides/axiom-v2.1-betrieb.md) · [Control Center bedienen](../guides/axiom-v2.1-bedienung.md) · [Architektur](../../governance/architecture/governance-as-code-system-architecture.md#axiom-v21) · [Funktionskatalog](../guides/repository-function-catalog.md) · [Technisches Inventar](../guides/repository-technical-function-inventory.md)

## Historical reading map

This navigation was prepared on 14 December 2026 against functional source
`1bbfc5c915a69d0d04c131cc1d3745404bbb904a` on `feat/axiom-v2.1`, in PR
[#450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
It is a dated reading map, not a second live status record or release approval.

| Need | Authority / bounded evidence | Next action |
| --- | --- | --- |
| Actual code | `git branch --show-current`, `git rev-parse HEAD`, `git status --short` in the intended checkout | Bind the task to the actual SHA/tree and preserve user work; branch labels alone are insufficient |
| Full Goal, services, remaining acceptance | [Goal and status](axiom-v2.1-goal-and-status.md), especially Native4 and the retained qualification boundaries | Complete the named outcome and its positive/negative evidence; a passing pilot is not the full Goal |
| Native proof/history/report contracts | [Native assurance](../guides/native-assurance-proofs.md), [GCR-241](../../governance/change-requests/GCR-2026-241-v2.1-native-joined-assurance-history.md) | Keep technical result, Trust, raw V1 replay, eligibility and authority distinct |
| Source-to-result gap and real targets | The Goal's remaining source/authority, provider, operating-profile and human conditions; [recorded lineage](../../governance/change-requests/GCR-2026-239-v2.1-recorded-lineage-and-assurance-proofs.md) | Inspect a coherent source-decision-policy-visible-result path; independent candidate import and assessment do not prove causal adoption |
| Current measured completion / captured usage | Local ignored `.axiom-measurements/CURRENT_MEASUREMENT.json` and `.md` point to dated snapshots; [measurement guide](../agents/axiom-v2.1-measurement.md) | Compare assessed SHA/cutoff with HEAD and heed `source_reassessment_required`; use `usage-report` for recorded consumption |
| Original execution evidence | Linked Goal/GCR scopes plus the relevant private source/run/validation manifest | Inspect original terminal logs and archive identities; do not infer hosted qualification from configured jobs or historical packages |
| Task handoff / next step | [Short work package](../agents/templates/work-package.md), [efficient workflow](../agents/efficient-workflow.md) | Name acceptance criteria and one next step; load full history only for an unresolved dependency |

The private measurement pointers may be absent in a new clone. That is missing
local observation, not zero consumption or zero progress. The legacy July
`agent-usage-snapshot-latest.md` is historical. Session pause/resume is controlled
by the user's current instruction, independently of the versioned Goal definition.

The separate CI optimization has its own scope and qualification. Do not mix its
unfinished workflow edits into an unrelated task or count projected runner/token
savings as measured results.
