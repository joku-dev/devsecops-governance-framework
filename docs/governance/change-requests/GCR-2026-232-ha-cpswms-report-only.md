# Governance Change Request

## Change ID

`GCR-2026-232`

## Decision And Scope

On 13 December 2026 the maintainer instructed "bitte auf report only umstellen"
after review of the expired `ha-CPsWMS` legacy blocking risk. This selects the
nonblocking consumer transition, outcome 2 in the Blocking Mode Alignment
runbook. It does not extend the `2026-12-12T22:59:59Z` deadline, retrospectively
pass failed validations, approve sources or readiness, grant waivers or accept
the complete AXIOM V2.1 Goal.

The consumer implementation is
[ha-CPsWMS PR #31](https://github.com/joku-dev/ha-CPsWMS/pull/31).
Its signed implementation commits are `c2720fb9311ed80e93273a8b9f41dfa8147c0295`
(mode), `889286e75a0e7fe4e851985892a1d93b91fa6133` (package pin), and
`693852ddaa046f7fa7e7682390b7a70b444ecb16` (verified OCI identity compatibility).
PR #31 merged normally after all required checks passed, producing main commit
`4d3f71493fbae013c53770b04b40502153e7f6ff`. Direct main readback confirms
the literal report-only settings in both DevSecOps workflows. PR qualification
run `49048131358` passes every measured-evidence job, including real HTTP/Neo4j
tests and the L1 coverage report; baseline run `49048131875`, supplemental
governance run `49048131418`, architecture run `49048131367` and application CI
run `49048131369` also pass. These are PR-context results, not central mainline
intake or approval of the remaining findings.
The L1 baseline caller explicitly passes `governance_mode: report-only` for
push, PR and manual triggers. The supplemental DevSecOps Governance workflow
fixes its effective mode to report-only, including manual dispatch. Architecture
and measured L1 evidence retain report-only behavior. Technical execution and
integrity failures remain failures; branch protection and required checks remain.

The central integration registry records `report-only`, `blocks_merge: false`,
`records_result: true`, and `requires_waiver_on_failure: false`. Its historical
evaluated commit and run ID remain unchanged: configuration is not a new
successful governance assessment. Readiness is regenerated without changing its
criteria, thresholds or approval entries.

## Historical Evidence

The complete former active registry is retained byte-for-byte in
[`2026-12-13-blocking-mode-transition.yaml`](../../operations/reference-runs/2026-12-13-blocking-mode-transition.yaml),
SHA-256 `f1edfd31cd558b1a0a7c6fd6994bbc5afe92470479cc90684a4af85f3ca574f4`.
The current registry has no applicable legacy blocking record. The original
GCR-2026-043, GCR-2026-050 and GCR-2026-057 and all result histories remain.
The archived record remains schema-valid, and the historical boundary test
still rejects blocking after midnight on 13 December in Europe/Berlin.
Returning to blocking requires current technical readiness, accountable
approval and a separate consumer change.

## Artifact Classification And Impact

| Field | Classification |
|---|---|
| Artifacts | Maintainer decision, consumer configuration, authoritative integration registration, historical risk record and derived projections |
| Owner | Repository Owner; action owner Governance Platform Lead |
| Source Document Intake | Not required; no new normative source or derivation |
| Evidence contracts / OPA / controls | Unchanged |
| Released baseline and tags | Unchanged; L1 remains `l1-baseline-v1.1.3` |
| Enforcement | Consumer findings become nonblocking through explicit authorization |
| Model assessment authority | `enforcement_change_authorized: false` remains fixed; projection is not authority |
| Release impact | No baseline release required |

## Validation And Delivery

Consumer qualification parses all six workflows and runs the exact unchanged
released gate at `ffad111c54726d244e5ab131342bac3890b369b4` with five explicitly
synthetic cases. Clean and finding report-only cases return 0; the same finding
under blocking returns 1; missing and invalid JSON inputs return 1. Findings
remain present in the generated gate record. These are local contract checks,
not actual consumer results or original measurement-skill validation.

The first PR qualification `49047118196` failed because the exact Debian PCRE2
pin `10.46-1~deb13u2` was no longer offered. The follow-up selects security update
`10.46-1~deb13u3` in the five consumer Dockerfiles, preserving other package pins,
base-image digests and required checks. That failure is retained, not waived.

Successor run `49047420975` built and scanned the images but exposed Docker's
containerd OCI-index identity format. The follow-up binds the engine ID through
hashed, size-checked archived OCI descriptors to the exact config and layers,
retaining tag, SBOM, scan and execution checks. All 22 local integrity tests pass,
including seven synthetic OCI cases. A replay of the retained real query image
verifies its index/manifest/config chain and 91 measured components; the replay's
missing subject was explicitly reconstructed locally and is not fresh producer
evidence. The existing central full-archive collector still requires a config
digest as image ID; current OCI-index producer IDs need a separate compatible
collector follow-up. This transition claims no fresh central Trust acceptance.

Central checks retain rejection of unapproved new blocking, incomplete and
expired records, orphaned records and the cutoff guard. Run the pinned bootstrap,
full validation, focused enforcement tests, strict documentation build and a
revision-bound review. Delivery requires verifying the actual consumer main
configuration; an open PR alone does not make the transition effective.
