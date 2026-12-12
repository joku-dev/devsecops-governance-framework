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
python3 scripts/manage_requirement_lifecycle.py decide --case-id RLC-EXAMPLE-MIGRATION --proposal-id RLC-EXAMPLE-MIGRATION-P0001 --disposition approve --classification new --decided-by jane.doe --decision-role governance-owner --rationale "Approved as a new requirement" --authorized-derivation documentation
python3 scripts/manage_requirement_lifecycle.py activate --case-id RLC-EXAMPLE-MIGRATION --effective-from 2026-10-09 --commit <commit>
python3 scripts/manage_requirement_lifecycle.py complete-migration --case-id RLC-EXAMPLE-MIGRATION --catalog-release requirement-catalog-v1 --effective-from 2026-10-09 --decision-ref docs/governance/change-requests/GCR-....md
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

The CLI records supplied human actor/role metadata; it does not authenticate
those strings or grant source ownership. Advisory analysis and synthetic tests
remain separate from actual source approval, owner decisions and confirmation
of derived policy/model equivalence. See
[GCR-2026-214](../../governance/change-requests/GCR-2026-214-v2.1-bound-requirement-activation.md).

## Initial migration

The first six cases cover DSCB, PRA, ARCH-TPL, ARCH-EA, ARCH-SA, and ARCH-PA in that order. They contain 867 analyzed proposals. They remain `migration_in_progress`; no bulk approval or authority switch is implied.
