# AXIOM V2.1 runtime implementation boundary

Current continuation: [AXIOM V2.1 Goal and status](axiom-v2.1-goal-and-status.md).
The retained technical V2 names below identify historical implementation origins.

The [functional architecture and acceptance plan](axiom-v2-functional-architecture-acceptance.md)
consolidates the maintainer's 4 December clarification, the 22 capability areas,
adapter contracts and ordered remaining work. Its functional acceptance criteria
govern continuation; old output reproduction is required only by specific
consumer/integrity contracts. Historical evidence and inventories are retained.

This increment implements shared runtime services and the macOS/Linux deployment
entrypoints. The retained V2 integration candidate `874febe65a9a4a69d19a326eeb15fb0661d14067`
is a reference, not a wholesale merge or a newly qualified release. Existing
source intake, evaluation and Control Center components are reused selectively.

## Capability disposition

| Existing functional inventory | Target module and disposition |
| --- | --- |
| FP-01, FP-02 | Sources/requirements: import candidate sources; existing requirement lifecycle retains approval/activation authority. |
| FP-03 | Shared source/evidence references; lineage projections retained. |
| FP-04, FP-07 | Existing DevSecOps and architecture models retained; no normative edits. |
| FP-05, FP-06, FP-08 | Existing evaluators retained; runtime bridges the scoped portable L1 evaluator. Other assessment entrypoints remain existing CLI capabilities pending facade integration. |
| FP-09, FP-11, FP-12, FP-13 | Encrypted evidence intake, immutable receipts and subject context; imported claims remain unverified. |
| FP-10 | Released packages retained byte-for-byte; no new baseline release. |
| FP-14 | Existing replay/attestation tooling retained; new ML-DSA verification capability does not upgrade historical trust. |
| FP-15 | Durable jobs, idempotency, lease fencing and explicit unknown outcomes replace blind replay for central work. |
| FP-16 | Digest-bound approvals feed GitHub/GitLab draft-change adapters with independent read-back; hosted-provider acceptance remains open. |
| FP-17 | Existing snapshot journey retained; authenticated runtime workspace added. |
| FP-18, FP-19 | Native CLI, service deployment and health checks added; VM installation, restart and restore acceptance remain open. |
| FP-20 | Separate hash-locked runtime validation and portability CI; existing mandatory governance validators retained. |
| FP-21 | Job decisions/approvals are operational records; existing governance lifecycle keeps its normative authority. |
| FP-22 | Existing documentation reconciliation retained; no claim of byte-identical historical publications. |

## Current acceptance limits

Runtime source/evidence intake, durable state, repository ACL, OIDC/PKCE, encrypted
sessions, actual ML-DSA signatures and native startup have focused tests. PostgreSQL
tests use a dedicated database, never an existing application database. Configured
adapters create bounded candidate reports and draft PRs/MRs after separate approval.
Missing adapters fail explicitly. Stateful provider-wire tests and actual OPA
evaluation establish a kernel workflow, not hosted-provider acceptance.

Remaining work includes hosted-provider qualification, binding the
remaining evaluators/workflows, real signed-package installation, deployed PQ transport,
controlled upgrades/restore, full capability acceptance, VM end-to-end testing and
the required revision-bound specialist reviews with Repo Steward last. Full V2
completion is not claimed by this increment. A prepared CI file is not a hosted CI run.

The legacy Ed25519 verifier now uses a maintained crypto backend when installed,
retaining an OpenSSL fallback for existing installations. The macOS LibreSSL
incompatibility is resolved without changing effective Trust. Full pinned validation
completed with 1,159 tests and six explicit skips. Its first sandboxed attempt failed
at six prohibited loopback bindings and is retained separately. New
runtime tests live in `tests/axiom_runtime/` and use the explicit runtime lock so
the fingerprinted pilot bootstrap and validation dependency files remain unchanged.
Database schema 2 authenticates job/repository bindings, approvals, execution state
and event tails. Partial database substitutions and mutation requeue are rejected.
Detecting coherent replay of an entire older job history (or the whole database)
requires an independently anchored monotonic checkpoint; database-local seals
alone do not provide this protection. Backup and retention remain operational
recovery measures. Grants and evidence key revocation
are checked against current trusted configuration; identity-profile changes fail
closed until restart. Old schema-1 candidates require explicit migration.
The historical `l1/v1.1.2` package has two pre-existing checksum mismatches in its
example/reusable workflow files. Both files remain byte-identical to HEAD. This
is a release-integrity finding, not a result of the runtime changes. New runtime
packages admit the checksum-verified compatibility-registry baseline (`v1.1.3`)
and the explicitly pinned architecture baseline; unsupported historical packages
are excluded, and an explicit include cannot bypass admission. The historical
finding remains open for its own controlled disposition.
See [platform operations](../guides/axiom-v2-runtime-platforms.md) for native and
Ansible commands and verification boundaries.
