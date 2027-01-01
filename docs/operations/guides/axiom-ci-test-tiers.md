# AXIOM CI test tiers

This proposal changes CI selection, not runtime behavior or release authority.
The reference for routine PRs is Ubuntu 24.04 x86_64 / Python 3.13. This is the
provisional reference requested for CI; it does not narrow supported platforms.

| Trigger or cumulative changed paths | Runtime/API matrix | Additional required operating checks |
|---|---|---|
| Every PR, including explanatory guides | One full reference; three compatibility smokes | Four native installation profiles; consumer-service smoke; existing artifact-adapter check |
| Runtime, state, worker, API, transactions, recovery, schemas, packaging, governance inputs | Same PR matrix | PostgreSQL, migration/recovery and signed native package update |
| Deployment, credentials, shared dependencies/workflows/helpers, unknown paths, deletions/renames, unavailable diff | Same PR matrix | All operating checks above, plus disposable VM deployment |
| Packaged UI only | Same PR matrix | Signed native package update |
| Nightly, manual full, release candidate | Four full Runtime/API combinations | All operating checks and installation profiles |

The four combinations remain Linux/macOS × Python 3.12/3.13. The historical
`native (ubuntu-latest, …)` context uses a pinned Ubuntu 24.04 runner; its name
is retained for compatibility. The other three PR combinations run all cases in
the real crypto/bootstrap classes, with minimum counts of 12 and 9 respectively.
Empty/partial discovery, failed imports, skips, expected failures and incomplete
execution fail the smoke. Full qualification runs the complete Runtime and API
suites on every combination. The four short native installations remain Ubuntu
24.04/26.04 × x86_64/ARM64.

Safety selection uses the entire PR base-to-checked-out-merge-source diff. An
older unresolved database or deployment change therefore remains relevant after
a later guide-only push. Both PR workflows have no outer path filter: releases,
status, generated content, agent contracts and unknown roots reach the selector.
Missing/ambiguous inputs broaden the operating gates or fail planning. A failed
PostgreSQL check remains blocking for affected PRs and all full/release runs.

For measured result intake, the full reference suite owns the diagnostic
and SQLite cases. On a direct routine PR the PostgreSQL job runs the two
additional cases for concurrent delivery and signed restore against fresh
databases. The full runtime job remains mandatory. Scheduled, manual and
release qualifications run the entire module again with PostgreSQL available.
Unexpected class counts or extra cases widen selection to the entire module.
Missing mandatory database methods, import errors, duplicate IDs, skips,
expected failures or incomplete execution in the selected suite fail the job.

To repeat this step in the disposable PostgreSQL environment prepared by
the workflow, run `python scripts/ci/axiom_test_plan.py measured-postgres`
from the checkout. The default is the full module. Only the exact value
`AXIOM_MEASURED_PR=true` selects the routine profile. Keep the workflow's
`PYTHONPATH`, `AXIOM_RUNTIME_TEST_OPA` and `AXIOM_STREAM_SNAPSHOT_TEST_CONFIG`.
Use dedicated empty test databases. The restore tests replace their contents.
See [GCR-2026-326](../../governance/change-requests/GCR-2026-326-v2.1-measured-postgres.md).

The PostgreSQL job uses the same pinned PostgreSQL 17 image twice. The main
service on port 5432 keeps normal maintenance for capture, restore, fencing,
proof and migration tests. The twelve schema4 history and producer cases
use a separate disposable service on loopback port 5433. After they pass,
three mapping guards check exclusive access, preservation of a foreign table
and refusal of an incorrect database comment or schema version. Missing,
skipped or failing cases and expected failures fail the job. The final
empty-database check still runs after a failure.
See [GCR-2026-313](../../governance/change-requests/GCR-2026-313-v2.1-schema4-mapping-guards.md).
Routine autovacuum
is disabled at initialization of that service because these tests require
exclusive database access even during cleanup. The step checks service identity,
maintenance and durability settings before provisioning. Every other backend
still causes refusal, including any background worker. Do not apply this
synthetic fixture setting to a persistent or operational database.
See [GCR-2026-261](../../governance/change-requests/GCR-2026-261-v2.1-schema4-service-isolation.md).

Platform breadth is a separate, explicit axis. Cumulative workflow/lock changes
do not permanently force four full suites on a long-lived PR. This version does
not implement automatic incremental matrix expansion or reuse earlier green
qualifications. A push's `before` SHA, an old job name, or unchanged paths cannot
establish that a platform-sensitive input was qualified. Trustworthy reuse would
need exact predecessor/PR identity, ancestry, declared input trees and a successful
source-bound full receipt; missing evidence must not silently authorize reuse.
Use the full entry for extra platform qualification and every release candidate.

`axiom-full-qualification.yml` provides the nightly entry at 02:23 UTC
and manual `full`/`release` modes. Scheduled and manual full-mode runs with no
explicit source select the immutable triggering commit (`github.sha`), not a
long-lived branch name. An explicitly supplied full-mode source is resolved
once. Release mode still requires an explicitly supplied exact 40-hex commit
and all candidate inputs before checkout; it never falls back to the event
commit. **Schedule activation requires this entry and both compatible reusable
workflows on the default branch.** A PR-only schedule does not activate it.

After those prerequisites, examples are:

```bash
gh workflow run axiom-full-qualification.yml --ref main \
  -f source_ref=<exact-40-hex-commit> -f qualification_mode=full
gh workflow run axiom-full-qualification.yml --ref main \
  -f source_ref=<exact-40-hex-commit> -f qualification_mode=release \
  -f candidate_artifact_id=<same-repository-artifact-id> \
  -f candidate_artifact_sha256=<sha256-of-candidate.tar.gz> \
  -f candidate_trust_registry=config/reviewed-rc-public-trust.json
```

The entry resolves source once and passes its exact SHA to both callees. Every
current-source test job checks and records its actual HEAD/tree separately from
`github.workflow_sha`; retained package A remains pinned to `59c51c8b…`.
The tested source must contain the compatible CI helper. Release mode additionally
requires an existing same-repository artifact, containing exactly one regular
`candidate.tar.gz`. Its actual bytes must match the requested SHA-256 and its
provider head metadata must name the exact selected commit. Unsupported build
contexts, including an artifact declared only against another head, refuse.

`candidate_trust_registry` names a reviewed, tracked JSON file under `config/` or
`model/`. Use the existing public trust registry fields (`schema_version: 1`,
`keys` with `key_id`, `public_key_path`, `public_key_sha512`, `not_before`,
`not_after` and optional `revoked`); in this portable source profile every public
key path is repository-relative and tracked. The CI controller verifies the Git
bytes and key pins and materializes absolute paths privately. Missing/stale
profiles fail in the planner. No publisher private key is requested, and roots
from a downloaded package/packet are never used. This change adds no real roots
or approvals; an operator must separately review the actual profile.

The existing read-only artifact job verifies the RC signature against those
source-controlled public roots and uploads the unchanged archive plus its bounded
binding to this same run. All four native installation profiles independently
reverify this packet and execute the existing installer/API/worker/systemd checks
against that supplied archive. The native qualifier also joins every source Git
blob/mode and every independent current web-build byte/mode before installation;
it never rebuilds or resigns a supplied RC. Source-mode test package generation
remains the default.

Release VM work waits for runtime completion to receive the same-run admitted
packet using the existing pinned download action and no extra API permissions.
Only retained A is test-built in this mode. The RC is the unchanged B input to the
existing checkpoint/fresh-PostgreSQL-restore/activation/admission/reprepare/health/
rollback qualification. Source-mode full/nightly runtime and VM work remains
parallel. This release-only dependency may increase elapsed qualification time;
no timing improvement is claimed for it.

Family/final gates require successful jobs and matching source, artifact ID,
SHA-256/SHA-512, release ID, trust-profile hash and run identity across actual
installation/update summaries. A digest-only binding, skipped/failed check or
foreign/unsigned/tampered archive cannot satisfy the release gate. Installation binding checks source/tree, expected and actual Ubuntu/architecture
and final operating checks separately in each of the four fixed matrix instances.
Matrix success requires all four successful instances. The family output carries
one representative candidate binding, not four individually archived receipts.
Technical
qualification still grants no human/production release authority. No current
external RC, approved publisher root, four-host RC installation or controlled RC
update was executed while preparing this proposal; local synthetic real-signature
component tests are separate from those required hosted executions.

The existing job/context names remain; `runtime-checks`, `vm-checks` and the full
entry's final gate require exact successful expected result sets. Required
failure, cancellation, missing or skipped work cannot produce success. Only
planned optional skips pass. Existing branch-protection contexts are preserved;
whether the new aggregate contexts are required server-side must be verified
before relying on them as merge gates. Fork PRs retain read-only permissions,
no inherited secrets and no `pull_request_target`. Cancelable native development
jobs and full qualifications use separate groups; full run IDs also protect
pending qualifications against replacement. No active run is canceled by this
proposal.

The user's historical comparison was 13 runner jobs, about 12 installation
minutes, 7h45 across four full suites, 107 PostgreSQL minutes (failed), 53 VM
minutes and 8 update minutes. These figures are historical, not remeasured here.
The proposal retains four runtime matrix jobs but changes three to smokes. It
adds two planners and two aggregate runner jobs: 17 jobs for a broad-risk PR,
16 for ordinary runtime changes, 15 for UI-only and 14 for explanatory guides;
the full entry adds two more runner jobs (19 total). Job count is not the saving.

Two completed PR observations used 17 jobs each. Times are h:mm:ss from the
GitHub job timestamps. Elapsed time spans the first start to the last finish.
Summed time includes parallel jobs. Neither includes earlier queue time.

| Runtime and VM runs | Four runtime jobs | All jobs summed | Elapsed | First passing smoke |
|---|---:|---:|---:|---:|
| [c727a656 runtime](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49451332490) / [VM](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49451332506) | 3:34:12 | 7:31:50 | 3:33:18 | 35 s |
| [419bb9df runtime](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49498601651) / [VM](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49498601653) | 3:34:32 | 7:55:48 | 3:33:55 | 34 s |

Both PostgreSQL jobs failed. The second deployment timed out. The original
four-suite estimate lacks a complete job timeline. These observations cannot
establish net savings. Preserve the deadlines, checks and required failures.

## Reading the disposable VM job

Search for `AXIOM_VM_PHASE` in the deployment step. Each JSON record identifies
the action number, operation and expected synthetic Git revision. Use the job's
checkout for the tested source identity. The controller measures monotonic
nanoseconds from the start of each playbook. An action includes its tasks.
Never sum the action duration with the nested task durations. Setup, assertions,
restore work between actions and follow-up jobs are outside those timers.
A start without a terminal record leaves the result and duration unknown.

Only selected task labels and fixed statuses cross the callback channel.
Console text, task arguments and results stay in private files on the runner.
The harness checks completed validation for all nine non-import plays, smoke
and receipt for activations, and a separate unchanged-service smoke on play 03.
Plays 01 and 06 must fail at activation, 08 at import, 09 at backup verification
and 11 at the schema guard. The first four require the corresponding recovery
and final refusal. Each negative play requires exit 2. Every play must release
the lock. A timeout, missing completion or unrelated error still fails the job.

### Independent test cases on the disposable runner

The integration controller requests `vm_disposable_test_workers: true` only for
its local Ansible fixture. Candidate validation still runs `./scripts/validate_all.sh`
on every non-import play. The environment flag `AXIOM_TEST_INDEPENDENT_CASES=1`
lets nine test modules distribute their cases over at most four worker processes
per module. The modules run one after another. Regular deployments, individual
named tests, debug and fail-fast runs use the standard serial path.

The selected modules cover functional coverage, blocking readiness, installed
lifecycle overviews, pilot publication, joined evidence history, portable intake,
requirement derivation, requirement journeys and the lifecycle operator. Each
case must work with fresh class fixtures, its own temporary state and no shared
writes. Keep tests that need a shared class lifecycle or process state outside
these modules. New modules run serially by default. Each worker loads one
discovered ID and must report exactly one success for it, including successful
cleanup. A skip, missing result, wrong ID, assertion, exception or lost worker
fails qualification. No result from another play or revision is reused.

To compare both paths on an isolated checkout with the pinned tools on PATH,
run `./scripts/validate_all.sh` and then
`AXIOM_TEST_INDEPENDENT_CASES=1 ./scripts/validate_all.sh`. Compare the discovered
IDs, outcomes and elapsed times. Use `python3 -m unittest discover -s tests -p
'test_disposable_cases.py'` to exercise the synthetic failure cases. Keep the
120-minute job limit and all activation, refusal, recovery and consumer checks.
For a serial rerun remove the fixture's opt-in and qualify that revision anew.

Run `python3 -m unittest discover -s tests -p 'test_vm*.py'` for local checks.
Use the disposable Ubuntu workflow for deployment. Never run this deployment
on the workstation or a persistent VM.
