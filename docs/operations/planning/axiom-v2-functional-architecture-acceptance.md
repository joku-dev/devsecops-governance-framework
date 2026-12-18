# AXIOM V2.1: functional architecture and acceptance

The [V2.1 Goal and current status](axiom-v2.1-goal-and-status.md) is the central
continuation entrypoint from 8 December 2026. The 4 December functional criteria
below remain binding; historical V2 evidence is retained with its original scope.

Technical continuation of `AXIOM-V2-FUNCTIONAL-PARITY-001`, consolidated on
7 December 2026 against runtime foundation `f421cb1f`. The maintainer's
4 December clarification governs this plan: equivalent business effects,
modular services and replaceable Git/SCM and CI adapters take priority over
reproducing historical V1 execution and presentation details.

This is an implementation and acceptance plan under
[GCR-2026-190](../../governance/change-requests/GCR-2026-190-functional-runtime-adapters.md).
It grants no source, baseline, Trust, blocking or operational approval.

## Acceptance unit and retained references

Each capability needs a mapping from its V1 responsibility to the shared V2
service, required adapter capability and positive/negative functional evidence.
One service may cover several old entrypoints. A retained file or an empty
adapter class does not establish an integrated capability.

The original inventory remains the search and reconciliation basis: 22 areas,
135 entrypoints, 37 CI definitions and 16 operating workflows. V1 reference
`6b557fefe295b58272d2271326576ca3a3687197`, the original 1,159-case inventory,
dated receipts and frozen consumer references remain available as evidence.
These counts do not require one replacement command or identical output for
each historical file. The old parity matrix and its historical statuses are not
rewritten by this consolidation.

Exact bytes remain required where integrity, signatures, source identity or a
consumed data contract depend on them. Other comparisons establish the same
decisions, findings, coverage, provenance, references and error behavior at the
agreed boundary. Rendering, internal call order and legacy CLI spelling require
exact matching only when an identified consumer contract needs it.

## Capability-to-service map

The area numbers refer to the [V1 catalogue](../guides/repository-function-catalog.md).
"Candidate" means an integrated implementation with focused tests available;
"retained" means existing tooling/data still exists but full shared-service
integration or acceptance is open. No whole area is declared verified here.
Test references below are under `tests/axiom_runtime/` unless stated otherwise.

| Area and required effect | V2 service and adapter boundary | Positive / negative evidence and remaining gap |
| --- | --- | --- |
| 01 Sources: preserve identifiers, version, original bytes and locators | `sources.import_source`, `SourceAdapter`, document adapter | `test_axiom_runtime_sources.py`: explicit IDs/locators and structured extension / invalid metadata, expansion and malformed results. Candidate; plain-text API admission currently lacks a matching document parser, and shared source review is open. |
| 02 Requirement changes and DCR: controlled proposals, differences and human decisions | Existing requirement/DCR tools; future source/review service above import adapters | Existing lifecycle tests remain usable; integrated candidate-to-delta-to-review positive and rejection paths still required. Retained. |
| 03 Lineage: preserve source and evidence references | `SourceImport`, evidence receipts and existing lineage projections | Source digest/locator and evidence binding tests / changed references and wrong subjects; end-to-end lineage projection across both services open. |
| 04 Control model: retain approved control semantics | Existing `model/controls` and common model loaders | Existing repo/model validators / invalid model fixtures; authenticated runtime model access and complete evaluation linkage open. Retained. |
| 05 DevSecOps evaluation: decisions, findings and explicit unassessed controls | `RuntimeApplication.evaluate` bridges `lib.portable.runtime`; other existing evaluators pending integration | `test_axiom_runtime_workflow.py`: real OPA pass and critical finding / wrong repository and changed bindings. Candidate for scoped portable L1 only; full/measured/release assessments open. |
| 06 Policy execution: same pinned rules and tools | Shared OPA execution, baseline/runtime digest binding | Workflow tests execute actual OPA / invalid context and baseline/runtime mismatch; remaining evaluator modes open. |
| 07 Architecture model: retain approved markers and baseline | Existing `architecture/`, loaders and schemas | Existing runtime-governance validator / invalid marker fixtures; model changes not part of this increment. Retained. |
| 08 Architecture assessment: all required gates and findings | Existing architecture evaluator; shared facade pending | Existing evaluator tests / gate failures; complete runtime facade and consumer comparison open. Retained. |
| 09 Collection: normalize provider observations without inventing evidence | `CIRegistry`, `CIAdapter`, evidence intake; separate SCM and CI mappings | `test_axiom_runtime_ci.py`: both providers and new-backend port / wrong run, attempt, project and revision. Run observations and bounded job/artifact acquisition feed encrypted archive/member receipts and real report-only OPA evaluation (`test_axiom_runtime_ci_artifacts.py`); hostile ZIP, redirect, digest and drift negatives covered. Hosted targets, full context/producer closure and scanner integration remain open. |
| 10 Baselines: consume approved immutable packages and release deliberately | Existing baseline admission and signed runtime packaging | `test_axiom_runtime_packaging.py` / changed payload, untrusted key and historical package rejection; baseline release authority remains separate. |
| 11 Result intake: correctly bound evidence, assessment and accepted projection | `EvidenceStore`, `RuntimeApplication`, future typed result-import adapters | `test_axiom_runtime_evidence.py`: encrypted immutable receipts / wrong subject and signature; accepted official result publication still open. |
| 12 History: retain immutable audit records and recovery | `RuntimeJobs`, stores and evidence receipts; deployment backup boundary | `test_axiom_runtime_jobs.py`: durable state/event seals / tampering and stale leases; complete backup/restore acceptance open. |
| 13 Trust: distinguish declared, observed and verified evidence | `EvidenceStore`, signature verifier and existing shared Trust rules | Evidence/crypto tests verify configured signatures / revoked or wrong key. CI status confers no Trust upgrade; full existing assurance integration open. |
| 14 Replay/attestations: investigate consistently without changing historical Trust | Existing replay/attestation tooling; common verifier facade pending | `test_axiom_legacy_attestation.py` and crypto tests / altered signatures; full shared replay and historical-context integration open. |
| 15 Collection failures: durable failure, cancellation and controlled retries | `RuntimeJobs` plus adapter error contracts | Jobs/CI tests: idempotency, cancellation and provider errors / lost effects and stale execution. Collection-specific retry/health reporting open. |
| 16 Proposals: exact approved candidate and verified draft PR/MR | `ProviderRegistry` over SCM adapters; Git transport stays a distinct capability | Provider/workflow tests: approved draft and read-back / changed plan, stale base and uncertain writes. Hosted-provider acceptance open. |
| 17 Status: authenticated shared results and readable findings | Runtime API and Control Center; existing public snapshot retained | API/frontend tests: scoped views / anonymous, cross-repository and CSRF rejection. Shared CI observation visible as job result; consolidated full-domain view open. |
| 18 Readiness: explicit supported capabilities and operating boundaries | Adapter capability declarations and existing readiness tools | CI tests reject missing/unsupported adapters / no implicit provider fallback. Whole-product readiness and target-version qualification open. |
| 19 Operations/security: same product on Mac/Linux, isolated service state | Native runtime, signed package and deployment adapters | Bootstrap/packaging tests / unsafe paths and unsigned bytes; managed service upgrade, recovery, real IdP and deployed PQ transport acceptance open. |
| 20 Review/validation: accountable decisions and reproducible checks | Existing review protocol, CI and runtime validation | Agent harness and mandatory repo checks / stale or incomplete review packets. Independent human approval stays separate. |
| 21 Findings/actions: durable review and remediation without authority transfer | Job approval mechanism; existing governance lifecycle pending facade | Jobs/workflow tests: separate approver / self-approval and revoked authority. Full findings/waiver/remediation workflow integration open. |
| 22 Documentation reconciliation: consistent necessary reports | Existing reconciliation tools and documentation build | Existing reconciliation/strict docs checks / stale projections. No general requirement to recreate old presentation bytes. Retained. |

## Explicit adapter contracts

| Boundary | Contract and capability | Current first backends / limits |
| --- | --- | --- |
| Git transport | Read exact revision/tree; propose commits through explicit credentials | Existing Git workspace tools; distinct from repository/PR API capabilities. Full runtime port remains open. |
| SCM | Repository identity, branch and draft proposal with independent read-back | GitHub/GitLab proposal adapters. Live target acceptance remains open. Bitbucket remains a follow-up based on actual target need. |
| CI | `CIAdapter.inspect` returns typed `CIObservation`; repository, run, attempt semantics and revision are bound | GitHub Actions specific run attempts; GitLab current pipeline snapshots (`attempt=1` convention). Explicit mapping permits a different SCM and CI provider. |
| CI artifacts/dispatch | Separate capabilities; fetching bytes must feed common evidence verification | `CIAdapter.catalog/download` connect GitHub/GitLab archives through the common ZIP verifier and `EvidenceStore`; `artifacts=true`, `dispatch=false`. GitHub artifact job/attempt binding remains unavailable; GitLab uses native job ID/current-snapshot semantics. Bamboo and hosted qualification remain open. |
| Source import | `SourceAdapter.parse` returns `ParsedSource`; common import enforces identity/provenance and candidate authority | Documents; trusted synthetic structured adapter demonstrates extension. Production OSCAL remains a separate assignment, preserving DSCB identities and source decisions. |

Providers are selected only by trusted deployment configuration. Requests cannot
select modules, endpoints or credentials. Unsupported capabilities fail explicitly.
A new CI backend connects through the port without provider branches in shared
job/evaluation logic; contract tests exercise this path.

## Ordered continuation

1. **Run observations:** close the missing CI adapter implementation and verify
   CLI/API -> durable job -> selected backend -> normalized result, including
   credential, wrong-subject, cancellation and failure cases. Keep hosted
   authentication/target qualification distinct from synthetic wire tests.
2. **Evidence and evaluation:** add bounded job/artifact retrieval feeding the
   shared evidence/verifier contract; integrate the existing full DevSecOps and
   architecture evaluators. Compare representative positive/negative domain
   outcomes with fixed V1/consumer inputs, including unassessed controls.
3. **Source/review lifecycle:** close plain-text source intake, bind original
   source metadata through extraction/delta/review and requirement lifecycle;
   retain format-independent contracts and explicit source decisions.
4. **Operations and delivery:** complete controlled backup/restore/update and
   isolated signed Mac/Linux installation, then qualify actual SCM/CI/IdP targets
   where authorized. Existing partial backup work is separate from this branch.
5. **Whole capability acceptance:** reconcile every inventory subject with its
   functional service/adapter/evidence, run the current mandatory validation,
   perform revision-bound reviews with Steward last and deliver reviewable PRs.
   Unimplemented business behavior stays open; historical suites are reused
   according to contract and risk, without blanket replay requirements.

## Current verification boundary

Run the pinned repository checks and the separate hash-locked runtime/API and
frontend tests on the final source. Retain the actual logs privately and report
their results in the PR. This plan itself is not a passing receipt or a new
completion percentage. No historical matrix entry is relabelled as verified.

## Shared domain and operating continuation

The current team increment adds `assess_evidence` with all selected existing V1
control evaluators (16 released L1 /46 current model controls) and four architecture
gates, explicit not-tested/inapplicable coverage and source/OPA/input binding.
Released-package and repository-model authority stay distinct. Specialized
measured-consumer normalization, complete producer/checkout closure and the whole
inventory are still open; gate execution does not prove individual architecture
requirements or whole compliance. See [GCR194](../../governance/change-requests/GCR-2026-194-v2.1-shared-domain-assessment.md).

Controlled single-host native snapshots now cover actual terminal runtime state,
encrypted evidence, closed references and fresh SQLite/PostgreSQL restoration;
external keys/configuration and session reauthentication are explicit. In-place
switch, update/production recovery and full operating acceptance stay open. See
[GCR195](../../governance/change-requests/GCR-2026-195-v2.1-controlled-runtime-snapshots.md).

These additions refine the service/evidence map. They do not retrospectively mark
all22 areas or all135/37/16 inventory entries accepted.
