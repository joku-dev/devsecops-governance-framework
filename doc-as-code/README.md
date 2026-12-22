# Doc-as-Code component

This directory contains the reusable publication machinery for Git-authored
documents in this repository.

## Component boundary

| Concern | Location |
|---|---|
| Publication source and reader-facing navigation | `docs/publishing/` |
| Publication catalog and order | `publication.yaml` beside each publication |
| Individual requirements | `requirements/*.md` with validated YAML frontmatter |
| Publication and requirement contracts | `doc-as-code/schemas/` |
| Shared HTML styling | `doc-as-code/styles/` |
| PDF-only inline path wrapping | `doc-as-code/filters/pdf-inline-paths.lua` |
| Renderer | `doc-as-code/scripts/build_publication.py` |
| Renderer and PDF toolchain pins | `doc-as-code/toolchain.env` |
| Generated local output | `build/doc-as-code/` (ignored by Git) |
| Shared CI build action | `doc-as-code/action.yml` |
| CI entrypoints | `.github/workflows/doc-as-code-preview.yml` and `publish-docs.yml` |

The component also renders the canonical governance requirement catalog from
`docs/publishing/governance-requirement-catalog/publication.yaml`. That
publication is generated from the active catalog revisions by
`scripts/manage_requirement_lifecycle.py generate-publication`. Its
`publication_class: normative` identifies the content class; the Requirement
Authority Ledger still determines whether Git or an external source document
is authoritative for each migrating source.

The split is deliberate: MkDocs continues to own the repository's full
documentation tree, while the renderer, toolchain and publication styling have
their own directory boundary. GitHub Actions workflow definitions stay under
the root `.github/workflows/` path and call into this component.
Both workflows invoke the same local composite action, so tool installation
and export behavior have one implementation.

## Build

Validate the manifest, referenced files and requirement metadata without a
rendering toolchain:

```bash
python3 doc-as-code/scripts/build_publication.py --validate-only
```

The shared PDF packages include German Babel support for the governance
requirement catalog's `de-DE` publication language.

PDF exports allow invisible line breaks after separators in plain inline paths.
The filter escapes LaTeX special characters and preserves the visible path;
ordinary code, attributed code spans, source Markdown, HTML and Word are unchanged.
Build provenance records the PDF filter path and SHA-256 alongside the stylesheet.
With pinned Pandoc on `PATH`, exercise the real filter and escaping independently:

```bash
python3 doc-as-code/tests/check_pdf_inline_paths.py -v
```

Word exports contain a generated contents list with links to the actual heading
bookmarks. It is populated during the build and needs no desktop field refresh.
It uses heading levels 1–3 and deliberately omits reader-dependent page numbers;
rebuilding the document refreshes the links. Short tables stay together across
page boundaries; larger tables keep Pandoc's pagination behavior. Source text and
existing bookmarks remain intact. Provenance records this navigation profile,
link/table counts and the implementation hash. The shared action also checks an
actual Pandoc DOCX with synthetic headings and a table:

```bash
python3 doc-as-code/tests/check_docx_navigation.py
```

Install the Pandoc release listed in `toolchain.env` and the configured PDF
engine/packages, then build the ordered publication:

```bash
python3 doc-as-code/scripts/build_publication.py
```

Install the shared Python validation dependencies and the component's locked
PDF readback parser with `python3 -m pip install --require-hashes
-r requirements-validation.lock -r doc-as-code/requirements.lock`.
The shared publication action installs the component lock and runs
`python3 doc-as-code/tests/check_publication_boundaries.py -v` automatically.
The stylesheet must be inside the repository. Output paths stay under `build/`;
symlinks in that directory chain or at destination files are refused.

Each build renders into fresh private candidates. All required formats must be
produced; PDF pages and text must be readable, Word navigation must resolve, and
HTML must contain its standalone body. These checks do not replace visual QA.
Manifest, source, schema, stylesheet, filter, toolchain and implementation hashes
bind the bytes consumed during the build. Observed input changes or an exchanged
output directory refuse publication. Renderer/readback failures preserve the
previous output set. Final files are replaced individually, with provenance last;
this is not a crash-atomic transaction across all files.

For CI, install the configured Pandoc archive, then pass that archive to verify
its checksum and include the verified hash in `publication-provenance.json`:

```bash
python3 doc-as-code/scripts/build_publication.py \
  --pandoc-archive /path/to/pandoc-3.12-linux-amd64.tar.gz
```

## Future extraction

The component does not own governance source documents or approval decisions.
If a later decision creates a dedicated documentation repository, this folder
is the natural home for its renderer and shared style/toolchain configuration;
selected source documents can be moved with their Git history and publication
workflow after MkDocs and governance references have a migration plan.
