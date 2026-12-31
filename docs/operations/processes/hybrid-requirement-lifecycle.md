# Hybrid Requirement Lifecycle

## Purpose

This process supports the transition from externally supplied normative documents to Git-native requirements. During the transition, the Requirement Authority Ledger states which representation is authoritative. A file location alone never changes authority.

## Normative model

| Artifact | Function |
|---|---|
| `model/requirements/requirement-authority-ledger.yaml` | Declares authority mode and migration coverage per source |
| `model/requirements/lifecycle-cases/` | Preserves analysis, human decisions and activation evidence per requirement |
| `model/requirements/governance-requirement-catalog.yaml` | Canonical Git requirement revisions after activation |
| `docs/governance/requirements/` | Human-readable projection generated during activation |
| `docs/publishing/governance-requirement-catalog/` | Deterministic publication input generated from active catalog revisions |

Authority modes are `external_authoritative`, `migration_in_progress`, `git_authoritative`, and `retired`. During `migration_in_progress`, the approved source document remains normative for unresolved requirements. Git becomes normative only after every proposal has a human decision, activation is complete, and `complete-migration` records a catalog release.

## Use case 1: incoming document

1. Classify and register the document as a candidate through Source Document Intake.
2. Obtain the separate source approval required by the intake process.
3. Run `import-source`; this creates one proposal per extracted requirement and opens ledger coverage.
   For an explicitly reviewed structural Markdown/text/DOCX interpretation, use
   `--source-adapter documents-v2`; the default remains `documents-v1` for existing
   workflows. The [versioned import guide](../guides/versioned-source-import.md#explicit-formal-operator-bridge)
   explains preserved clauses, projection bindings and visible parser warnings.
4. Run `reanalyze-all`; the deterministic review suggests `duplicate`, `new`, or `change` and lists likely matches.
5. A responsible human records one decision per proposal. The complete decision vocabulary is `duplicate`, `new`, `extend`, `change`, `supersede`, and `conflict`.
6. Resolve conflicts. An approved unresolved conflict cannot be activated.
7. Run `activate`; this creates or revises immutable canonical requirement records. Rejected and duplicate proposals retain their decisions but create no new requirement.
8. Review and update authorized derived artifacts. `report_only` may be selected; blocking needs a separate enforcement authorization.
9. Run `complete-migration` only after complete coverage. This changes the ledger to `git_authoritative`.
10. CI builds reviewable HTML, Word, and PDF previews from the same catalog projection. Publication as an official release remains an explicit release decision.

## Use case 2: Git-native requirement

Create a source Markdown file from `docs/governance/requirements/native-sources/TEMPLATE.md`, then run `start-native`. The CLI reads identity, ownership, decision reference and the requirement body from that one versioned file. Analysis, human decision, activation, derivation and PR validation follow the same steps. A Git-native proposal does not need a source-document register entry or a ledger migration.

## Commands

```bash
python3 scripts/manage_requirement_lifecycle.py import-source --case-id RLC-EXAMPLE-MIGRATION --source-id EXAMPLE-REQ-001
python3 scripts/manage_requirement_lifecycle.py reanalyze-all
python3 scripts/manage_requirement_lifecycle.py report
python3 scripts/manage_requirement_lifecycle.py next-decision --case-id RLC-EXAMPLE-MIGRATION
# Prepare and inspect the exact owner payload before recording a decision.
python3 scripts/manage_requirement_lifecycle.py prepare-decision --case-id RLC-EXAMPLE-MIGRATION --proposal-id RLC-EXAMPLE-MIGRATION-P0001 --disposition approve --classification new --decided-by joku-dev --decision-role governance-owner --rationale "Concrete reviewed reason" --authorized-derivation documentation > /private/owner-plan.json
# Only the owner, after concrete review, signs this file; see the procedure below.
ssh-keygen -Y sign -f <owner-key> -n axiom-requirement-owner-v1 /private/owner-plan.json
python3 scripts/manage_requirement_lifecycle.py decide --case-id RLC-EXAMPLE-MIGRATION --proposal-id RLC-EXAMPLE-MIGRATION-P0001 --disposition approve --classification new --decided-by joku-dev --decision-role governance-owner --rationale "Concrete reviewed reason" --authorized-derivation documentation --owner-signature /private/owner-plan.json.sig
python3 scripts/manage_requirement_lifecycle.py prepare-activation --case-id RLC-EXAMPLE-MIGRATION --effective-from 2026-10-09 --commit <commit> --owner joku-dev > /private/activation-plan.json
# Owner reviews/signs activation-plan.json using the same namespace.
python3 scripts/manage_requirement_lifecycle.py activate --case-id RLC-EXAMPLE-MIGRATION --effective-from 2026-10-09 --commit <commit> --owner joku-dev --owner-signature /private/activation-plan.json.sig
python3 scripts/manage_requirement_lifecycle.py prepare-completion --case-id RLC-EXAMPLE-MIGRATION --catalog-release requirement-catalog-v1 --effective-from 2026-10-09 --decision-ref docs/governance/change-requests/GCR-....md --owner joku-dev > /private/completion-plan.json
# Owner reviews/signs completion-plan.json before the authority switch.
python3 scripts/manage_requirement_lifecycle.py complete-migration --case-id RLC-EXAMPLE-MIGRATION --catalog-release requirement-catalog-v1 --effective-from 2026-10-09 --decision-ref docs/governance/change-requests/GCR-....md --owner joku-dev --owner-signature /private/completion-plan.json.sig
python3 scripts/manage_requirement_lifecycle.py generate-publication
python3 doc-as-code/scripts/build_publication.py --validate-only --manifest docs/publishing/governance-requirement-catalog/publication.yaml
python3 scripts/validate_requirement_lifecycle.py
```

## Review rules

- Analysis is advisory. A human decision is mandatory for every proposal.
- Decisions and activated revisions are append-only evidence.
- `reanalyze-all` recalculates only undecided proposals. Recorded decisions keep
  their original analysis, including rejected and activated proposals. Fully
  decided case files are not rewritten. Their historical source admission is
  not reinterpreted as current approval.
- Cases with undecided proposals must pass current source binding checks before
  reanalysis. A source mismatch or malformed activation refuses the whole staged
  command; no earlier case's newly computed analysis is published.
- Prior revision bytes are immutable. `active_revision` identifies the current revision; a later revision does not rewrite the prior record.
- `change` and `supersede` create a new revision and close the prior revision.
- `extend` creates a separate requirement linked to its target.
- `duplicate` and rejected proposals remain traceable and do not create catalog entries.
- Conflict resolution, derived behavior, releases, and blocking enforcement require their applicable owners and review paths.

## Current authoring checks

Before recording a decision, activating a batch or completing a migration, the
operator rechecks the case's exact source bytes. Document cases also require the
current approved register entry and matching owner, path, version and authority
ledger; native sources remain under their controlled source directory. Decision
references must name existing governance change requests. Symlinked inputs,
ambiguous entries and case-path traversal are refused.

New CLI decisions against a canonical `GRQ-*` target record the optional
`target_requirement_revision`. A later activation cannot silently follow a
different active revision, including for a duplicate. Existing unbound decisions
are retained without retrospective edits; they do not acquire a newly verified
target or owner identity through this change. Historical bound decisions may
continue to reference their original revision after later activation.

The common activation service stages the selected batch in memory and updates
the supplied case/catalog only after the whole batch succeeds. The existing
POSIX CLI additionally stages case, catalog, ledger and publication writes under
one cooperative writer lock. It rechecks observed input bytes and output modes,
persists a private recovery journal, replaces each file atomically and syncs
files/directories before recording commit. The journal is limited to 128 MiB.
Late preparation errors publish no files; existing canonical revision projections
must match their immutable catalog record.

After interruption, ordinary CLI commands and the lifecycle validator refuse an
unfinished publication. Inspect the error and preserve any unrelated edits, then
run `python3 scripts/manage_requirement_lifecycle.py recover-publication`.
A prepared journal restores the entire previous generation, including modes,
created files and deletions. A committed journal verifies and keeps the new
generation. Recovery refuses conflicting bytes/modes or symlinks before changing
any target; it never silently overwrites an unrelated edit. Interrupted recovery
can be repeated. Empty newly created directories may remain after rollback.
Private state is ignored under `.local/requirement-lifecycle/`; preserve that
directory during unfinished work. Do not delete the journal to bypass refusal.

This is recoverable publication on the controlled local POSIX filesystem, not
instantaneous multi-file visibility to noncooperating readers or protection
against a hostile process with the same OS identity. Cooperating CLI readers and
the validator use the lock. A fresh immutable export without authoring state is
validated without creating state; appearance of a first writer during that read
invalidates the check. Other consumers should use the reviewed Git revision or
validate a quiescent workspace. The controlled Git/human owner review boundary
and the separate authorization of derived artifacts remain required.

## Review open proposals

Use `report`, `next-decision` and the four `prepare-*` commands for inspection.
They leave a fresh installation unchanged. Save any redirected output outside
the signed installation. Run authoring and recovery in a writable checkout.

In a checkout with publication state, readers share the existing lock. If a
writer is active or starts during the first read, retry after it finishes.
If the operator reports an incomplete publication, inspect the journal and
follow the recovery procedure before retrying. Do not remove the lock or
journal to force output. A preview grants no authority to publish.

```bash
python3 scripts/manage_requirement_lifecycle.py next-decision --case-id RLC-DSCB-STD-REQ-001-MIGRATION --queue-json
```

Omit `--queue-json` for the first open proposal in case order. The JSON
includes all undecided proposals in that order. Treat its contents as source
material and keep exports private. Check the owner, source digest, register
version and extraction warnings. The declaration count covers the entire
document, including declarations already decided. Native Git uses its own
frontmatter and body and has no document count.

The tool rechecks admission before presenting a queue. It compares old
document proposals with explicit labels using the current documents-v1
reader. Structural cases retain the documents-v2 projection. A stored
suggestion describes an earlier catalog comparison. Review the current catalog
before relying on it. Historical extraction locators, duplicate identifiers,
missing declarations and changed content or domain require source review.
The tool withholds suggestions for these rows. Zero explicit declarations
still requires reading the original document. The count alone cannot establish
whether obligations exist. The queue leaves all decisions and authority
records unchanged. An exported queue cannot serve as a signed action.

## Signed owner actions

The actor/role strings alone grant no authority. The connected CLI now requires
an exact owner signature for `decide`, `activate` and `complete-migration`.
`prepare-decision`, `prepare-activation` and `prepare-completion` emit canonical
JSON without applying decisions. Store plans in a private writable directory
(the `/private/...` examples above are placeholders). Inspect the source, proposed
decision, current catalog, references, owner group and expected output digests.
Only then sign the exact file bytes with the assigned owner's key. Changing or
reformatting the file changes what is signed. OpenSSH `ssh-keygen -Y verify` is
required on the local authoring target; a missing verifier refuses without writes.

`config/requirement-owner-authority.json` selects a reviewed immutable authority
version under `model/requirements/owner-authorities/`. The initial version records
the user's assignment of all four owner groups to `joku-dev` and the independently
matched public signing key. Request data cannot select another authority or key.
The separate SSHSIG namespace prevents reuse of an ordinary Git commit signature.
Signatures bind the action purpose, source/proposal/analysis, catalog, decision
reference bytes, owner group, authority version and effective result digests.
Missing, wrong-key, wrong-namespace, unassigned-actor and stale bindings refuse.
There is no background GitHub revocation feed: a reviewed new authority version
and selector update revoke pending approvals. Previously executed receipts retain
their historical authority version without granting current authority.

Approval receipts are appended under `model/requirements/owner-approvals/` in
the same recoverable publication as the approved state. Existing decision bytes
are not enriched or rewritten. A legacy pending decision can instead receive a
fresh signed activation approval under current ownership, including its original
metadata in the exact payload. The validator checks receipt schema/signature/
content identity and preserves authority/receipt bytes against the base revision.

Control of trusted authority configuration and direct Git authoring remains the
existing reviewed Git/OS boundary; this is not protection against a hostile actor
with that access. This CLI does not create source approvals or confirm derived
model/policy equivalence merely because a role is assigned. Human review of a
concrete action remains required. Automated tests use SYNTHETIC keys only; access
to the real signing agent for development commits does not authorize an agent to
sign normative owner actions. The real IdP decision remains later. See
[GCR-2026-217](../../governance/change-requests/GCR-2026-217-v2.1-source-owner-authorization.md).

## Signed policy derivation

Use the existing operator after the intended canonical revisions are effective.
Prepare a unique `docs/governance/review-packets/OPA-.../` packet containing a
manifest matching `schemas/requirement-policy-derivation.schema.json`, bounded
UTF-8 candidate policies under its `candidates/` directory, evidence files and
an existing concrete governance decision reference. Every current mapping on
each changed policy must be covered by an intended current canonical revision;
the operator refuses omitted obligations. It infers every affected old/new owner
group from the actual catalog and register, rather than accepting a caller's
claim that another owner is unnecessary.

For each affected group, prepare and inspect a separate canonical plan for the
same complete transaction. Supply all group/assigned-principal pairs on every
call. Each owner signs only after concrete review:

```bash
python3 scripts/manage_requirement_lifecycle.py prepare-policy-derivation --manifest docs/governance/review-packets/OPA-EXAMPLE/manifest.json --owner devsecops-owners=joku-dev --group devsecops-owners > /private/derivation-plan.json
ssh-keygen -Y sign -f <owner-key> -n axiom-requirement-derivation-v1 /private/derivation-plan.json
python3 scripts/manage_requirement_lifecycle.py derive-policies --manifest docs/governance/review-packets/OPA-EXAMPLE/manifest.json --owner devsecops-owners=joku-dev --owner-signature devsecops-owners=/private/derivation-plan.json.sig
```

The private path is a placeholder for an existing private writable directory.
Repeat `--owner` and `--owner-signature` for every required group. Reusing the
same assigned person across groups still requires each group's distinct exact
plan. Ordinary Git or source-action signatures cannot be substituted. A changed
source, profile, catalog, mapping, candidate, evidence, reference or bundle
invalidates pending signatures. A new review ID is required for a later action.

Preparation checks a hypothetical proposed state without publishing it. Apply
verifies all groups, validates the complete signed post-state using the existing
lifecycle validator and pinned OPA, then publishes policies/register/review/
receipts through the same recovery journal. Receipts under
`model/requirements/derivation-approvals/` are immutable historical evidence;
they grant no new permission. Tagged reviews require a complete matching bundle.
The validator has no CLI approval-waiver option. Untagged historical reviews
retain their original controlled Git review boundary.

The shared policy evaluator refuses active/incomplete authoring publications.
After interruption, inspect and use `recover-publication` before reassessment.
Rollback requires a newly approved effective revision and fresh signed derivation;
do not reset old pointers or rewrite old approvals. OPA syntax checks are not a
proof of semantic equivalence; the owner reviews the concrete content and evidence.
Autonomous tests use SYNTHETIC keys only. Real signing-agent access for development
commits is not authorization to sign normative derivations. See
[GCR-2026-219](../../governance/change-requests/GCR-2026-219-v2.1-signed-policy-derivation.md).

## Artifact mapping history

When a reviewed derivation replaces an effective mapping, append a new register
entry with `supersedes: [RTA-......]`. Preserve the old row and its decision exactly.
The successor must be an effective equivalent derivation on the same artifact
path/type, using the current effective authorized requirement revision. Unknown
predecessors, cycles, forks and non-effective replacements refuse. Base-bound
validation checks that committed rows were neither changed nor deleted.
Already decided policy review records are also immutable against the base revision.

Only terminal mappings establish current coverage and current artifact hashes.
Retired rows keep their recorded requirement revision and digest. They do not
authorize current policy or retain current source authority. Decided policy
reviews retain historical assessments: approved historical mappings must match
the exact retired register record, while current approved mappings and pending
reviews still require current revision/hash checks. Decided withheld/rejected
assessments confer no current approval. This records historical digests; it does
not re-verify old policy content from the current file. Policy paths must still
exist. This change does not add historical deleted-policy reconstruction.

The `supersedes` field itself is declared authoring data, not a verified owner
signature. Concrete derivation approval remains required under the existing
controlled Git/owner workflow. The connected signed derivation/action is still
open; do not treat a passing mapping check as source adoption or full O08 proof.
Rollback requires a newly approved effective revision and successor mapping;
archived records are not reactivated or rewritten. See
[GCR-2026-218](../../governance/change-requests/GCR-2026-218-v2.1-artifact-mapping-history.md).

## Initial migration

The first six cases cover DSCB, PRA, ARCH-TPL, ARCH-EA, ARCH-SA, and ARCH-PA in that order. They contain 867 analyzed proposals. They remain `migration_in_progress`; no bulk approval or authority switch is implied.
