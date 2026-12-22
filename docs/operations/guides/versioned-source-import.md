# AXIOM V2.1 — versioned source import

Submit source bytes through the existing runtime, API or Control Center intake.
New Markdown, text and DOCX jobs record `documents-v2` during server preparation.
PDF records `documents-v1`; this change does not add PDF layout reconstruction
or OCR. No new caller-supplied module name, parser flag or filesystem path is
needed. A declared source path describes the admitted bytes and is never opened.

### PDF intake failures

The worker needs the optional parser pinned in
`requirements-source-document-intake.lock`. If a new intake job fails with
`source_pdf_parser_unavailable`, install this profile in the worker's Python
environment, restart the worker and submit a new job. For
`source_extraction_failed`, check whether the input can be read, including
whether a PDF is encrypted or malformed. Preserve the original and handle any
replacement through the normal source review process. Both failures occur
before an original receipt is issued. Previously recorded errors stay unchanged.

An unreadable page in an otherwise accepted PDF may instead produce an
extraction warning. Inspect the pages identified in that warning. Incomplete
extraction prevents an approval recommendation.

### Structural declarations

The structural parser preserves explicitly declared requirement bodies and their
attached nested list items. It retains actual declaration/fragment locators,
heading context and exact consumed DOCX main/relationship/style/numbering part
hashes. Unused orphan parts do not supply requirements. Code, unrelated prose,
peer lists, tables and headings form boundaries. Unsupported nested text-bearing
structures refuse; comments, tracked moves and omitted non-body content carry
review warnings. These bounds matter when deciding whether a clean source or
manual review is needed. A successful import does not claim complete rendering
of every possible Word construct.

Original bytes remain in encrypted custody. Parsed IDs are unverified explicit
declarations, not inferred obligations or approved catalog IDs. Imported source
status stays candidate, and comparison/reviewer output remains advice. Source
adoption and normative derivation use the separately governed owner workflow.
The missing original GRQ43/46 lists are not reconstructed by this parser.

## Review an empty comparison

The delta covers explicitly identified declarations. Review both originals
for changes in prose and tables outside those declarations. An empty table
alone cannot establish that two originals match.

When the original SHA-256 values differ and there are no declarations on
either side, the Control Center displays a warning. A new comparison records
`changed_originals_without_explicit_declarations` and sets
`complete_extraction` to false. The service also checks both original digests
before it accepts new recommendations on older comparisons. Request changes
or reject the candidate and refer the originals to the document owner. The
existing review and authority requirements still apply to matching bytes.
See [GCR-2026-327](../../governance/change-requests/GCR-2026-327-v2.1-empty-source-comparison.md).

## Existing work and repeatable reads

Already prepared jobs without a parser selector execute with documents-v1.
Historical records reopen with their own recorded adapter, rather than today's
new-job default. The v1 extractor, text parser and adapter bodies are retained;
fifteen synthetic originals include canonical records actually produced using
historical source `b2c6f9f4`. A new v2 import of identical original bytes keeps the
same original digest and gets a different canonical import commitment. Compare
these as explicit versions; do not overwrite old originals or recommendations.

New parsed structured JSON contains `explicit-declaration-blocks-v2` with ordered
fragments and `source_parts`. Runtime/API source results expose this record.
The historical direct parser and default standalone import retain their v1
contract. The formal operator now offers the explicit bridge below; selecting
it does not change existing cases, approved catalogs or their derivation.

## Explicit formal operator bridge

After the separate source review has approved the registered document, create a
new formal case with the same structural adapter used by native import:

```bash
python3 scripts/manage_requirement_lifecycle.py import-source \
  --case-id RLC-EXAMPLE-STRUCTURAL --source-id EXAMPLE-REQ-001 \
  --source-adapter documents-v2
```

The finite option accepts `documents-v1` (the unchanged default) or `documents-v2`.
V2 supports Markdown, text and DOCX; an explicit V2 PDF request refuses. The case
records `source.extraction`: adapter ID, SHA-256 of the canonical native parsed
projection and its visible review warnings. That projection includes complete
clauses, declaration/fragment locators, heading context and consumed DOCX part
hashes. Native/formal source IDs or candidate/approved status may differ; compare
the original digest and parsed projection rather than the whole import envelope.

Before a new decision, activation or migration completion, the operator reopens
the selected V2 projection and checks every proposal's identifier, full statement,
strength and context. The lifecycle validator also checks marked V2 cases.
Missing clauses, changed digests/warnings, unsupported profiles, duplicate IDs and
unsupported input refuse. Existing unmarked V1 cases are never reparsed as V2.
An older formal reader/schema rejects the added extraction binding; do not strip
it to force compatibility. Use a new reviewed case for a changed interpretation.

The existing signed owner plans include this binding and all proposal content.
Keep the separate source approval, exact owner decision/activation, signed policy
derivation and report-only assessment steps in the
[hybrid lifecycle](../processes/hybrid-requirement-lifecycle.md). Neither a native
candidate import nor this explicit parser choice performs those authorizations.
Historical signed decisions and originals remain unchanged. See
[GCR-246](../../governance/change-requests/GCR-2026-246-v2.1-formal-structural-source-import.md).

## Backup and update readers

Use the existing signed terminal backup or gated queue checkpoint commands.
Their contexts now declare `axiom-native-source-block-import-v2` alongside the
lineage reader requirement. The new reader accepts the known older profile when
its contents need no v2 parser; v2 jobs require the new feature even when queued,
failed or cancelled. Removing the feature and signing again cannot admit a v2
body. An older reader refuses the new declaration before creating a destination.
Existing package identity, independent signature, fresh target, admission and
explicit queue-resume checks still apply. The adapter change adds no database
schema version or release authorization.

The source-case freshness check includes the new helper and its finite imported
bindings. A changed function, detached function-global namespace or changed
parser alias needs a real reload and fresh context observation. It is not a
privileged-keyholder guarantee or dependency-binary audit.

See [GCR-2026-240](../../governance/change-requests/GCR-2026-240-v2.1-versioned-source-block-import.md)
for classification and compatibility. Synthetic test identities, sources and
signatures remain separate from real source, provider, IdP or human approval.
