# Governance Result Intake And Viewer Usage

For credential setup and rotation, see [GitHub access maintenance](../security/github-access-and-token-maintenance.md).
For daily checks, failure handling and pilot acceptance, see the
[operations handbook](../guides/governance-repository-operations-handbook.md).

For the new overview, repository details, central Repository Security status,
container findings and evidence navigation,
open the [Governance Workspace application](../guides/governance-viewer-app.md).
Graph, controls, models, source intake and operational views are integrated into
the application under Governance, Evidence and Operations. The old static viewer
remains available as a compatibility fallback.
Both are built by `scripts/generate_status_viewer.py`.

## Purpose

This guide explains two operational capabilities of this repository:

1. how to create normalized governance result snapshots for downstream repositories
2. how the status viewer distinguishes `main` results from branch or pull-request results

The current intake stores governance outcomes and additive provenance,
integrity, and custody metadata. The report-only model for evaluating that
metadata is defined in `docs/operations/evidence/evidence-trust-model.md`.
Trust verification does not change latest-result selection. The viewer projects
Trust as a separate report-only signal.

Typed evidence such as vulnerability scans uses a separate snapshot store and
index. This prevents an evidence-quality signal from being mistaken for a
governance outcome.

Measured ha-CPsWMS container findings have a separate **Container Security**
viewer section and append-only intake. See
[L1 measured evidence and viewer intake](l1-measured-evidence-ha-cpswms.md).
It exposes actual severities and image identities without changing compliance
results, Evidence Trust levels, or lifecycle state.

## Part 1: Result Intake

### Goal

The goal of result intake is to convert a successful downstream governance run into a standardized JSON snapshot under:

- `status/results/`

This keeps downstream evidence history:

- Git-tracked
- comparable across repositories
- reusable for the central viewer

New automated GitHub Actions intake snapshots contain an optional `trust`
block. It records content hashes, run attempt, source binding, and initial
custody through the versioned Evidence Collector Contract defined in
`docs/operations/evidence/evidence-collector-contract.md`. The collector record
is stored as `trust.capture`; DevSecOps and architecture intake use the same
profile with explicit domain context. The central verifier recomputes
captured-subject hashes and compares the workflow update time with intake time
using the provisional 24-hour governance-result Freshness policy. DevSecOps
intake can derive `provenance_verified` when the producer run resolves a tagged
baseline to an immutable workflow SHA, the selected baseline matches it, and
the required identity, digest, run, artifact, freshness, replay, and custody
checks all pass. Missing or inconsistent data prevents promotion. Architecture
intake remains at its supported lower level until it resolves its baseline
from authoritative run metadata. Expired or future-dated results create a
report-only failed Trust check; trust assessment does not change the governance
outcome or latest-result selection. Historical snapshots are not rewritten or
reclassified and project as `unverified` when they lack a trust record.

### Append-Only Result Ledger

All central intake paths use append-only snapshot writes:

- a new snapshot path is created once
- re-intake with the same run context and subject digests is an idempotent no-op
- different evidence for an existing snapshot path never overwrites the original
- the conflicting identity and payload digests are stored under `status/intake-conflicts/`
- conflict handling remains report-only and does not replace `latest_result`

For legacy compatibility, an existing identity without `artifact_digest` is
treated as the same evidence when a later verification adds that digest and
all core run-context fields and subject digests are unchanged. The original
snapshot remains immutable; the richer retry is an idempotent no-op. If both
identities contain an artifact digest and those values differ, the write is
still quarantined as a conflict.

The central verifier also evaluates `replay_key_unique`. The replay identity
binds repository, commit, workflow, run, run attempt, artifact, and subject
digests. Digest reuse within the same repository, commit, and artifact context
is compatible; reuse across an incompatible decision context is a report-only
finding. Replay findings do not alter the independently derived integrity
level or governance outcome.

GitHub Actions intake records the default branch protection lookup separately
from the boolean result. `repository.branch_protected` is `true` or `false`
only when the GitHub API returned a valid branch record; API errors, inaccessible
repositories, missing fields, and malformed responses are stored as `null`.
`repository.branch_protection_lookup.status` identifies `protected`,
`unprotected`, or `unavailable`, with only a safe HTTP status or error type for
unavailable lookups. A failed lookup must never be interpreted as evidence that
branch protection is disabled.

`scripts/generate_replay_triage_report.py` provides the operational
interpretation layer over this immutable history. It records both the original
check and its result under current rules, classifies the relationship, and
recommends an action. It does not alter the snapshot, Trust, governance result,
latest-state selection, or enforcement. See
`docs/operations/evidence/replay-triage.md`.

The governance, architecture, and typed-evidence workflows use concurrency
groups scoped to intake type, consumer repository, and downstream run ID.
Duplicate delivery of the same run is therefore serialized, while distinct
runs from the same or different consumers can remain queued and execute. This
avoids GitHub replacing an older pending multi-consumer intake event with a
newer one. The recomputable portfolio projection retains its own static group.

Each execution proposes its changes on a separate
`automation/<scope>/<run-id>-<attempt>` branch through
`scripts/publish_operational_update.py`. Publication requires a workflow running
from `main`, permits only scope-specific operational paths, and rejects changes
to existing append-only evidence. It opens a PR without approving or merging it.
Official indexes and the published viewer change only after review and merge.
Concurrent PRs retain their distinct events; if main advances, reconcile the
branch and regenerate its projections before review and required checks. Do not
resolve conflicts by discarding evidence or force-pushing over another run.

Failed DevSecOps, architecture, and typed-evidence collection attempts are
written append-only under `status/collection-attempts/` before the workflow is
reported as failed. These records are report-only and never replace successful
evidence or official latest state. If authoritative GitHub run metadata cannot
be retrieved, the attempt is still recorded with the requested repository and
run identity plus a `source_metadata_unavailable` error so that authentication
and availability failures do not become invisible.

Every central DevSecOps, architecture, and typed-evidence intake execution also
creates an append-only operation event under `status/intake-events/`. Unlike a
Collection Attempt, this telemetry includes successful execution and records
the central workflow run attempt plus measured collection duration. It supplies
the denominator for the report-only Intake Health projection at
`status/intake-health.json`. The projection is regenerated after every central
intake and summarizes a 30-day event window, lifecycle counts, conflicts, and
latest-result age. Telemetry and its projection do not change the collected
result, Evidence Trust, or latest-state selection. The complete contracts and
operating guidance are documented in
`docs/operations/evidence/intake-operation-telemetry.md` and
`docs/operations/evidence/intake-health-projection.md`.

### Controlled Retry And Backfill

Retry remains an explicit operator decision. Start the `Retry Collection
Attempt` workflow and provide the repository-relative path of an existing
record below `status/collection-attempts/`, for example:

```text
status/collection-attempts/owner__repo/20260717T120000Z-run-42-governance_result.json
```

The workflow validates the record against the collection-attempt schema and
requires every recorded error to be marked `retryable`. It accepts only known
collector, evidence-type, and artifact combinations, then dispatches the
existing DevSecOps, architecture, or typed-evidence intake workflow with the
recorded repository and run ID. The original failed-attempt record remains
unchanged; the retry is visible as a separate GitHub Actions run. A successful
retry follows the normal append-only intake and latest-state rules.

Automatic retries are intentionally not enabled. This avoids retry storms and
keeps authentication, expired-artifact, and permanent producer failures under
operator control.

The viewer derives a lifecycle state without modifying the append-only attempt:

- `open`: all errors are retryable and no matching successful snapshot exists
- `resolved` requires a collected snapshot for the same repository, downstream
  run ID, artifact name and evidence type. The earliest central verification
  strictly after the failed attempt supplies the resolution time. A matching
  SBOM cannot resolve a failed vulnerability scan. For an identical retry that
  retains an earlier snapshot, use the matching successful central intake
  event as described in the [collector contract](evidence-collector-contract.md).
- `permanent`: at least one recorded error is not retryable

Resolution means that collection eventually succeeded. It does not imply that
the collected governance result passed, and it does not change `latest_result`
selection. The viewer shows the recovery timestamp while the
original failure remains available for audit.

## Typed Evidence Trust Intake

For a GitHub Actions run containing an `application-evidence` artifact, use:

```bash
python3 scripts/intake_evidence_trust_github_actions_run.py \
  --repository-id joku-dev/governance-framework-demo-consumer \
  --run-id 34606820493
python3 scripts/generate_typed_evidence_results_index.py
python3 scripts/generate_status_viewer.py
```

The intake requires a vulnerability Trust record plus the exact scan report
and evaluated application artifact. It binds the repository, commit, run, and
artifact to authoritative GitHub Actions metadata, recomputes both subject
digests, and applies the 24-hour vulnerability Freshness policy. Producer-side
Trust is therefore not accepted without central re-verification.

Typed snapshots and their aggregate index are stored under:

```text
status/typed-evidence-results/
status/typed-evidence-results-index.json
```

The latest typed result follows the same operational principle as governance
results: a `main` branch `push` is preferred, so a later manual diagnostic run
does not replace it. This selection is confined to the typed-evidence index;
it does not change governance `latest_result`.

The global viewer's **Evidence Trust** section displays governance Trust from
the DevSecOps and architecture indexes first, including ha-CPsWMS. Its **Latest
Typed Evidence** table remains scoped to this separate typed index. The coverage
notice identifies governance repositories with no latest typed entry. Measured
L1 and container-security snapshots do not qualify as typed evidence merely by
appearing in the viewer. Die separate Kontroll-Assurance übernimmt nur explizite,
exakt an denselben Run, Versuch und Commit gebundene typisierte Prüfresultate;
andere Trust-Stufen werden nicht zwischen Speichern vererbt.

The current typed index contains the demo consumer and `joku-dev/ha-CPsWMS`.
For ha-CPsWMS, the latest entry expands the five verified image archives and
their Critical and High finding counts directly in the table.

## ha-CPsWMS container Typed Evidence

The additive `ha-cpswms-container-evidence-v2` profile accepts only a completed,
successful `push` to `main` from `.github/workflows/l1-measured-evidence.yml` in
`joku-dev/ha-CPsWMS`. Its `l1-control-coverage` artifact includes a
`typed-evidence-manifest.json` declaration binding exactly five named images.
The earlier `ha-cpswms-container-trust-v1` declaration remains readable for
historical vulnerability-only replay.

```bash
python3 scripts/intake_ha_container_trust.py --run-id RUN_ID
python3 scripts/generate_typed_evidence_results_index.py
python3 scripts/generate_status_viewer.py
```

The central verifier downloads all five complete image ZIP artifacts and checks
GitHub artifact/run/repository/commit metadata, ZIP size and available provider
digest, producer file SHA-256/size, image archive SHA-256, Docker config digest,
source revision label and every layer's uncompressed digest. Raw Trivy results,
CycloneDX SBOMs, execution status, scanner version, image identity, component
counts and vulnerability totals must agree.
Archives are parsed without extraction to arbitrary paths and never executed.
A missing image, failed tool, stale run binding or altered bytes prevents a
complete snapshot. Intake failures enter the existing collection-attempt records.

A successful v2 intake writes separate `vulnerability_scan` and `sbom` snapshots.
Each snapshot holds all five images and independently checked archive hashes.
The viewer shows critical/high counts for the scan and verified component counts
for the SBOM. The index retains `latest_result` for compatibility and adds
`latest_results` so each evidence type has an official mainline selection.
The same verified source bytes also create the detailed report-only container
security snapshot under `status/measured-security-results/`. The Container
Security view therefore uses the same run, commit, image identities and findings
as the typed Trust result instead of retaining an older, separately collected
scan. This projection does not promote findings to a compliance decision or risk
acceptance.

The verifier checks all five image manifest times against the existing
24-hour window. A future or expired time fails the scan freshness check.
The scan capture records the earliest failing time or, when all five pass,
the oldest passing time. Fractional seconds are preserved. Missing or
invalid image times prevent admission of the complete profile.
SBOM freshness is subject-bound and passes only after the central verifier binds
the CycloneDX document and complete archive to the same immutable image. Integrity
verification is separate from content findings, Freshness and Replay. The binding
remains `co_collected`, without independent producer attestation or deployment approval.

The consumer's `Notify Typed Evidence Intake` completion workflow sends
`typed-evidence-trust-ready` with artifact name `l1-control-coverage` using its
existing `GH_RESULT_INTAKE_TOKEN`. PR/manual producer runs are excluded. The
central intake opens an operational PR; the public viewer updates after merge
and Pages publication. Derselbe zentrale Lauf führt danach
`scripts/intake_measured_l1.py` aus und schreibt die gemessene L1-Bewertung sowie
die Kontroll-Assurance in denselben begrenzten operativen PR. Existing
demo-consumer contracts and historical snapshots remain valid; no released
baseline is changed.

## Control Evidence Assurance

`control-evidence-assurance-v1` erzeugt für alle 16 DevSecOps-L1-Kontrollen eine
eigene report-only Aussage über Abdeckung, Trust, Freshness, Integrität,
Provenienz, Replay, Custody und Attestation. Die Zuordnung liegt in
`model/evidence/control-evidence-assurance-profile.yaml`; Schema und append-only
Ergebnisse liegen unter `schemas/control-evidence-assurance.schema.json` und
`status/control-evidence-assurance/`.

Die Assurance verwendet die zentral validierte gemessene L1-Bewertung als
Ausgangspunkt. Für SBOM und Schwachstellenscan werden passende typisierte
Snapshots nur übernommen, wenn Repository, Run, Versuch und Commit identisch
sind. Ein fehlender erforderlicher Nachweisanteil bleibt als eigene Gruppe
sichtbar und setzt den aggregierten Kontroll-Trust auf `unverified`. Findings
ändern die Nachweisqualität nicht; Trust ändert umgekehrt weder Kontrollstatus
noch Governance-Ergebnis, Blocking-Modus, Produktionsfreigabe oder
Risikoakzeptanz.

## Staging Deployment Evidence

Ein realer, explizit autorisierter Staging-Lauf wird getrennt von CI- und
Governance-Ergebnissen aufgenommen. Das Anwendungs-Repository bewahrt Approval,
Receipt, Prüfliste, HTTP-Antworten, Containerlogs und relative SHA-256-Prüfsummen.
Der zentrale Intake prüft die vollständige Hashabdeckung, Receipt-interne Hashes,
Ziel, Approval, deployten Commit und den zugehörigen erfolgreichen Mainline-Lauf.

```bash
.venv-validation/bin/python scripts/intake_staging_deployment_evidence.py \
  --bundle /path/to/ha-CPsWMS/deployment/staging/evidence/<bundle> \
  --evidence-repository-commit <full-commit>
```

Der append-only Snapshot liegt unter `status/staging-deployment-results/`. Im
Viewer erscheint er im Repository-Reiter **Staging**, im Evidence-Trust-Bereich
und bei exakter Run-/Commit-Zuordnung in einer konsolidierten L1-Bewertung unter
`status/consolidated-l1-results/`. Nur die Kontrollen 013, 014 und 016 dürfen aus
dem Staging-Snapshot ergänzt werden. Bei einer Abweichung von Repository,
Baseline, Commit, Producer-Run oder Versuch bleibt die aktuelle gemessene
L1-Bewertung unverändert. Beide Quellsnapshots bleiben append-only. Das Ergebnis
bleibt report-only und gilt nicht als Produktionsfreigabe oder allgemeine
Risikoakzeptanz. Die vollständigen Prüfgrenzen stehen in
`docs/operations/evidence/staging-deployment-evidence.md`.

## Intake Script

Use:

```bash
python3 scripts/intake_governance_result.py
```

For GitHub Actions runs that already uploaded the standard governance artifacts, use:

```bash
python3 scripts/intake_github_actions_run.py \
  --repository-id joku-dev/ha-CPsWMS \
  --run-id 28314109954
```

This script fetches the downstream run metadata, jobs, artifact list, the
`devsecops-pipeline-evidence` artifact, and (when present) the separate
`devsecops-governance-run-input` artifact. It verifies that declared SBOM,
scan, and build files are present in the downloaded artifact; the build digest
is compared with the actual file bytes. A governance-control-evaluation report
remains available by explicitly selecting its artifact name for older runs.

The snapshot separates `checks.baseline_gate` (the recorded governance decision)
from `checks.baseline_gate_workflow_job` (the GitHub Actions job conclusion).
A report-only gate can therefore record `failure` while its Actions job records
`success`. The snapshot's `evidence_context` retains central pipeline values,
producer-declared run-input values, and the gate's configured mode separately.
`external_direct_downloads_detected` remains a producer declaration; this
intake does not independently observe network traffic.

In the versioned v1.2.1 workflow, when a consumer supplies
`governance_run_input_path`, the reusable collector copies the boolean at
`pipeline.external_direct_downloads_detected` into `pipeline-evidence.json`.
This keeps the two source records aligned while preserving their producer
provenance. It is not an independent measurement of network traffic. If the
configured run-input file or boolean is missing or invalid, evidence collection
fails rather than substituting `false`.

`pipeline.security_gates.enforced` means that the gate ran and evaluated the
run. Merge blocking is represented separately as
`pipeline.security_gates.blocks_merge` and `baseline-gate-result.json`'s
`blocks_merge` value. A report-only gate is evaluated (`enforced: true`) while
it does not block merge (`blocks_merge: false`).

If the GitHub artifact download URL is unavailable to Python but `gh` is
authenticated, the intake downloads the raw artifact ZIP through the Actions
artifact API. It retains and hashes those original archive bytes before safe
extraction. It does not treat an extracted directory as a substitute for an
archive custody subject.

## What The Script Produces

The script writes one normalized file to:

```text
status/results/<owner>__<repo>/<timestamp>-run-<run-id>.json
```

For guidance on verifying that intake artifacts are real and not placeholder evidence, see:

- `docs/operations/processes/spot-check-governance-intake.md`

## Example

```bash
python3 scripts/intake_governance_result.py \
  --repository-id joku-dev/ha-CPsWMS \
  --baseline-level L1 \
  --governance-baseline-ref l1-baseline-v1.1.3 \
  --pipeline-name "DevSecOps Baseline" \
  --pipeline-run-id 28302814664 \
  --pipeline-url https://github.com/joku-dev/ha-CPsWMS/actions/runs/28302814664 \
  --pipeline-event push \
  --pipeline-status success \
  --branch main \
  --branch-protected true \
  --commit-id a7c0f5beef39405887a0caaac23fa785147151b9 \
  --baseline-gate-status success \
  --ci-status success \
  --governance-control-evaluation-status success \
  --governance-control-report true \
  --governance-run-input true \
  --static-analysis-summary true \
  --traceability-mapping true \
  --operations-evidence true \
  --overall-status pass \
  --control-evaluation-summary-file generated/control-evaluation-report.json \
  --notes "Full structured L1 coverage retained on main with run-context-aware evaluation."
```

## Recommended Intake Rule

Use the script for:

- successful `main` runs
- important PR or branch runs that show meaningful governance improvement

Do not use it for:

- broken experiments
- partial local tests without a real pipeline run
- duplicate snapshots without new information

## Pull Request Versus Mainline Behavior

For the full timing diagram from application repository evidence production to central intake and viewer update, see:

```text
docs/operations/processes/application-repo-governance-timing.md
```

For `joku-dev/ha-CPsWMS`, governance checks and central result intake are intentionally separated.

| Event in app repository | Governance checks run in app repo? | Governance repo checked out as tooling? | Artifacts created in app run? | Central governance intake triggered? | Viewer latest mainline updated? |
|---|---:|---:|---:|---:|---:|
| `pull_request` | yes | yes | yes | no | no |
| `workflow_dispatch` | yes | yes | yes | no by default | no |
| `push` to `main` | yes | yes | yes | yes | yes |

Meaning:

- Pull requests validate the proposed application change and publish evidence in the application repository's GitHub Actions run.
- Pull requests do not automatically update this governance repository's status indexes or viewer.
- A merge or direct push to `main` is the official operational signal.
- Mainline push runs trigger `repository_dispatch` intake into this governance repository when `GH_RESULT_INTAKE_TOKEN` is configured.
- The viewer's latest status is therefore the official mainline state, not the latest PR state.

This distinction prevents temporary pull-request findings, experimental branch checks, or diagnostic reruns from replacing the official mainline status.

Current `ha-CPsWMS` behavior:

| Workflow | Runs on PR | Runs on push to `main` | Triggers central intake |
|---|---:|---:|---:|
| `Architecture Runtime Governance` | yes | yes | only on `push` to `main` |
| `DevSecOps Baseline` | yes | yes | only on `push` to `main` |
| `DevSecOps Governance` | yes | yes | no central intake in the current workflow |

If PR-level central visibility is needed later, add explicit PR result intake and keep it marked as `branch` or `pull_request` history so it does not replace `latest_result`.

## Part 2: Viewer Usage

## Mainline Versus Branch Results

The viewer's **Replay Triage** section shows the official-latest assessment for
each available domain. **Recorded** is the immutable snapshot value; **Current
Interpretation** is a derived diagnostic result. Use the generated JSON report
for full historical relationships and never remediate a triage finding by
editing stored Evidence.

The viewer now distinguishes between:

- `mainline`
- `branch`
- `manual`

Meaning:

- `mainline` means the recorded run belongs to a `push` event on the repository's `main` branch
- `branch` means the recorded run belongs to a feature branch or PR flow
- `manual` means the recorded run was started through `workflow_dispatch`

This matters because:

- `mainline` is the official operational state
- `branch` shows improvement work in progress
- `manual` shows diagnostic checks without replacing the official push-based mainline state

Manual diagnostic runs should normally provide:

- `run_context.event: workflow_dispatch`
- `run_context.purpose: diagnostic`
- `run_context.release_context: false`

This allows release-specific controls to be shown as `not_applicable` instead of false failures.

## Latest Result Rule

The repository results index intentionally keeps:

- `latest_result` = latest `main` `push` result if one exists

This prevents a feature-branch result from replacing the official mainline state.

It also prevents a manual diagnostic run from replacing the official push-based operational state.

At the same time:

- branch, PR, and manual runs still remain visible in `history`

## How To Refresh The Viewer

After adding or updating result snapshots, run:

```bash
python3 scripts/generate_repository_results_index.py
python3 scripts/generate_status_viewer.py
```

## Recommended Workflow

Use this order:

1. record the downstream result with `scripts/intake_governance_result.py`
2. regenerate `status/repository-results-index.json`
3. regenerate `generated/viewer/status-viewer.html`
4. validate the governance repository
5. commit the updated result and viewer state on a branch and submit a reviewed PR

## Automated Intake Workflow

The repository includes:

- `.github/workflows/intake-governance-result.yml`

It can be run manually with:

- `repository_id`
- `run_id`
- optional `governance_baseline_ref`
- optional `baseline_level`

The workflow then:

1. downloads the downstream `devsecops-pipeline-evidence` artifact (or the
   explicitly selected legacy governance-control-evaluation artifact)
2. writes a normalized result under `status/results/`
3. regenerates `status/repository-results-index.json`
4. regenerates `generated/viewer/status-viewer.html`
5. validates the repository
6. opens an operational review PR for the proposed central status

For cross-repository artifact access, configure a repository secret:

- `GH_RESULT_INTAKE_TOKEN`

The token should have read access to the downstream repository's GitHub Actions artifacts.

The workflow uses this governance repository's `GITHUB_TOKEN` to push its
automation branch, create a PR, and explicitly dispatch Governance CI, CodeQL,
and repository self-security checks for that branch. It needs `contents: write`,
`pull-requests: write`, and `actions: write`. Enable GitHub's combined setting
allowing Actions to create and approve pull requests; this implementation only
creates PRs and never approves them. Repository-wide default permissions remain
read-only. If GitHub also queues PR workflows for approval, a maintainer must
approve those workflow runs. Required human PR review is a separate step.

Failed collection attempts and operation events follow the same review path,
even when the intake workflow ultimately reports failure. A publication failure
must be investigated in the workflow logs; a branch or PR already created before
the failure remains available for recovery. No-change runs create no PR.

The same workflow also accepts `repository_dispatch` events of type:

- `governance-result-ready`

Expected `client_payload` fields:

```json
{
  "repository_id": "joku-dev/ha-CPsWMS",
  "run_id": "28314109954",
  "governance_baseline_ref": "l1-baseline-v1.1.3",
  "baseline_level": "L1"
}
```

## Automated Typed-Evidence Workflow

The separate `.github/workflows/intake-evidence-trust.yml` workflow accepts:

- manual inputs `repository_id`, `run_id`, and optional `artifact_name`
- `repository_dispatch` events of type `typed-evidence-trust-ready`

Expected dispatch payload:

```json
{
  "repository_id": "joku-dev/governance-framework-demo-consumer",
  "run_id": "34606820493",
  "artifact_name": "application-evidence"
}
```

For cross-repository artifact access, configure `GH_RESULT_INTAKE_TOKEN` with
Actions read access to the producer repository. The workflow centrally
verifies the evidence, regenerates only the typed index and shared viewer,
validates the repository, and proposes the new typed snapshot in a review PR. Producer-side
automatic dispatch is optional; manual workflow dispatch remains sufficient
for the demo.

## Practical Benefit

With this model, the viewer can now show:

- official operational `main` status
- branch-level improvement runs
- coverage trends over time
- baseline version changes across runs
- evidence Trust independently from governance `pass`, `fail`, or `findings`
- typed vulnerability Trust, scanner observations, Freshness, integrity, and subject binding without creating a governance outcome
- append-only intake conflicts and replay findings without replacing official mainline state
