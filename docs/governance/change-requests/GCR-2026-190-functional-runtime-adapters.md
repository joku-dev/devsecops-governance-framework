# GCR-2026-190 — Functional V2 architecture and CI observation adapters

Date: 7 December 2026. Status: implementation candidate.

The maintainer resumed the V2 Goal with the 4 December clarification: preserve
business capabilities through modular common services and explicit SCM/CI
adapters. Historical command layouts, execution order and presentation bytes
are acceptance requirements only where a specific contract depends on them.

## Artifact classification

| Field | Value |
| --- | --- |
| Artifact type | Executable runtime/CI adapter logic, functional acceptance plan and guide |
| Target paths | `scripts/lib/axiom_runtime/`, native CLI, Control Center API/UI, tests and `docs/operations/` |
| Owner | AXIOM runtime development / repository maintainer |
| Source Document Intake required? | No; technical implementation instruction, no new normative source |
| Evidence contract impact | Additive internal CI-observation result and `inspect_ci` job; no change to accepted result/evidence schemas |
| Runtime governance impact | Report-only; provider status never grants compliance, Trust or blocking authority |
| Release impact | Additive runtime candidate; no baseline or released package modification |
| Validation | Pinned bootstrap/full validation, runtime/API tests, frontend build/tests, strict documentation and revision-bound reviews |

## Change and acceptance

The [functional acceptance map](../../operations/planning/axiom-v2-functional-architecture-acceptance.md)
maps all 22 areas to shared services, adapters, functional tests and open gaps.
It retains the 22/135/37/16 inventory and historical evidence, without rewriting
the old parity matrix or asserting complete V2 acceptance.

`CIRegistry` provides a provider-neutral observation port. The first implemented
backends are GitHub Actions and GitLab CI, selected by an explicit deployment
mapping independently of SCM identity. The runtime CLI/API enqueue the same
durable `inspect_ci` work and existing workers execute it. The Control Center
shows that operation and its result through the existing authenticated job view.

Acceptance includes positive workflows and wrong-project/run/revision/attempt,
unknown provider status, missing/unsupported backend, private credentials,
cancellation, revoked grants and stable error codes. A third synthetic backend
demonstrates functional connection through the same port. Provider wire fixtures
do not establish live target compatibility.

GitLab returns a current pipeline snapshot; attempt 1 is an explicit contract
convention, never a claim of numbered historical retry evidence. Artifact/job
collection and CI dispatch remain unsupported in this port. Full evaluator,
source lifecycle, operating and whole-Goal acceptance remain open as recorded
in the plan.

An oversized transport response previously lost its specific public error code
because `RuntimeFault` inherits `ValueError`. Preserve existing typed faults
before mapping transport/JSON failures; a regression case covers the distinction.

The Control Center application workflow uses the existing runtime lock and both
API/runtime import roots. Its older public-snapshot dependency set lacks JWT
support needed by the authenticated runtime tests; dependencies remain hash-pinned
and no test or gate is skipped to bypass that failure.

Repeat runtime qualification exposed a first-lock creation race on macOS during
parallel evidence writes. Exclusive creation elects one lock-file creator; other
writers open the persistent existing lock. Directory-relative access, no-follow,
private-file/link checks, encryption and atomic evidence publication remain in
force. Independent-store concurrency and unsafe-existing-lock tests cover this
correction; failed qualification evidence is retained separately.

Protected pilot fingerprints, source decisions, historical results and released
baselines are unchanged. Existing uncommitted backup work and user deletions in
the maintainer checkout are outside this isolated branch.

## V2.1 continuation — 8 December 2026

The maintainer explicitly requested one continued integration branch and the
product/feature identifier **AXIOM V2.1**. The
[central Goal and status](../../operations/planning/axiom-v2.1-goal-and-status.md)
records `AXIOM-V2.1-FUNCTIONAL-PARITY-001`, the controlling 4 December criteria,
source/branch/PR disposition and remaining work. It is implementation/planning
documentation, not a normative source or new released baseline. Current UI,
CLI help and application development metadata use V2.1 / `2.1.0-dev.0`.
Existing protocol versions, historical evidence and packages retain their
identities. Full validation and focused API/frontend/documentation checks are
required for this continuation; old passing receipts do not validate new bytes.
