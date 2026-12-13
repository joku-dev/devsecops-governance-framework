# AXIOM V2.1 — versioned source import

Submit source bytes through the existing runtime, API or Control Center intake.
New Markdown, text and DOCX jobs record `documents-v2` during server preparation.
PDF records `documents-v1`; this change does not add PDF layout reconstruction
or OCR. No new caller-supplied module name, parser flag or filesystem path is
needed. A declared source path describes the admitted bytes and is never opened.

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
The historical direct parser and standalone derivation/report CLIs retain their
v1 contract. This increment does not silently change approved catalogs or their
derivation. A later explicit normative/operator integration must review that delta.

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
