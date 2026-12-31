# AXIOM V2.1 controlled package updates

Implementation candidate GCR-2026-211. This guide describes the candidate
protocol; qualification and operating acceptance remain separate. Use the
revision-bound Goal/status record for actual completed checks.

## Packages and retained work

A package update has two genuinely distinct signed releases, A and B. Use the
existing native Ansible runtime role and its public trust registry. Verify both
archives and retain the actual source/target release IDs. Do not relabel an
archive, substitute a checkout for installed code or infer compatibility from
the database schema number.

The operator stages B without switching running services, then stops the managed
API and worker for the exclusive local update operations. The B controller reads
A's state, creates an immutable intent and blocks execution through the existing
authenticated recovery frontier. A cannot understand this new frontier and must
refuse startup. The controller produces a signed encrypted checkpoint of the
blocked state and proves restoration in a fresh verification destination. This
is explicitly B-produced capture of A-state; ordinary queue-v1 recovery retains
its same-package requirement.

After the existing installer switches the verified code/environment/configuration,
it records activation through the actual installed B controller before starting
the services. B may serve the update controls while execution remains blocked.
A separate current operator admits new work. Failure after the frontier is
published leaves services stopped with the retained state and B recovery path;
there is no schema-only automatic downgrade to A.

## Interrupted replacement receipt

If the operator process exits between submitting the replacement and linking
its receipt, retry the same reprepare request with the original idempotency
key. The operator must still be authorized. A single complete, authenticated
temporary receipt for that exact link can be published after the stored body
and job are verified. No second job is needed. Inspect the replacement's
terminal state and read back its result. A successful worker process exit
alone does not establish that the job succeeded.

For `package_update_replacement_temporary_invalid`, preserve the private state
and investigate the receipt directory and update identity before recovery.
Do not delete temporary files, launch an incompatible predecessor, or use a
new key to bypass the refusal. Already published links do not authorize
cleanup of an unrelated temporary file. See [GCR-350](../../governance/change-requests/GCR-2026-350-v2.1-replacement-link-recovery.md).

## Local operator interface

For a required [offline transition to schema4](native-assurance-proofs.md#schema4-and-explicit-offline-transition), use `package-update-schema-preview`, bind the reviewed `preview_digest` to `package-update-migrate-schema` and follow the blocked successor procedure. This is a separate entry path from an ordinary plan. Never migrate as a generic retry.

The existing `scripts/axiom_runtime.py` command supports these ordinary actions.

| Action | Required private request fields |
| --- | --- |
| `package-update-plan` | `source_root`, `target_root`, `trust_registry`, `operation_key` |
| `package-update-capture` | `update_id`, `destination`, `encryption_key_base64`, `key_id`, `private_key_path`, `trust_registry` |
| `package-update-verify-restore` | `update_id`, `bundle_path`, `verification_config`, `encryption_key_base64`, `trust_registry` |
| `package-update-activate` | `update_id` |
| `package-update-admit` | `update_id` |
| `package-update-status` | optional `update_id`, `limit`, `cursor` |
| `package-update-reprepare` | `update_id`, `old_job_id`, `idempotency_key`; optional ID-only `selection` |
| `package-update-abort` | `update_id` |

Supply the existing private `--config`, a current configured `--subject` and an
absolute `--request-file`. The request must be a private regular file, bounded to
1 MiB, with duplicate JSON keys rejected. Follow the existing ACL-aware private
configuration ownership rules. The controller derives the normalized actor from
the trusted current configuration; request JSON cannot set actor, configuration
or action. Keep encryption keys, signing paths and configuration files on the
operator host. They are never Web API request fields.

The private critical configuration commitment covers state/database, Original
options, stable repository identities and identity issuer; current grants are
rechecked instead of frozen. Before admission, retained repository documents
still match the exact inventory. A later same-identity repository rename uses
current bindings; it does not authorize identity replacement or silent state
reconfiguration. Update records derive authority from their authenticated exact
managed slot, not from an arbitrary evidence metadata label.

An optional replacement selection contains at most128 objects with `source_kind`
(`job`, `evidence` or `original`), `source_id`, `target_id` and, for an original,
its existing evidence/original profile. It selects a fresh dependency rather
than importing a prepared binding. The kernel authenticates the old dependency
and current same-repository B input. A retained evaluation tied to A's source
context requires an explicitly revised input; changing its context silently is
not a valid replacement.

### Repeated installation checks

The worker reads the installed manifest on each package identity check.
When its bytes are identical, the process can reuse the validated file
list from its most recent manifest. It still checks the actual package
files, sidecars and loaded code. A new process starts with an empty cache.
No operator action is needed to refresh it.

Keep verifying the signature with the external trust registry. Treat
manifest or file mismatches as integrity failures. Restarting a worker
does not authorize a different installation or an older checkpoint.

### Producer proof history

The status reader accepts a stored `claim_profile` on prepared producer
context proofs with both server bindings. It includes the marker in the
source payload digest. Older proofs without a marker remain readable.
Unknown markers and markers on legacy or container proofs are rejected.
The status page and replacement request omit the marker. When queued work
is prepared again, the target runtime derives the applicable claim profile
from the newly resolved inputs. Terminal proofs remain historical.

## Control Center

An installation-wide operator may read bounded status pages through
`GET /api/runtime/v1/package-updates`. Every registered repository requires
operator access, including repositories omitted from an identity's visible list.
The response contains package IDs, phase, checkpoint/restore commitments and
bounded work IDs/dispositions. It contains no private payloads or host paths.

The Control Center asks the operator to confirm the displayed update ID before
`POST /package-updates/{update_id}/admit`. `POST /package-updates/{update_id}/reprepare`
accepts an old job ID and optional dependency selection, with a new
`Idempotency-Key`. Browser writes retain session and CSRF checks. Current grants
are rechecked before effects. Delayed responses from a replaced session must not
populate the new view or log out its new identity.

| Work disposition | Operator meaning |
| --- | --- |
| `retained_history` | Preserve the terminal historical record; do not rerun it |
| `held_unknown` | Preserve uncertain effects for human investigation |
| `refused` | Preserve active claims; no automatic replay |
| `reprepare` | Prepare a new request under B's current bindings |
| `fresh_capture` | Prepare an actual fresh provider read |
| `input_revision` | Supply an explicitly revised applicable input |
| `restage_required` | Reauthenticate a complete retained stage for the same current owner using a new key |

A replacement receives a new job ID and current preparation. Existing actors,
approvals, claims and idempotency keys are not execution authority for B. A new
mutating plan requires the ordinary independent reviewer. Partial or unauthenticated
stages remain opaque retained inventory and never become verified plaintext.
A successful update is neither a governance release decision nor whole-Goal
acceptance. Production OSCAL remains a separate follow-up.
