# AXIOM V2.1 streaming originals and measured assurance

This development candidate connects original custody, read-only acquisition,
measured assessment and quiesced recovery through the shared runtime. It follows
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
TLS/deadline/origin rules and drop credentials on redirects; their total deadline
is 300 seconds. GitHub artifact job/attempt provenance remains unavailable.
GitLab current-pipeline snapshot and native job-retry semantics remain explicit.
Provider observations, collection success and original signatures do not attest
scanner execution, tested checkout, replay, policy acceptance or production use.

## Assess all measured roles

The current measured profile is `ha-cpswms-l1-measured-v2`, scoped to the existing
ha-CPsWMS measured workflow contract. `selected_measured` requires exactly 94
roles; `container_verified` requires exactly 105, including five actual image
TARs. This explicit profile scope is separate from the provider-neutral runtime
and other shared domain-evaluation profiles.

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
Queued-work recovery and final production operating acceptance remain Goal work.

## Qualification boundary

Capacity, local wire, actual local TLS, signed HTTP, separate CLI workers,
full role/assurance joins and signed fresh recovery are individually recorded
against exact source revisions. Test provider data are explicit fixtures; they
are not live enterprise or hosted ha-CPsWMS evidence. Current required validation,
revision-bound reviews and signed package qualification precede a coherent
candidate delivery. No component result closes the full V2.1 Goal or provides
human source, release, risk or production approval. Production OSCAL remains separate.
