# AXIOM V2.1 originals, assurance and controlled recovery

This development candidate connects original custody, read-only acquisition,
measured/consolidated assessment and controlled recovery through the shared runtime.
The streaming-original and measured path follows
[GCR-2026-200](../../governance/change-requests/GCR-2026-200-v2.1-streaming-originals-and-measured-assurance.md).
The [central Goal](../planning/axiom-v2.1-goal-and-status.md) remains active.

## Configure explicit capacity

Add these operator-selected fields to the private runtime configuration. Adjust
capacity to the selected workload and available private state/scratch storage.
These are server settings, never request fields.

```json
{
  "originals": {
    "deployment_id": "isolated-v2-1",
    "key_id": "runtime-evidence-key-1",
    "quota_bytes": 34359738368,
    "max_original_bytes": 2281701376
  },
  "ci_streaming": {
    "max_archive_bytes": 2281701376,
    "max_expanded_bytes": 17179869184,
    "max_member_bytes": 2147483648,
    "max_members": 1024
  },
  "streaming_snapshot": {
    "max_bytes": 51539607552
  },
  "measured_small_byte_budget": 67108864
}
```

The original profile admits an object up to 2 GiB plus 128 MiB of archive
allowance. A container image member is capped at 2 GiB. ZIP aggregate expansion
has an independent explicit cap; a valid highly compressible image does not
increase the existing small-archive budget. Central directory bytes and actual
entry count are checked before ZIP metadata objects are constructed. Members
are streamed through CRC and SHA-256/SHA-512 checks without extraction.

Original quota covers original objects, receipts and reservations. Acquisition,
full original authentication and snapshot admission also use bounded private
scratch files; provision space for concurrent raw, encrypted and restored copies.
A streaming snapshot's payload is capped at 64 GiB minus 32 bytes, the single
GCM-message limit. Sessions and operator configuration/credentials/keys are
excluded. Existing byte-oriented evidence remains limited to 16 MiB per object;
legacy snapshots retain their explicit v2 contract and 64 MiB limit.

Original references are explicit `{ "profile": "axiom-original-stream-v1",
"id": "<32 hex>" }`. They are distinct from `axiom-evidence-v1` references.
Immutable receipt manifests use `axiom-original-receipt-v2`; new incomplete
reservations use the separate authenticated `axiom-original-reservation-v2` / AXQ2
format. Existing AXS1 stages and AXR2 receipts are not rewritten. AXQ1 reservations
remain readable; an old incomplete AXQ1 record without an authenticated actor/key
is not silently attributed to an operator or automatically deleted.

## Import and resume an original

The Control Center operation **Originaldatei aufnehmen** sends the selected
browser File directly, without Base64 or a whole-file JavaScript buffer. Keep
the displayed upload key if the connection is lost. **Gespeicherten Upload
fortsetzen** performs an authenticated lookup and explicit original selection.
A submission retry reuses its already prepared stage and key.

The local CLI opens an operator-selected regular file and submits the same
worker job. Run it in the installed runtime environment:

```bash
python scripts/axiom_runtime.py import-original --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001 --original-file /absolute/operator/subject.tar
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

The CLI subject is selected from private operator grants; it is not an interactive
OIDC login. HTTP uses the actual authenticated identity and browser CSRF boundary.
A stage is unpublished input. Only the durable worker publishes an original
receipt after full stream authentication and current actor/grant/operating-lease
checks under its live claim fence. Identical bytes in another receipt do not
inherit acquisition or producer authority.

For an upload which reached `finish` but whose response was lost:

```bash
python scripts/axiom_runtime.py recover-original --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001
python scripts/axiom_runtime.py import-original --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001 --staged-id '<selected recovered stage ID>'
```

The authenticated HTTP routes are `POST /api/runtime/v1/repositories/{id}/originals/stages`
with `application/octet-stream` and `Idempotency-Key`, followed by the ordinary
`import_original` job whose payload is exactly `{ "staged_facts": <returned object> }`.
The job uses the same key. `POST .../originals/stages/recover` accepts only
`{ "idempotency_key": "..." }` and returns the current actor's scoped finished
inputs. HTTP enforces actual bytes/quota and a 900-second total upload deadline.
A partial/disconnected upload is never an authoritative receipt.

## Reconcile a dead upload explicitly

Cancellation preserves finished input. Reusing an idempotency key does not promise
that multiple separate uploads become one stage. A service/process crash before
`finish` can leave an incomplete reservation. Recovery exposes the distinction;
no background cleanup discards unknown work.

First resolve/cancel affected queued or running jobs through the controlled job
workflow, then stop API and worker services. The following local operations
require exclusive host/database exclusion, all jobs terminal and current operator
grants. Active services, queued jobs, foreign actors/keys and incomplete schemas
are rejected. There is no HTTP filesystem/discard endpoint.

```bash
python scripts/axiom_runtime.py recover-original-attempts --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001
python scripts/axiom_runtime.py discard-original-attempt --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001 --attempt-id '<selected authenticated incomplete attempt>'
python scripts/axiom_runtime.py discard-original-stage --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key original-001 --staged-id '<selected finished unpublished stage>'
```

The selected reservation facts and exact scope are rechecked before deletion.
Persistent intent/completed audit receipts remain. Published originals and
historical jobs are retained. For CI/SCM acquisition slots, the internal key is
`original_custody.custody_key(job_id, slot)`; server-defined slots are
`provider-original`, `archive` and `member:<exact archive member>`. They remain
separate from the submitting request's key and never confer producer authority.

## Capture real provider context and archive originals

Use the existing explicit SCM/CI mappings, private read credentials, TLS and
redirect-origin configuration in the [platform guide](axiom-v2-runtime-platforms.md).
SCM and CI mapping alone does not prove that one checked out the other.

`capture-ci-facts` takes the same run/attempt/revision selector as `inspect-ci`.
It preserves native run fields, artifact metadata and capture time as a separate
original. Missing fields are not invented. Retrying after publication retains
the same observed bytes and time. A new observation requires a new job/key.

`capture-scm-source` accepts an immutable commit and repository path:

```bash
python scripts/axiom_runtime.py capture-scm-source --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --revision '<full immutable commit>' --source-path quality/traceability.json \
  --idempotency-key traceability-001
```

GitHub/GitLab read-only adapters check repository, exact commit, regular tree
entry and actual Git blob SHA-1/content hashes. This separate source port allows
up to 32 MiB without enlarging proposal mutation budgets. Response URLs and
branch aliases cannot select another endpoint or source revision.

`collect-ci-originals` uses run/attempt/revision plus catalog-selected job and
artifact IDs, like `collect-ci`. It retains the full verified archive and each
member through the common streaming store. Built-in streaming downloads retain
TLS and origin checks and drop credentials on redirects. The GitHub Actions
and GitLab CI adapters allow 300 seconds per streaming download by default.
For a slow link, an operator can set `"stream_timeout_seconds": 1200` in the
individual repository profile under `ci_integrations`. Use an integer from
1 through 1800. Omit the field for the default. An invalid value prevents use
of that mapping before provider access. Requests cannot select the timeout.

The same deadline covers all redirects, response headers and body reads
for one archive. It excludes catalog requests and local verification. Longer
downloads occupy a worker and temporary storage for longer. Retain the
existing byte quotas, review capacity and check cancellation on slow links.
The in-memory `collect-ci` path keeps its own deadline. Remove the optional
field before rolling back to a version that rejects unknown profile fields.

GitHub artifact job/attempt provenance remains unavailable.
GitLab current-pipeline snapshot and native job-retry semantics remain explicit.
Provider observations, collection success and original signatures do not attest
scanner execution, tested checkout, replay, policy acceptance or production use.

## Assess all measured roles

The current measured profile is `ha-cpswms-l1-measured-v2`, scoped to the existing
ha-CPsWMS measured workflow contract. `selected_measured` requires exactly 94
roles; `container_verified` requires exactly 105, including five actual image
TARs. This explicit profile scope is separate from the provider-neutral runtime
and other shared domain-evaluation profiles.

For DSCB-L1-REQ-009 the service checks `context.observed_at` on all five
image manifests. DSCB-L1-REQ-010 also checks the source dependency audit.
Supply a full date and time with seconds and a UTC designator (`Z`) or
numeric offset. The inclusive window is 24 hours before verification
through the verification instant. A future or expired time yields `fail`.
Otherwise a missing or invalid time yields `not_evaluated`. The complete
container profile rejects invalid or missing image times at admission.
The displayed time identifies the earliest failing scan, is absent for
unknown freshness, or names the oldest passing scan. A later action
requires a separate check of all six times against the run and current time.
The review preview requires the same timestamp format for run start, run
end and observation. Each manifest time must fall between run start and
end, inclusive. The run must have ended by the time of the check. Fractional
digits beyond microseconds count at each boundary. An invalid time stops
preparation before provider access. A valid preview grants no consent.

Prepare a small JSON request containing `profile`, `scope`,
`run_facts_job_id`, `source_job_id` and `originals`. The latter maps each exact
role to its storage-profile/ID reference. The traceability role must be the exact
SCM original at the observed source commit. An optional
`baseline_run_facts_job_id` refers to another actual captured observation.
The service resolves completed capture parents, archive/member relationships,
receipts and native artifact IDs itself. Client confidence, Trust, code, paths,
processing budgets and approvals are not accepted.

```bash
python scripts/axiom_runtime.py assess-measured --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key measured-001 --request-file /absolute/operator/measured-request.json
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

The Control Center exposes the same original-reference request file through
**Vollständige L1-Messbewertung**. The worker hashes the actual originals, executes
the shared V1 measured and assurance rules, and persists both 16 technical
control results and 16 assurance rows. Missing/incomplete results remain visible.
Image-only proof is projected only onto controls whose complete evidence set is
covered by that proof; mixed source/image controls retain their missing dimensions.
Generic receipt signatures, raw API results and execution logs do not become
independent scanner/producer attestation or replay proof. L1-013/014/016 runtime,
approval and operational gaps remain separate from this report-only result.

## Join staging originals to a native measured assessment

`assess_consolidated` uses the fixed profile
`ha-cpswms-l1-staging-consolidated-v1`. Select a **succeeded native
`assess_measured` job in the same registered repository**. Its original 16
technical results and 16 assurance rows are retained unchanged. A stored report,
a locally imported lookalike or a report's evidence ID cannot replace that job.

Acquire the thirteen staging originals through a consistent captured SCM bundle
or CI archive context. An SCM bundle uses one immutable evidence commit and the
prefix `deployment/staging/evidence/<bundle>/`. A CI bundle uses actual completed
`collect_ci_originals` or bounded legacy `collect_ci` capture parents, with the
same archive identity and member prefix. The producing CI run can differ from
the measured subject run: the approval and deployment receipt must identify the
measured subject. The service derives custody from those parents itself.
An `import_original` receipt alone does not establish this acquisition chain.

Capture the exact `deployment/staging/compose.yml` through `capture_scm_source`.
Selecting its deployed commit provides the explicit same-captured-commit fact;
capturing identical bytes at a later evidence commit leaves deployed-commit
membership `not_evaluated`. In either case its actual SHA-256 must match the
staging receipt. An image build-config digest and a runtime transport image ID
are different producer fields; literal equality is not a new admission rule.
Their equivalence needs separate evidence.

The request file has **exactly these four top-level fields**. Set `profile` in
this file. Replace every placeholder below with the reference returned by the
actual capture job; placeholder IDs are intentionally not submittable.

```json
{
  "profile": "ha-cpswms-l1-staging-consolidated-v1",
  "measured_job_id": "job_<actual 32-hex job ID>",
  "staging_originals": {
    "SHA256SUMS": {"profile": "axiom-original-stream-v1", "id": "<checksum original ID>"},
    "deployment-receipt.json": {"profile": "axiom-original-stream-v1", "id": "<deployment receipt original ID>"},
    "deployment-approval.json": {"profile": "axiom-original-stream-v1", "id": "<approval original ID>"},
    "checks.txt": {"profile": "axiom-original-stream-v1", "id": "<checks original ID>"},
    "capabilities.json": {"profile": "axiom-original-stream-v1", "id": "<application capabilities original ID>"},
    "query-api.log": {"profile": "axiom-original-stream-v1", "id": "<query log original ID>"},
    "neo4j.log": {"profile": "axiom-original-stream-v1", "id": "<database log original ID>"},
    "health.json": {"profile": "axiom-original-stream-v1", "id": "<health original ID>"},
    "health-after-api-restart.json": {"profile": "axiom-original-stream-v1", "id": "<restart health original ID>"},
    "health-after-recovery.json": {"profile": "axiom-original-stream-v1", "id": "<recovery health original ID>"},
    "health-during-db-outage.json": {"profile": "axiom-original-stream-v1", "id": "<outage original ID>"},
    "simulation-readiness.json": {"profile": "axiom-original-stream-v1", "id": "<simulation original ID>"},
    "what-if-zigbee.json": {"profile": "axiom-original-stream-v1", "id": "<scenario original ID>"}
  },
  "compose_original": {"profile": "axiom-original-stream-v1", "id": "<compose original ID>"}
}
```

Each reference contains only `profile` and its actual 32-lowercase-hex receipt
`id`. The thirteen staging roles may also use `axiom-evidence-v1` references
from the existing bounded CI collector. The compose reference is the streaming
SCM original. Distinct roles require distinct receipt references. Upload stage
IDs, local paths, archive URLs and client-supplied custody/Trust are not references.
Small streaming roles retain the 32 MiB cap; legacy evidence retains 16 MiB;
compose metadata is capped at 1 MiB. The trusted aggregate setting remains
`measured_small_byte_budget`.

```bash
python scripts/axiom_runtime.py assess-consolidated --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key consolidated-001 --request-file /absolute/operator/consolidated-request.json
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

The Control Center operation **L1-Bewertung mit Staging-Belegen** accepts the same
original-reference JSON file. HTTP uses the ordinary authenticated
`POST /api/runtime/v1/jobs` with `kind: "assess_consolidated"`, the registered
`repository_id`, this object as `payload`, and an `Idempotency-Key` header. The
worker rechecks current operator grants, lease, immutable parent/result/receipt
bindings, source/model/helper binding and actual original bytes. It authenticates
the complete measured-parent closure and each referenced staging archive before
publication. Preparation binds metadata without scanning the large parent bodies.

The result's `measured_result` preserves the parent;
`technical_consolidation.controls` and `control_assurance.controls` each contain
exactly 16 rows. Only L1-013/014/016 receive the staging supplement, and L1-016
remains partial. Technical consistency is separate from evidence assurance:
approver-name/basis text, health/check/log claims, compose declarations and receipt
signatures do not prove approver authority, actual target execution, scanner or
producer provenance, replay uniqueness, independent attestation or production use.
`evidence_source` distinguishes captured Git evidence from a CI producer context.
The assessment remains a report-only technical candidate, without official
compliance, risk acceptance, human governance acceptance or production approval.

The worker uses execution-time server time and rejects a staging bundle whose
claimed deployment finish is older than seven days. Upload/capture time does not
refresh it; no public `verified_at` or historical-mode field exists. The retained
19 September run `35428987714`, attempt 1, and its actual raw originals provide a
historical technical comparison. They are not current staging admission, a live
host check or authenticated human approval. A historical report cannot manufacture
an authenticated native 94-/105-role parent when its original capture chain is
unavailable. The [historical staging result](https://github.com/joku-dev/devsecops-governance-framework/blob/2b0954edda1e56f848c0e467d56141cc8f521cd0/status/staging-deployment-results/joku-dev__ha-CPsWMS/2026-09-19T08-06-52Z-run-35428987714.json)
and [measured result](https://github.com/joku-dev/devsecops-governance-framework/blob/2b0954edda1e56f848c0e467d56141cc8f521cd0/status/measured-l1-results/joku-dev__ha-CPsWMS/run-35428987714-attempt-1.json)
retain their original scope; no import rewrites their meaning or age.

## Capture and restore a complete quiesced state

Stop API/worker services and reconcile outstanding work first. Select
`--snapshot-profile stream-v1` on both existing `backup-runtime` and
`restore-runtime` CLI commands. Supply the external private snapshot destination,
separate backup key, trust registry, expected signing key ID, deployment ID,
snapshot ID and runtime revision as for the [existing operator contract](axiom-v2-runtime-platforms.md).
Backup also requires the local signing key. Neither HTTP nor a job can select
these paths or keys.

The profile is explicitly terminal-only: queued work and unfinished inputs are
rejected, not omitted. Complete signature/context/tag/hash/schema/reference
checks precede publication into a fresh SQLite/PostgreSQL destination. Schema
admission is read-only and cannot repair missing serialized rows. Historical
assessments, events and original references remain unchanged; restore does not
rerun current business models or restore login sessions. Operators reauthenticate.
Use the separate queue-checkpoint profile below when pending work must be
preserved. Final production operating acceptance remains separate.

## Preserve queued work with an explicit queue checkpoint

Select `--snapshot-profile queue-v1` for the separate
`axiom-runtime-queue-checkpoint-v1` contract. Its scope is **the same package,
one host, an available unchanged source and a fresh destination**, using the
configured SQLite or PostgreSQL backend. It retains pending jobs and unfinished
inputs under a persisted recovery gate. The terminal-only `stream-v1` and
`legacy-v2` profiles keep their existing contracts.

Stop source API and workers before capture and keep that source unchanged until
cutover completes. Provision the fresh target configuration, matching independent
runtime keys and original settings, separate raw 32-byte backup key, signing-key
trust and explicit capacity before restore. Use the same verified installed
package for capture, restore and resume; a matching `--runtime-revision` label
alone does not establish package identity. Keep snapshot/key/trust/configuration
paths private and absolute as in the
[operator snapshot contract](axiom-v2-runtime-platforms.md#capture-and-restore-a-controlled-native-snapshot).

```bash
python scripts/axiom_runtime.py backup-runtime --config /absolute/operator/source-runtime.json \
  --snapshot-profile queue-v1 --snapshot-file /absolute/operator/backups/queue-001.axq \
  --backup-key-file /absolute/operator/keys/backup.aes256 \
  --backup-trust-registry /absolute/operator/trust/backup-publishers.json \
  --backup-signing-key /absolute/operator/keys/backup-publisher.private.pem \
  --backup-signing-key-id backup-publisher-1 --deployment-id deployment-1 \
  --snapshot-id queue-001 --runtime-revision '<actual captured full 40-hex revision>'
python scripts/axiom_runtime.py restore-runtime --config /absolute/operator/fresh-runtime.json \
  --source-config /absolute/operator/source-runtime.json \
  --snapshot-profile queue-v1 --snapshot-file /absolute/operator/backups/queue-001.axq \
  --backup-key-file /absolute/operator/keys/backup.aes256 \
  --backup-trust-registry /absolute/operator/trust/backup-publishers.json \
  --backup-signing-key-id backup-publisher-1 --deployment-id deployment-1 \
  --snapshot-id queue-001 --runtime-revision '<same expected full 40-hex revision>'
```

On restore, `--config` selects the fresh destination; required `--source-config`
selects the still-available source. The controller derives the expected context
from that source configuration/state and the independently supplied identity
arguments, then checks the signed snapshot against it. Copying an envelope's
context into a request or substituting the target configuration for the source
cannot provide that check. A missing/changed source, different package, mismatched
context, untrusted signer or nonfresh destination is refused. No configuration,
credentials, keys or login sessions are recovered from the snapshot.

A successful restore is **blocked pending recovery**, not an instruction to start
workers. Run the following as a currently configured local operator with grants
for all configured repositories. These local recovery commands take exclusive
state/database leases, so stop target services while executing them. Keep source
services stopped too.

```bash
python scripts/axiom_runtime.py recovery-inventory --config /absolute/operator/fresh-runtime.json \
  --subject '<local operator>'
```

Read `checkpoint_id`, `inventory_digest`, job `recovery`/state, `pending_inputs`,
`held_job_ids` and `unknown_job_ids`. Browser job views expose blocked/held reasons;
cutover and pending-input disposal use the local operator commands. Sessions are
excluded and users reauthenticate against current identity/grants.

An interrupted unpublished input whose inventory entry requires reconciliation
can be explicitly discarded using its exact recorded scope:

```bash
python scripts/axiom_runtime.py recovery-discard-attempt --config /absolute/operator/fresh-runtime.json \
  --subject '<local operator>' --checkpoint-id '<inventory checkpoint_id>' \
  --inventory-digest '<current inventory_digest>' \
  --repository-id '<inventory repository_id>' --input-actor '<inventory actor>' \
  --idempotency-key '<inventory input idempotency_key>' --attempt-id '<inventory attempt_id>'
```

The recorded input actor is separate from the local operator subject. Selection
is exact; this command neither deletes published originals nor chooses a local
path. A nonterminal import still referring to the input must first be explicitly
cancelled through the existing authenticated job operation; then stop services
and reread inventory. Intent/completion audit evidence is retained. Every discard
changes the inventory, so obtain a fresh digest before the next decision.

After reconciling required inputs, inspect a fresh inventory and explicitly
resume the chosen checkpoint:

```bash
python scripts/axiom_runtime.py recovery-resume --config /absolute/operator/fresh-runtime.json \
  --source-config /absolute/operator/source-runtime.json --subject '<local operator>' \
  --checkpoint-id '<inventory checkpoint_id>' --inventory-digest '<current inventory_digest>'
```

If `unknown_job_ids` is nonempty, first investigate the actual possible external
effects; append `--reconcile-unknown-job-id '<exact job ID>'` once for **each**
unknown job when explicitly acknowledging that uncertainty. Expired claims can
be classified during resume, requiring another inventory read and decision. An
acknowledgement records uncertainty; it does not mark the operation successful,
prove that no external effect occurred or requeue it. Resume refuses unexpired claims; wait for
their recorded lease expiry and inspect the resulting status. Do not turn an
error into a generic retry/replay of remote mutations.

Resume rechecks the exact inventory, current grants, package, unchanged source
identity/state and complete original bodies under exclusive source/target fences.
It persistently retires the source for this particular target before admitting
the destination. Keep the retired source stopped. It cannot be reused as a
second writable runtime, and this is not an in-place migration or package upgrade.
If interrupted after source retirement, retry only this same target/context and
fresh inventory through the controlled resume path.

After admission, eligible retained read-only work can be claimed normally.
`outcome_unknown` remains held; retained mutating work requires a fresh independent
review and old approvals cannot authorize its execution. A restored
`record_source_review` stays held as an old human decision: a new decision uses
the ordinary separately authorized review workflow. Unclassified kinds remain
held. Check `resumable_job_ids`, `held_job_ids`, `unknown_job_ids` and review
requirements before restarting target services.

This single-host, source-available checkpoint provides no HA/NFS, host-loss
failover, independent rollback-age/whole-state replay protection or production
operating acceptance. An acknowledgement, restored session history, framework VM
or successful synthetic test does not supply those missing proofs.

## Qualification boundary

Capacity, local wire, actual local TLS, signed HTTP, separate CLI workers,
full role/assurance joins and signed fresh recovery are individually recorded
against exact source revisions. Test provider data are explicit fixtures; they
are not live enterprise or hosted ha-CPsWMS evidence. Current required validation,
revision-bound reviews and signed package qualification precede a coherent
candidate delivery. No component result closes the full V2.1 Goal or provides
human source, release, risk or production approval. Production OSCAL remains separate.


## Complete native reports and reviewed candidate files

Implementation qualification is pending for this successor to the f8e package.
The existing `prepare_proposal` job accepts an explicit native report request:

```json
{
  "evaluation_job_id": "<succeeded native measured or consolidated job ID>",
  "export_profile": "ha-cpswms-l1-native-report-v1"
}
```

Submit through the authenticated runtime jobs API or choose **Vollständiger nativer
L1-Bericht** under **Berichtsart** in the Control Center proposal form. Use the
registered source repository; it is also the destination repository. Do not send
a description, paths, report bytes, trust flags or a destination override. Existing
legacy proposals retain their `evaluation_job_id`/`description` contract.

A successful preparation retains the complete private `assessment.json` and
`report.md`. Download them from the job card or the authenticated
`GET /api/runtime/v1/jobs/{job_id}/artifacts/assessment.json` and
`.../artifacts/report.md` routes. These resolve only fixed stored artifacts in the
job's authorized repository. They are attachments with JSON/plain-text media
and no-store/nosniff headers. The derived report is not a new raw observation.
The JSON preserves the entire parent result; the readable report retains its
technical and assurance detail. Limits are17MiB JSON and32MiB text, subject to
quota; oversized reports fail without truncating the existing parent.

The stored provider plan contains exactly two separate public candidate files,
JSON and Markdown, under the configured candidate prefix. They expose a strict
redacted projection with all16 technical and16 assurance rows and commitments to
the private result. The public pair together must not exceed128KiB. Full internal
observations, logs, paths and private identity/custody details are excluded.
Native descriptions are fixed server text. No official/latest index is updated.

To publish, submit the existing `apply_proposal` for this preparation, open the
exact stored file/diff plan and obtain the existing independent reviewer approval.
The ordinary provider adapter creates/reconciles the draft with these exact bytes.
Preparation alone publishes nothing; a draft or merge does not create governance,
production, risk or blocking approval. Export time does not refresh evidence.
Historical stream/queue snapshots bind the stored report bytes and full native
parent graph; restoring them does not render a new report against current policy.
See [GCR-2026-204](../../governance/change-requests/GCR-2026-204-v2.1-native-assessment-report-candidates.md).

## Inspect architecture findings in the Control Center

In **Letzte Aufträge**, open **Architekturbefunde und Empfehlungen ansehen**
on a completed architecture assessment. Expand a finding to read its saved
recommendation, suggested action and required evidence types. The count
shows how many findings have a matching recommendation. **Keine Zuordnung**
marks a gap in the recorded result. The application uses the suggestions
saved with that gate and does not consult the current catalog.

The panel checks the selected repository, revision, submitted binding,
gate results and totals. If those disagree, return to the stored input and
assessment to investigate. The view is report-only. Required evidence
types do not establish that evidence was provided. Ownership, deadlines,
consent, execution, exceptions, closure and reopening require separate records.

## Switch repositories in the Control Center

Open **Verlauf öffnen** on a job to read its recorded events under
**Auftragsverlauf**. Check the job ID above the events. This lookup leaves
the current job list in place. The history is a snapshot. Open it again
to fetch subsequent events.

Changing **Repository** clears the current job history, evidence list and
unsent form data, including the selected file and recovered upload choices.
A stored upload stays in its original repository. Return to that repository
and enter its upload key to look it up again. A failed request in another
repository does not restore the previous view.

## General DevSecOps and architecture reports

The additive general profile uses the same native proposal lifecycle with a
completed general `assess_evidence` job. Choose **Vollständiger
DevSecOps-/Architekturbericht** in the Control Center. The native L1 measured
option continues to use the separate ha-CPsWMS profile above.

```json
{
  "evaluation_job_id": "job_<actual 32-hex general assessment job ID>",
  "export_profile": "governance-domain-native-report-v1"
}
```

Submit this as the exact `payload` of `prepare_proposal` through the authenticated
jobs endpoint with the registered repository and an idempotency key. A measured,
consolidated, failed or foreign-repository parent is not a general assessment.
The parent already determines domain and model profile; callers cannot select
or replace its result, model, input receipt, target branch, file paths or text.
The original general proposal request with `description` remains a separate
legacy interface.

The general assessment has an actual input receipt and recorded job result,
not a generated measured-assessment receipt. The export binds both, the prepared
input/model/OPA binding and any actual retained CI capture/archive/member graph.
Provider observation does not authenticate the producer. Declared inputs remain
`declared_input` with `unverified` evidence trust.

The named protected downloads remain `assessment.json` and `report.md` on the
completed proposal. JSON preserves the entire canonical parent result. The
private text retains all16 released or46 repository-model DevSecOps decisions,
or all four architecture gates with findings, remediation, evidence advice and
individual requirement inventory. `not_tested`, `not_applicable` and
`not_individually_assessed` retain their exact scope. A processed row or passing
gate does not mean full baseline compliance or human approval.

The public candidate files are a new strict projection of selected IDs,
statuses, counts and bound source/parent/input commitments. Complete private
messages, logs, owner details and paths remain in the protected report. Neither
public nor private generation supplies new assurance rows, freshness, producer
attestation, official latest eligibility or blocking authorization. Independent
review and the existing exact-byte draft publication path remain required.

Limits are unchanged: complete private JSON17MiB, private text32MiB and both
public files together128KiB, also subject to configured storage quota. A valid
large assessment may exceed this export profile's limits; it fails explicitly
rather than silently omitting rows or truncating detail. Historical download and
signed recovery preserve the retained parent/input/report/plan graph without
running today's model, OPA, formatter or source decision again.

[GCR-2026-205](../../governance/change-requests/GCR-2026-205-v2.1-general-domain-report-delivery.md)
and the [current Goal status](../planning/axiom-v2.1-goal-and-status.md) distinguish
implementation, actual qualification and outstanding acceptance.


## Gespeicherte native Bewertung im Control Center ansehen

Bei einem abgeschlossenen nativen Bericht **Bewertung ansehen** öffnen. Die
Ansicht verwendet genau den gespeicherten Bericht: alle16/46 Controlzeilen,
vier Architekturgates mit Maßnahmen und Hinweisen oder16 technische und16
Assurancebewertungen. Vollständige interne Details bleiben über die vorhandenen
Berichtsdownloads verfügbar. Die Repository-Leseberechtigung gilt auch hier.

Die Ansicht führt keine neue Bewertung oder Herkunftsprüfung aus. Deklarierte
Revisionen und fehlender CI-Kontext behalten ihre Bedeutung; ein gespeicherter
Messkontext bestätigt keinen getesteten Checkout. Die Prüfung umfasst gespeicherte
Parent-/Berichtsbindungen und abgeleitete Berichtsbytes. Große ursprüngliche
Nachweise werden dafür nicht erneut gehasht, Trust und Aktualität nicht erneuert.
Offizieller Ergebnisstand, Quellenentscheidung und fachliche Abnahme bleiben
separate Aussagen. Ein Sitzungs- oder Repositorywechsel verwirft die alte Ansicht.
[GCR-2026-206](../../governance/change-requests/GCR-2026-206-v2.1-native-result-view-consumer.md)
führt Vertrag und Grenzen. Dieser Leseweg schreibt keine öffentliche Statusdatei
und ersetzt die gesondert geregelte Ergebnisaufnahme nicht.

## Messlauf einer verknüpften Bewertung prüfen

Im geschützten Arbeitsbereich das Repository und den abgeschlossenen
Auftrag `assess_measured` mit Profil `ha-cpswms-l1-measured-joined-v3`
und verknüpften Nachweisen der Version 2 wählen. Mit Leserecht
**CI-Lauf und Checkout anzeigen** öffnen. Erst dann liest das Control
Center die gespeicherten CI- und SCM-Bezüge dieses Auftrags. Vergleiche
Laufnummer, Versuch und Quellrevision mit der Revision der Traceability-Datei.
Der Workflowname stammt aus dem Messprofil. Für die tatsächliche Ausführung,
die Signatur und den Trust gelten weiterhin die getrennten Nachweise.

Bei **Laufdetails nicht verfügbar** die Berechtigung und die beiden
Auftragsbezüge prüfen. Fehlende oder widersprüchliche Bezüge bleiben
offen. Weder der Vergleichslauf noch ein neuerer Lauf dienen als Ersatz.
Die Anzeige erneuert keine Prüfung und löst keine Aktion beim Anbieter aus.

## Quellenreview mit aktuellem GRQ-/DCR-Kontext prüfen

Bei einem abgeschlossenen separaten Quellenreview **Quellenprüfung ansehen**
öffnen. Die Ansicht zeigt für beide Originalversionen die exakte
Registerzuordnung und aktuelle heuristische GRQ-Vorschläge aus den Quellendeltas.
Bei einem darstellbaren registrierten Umfang erscheinen die zehn tatsächlichen
strukturellen DCR-Regeln. Andernfalls erscheint der konkrete Grund, warum diese
Prüfung nicht ausgeführt wurde. Detailtexte werden in dieser begrenzten Ansicht
vollständig unterdrückt; Regelzustände und Anzahl der Hinweise bleiben erhalten.
Den vollständigen DCR-Bericht liefert weiterhin die bestehende geregelte
Operatorstrecke. Die Repository-Leseberechtigung gilt auch hier.

Unter **Prüfergebnisse zu den Originalen** für Vorher oder Nachher eine
gespeicherte Bewertung auswählen. Die Auswahl umfasst die geladenen erfolgreichen
Report-only-Bewertungen desselben Repositorys mit geprüftem Bezug zu einem
Quellenmanifest. Erst die Auswahl lädt das einzelne Manifest. Der Browser prüft
es vollständig und zeigt die passenden Anforderungen, Regeln, Entscheidungen
und den Eingangsbeleg. Bei Architektur bleibt die Einzelbewertung offen.

Der Einstieg erfordert eine eindeutige bestätigte Registrierung mit identischer
Kennung, Version und SHA-256. Eine ähnliche Formulierung genügt nicht. Fehlende
Registrierung, fehlender Treffer und ein nicht prüfbarer Nachweis werden getrennt
angezeigt. Eine ältere Bewertung kann sich auf dasselbe Original beziehen.
Daraus folgt keine Wirkung des Reviews auf die damalige Entscheidung.
[Änderungsnachweis](../../governance/change-requests/GCR-2026-351-v2.1-source-results.md)

Dies ist eine vorübergehende Analyse mit dem aktuellen Modell und aktuellen
Extraktionsadapter. Ein erneuter Abruf kann nach Modelländerungen andere Hinweise
liefern. Gespeicherte Originale und Reviewempfehlung bleiben gesonderte Nachweise.
Ein fehlender sauberer Git-Prüfstand bleibt sichtbar; eine Paketrevision ersetzt
ihn nicht. Registermetadaten und ähnliche Anforderungen erteilen keine
Quellenfreigabe. Quellenentscheidung und semantische Prüfung bleiben offen;
formaler Quellenfall und GRQ-Aktivierung werden nicht ausgeführt.
[GCR-2026-207](../../governance/change-requests/GCR-2026-207-v2.1-source-case-support.md)
beschreibt tatsächliche Bindungen, Ressourcenlimits und den aktuellen Umfang.


## Ältere gespeicherte Vorschläge finden

Die Liste **Letzte Aufträge** zeigt weiterhin die letzten100 Aufträge. Für ältere
Berichte öffnen Sie im ausgewählten Repository **Gespeicherte Vorschläge suchen**.
**Weitere Vorschläge laden** holt weitere Bezüge; **Vorschlagssuche aktualisieren**
beginnt eine neue Suche und berücksichtigt inzwischen abgeschlossene Aufträge.
Ein Repository- oder Sitzungswechsel verwirft die vorherige Suche und Auswahl.

Die Treffer sind gespeicherte Vorschlagsbezüge mit noch ungeprüftem Berichtsinhalt.
Öffnen Sie einen Treffer mit **Vorschlag öffnen** und anschließend
**Bewertung ansehen**. Erst der bestehende Berichtsleser prüft den tatsächlich
gespeicherten Vertrag und zeigt seine vollständigen aufgezeichneten Entscheidungen.
Auch ältere allgemeine Vorschläge können gefunden werden; ein unpassender oder
beschädigter Bericht liefert eine ausdrückliche Fehlermeldung. Die benannten
Downloads prüfen ihre gespeicherten Berichtsbindungen ebenfalls.

Die Suche ist eine laufende Sicht ohne Vollständigkeits-, Gesamtzahl- oder
Latest-Zusage. Gespeicherte Zeiten erneuern keine Aktualität oder Herkunft.
Repository-Leserechte gelten bei jeder Seite und beim Öffnen. Weder Suche noch
Anzeige erteilen eine Freigabe oder nehmen zurückgehaltene Arbeit wieder auf.
[GCR-2026-208](../../governance/change-requests/GCR-2026-208-v2.1-retained-proposal-discovery.md)
beschreibt Bindungen, Grenzen und getrennte Qualifikationsumfänge.


## Record a manual native L1 result

After a completed general native DevSecOps report for `released-l1`, use the
Control Center operation **L1-Bewertungsbericht dauerhaft aufnehmen** with its
report job ID. The worker records the exact16 decisions and original overall
judgment. **Aufgenommene Bewertungen laden** reads the distinct authenticated
manual candidate history. An overall policy finding may coexist with16 passing
L1 controls. Working-model/architecture/measured/consolidated profiles are
explicitly outside this initial manual-intake profile.

```bash
python scripts/axiom_runtime.py intake-native-result --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key native-result-001 --report-job-id '<completed report job ID>'
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

Exact redelivery preserves the original record and creates a separate real local
attempt; a semantic conflict preserves the original and records disagreement.
Local recording does not establish producer provenance, official/latest status,
complete history, current freshness or governance approval. Use stream-v1 for
terminal-state backup; legacy-v2 refuses these jobs. Nonterminal native intake is
initially refused by queue-v1 and must finish or be resolved before that capture.
Current signed SQLite/PostgreSQL qualification is required before claiming restore
support for a delivered revision. See [GCR209](../../governance/change-requests/GCR-2026-209-v2.1-native-manual-result-intake.md).

For the separate portable collector, the explicit operator flag
`--installed-source-trust /absolute/operator/package-trust.json` selects verified
installed-package identity. Publication compatibility additionally requires an
actual data-only source checkout at the package revision and the full genuine Git
dependency closure. It does not make a declared source revision content proof or
configure a missing central integration. Default CLI/config behavior is retained.

## Record working-model and architecture results

Select **DevSecOps-Arbeitsmodell oder Architektur** for the intake operation and
supply the completed general report job ID. This explicit profile records all46
working-model control decisions, or four architecture gates with the selected
four/eleven requirement markers, remediation IDs and advice. The separate history
selection **DevSecOps-Arbeitsmodell und Architektur** displays those records.
Markers remain unassessed individually; an overall policy finding may coexist
with zero failed controls.

```bash
python scripts/axiom_runtime.py intake-native-result --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --subject '<local operator>' \
  --idempotency-key domain-result-001 --report-job-id '<completed report job ID>' \
  --intake-profile native-manual-domain-intake-v1
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

The existing history endpoint accepts
`?profile=native-manual-domain-intake-v1`. Omission retains the original16-result
history. Cursors from either profile cannot be reused in the other. The new
history retains its recorded catalog and source/model identity, not today's
working model. Use stream-v1 for qualified terminal-state recovery; the existing
legacy-v2/nonterminal queue-v1 restrictions remain. Manual recording does not
establish producer verification, freshness, official/latest status or approval.
Measured/consolidated intake remains separate. Current successor qualification
is still pending; see [GCR210](../../governance/change-requests/GCR-2026-210-v2.1-manual-domain-result-intake.md).
