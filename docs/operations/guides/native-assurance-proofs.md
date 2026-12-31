# Native assurance proof receipts

The `verify_assurance_proof` job verifies an existing legacy Ed25519 attestation against server-resolved, immutable captured originals. It records a report-only proof receipt and a narrow physical-execution replay decision. The proof job alone stays at `integrity_verified`; it does not approve a source or baseline, authorize blocking, or establish complete model replay. The explicitly versioned joined assessment profiles additionally consume server-validated per-role proof and history references. They preserve the original technical result and old profile guards; only fully supported role prerequisites can derive higher Trust.

## Independent archive observations

For a new GitHub assessment or proof, the runtime compares the separately
captured run facts with the acquired ZIP. The selected ID and name must
identify an unexpired artifact. When present, the provider digest must
match the verified ZIP digest and the byte count must match the authenticated
archive receipt. The size of an extracted member cannot establish archive
size. Two different ZIP digests for one observed ID are contradictory.

A fresh use also checks applicable measured parents and proof archives,
including separately acquired producer signatures. A mismatch stops the
operation. Inspect both captures and repeat the acquisition for the correct
run if necessary. Missing optional facts stay unknown. A matching archive
does not establish producer identity. Historical restore continues to check
the recorded decision under its original contract.

## Inputs and reads

First complete `capture_ci_facts`, `capture_scm_source`, and `collect_ci` or `collect_ci_originals` jobs for the same repository/commit/run. Legacy attestation and subject originals must be members of the same captured archive. The producer-context profile instead selects a separately captured signed context archive, avoiding a signature/archive digest cycle. An arbitrary upload with identical bytes does not inherit capture authority.

A private request file contains only selectors:

```json
{
  "profile": "native-legacy-subject-proof-v1",
  "subject_kind": "vulnerability_scan_report",
  "run_facts_job_id": "job_00000000000000000000000000000001",
  "source_job_id": "job_00000000000000000000000000000002",
  "subject": {"profile": "axiom-original-stream-v1", "id": "00000000000000000000000000000003"},
  "attestation": {"profile": "axiom-original-stream-v1", "id": "00000000000000000000000000000004"}
}
```

These IDs illustrate shape only. Use actual completed capture receipts. Submit through `axiom_runtime.py verify-assurance-proof --config … --subject … --repository-id … --idempotency-key … --request-file …`, or authenticated `POST /api/runtime/v1/jobs`. The API accepts no caller-supplied checks, expected context, registry path, key, verifier, or Trust level.

The legacy profile supports `vulnerability_scan_report` (`security/vulnerability-scan.json`), `sbom_document` (`sbom.cyclonedx.json`), and `evaluated_artifact` (one selected captured member). The container profile additionally requires one of the finite existing service names and the exact `l1-image-<service>` archive. It preserves the existing producer's service/member-derived signed subject IDs. Scan signatures cover the selected scan bytes; SBOM signatures cover the selected SBOM bytes. Basic container subject-format admission does not claim complete image/build/execution validation.

Configured current viewers can read the public receipt at `/api/runtime/v1/repositories/<repository_id>/assurance-proofs/<proof_id>` and through ordinary job reads. Generic job results contain only the safe projection; raw signatures, root registries, verifier source and private prepared context remain outside public DTOs. Removing a reader's repository grant removes access. Historical publication does not grant current read authority.

## Streamed image limits

A container or producer proof for a supported service can hash a streamed
`image.tar` up to the smaller of 2 GiB and the configured original-store
limit. The archive must be named `l1-image-<service>`. Acquisition limits
still apply. Verification reads the image in chunks and checks its length
and digest. It does not unpack the image or renew freshness.

Ordinary subjects, including images from the in-memory evidence path,
remain capped at 256 MiB. Signature and document limits are unchanged.
If an earlier proof job failed with `assurance_proof_original_byte_limit`,
check the captured member, its storage profile and the configured limits.
Use a fresh job key with the same verified inputs after upgrading. Retain the
failed job and check the new proof receipt separately.

## Signature, time and replay scope

The shared legacy primitive signs only `statement`. Its envelope `signed_at`, issuer and key labels are not signed. Actual verification binds the selected registry public key and its configured repository scope. Claimed signing time is retained separately and never authenticates historical signing time. Root eligibility uses the independently retained capture time and actual verification clock; unknown, out-of-scope or not-yet-valid roots cannot consume the first replay slot.

The physical ledger keys native repository and observed CI provider/instance/run/job/attempt/artifact identity plus the finite semantic role. Incomplete provider association remains `not_evaluated`. Invalid/untrusted proof remains `not_admitted` and cannot reserve a slot. Accepted first use is `new`; the same claim is `duplicate`; a different claim of that slot is `conflict`. First receipt/time remain stable across actors and capture aliases. This does not detect logical execution/digest reuse across different artifact IDs/roles or pre-ledger accepted history. `model_replay_key_unique` remains `not_evaluated`.

Proof row, first slot, and sealed publication event commit in the same live fenced SQL transaction. Original/registry/source-body authentication happens before that short fence. A SQL row alone is insufficient: reads validate its authenticated job publication witness and replay closure. A crash after publication but before generic job completion preserves the first proof for exact retry reconciliation. Whole coherent database rollback still needs an independent monotonic anchor.

Every retained proof job keeps its exact immutable input-parent and member closure, including queued, running, failed and cancelled jobs that have no proof row. Historical input validation compares the prepared custody binding without refreshing registry policy, helper identity, signature outcomes or verification time. The queue profile still requires its separately defined exact package-content identity.

## Producer context and versioned physical claims

`native-producer-context-proof-v1` uses the full domain-separated producer statement. Issuer/key/issued time, exact native SCM/provider/workflow/run/job/attempt/source/tested-checkout/artifact identity and finite subject/assertion roles are signed. The expected consumed target comes from immutable SCM capture; a signed statement cannot choose its own expected context. The independently configured private authority resource supplies key and scope policy. Missing provider association or tested-checkout observation is labelled `signed_scoped_assertion` when justified by that policy, never renamed provider-observed. Signed issued time still does not establish independent signing-time authority. Current GitLab facts lack the required independently observed workflow identity; that path remains typed unavailable until an authenticated definition resource or provider observation genuinely supplies it.

Except for the two dependency SBOMs below, new producer submissions receive the server-only `axiom-native-producer-semantic-claim-v2` marker. Callers cannot select this marker, a root path or expected checks. The physical key independently includes the actual signed CI job ID. Its versioned claim compares execution meaning, including source/tested context, archive and subject digests, while preserving local capture references/times separately. Valid capture aliases and valid signer/date changes do not manufacture a different execution. First receipt/time and old slot ciphertext/digest remain unchanged. New v2 candidates can compare with an authenticated retained v1 first; missing/unsupported original closure refuses intact. Old v1 candidates retain their original full-context comparison and recorded outcomes.

A known producer physical conflict is refused as a fresh joined selector before history publication, even if the narrower unchanged raw V1 kernel reports idempotence. Historical joined entries retain their original interpretation. Physical slots are not model replay decisions.

### Prepare a measured GitHub upload

The optional [GCR-2026-335](../../governance/change-requests/GCR-2026-335-v2.1-github-producer.md)
adapter runs in a protected producer after the original upload job finishes
and while the same GitHub Actions run is in progress. It supports the
`.github/workflows/l1-measured-evidence.yml` push to `refs/heads/main`
on github.com. A PR, a tag or a historical run is ineligible. Use the
installed package's `scripts` directory on the trusted Python import path.

1. Independently authenticate the originating job, attempt, successful
   execution, actual checkout, full ref, upload ID and SHA-256. Record the
   subject digests from the actual output bytes before upload. A job name,
   a run-wide artifact listing or a file in the ZIP cannot establish this link.
   Keep the producer, signer and credentials outside consumer-controlled code.
2. Use a configured read-only `CIRegistry` and a private stream of the
   exact uploaded ZIP, positioned at byte zero. Set `ArchiveLimits` for the
   worker's disk and expansion budgets. Pin the Ed25519 public key independently.
   The signer must enforce the repository, workflow, job, issuer, key and role
   scope on each request. It receives bytes and returns a raw signature.
3. For the [complete measured run](../../governance/change-requests/GCR-2026-349-v2.1-producer-upload-set.md)
   supply one source upload and one image upload per service. Use a list
   of six tuples. Each contains the authenticated receipt, an open binary
   stream and a private copy of the pre-upload subject digests. Keep the
   streams open and the inputs unchanged until the call returns.

```python
from lib.axiom_runtime.github_producer import GitHubUpload, attest_run

# Each witness comes from the protected execution observer.
uploads = []
for witness in witnessed_uploads:
    receipt = GitHubUpload(
        repository_id=native_id, repository_path=owner_and_name, ref=full_ref,
        source_revision=source_sha, tested_revision=witness.checkout_sha,
        run_id=run_id, attempt=attempt, job_id=witness.job_id,
        artifact_id=witness.artifact_id, artifact_name=witness.upload_name,
        archive_sha256=witness.zip_digest_hex,
    )
    uploads.append((receipt, witness.uploaded_zip, witness.output_digests))
files = attest_run(
    registry, uploads, limits=limits, issuer=issuer, key_id=key_id,
    public_key=pinned_public_key, sign=authorized_signer.sign,
)
```

The adapter inspects one archive at a time and uses one common observation
of the run. All catalog reads must confirm all six originating jobs.
Each catalog read, including the final one, must also contain every selected
archive ID exactly once with its witnessed name, SHA-256, byte count and
unexpired status. If the adapter cannot confirm these fields, stop issuance
and reconcile the provider records with the witnessed uploads. This check
uses the existing reads and leaves ordinary diagnostic collection unchanged.
The signer receives its first request only after the last upload and all
statement inputs have passed. A signer failure or cancellation can leave
external signing activity. Reconcile that activity before retrying. No
partial file set is returned. The existing `attest_upload` entry point
checks only a single receipt and gives no run-wide completeness guarantee.

Publish the returned 17 files (19 with the optional audit pair) once in
a **separate artifact of the same run** outside the report workflow's
`l1-*` download pattern. This requires separate authorization. The adapter
performs no publication.

Use decimal strings for IDs and an integer for the attempt. Digests are lowercase
SHA-256 hex without a prefix. For `l1-source` supply both dependency SBOM filenames. To include the
audit, add both audit filenames and their digests. For each `l1-image-<service>` supply `image.tar`, `sbom.cyclonedx.json`
and `vulnerabilities.json`. The adapter requires the selected job ID exactly once
on each catalog read, with the expected name (`Source tests and SAST` or
`Image evidence (<service>)`), status `completed` and conclusion `success`.
An upload can exist even when a job failed. Missing or inconsistent success
evidence stops the request before signing. An adapter without this capability
cannot issue statements. Ordinary evidence collection remains available for
diagnosing failed jobs.

The adapter verifies the bounded ZIP, matching provider metadata, exact subject
set and returned signatures. The provider result alone cannot authenticate
which job uploaded the ZIP, the checkout, signing time or producer authority.

After completion, use the normal capture jobs for the run, SCM source and both
archives. Select each subject and its corresponding
`<artifact>-<member>.proof.json` in a producer proof request. The runtime
checks its own separately configured authority and original references.
Technical signature validity alone grants no Trust upgrade or blocking authority.

### Dependency audit for DSCB-L1-REQ-010

[GCR-2026-343](../../governance/change-requests/GCR-2026-343-v2.1-dependency-audit.md)
adds two optional source subjects. Upgrade the verifier and Control Center
together before enabling this producer extension. Existing two-SBOM uploads
continue to work. A separately managed issuer scope must explicitly allow
`scan_execution` and both subject kinds for this workflow and repository.

| Member of `l1-source` | Subject kind and signed ID |
|---|---|
| `dependency-audit.json` | `dependency_audit_report` |
| `dependency-audit.execution.json` | `dependency_audit_execution` |

Supply all four source digests in `produced_sha256`. Each audit file is
limited to 16 MiB. The report must contain a nonempty dependency list with
names, versions and vulnerability lists. Each finding needs an ID. The
execution record must declare `execution_ok: true`, the Python module
`pip_audit`, hash checking with pip disabled, JSON output to
`dependency-audit.json` and input `application-requirements.lock`.
The optional progress spinner may be disabled. Exit 0 requires no findings.
Exit 1 requires findings. The command records the declared operation. It
cannot independently establish tool identity, actual execution or complete
inventory coverage.

Create two producer proof jobs without a service. In the measured assessment
select both jobs under `producer_context_jobs` using the respective
`source/<member>` keys. The two subjects share the physical job and archive
and occupy distinct replay slots. The technical report keeps all six scan
references. When the audit pair is selected, the Trust calculation for 010
also requires its execution proof. A failed signature remains visible even
when the report signature passes. No approval or freshness follows from this
pair. A missing pair leaves both inputs in their previous document-only roles.

### Dependency SBOM replay

The server selects `axiom-native-producer-dependency-claim-v3` for exactly
`dependency-sbom-application.cyclonedx.json` and
`dependency-sbom-ci.cyclonedx.json` in a producer proof without a service.
It derives the member from verified archive custody. The signed subject
remains `sbom_document`. The archive and subject digests bind the bytes.
The filename is a local distinction between two roles in that archive.
It adds no producer assertion. The physical key and the compared claim
include the member. A changed claim for the same member still conflicts.

For a previous shared slot the runtime authenticates its first proof,
including retained originals, and checks that the slot and proof remain
unchanged at publication. The same member retains that first proof and
time. The other member can receive its own slot. A past conflict remains
part of history. Submit a fresh proof and use its job ID for the new join.
A repeat of an already published request returns the recorded outcome.
An unpublished v2 dependency request must be prepared again from the
original selectors with a fresh idempotency key.

New checkpoints declare the dependency capability. The current reader
accepts the previous capability set for previous records. Requests or
results using the new profile require that capability, including jobs
that have yet to publish a proof. Keep a compatible recovery point before
upgrading. See [GCR-2026-296](../../governance/change-requests/GCR-2026-296-v2.1-dependency-sbom-replay.md).

## Joined assessments and retained history

The catalogue exposes the explicit standalone, measured and consolidated profiles and their finite complete original-role maps. Proof/producer maps are sparse: missing proof remains explicit `not_evaluated`, with no synthetic default. Actual current repository authorization applies to both selector lookup and durable manual history. Public results preserve technical summaries, recorded policy diagnostics and raw/logical/combined replay separately. Private global replay can detect cross-repository reuse without publishing foreign rows, actors or original references.

`capture_assurance_history` accepts only configured source/revision selectors. The private server resolver authenticates the full signed Git/package inventory and retains its exact bytes/modes plus all native sealed jobs/events/results/manual records. Unreadable/partial records and opaque legacy context remain explicit gaps. Accepted diagnostic records stay in inventory even when they cannot reserve an eligible first slot. Recorded eligibility never changes retroactively with current root revocation.

Model replay uses the actual unchanged V1 aggregate groups and exact role contributions. Finite archive support binds supporting members to the genuine signed whole-archive digest; it does not transfer scan/build execution assertions to other roles. Composite assessment-input identities retain per-member custody separately and never supply CI-model replay or first-slot eligibility. The 105/119-input scope is not whole CI/producer/staging acceptance. Relevant unknown/opaque history cannot be pruned because Trust is low or proof is missing. The boundary is a complete declared immutable legacy cutoff plus a serialized native head, not live global Git consensus; active legacy writers still need a genuine bridge/cutover before unified-current-history claims.

Public joined report projections, manual records and complete history rows are bounded at 512KiB. Complete private exports have separate 24MiB JSON and 32MiB text bounds and remain subject to the installed profile’s effective EvidenceStore budget. History pages are size-aware, at most 20 complete rows and 5MiB: fewer large rows are returned with a cursor, never truncated role/check lists. Old manual protocols retain their original caps and interpretation. Plan2 is available only through the validated native report origin, with 512KiB/file and 2MiB total defense bounds; free proposal clients retain Plan1 / 128KiB. Actual separate reviewer approval, source-bound stored plans, current ACLs and provider readback still gate application. A report, proof or completed draft is no governance/release/production approval.

## Schema4 and explicit offline transition

The schema4 controller adds an authenticated history head and append-only history
entries to the original six schema2 tables and the two schema3 proof tables.
Startup neither upgrades state nor repairs an incomplete layout. The controller
version, installed package identity and requested destination schema must agree.

The previously delivered schema3 controller retains its original qualified
schema2-to-schema3 procedure. Its original package/source-bound results remain
historical. The schema4 controller refuses that target3 request before any state
mutation; using its old `migrate-assurance-state` entry point does not authorize an
intermediate schema3 migration. Use the explicit schema4 operation instead.

For **unanchored terminal** schema2 or schema3 state, stop the runtime and use the
verified schema4 installation's local operator command:

```sh
python scripts/axiom_runtime.py migrate-assurance-history-state \
  --config /absolute/private/runtime.json --subject configured-operator
```

This validates the complete original historical closure, preserves existing
rows/keys/history, and adds only the missing schema4 tables transactionally.
Pending work or a managed package anchor requires the controlled successor below.
It is not a successful operational upgrade merely because offline data can be
read: fresh schema4 preparation/admission and actual work are separate gates.

For **managed or queued** state, retain the exact installed old A (schema2 or3),
the verified installed new B (schema4), existing externally pinned package trust
registry and private current runtime configuration. The configured local operator
must cover every repository. A private0600 preview request contains:

```json
{
  "source_root": "/absolute/verified/installed-A",
  "target_root": "/absolute/verified/installed-B",
  "trust_registry": "/absolute/private/package-trust.json",
  "operation_key": "explicit-local-operation-key",
  "target_schema": 4
}
```

Run the new B controller's `package-update-schema-preview` with `--config`,
`--subject` and `--request-file`. Retain the returned `preview_digest`, exact A/B
package bindings, old state/inventory digests and source/target controller schemas.
Preview is observational: missing/unsafe state, lease or storage directories
refuse without initializing them. Changed state, keys, grants, anchor, installed
package or target schema invalidates the preview.

Then use `package-update-migrate-schema` with the same fields plus the retained
`preview_digest`. The action retains the old authenticated anchor/inventory in an
immutable migration receipt and creates an explicitly **blocked** schema4 package
successor in the same SQL transaction as the schema change. It does not resume old
work or renew old approvals. Repeat only the exact action for crash recovery:
pre-commit failures leave the original state; post-commit reconciliation must find
the exact sealed own successor and deterministic intent.

Complete the existing `package-update-capture`, signed fresh
`package-update-verify-restore`, `package-update-activate` and
`package-update-admit` sequence. Only then explicitly `package-update-reprepare`
selected old work using new idempotency keys/current authority, and execute B's
actual handlers. Preserve the original old checkpoint bytes, exact signed context
and restore provenance separately. The successor binds authenticated restored
state/anchor/inventory; it does not pretend to bind external checkpoint ciphertext.

The managed qualification harness requires an explicit
`--state-schema-transition=2-to-4` (or `3-to-4`) for a schema4 target. The original
`2-to-3` flag remains meaningful only with an actual verified schema3 target. No
Ansible startup action performs an automatic schema upgrade.

Authenticated old terminal, queue and update snapshots restore as their signed
schema2 or schema3 version with their exact old layout/context and complete
historical child closure. A restore does not rerun today's producer roots/models,
reload mutable current job state, require the original actor's current grant or
restore sessions. The separately configured fresh destination, keys and deployment
remain authoritative. Old readers reject new schema4 state.

Historical terminal/queue CLI restoration can use `--snapshot-context-file`: a
bounded private external operator-intent file containing the exact supported old
context. The signature must match that context exactly. The operator does not
learn trusted intent from an unverified snapshot. The current private
configuration independently selects the fresh destination, keys and deployment;
update checkpoints retain their existing dedicated operator/closure path.


Signed snapshots declare exact reader features. Current default is `(lineage, assurance-history, source-blocks-v2, producer-semantic-claim-v2)`. Only the explicitly supported historical tuples are admitted; unknown combinations/order refuse. Producer2 preparation requires its marker in every retained job state and every stored proof, including failed/cancelled/nonterminal work. Source2 keeps its independent marker and both graph-walk guards. Old snapshots retain their original schema/context and sessions remain excluded; features are not inferred from untrusted bodies or silently added to incoming contexts.

Qualification remains source/package/profile specific. Local SYN fixtures, pure component tests and native Mac PostgreSQL17.12 do not establish hosted CI-image equivalence, managed schema4 package acceptance, live operational roots, real human/IdP acceptance, full O16/O17 or whole-Goal completion.

The joined history view labels recorded policy checks as historical. Its finite
role/check tables use scoped native-table spacing; Carbon tables retain their
existing styling. Local HTTPS/OIDC synthetic browser evidence, actual backend
responses and visual checks remain distinct from real IdP, production and whole
journey acceptance. The generic public snapshot surface is a separate configured
resource; a native-only restored fixture does not fabricate that snapshot.

The schema4 PostgreSQL support step uses a separate fresh nonce, four explicit
databases and a role without superuser, database/role creation, replication or
RLS-bypass privileges. It refuses existing names before setup, retains exact
owner/claim/layout checks and requires all twelve accepted-history/Producer2
cases without skips. A final empty/zero-other-client check also runs after test
failure. The original fourteen physical-proof/successor checks retain their
separate resources. This workflow wiring is not evidence that the new hosted
step or a current installed package has executed.

Selected94 shares the ten image scan/SBOM proof-selector and resolver paths with
full105. It omits image archives, scanner-execution originals and the typed
manifest needed for full-container eligibility. Its inherited108-role view
preserves that boundary. Common implementation binding does not transfer the
full105/119 execution outcome or make missing producer prerequisites pass.
