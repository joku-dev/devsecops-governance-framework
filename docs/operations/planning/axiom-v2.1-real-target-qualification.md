# AXIOM V2.1 — real target qualification and open target decisions

The [16 December 2026 scope decision](axiom-v2.1-goal-and-status.md#16-dezember-2026-lieferumfang-des-kernprodukts)
selects GitHub and GitHub Actions for V2.1. The real O19 consumer case remains
required. The isolated product profile permits a test IdP and requires OIDC,
role and session checks and HTTPS. Enterprise identity, transport and additional
provider qualifications move to V2.2. The original baseline 1.0 retains its
full target criteria and historical results.

## Named profiles and evidence boundaries

| Profile | Identity / interface | Required effect and current evidence | Open binding |
| --- | --- | --- | --- |
| GitHub integration SCM | `https://github.com`, repository `joku-dev/devsecops-governance-framework`, native ID `1301369468`, branch `feat/axiom-v2.1`, PR #450 | Exact Git transport and the existing integration delivery; native SCM draft/review/readback needs its own actual execution | Runtime credential provisioning and bounded draft/readback scenario with independent approval and drift/rights negatives: O30-C1/C2 |
| GitHub integration CI | Same repository identity; `github-actions`; REST API version `2022-11-28` pinned by the existing reader | Actual authenticated provider and artifact-storage reads through CI adapter, queued worker and EvidenceStore: EV-CI-012 and successor qualifications | O31-C1/C2 verified for the named core profile at `93da57ed` with an ephemeral Actions credential. Permanent operator access requires separate deployment qualification. |
| Selected O19 consumer | `joku-dev/ha-CPsWMS`, native ID `1236254434`, branch `main`, report-only | Selected on 16 December 2026. Historical measured and pilot evidence retain their own trust limits | O19 operating acceptance and personal action proofs remain open. Separate runtime SCM/CI operations and credential scope need explicit selection |
| GitLab SCM / CI candidate for V2.2 | Existing `https://gitlab.com/joku-dev/devsecops-governance-framework`, native project ID `88905086`, default branch `main`, API v4 | Provider read confirms project and account only | Confirm the target and required operations before testing actual runtime access, source, pipeline and versions |
| Enterprise IdP / transport for V2.2 | Provider, issuer/client/roles/callback/logout and HTTPS/CA profile later | O32-C1/C2 and the enterprise part of G06-C2 remain unqualified | Test the chosen environment separately from isolated V2.1 authentication |

The repository IDs and authenticated GitHub account `joku-dev` (ID `81616324`)
were read through the connected provider on 14 December 2026. Runtime access is
qualified through the configured adapter and credential-file path separately.
Logical owner groups remain assigned to `joku-dev` as already decided.
GitHub.com is an observed SaaS instance; a backend release/build was not exposed
by that read. The pinned API contract is recorded without inventing a SaaS version.
GitLab instance/API/backend version stays explicit when the target is supplied.

The connected GitLab read on the same date found the existing public project
`88905086`, account `joku-dev` (ID `39149238`). Its last reported activity was
13 November 2026. Project discovery does not establish that the current V2.1
branch or a required pipeline is deployed there. This is a concrete candidate
for the pending user target decision, without assuming runtime credential scope.
The subsequent read returned protected `main` at
`4beaea7fdd8f7fb86ad1ed00fee8148568e1b3be` (13 November), HTTP 404 for
`feat/axiom-v2.1`, and an empty first pipeline page. The candidate therefore still
needs an explicitly selected source/pipeline and actual runtime qualification.

Bitbucket remains follow-up according to actual need. Bamboo remains an open
capability. Neither is silently included in, or removed from, the required real
matrix. The existing CI port declares `artifacts=true`, `dispatch=false`.

## Historical GitHub CI checks

The historical baseline `EV-CI-012` identifies run `48891363110`, job
`150358468384`: the worker acquired artifact `16579000412` from actual source
run `48891363056`, attempt 1, revision `27569d58…`. Provider digest verification
and EvidenceStore round trip passed. Its artifact/job and artifact/attempt
bindings remain `unavailable`, producer provenance remains `unverified`, and
`governance_assessment=false`.

A current successor positive proof is
[job 151670793728, run 49294642951](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49294642951/job/151670793728),
observed on 14 December 2026. Runtime test code used PR merge `d75c529f…`, whose
tree equals branch head `e5dfd058…`. It acquired artifact `16755995403`, two
members, from completed source run `49294642744`, attempt 1, revision
`e5dfd058b6a8495576006ef9d91c7bc3cb5e173f`. The original log declares provider
digest verification and preserves the same unavailable/unverified facts. This
refreshes the bounded real positive proof without replacing historical EV-CI-012.

[Job 152383132968](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49498601651/job/152383132968)
ran at PR merge `3edb8871` on 15 December 2026. Its tree matched `419bb9df`.
It read two members from artifact `16857824179` of run `49498601594`, attempt 1,
revision `419bb9df`. It verified the provider digest and rejected the wrong
revision, absent artifact and synthetic invalid credential with the three
expected reasons. Retained evidence stayed unchanged. Artifact-to-job and
artifact-to-attempt binding remain unavailable. Producer provenance remains
unverified.

Those earlier results remain partial under baseline 1.0.

## GitHub Actions in the core profile

On 16 December [job 153748575319](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49890097796/job/153748575319)
ran on PR merge `51eb9e76` with the same tree as `93da57ed` on Ubuntu 26.04,
CPython 3.13.18 and GitHub REST API `2022-11-28`. The real credential and
runtime adapters read source and run facts, requested job `153748470355`
of run `49890097955`, attempt 1, and acquired artifact `17042890531` through
both stores. The worker reopened the records. The checks included a wrong
revision, absent artifact, invalid credential and missing source path.

An independent download confirmed the 1,195-byte ZIP and both members.
Seven further checks on the installed Mac package used replayed responses,
synthetic credentials and simulated changes. These supplement the live run.
The measurement for O31-C1/C2 covers technical retrieval and refusal on that
revision. Artifact-to-job and artifact-to-attempt attribution stay unavailable.
Producer provenance, SCM writes, human approval and deployment access require
separate evidence. Reassess applicability after changes to the runtime.

## GitHub CI readback across both stores

The existing GitHub artifact job reads a completed public review artifact
through three queued operations. They use the same run, attempt and revision.
Both archive requests also use the same requested job and artifact ID.
The job closes the local runtime and opens it again before comparing the
authenticated run facts, the EvidenceStore archive and members, and the
streamed originals. The ZIP must match the provider digest and size. Both
sets of stored members must match the complete verified ZIP by name and bytes.

The summary reports `requested_job_id`, `ci_facts_reopened` and
`streamed_originals_reopened`. The requested job only identifies a completed
entry in the selected attempt. GitHub does not supply an independent upload
job or attempt in this artifact response. Both bindings stay `unavailable`.
The producer checks out the trusted base for PR review, so the PR source
revision does not establish a tested checkout. The summary keeps
`tested_checkout=not_verified` and `producer_provenance=unverified`.
This qualification cannot grant review, release or enforcement authority.

## GitHub draft readback

For O30 the approved plan fixes the target branch and base revision. GitHub
must return that base SHA and a canonical link to the numbered pull request
in the configured repository. The creation response or reconciliation list
entry must agree with the detail read on repository identity, number, URL,
state, branches and head revision. The adapter also checks the draft content
and rechecks both branch tips. See [GCR-2026-294](../../governance/change-requests/GCR-2026-294-v2.1-github-draft-readback.md).

Each GitHub branch observation must identify the exact `refs/heads/` name
and a commit. Check the created commit against the proposed tree, parent
and plan message before creating the branch. Read the commit back and
require a direct, one-commit comparison from the reviewed base to the
proposed head. Reconciliation checks both branches again. A contradictory
response stops further writes. See
[GCR-2026-308](../../governance/change-requests/GCR-2026-308-v2.1-github-proposal-refs.md).

For every approved file, derive the Git blob ID from its bytes. Verify the
upload response before using that ID to create a tree. On delivery and
reconciliation, check the added file in the comparison and the regular
file in the commit tree against that ID. Verify the Contents response path,
byte count and blob ID against the returned bytes, then compare the bytes
with the approved size and SHA-512 digest. The Git object ID is a repository
identifier. SHA-512 remains the plan's content check.
See [GCR-2026-302](../../governance/change-requests/GCR-2026-302-v2.1-github-blob-readback.md).

On contradictory readback after a write, treat the outcome as unknown.
Inspect the existing draft and use the same approved plan for reconciliation.
An unresolved mismatch on a read-only retry cannot confirm delivery.
Real access, an independently reviewed plan and execution on the selected
target remain necessary for qualification.

## GitHub SCM source capture

[The SCM qualification](../../governance/change-requests/GCR-2026-259-v2.1-github-scm-source-qualification.md)
uses the existing job and its read-only token. It checks the fixed path
`.github/workflows/axiom-runtime.yml` at the actual checkout. The artifact
producer revision is an independent value and need not equal the checkout.
The worker retains the source in the disposable OriginalStore. A verified
readback must match the checkout, and a missing path must leave stored content
unchanged. No additional job, API permission or provider write is required.

A separate local experiment used GitHub connector responses for `419bb9df`
and `3edb8871`. The connector returned decoded text, which the test transport
re-encoded as a Git blob response. Both installed-runtime captures resolved
the same 27,556 bytes and blob `45ddf791f4ae4e802f5182211c58824f2e48162f`.
Both originals survived closing and reopening the local store. A missing path
and a directory were refused. The existing Draft PR was normalized separately.
This experiment used a synthetic local identity. The direct HTTPS and token
path requires its own subsequent hosted execution. Draft creation, independent
review, operator credential provisioning and real target selection remain open.

## Observed GitHub reads on 15 December 2026

[Job 152514925995](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49536709883/job/152514925995)
verified the 28,126 workflow bytes for test merge `0f76d90c` against the
provider tree, checkout and stored original. The tree matched `cff76466`.
The CI adapter acquired two members from artifact `16877704921` of
[run 49536709127](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49536709127).
Wrong revision, missing artifact, invalid credential and absent SCM path
were refused. This exercises the read-only hosted credential.

A separate local experiment used the installed `cff76466` package and
recorded GitHub responses from [ha-CPsWMS run 49048475987](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475987),
attempt 1, main revision `4d3f7149`. The connector supplied the workflow as
decoded text. The local transport verified its Git blob identity and replayed
the projected metadata and the original 7,230-byte ZIP `16648327147`.
The SCM and CI jobs retained the workflow, run facts, archive and three
members. Both storage paths reproduced the original bytes after reopening.
Seven synthetic refusal cases preserved the stored inventory. The report
references all 16 L1 control IDs and remains report-only.

The upload log corroborates the digest, size and ID. The artifact API still
leaves job and attempt binding unavailable. Producer provenance, exact tested
checkout, permanent credentials, independent review and real write authority
remain open. The local experiment used a synthetic operator and no live Runtime
HTTP connection. It did not publish an intake result or change consumer state.

## Consumer comparison on 15 December 2026

The installed test-signed Mac package for `6910b8ed` processed recorded
GitHub responses for `joku-dev/ha-CPsWMS` at `4d3f7149`. The connector
retrieved the original archives. The local runtime used a simulated operator
and a read-only replay transport. No remote write was performed.

- [Measured evidence](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475987)
  supplied nine archives. The 94-original and 105-original paths reproduced
  all 16 normalized V1 decisions, including the scan finding and two gaps.
  The separate baseline reference did not establish producer attestation.
- [Architecture](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475924)
  supplied four passing gates and four advisories. Both runtime profiles
  matched V1. Individual requirements remain unassessed.
- [DevSecOps](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048476374)
  supplied the same run input in three archives. All 46 current-model control
  rows matched V1. Sixteen applied and passed. The other thirty were
  inapplicable. The released L1 results retained their package source paths.

The domain comparison used a private, explicit mapping into declared inputs.
The architecture runner path and short commit were checked against this
checkout layout and full release ID before using the repository path and
full revision. For DevSecOps the repository ID was copied from the verified
run context. Original members were kept separately. A raw historical member
alone is not a native assessment envelope. This experiment establishes no
automatic conversion, trusted checkout, official compliance or live target
acceptance. The scan finding above concerns measured container data, whereas
the general control report evaluates a different declared input.

## ha-CPsWMS architecture diagnostic

The maintainer selected this repository for AX21-O19-C3-FULL. The first
diagnostic checks its direct checkout of the governance tag. Run from the
project root with the validation environment on PATH, OPA available and
GitHub CLI read access to both repositories, workflow artifacts and logs.
Choose the actual successful first-attempt architecture push for current
`main`. Set `RUN_ID` to its numeric ID and `OUTPUT` to a new private file.

```sh
python3 scripts/prepare_lifecycle_architecture_candidates.py \
  --ha-github-run "$RUN_ID" --output "$OUTPUT"
```

This mode fixes repository ID `1236254434`, workflow ID `305872850`, the
workflow digest and annotated tag resolution. The pinned checkout is
`9fd5249b74e329ae36e9fecec7ede49032bffd7c`. If metadata changes, logs
are missing or the provider format changes, review the new producer before
updating pins. The reader uses GET only. Each response is limited to 16 MiB and 90 seconds,
including the job log. The output holds producer IDs,
digests and four unverified gate candidates. Only `operation_readiness`
gets a separate OPA check. Do not copy the log or tokens into the repository.
The existing `--report` and `--context` mode still uses caller-supplied data.

[Run 49048475924](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475924)
is the dated comparison at `4d3f7149`. Its three-member original ZIP
`16647454357` has SHA-256
`74547eb8b3fb6fe1aacb6fd404bdf1a647769886db641be383994591762df191`.
The source, ZIP and recorded job evidence support an offline comparison.
Injected test or replay transports remain marked synthetic. No diagnostic
establishes freshness for operational intake, official status or human consent.

## Measured scan case

The maintainer selected `DSCB-L1-REQ-010` for private preparation on
16 December. [Run 49048475987](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475987)
is a historical example. Its scan evidence exceeded the provisional
24-hour window. A successful workflow can still report a control finding.

Use the private local runtime configuration for GitHub repository
`1236254434`. Obtain a successful `assess_measured` job in that runtime
from captured CI facts, SCM traceability and archived originals. Both
`selected_measured` and `container_verified` are supported. The first
checks selected files only. The second also checks the five image bundles.
Use the AXIOM repository ID, the assessment job ID and a configured local
operator subject. Keep stdout private.

Both case and action preparation accept `ha-cpswms-l1-measured-v2` and
`ha-cpswms-l1-measured-joined-v3`. For a joined job, use its own job ID.
The reader verifies the published entry in the local history, its linked
proofs and the retained originals. The draft binds the joined result digest.
Missing or inconsistent history stops the read before any provider request.
The action request still requires fresh scan data and current provider facts.

```sh
python3 -B scripts/axiom_runtime.py prepare-measured-case \
  --config "$AXIOM_RUNTIME_CONFIG" --subject "$OPERATOR_SUBJECT" \
  --repository-id "$REPOSITORY_ID" --job-id "$MEASURED_JOB_ID"
```

In the Control Center, an interactive repository operator can inspect
`DSCB-L1-REQ-010` on a successful `assess_measured` job for this target.
Opening the panel calls `GET /api/runtime/v1/jobs/{job_id}/measured-case`.
The API reuses the local case verification, checks access again before
returning and limits concurrent verification to one per router. The summary
binds the assessment digest, revision, run and attempt to the selection.
It exposes the count of verified references and historical freshness.
It carries no scan payload, personal consent or authority to act. A missing
or inconsistent response leaves the details unavailable. Use the CLI for
joined cases.

The operator checks configured grants before opening the runtime and again
during the read. The subject selects a local grant. It cannot provide personal
consent. The command checks the retained facts for a successful main push,
the same head repository, first attempt, measured workflow ID `359811014`
and path `.github/workflows/l1-measured-evidence.yml`. If the ID is absent,
repeat acquisition and assessment under the updated adapter. The reader
does not contact GitHub or start a new scan.

The draft preserves one control finding, five image report references,
the application dependency audit reference and historical freshness.
It cannot establish current freshness, independent producer provenance,
job or attempt binding for an artifact, risk acceptance or closure. A
missing finding cannot become a closure through this command. A new
observation, independently confirmed authority and revision-bound action
records are required for an operational decision. No publication or
change to official state is part of this procedure.

## Compare two archived scan results

For a private review of control 010, select two successful assessments from the
same repository. Supply the older job as the comparison and the newer one as
the selected job. Keep the output private.

```sh
python3 -B scripts/axiom_runtime.py compare-measured-scans \
  --config "$AXIOM_RUNTIME_CONFIG" --subject "$OPERATOR_SUBJECT" \
  --repository-id "$REPOSITORY_ID" --job-id "$NEWER_MEASURED_JOB_ID" \
  --compare-measured-job-id "$OLDER_MEASURED_JOB_ID"
```

The local reader rechecks both histories, retained originals, main push facts
and operator access. It refuses repeated runs, missing times, overlapping or
reversed intervals, and incomplete evidence. Both snapshots must cover all
five image scans and the dependency audit. Inspect the job, digest, commit,
scope and historical freshness of each assessment separately.

| Relation | Earlier scan | Later scan |
| --- | --- | --- |
| `findings_to_zero` | Entries | Zero entries |
| `zero_to_findings` | Zero entries | Entries |
| `findings_in_both` | Entries | Entries |
| `zero_in_both` | Zero entries | Zero entries |

Counts refer to reported entries at control level. Scanners, inventories and
coverage may differ. The comparison cannot identify a particular vulnerability
as fixed or recurring, establish current freshness, close or reopen an action,
or grant any approval. It makes no provider request.

## Private scan review request

Use a fresh assessment with original streamed manifests. The separate
`prepare-measured-action` command requires configured GitHub SCM and
GitHub Actions read credentials for the same repository. It makes GET
requests and prints a private proposed review of DSCB-L1-REQ-010.

```sh
python3 -B scripts/axiom_runtime.py prepare-measured-action \
  --config "$AXIOM_RUNTIME_CONFIG" --subject "$OPERATOR_SUBJECT" \
  --repository-id "$REPOSITORY_ID" --job-id "$MEASURED_JOB_ID"
```

Check the complete returned `request`. Keep its `request_digest` in the
private review record. To compare it later, repeat the command with
`--expected-request-digest "$REVIEWED_DIGEST"`. Compare the newly returned
request with the reviewed content. A matching digest binds the request
bytes under canonical JSON. It confers no authority.

Version 2 of the private request identifies the control-level finding by
repository, domain, rule, finding type and resource. It retains the exact
GitHub path in the case. Only the fingerprint uses the lowercase repository
key after provider identity checks. Recreate any version 1 request and
review the complete new content. A version 1 digest will fail the recheck.

To compare another retained assessment for this finding, add
`--compare-measured-job-id "$PRIOR_MEASURED_JOB_ID"` to the command.
Supply a distinct successful assessment job in the same repository.
Repeat the same selection when checking the digest. The operator reads
the historical job, its evidence and its original inputs locally. Only the
current job can supply the fresh scan. Review `request.body.comparison`.

| Result | Meaning |
| --- | --- |
| `null` | No comparison was requested. |
| `same_delivery` | The two assessments match in producer context and measured content. Local job IDs can differ. |
| `different_run` | The same control has findings in a different measured push. This establishes no ordering or lifecycle transition. |
| `measured_action_delivery_conflict` | The same run has conflicting context or content. Stop and investigate both originals. No request is returned. |

The delivery key excludes local job IDs, retrieval time and result bytes.
The content digest covers the measured evidence binding, scan references,
assessment and counts. The request digest also binds the selected jobs.
These comparisons are private and read-only. They never add an occurrence,
authorize an action, close a finding or transfer a pilot decision.

The current main commit and the newest push of the measured workflow must
still identify the original first attempt. The runtime compares the retained
run, jobs and artifact catalog with the provider and checks all six manifest
times against the run interval and the provisional 24-hour policy. Missing
or changed observations stop preparation. A historical draft remains readable
with `prepare-measured-case`. The two provider observations bound the read
interval. They cannot guarantee that the provider remains unchanged later.

This review request leaves producer attestation, artifact job and attempt
binding, role assignment, personal consent, execution, closure and reopening
open. Never feed it into a pilot ledger. A clean measurement alone cannot
authorize closure. No consumer change or publication is part of this step.

## Concrete information needed for the next target

GitLab selection is explicitly deferred. If selected later, record the project
URL/native ID, instance and API/backend version,
SCM repository versus CI project identity, and required operations. Distinguish
read-only catalog/artifact access from a specifically authorized draft action.
Bind each actual qualification to source revision, target identity, credential
scope, command, original result and failure cases. Keep credential values and
private configuration outside this checkout; use the existing private runtime
configuration and `ProviderRegistry` / `CIRegistry` contracts.

The private VM is excluded. Qualify the selected GitHub paths and the isolated
Mac and Linux profiles independently of the later enterprise targets.

References: [canonical Goal](axiom-v2.1-goal-and-status.md),
[adapter contracts](axiom-v2-functional-architecture-acceptance.md),
[local operating profile](../guides/axiom-v2.1-local-operating-profile.md),
[measurement guide](../agents/axiom-v2.1-measurement.md).
