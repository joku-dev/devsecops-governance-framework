# Native assurance proof receipts

The `verify_assurance_proof` job verifies an existing legacy Ed25519 attestation against server-resolved, immutable captured originals. It records a report-only proof receipt and a narrow physical-execution replay decision. It does not raise effective Trust above `integrity_verified`, approve a source or baseline, authorize blocking, or implement complete accepted-history/model replay. Assessment proof-reference joins and a dedicated submission UI are separate work.

## Inputs and reads

First complete `capture_ci_facts`, `capture_scm_source`, and `collect_ci` or `collect_ci_originals` jobs for the same repository/commit/run. Both selected originals must be members of the same captured archive. An arbitrary upload with identical bytes does not inherit capture authority.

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

## Signature, time and replay scope

The shared legacy primitive signs only `statement`. Its envelope `signed_at`, issuer and key labels are not signed. Actual verification binds the selected registry public key and its configured repository scope. Claimed signing time is retained separately and never authenticates historical signing time. Root eligibility uses the independently retained capture time and actual verification clock; unknown, out-of-scope or not-yet-valid roots cannot consume the first replay slot.

The physical ledger keys native repository and observed CI provider/instance/run/job/attempt/artifact identity plus the finite semantic role. Incomplete provider association remains `not_evaluated`. Invalid/untrusted proof remains `not_admitted` and cannot reserve a slot. Accepted first use is `new`; the same claim is `duplicate`; a different claim of that slot is `conflict`. First receipt/time remain stable across actors and capture aliases. This does not detect logical execution/digest reuse across different artifact IDs/roles or pre-ledger accepted history. `model_replay_key_unique` remains `not_evaluated`.

Proof row, first slot, and sealed publication event commit in the same live fenced SQL transaction. Original/registry/source-body authentication happens before that short fence. A SQL row alone is insufficient: reads validate its authenticated job publication witness and replay closure. A crash after publication but before generic job completion preserves the first proof for exact retry reconciliation. Whole coherent database rollback still needs an independent monotonic anchor.

Every retained proof job keeps its exact immutable input-parent and member closure, including queued, running, failed and cancelled jobs that have no proof row. Historical input validation compares the prepared custody binding without refreshing registry policy, helper identity, signature outcomes or verification time. The queue profile still requires its separately defined exact package-content identity.

## Schema and offline transition

Fresh state uses schema3, with the original six schema2 tables plus two encrypted proof/slot tables. Startup never upgrades schema2, adds tables to schema2, reseals old jobs, or repairs an incomplete schema3 layout. Old readers reject schema3.

Authenticated old terminal, queue, and package-update snapshots restore **as schema2**, using the original six-table manifest/digest and original history. Sessions remain excluded. For historical terminal/queue CLI restoration, `--snapshot-context-file` selects a bounded private external operator-intent file containing the exact schema2 context; the signed snapshot must match it exactly. It does not learn trusted intent from an unverified snapshot. Destination, keys and deployment configuration still come from current private configuration. Update restoration uses the existing signed update-checkpoint operator/closure path. Historical restore does not rerun today's roots/models or require the original actor's current grant.

`migrate_axiom_assurance_state.py --config … --subject …` (or `axiom_runtime.py migrate-assurance-state`) is only for unanchored terminal schema2 state. It validates complete historical closure, adds empty proof tables and changes the schema row transactionally while retaining original six-table data/keys. Anchored or pending state refuses intact and requires the controlled successor below. Unsupported development-content predecessors stay operable as schema2; they are not relabelled as verified installed packages.

For an operational upgrade, use the actual new verified installed B controller, an exact matching verified installed old A, the existing externally pinned package trust registry and the currently configured all-repository operator:

1. Run `package-update-schema-preview --subject … --request-file …` with local `source_root`, `target_root`, `trust_registry`, and `operation_key`. Retain its `preview_digest`. Preview opens existing state observationally and validates complete old2 graph/history plus exact state/key/deployment/config/package bindings.
2. Run `package-update-migrate-schema` with the same fields plus that `preview_digest`. Changed state, keys, grants, anchor or packages refuse. The immutable managed intent retains a versioned old2 migration receipt and exact prior anchor/inventory. A single SQL transaction creates schema3 and a fresh **blocked** package-update successor, preserving original job bodies and event prefixes. No old work is admitted or executed.
3. Complete the existing `package-update-capture`, signed fresh `package-update-verify-restore`, `package-update-activate`, and `package-update-admit` steps. Then explicitly `package-update-reprepare` selected old work with new keys/current grants and execute the genuine B handlers. Unknown remote outcomes remain held; old approvals are not renewed.

If interrupted, repeat the exact migration action with its retained preview digest and fields. Only its authenticated deterministic own intent/blocked receipts can reconcile. Pre-commit failure leaves schema2 and its old gate; post-commit retry recognizes the exact schema3 successor. It never accepts an orphan intent as a live gate or automatically unblocks work. Keep the original raw old checkpoint and qualification records separately: the successor binds restored authenticated state/anchor/inventory, not external checkpoint ciphertext bytes.

Qualification remains source/package/profile specific. Local fixtures and native PostgreSQL tests do not establish live human/IdP acceptance, production approval, or full O16/O17 completion.
