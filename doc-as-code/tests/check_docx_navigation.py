#!/usr/bin/env python3
"""Check real pinned Pandoc DOCX navigation; all fixture content is synthetic."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.dom import minidom
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("publication_docx_check", ROOT / "doc-as-code/scripts/build_publication.py")
builder = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = builder
SPEC.loader.exec_module(builder)
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def check():
    with tempfile.TemporaryDirectory(prefix="SYNTHETIC-docx-navigation-") as temporary:
        path = Path(temporary) / "fixture.docx"
        source = ("# Übersicht & Grenzen\n\nSynthetic body text.\n\n## Zweiter Abschnitt\n\n"
                  "| Field | Value |\n|---|---|\n| Status | synthetic |\n| Owner | TEST only |\n\n"
                  "### Third level\n\nExact final source text.\n")
        subprocess.run(["pandoc", "--from=gfm", "--standalone", "--toc", "--to=docx", "-o", str(path)],
                       input=source, text=True, check=True, timeout=30)
        with ZipFile(path) as archive:
            original = {name: archive.read(name) for name in archive.namelist()}
        result = builder.prepare_docx_navigation(path, "de-DE")
        assert result['heading_links'] == 3 and result['short_tables_kept_together'] == 1
        with ZipFile(path) as archive:
            after = {name: archive.read(name) for name in archive.namelist()}
        assert original.keys() == after.keys()
        assert all(original[name] == after[name] for name in original if name not in ('word/document.xml', 'word/styles.xml'))
        dom = minidom.parseString(after['word/document.xml'])
        elements = lambda name: list(dom.getElementsByTagNameNS(W, name))
        assert not elements('instrText')
        links = elements('hyperlink')
        assert len(links) == 3
        names = {node.getAttributeNS(W, 'name') for node in elements('bookmarkStart')}
        assert all(link.getAttributeNS(W, 'anchor') in names for link in links)
        assert len(elements('cantSplit')) == 3
        assert 'Synthetic body text.' in after['word/document.xml'].decode()
        assert 'Exact final source text.' in after['word/document.xml'].decode()
        assert 'Inhaltsverzeichnis' in after['word/document.xml'].decode()
        style_dom = minidom.parseString(after['word/styles.xml'])
        for style in style_dom.getElementsByTagNameNS(W, 'style'):
            if style.getAttributeNS(W, 'styleId').startswith('AXIOMContents'):
                properties = style.getElementsByTagNameNS(W, 'pPr')[0]
                assert [n.localName for n in properties.childNodes if n.nodeType == n.ELEMENT_NODE] == ['keepNext', 'keepLines', 'spacing', 'ind']
        print('Actual Pandoc DOCX: three linked heading levels, preserved body/ZIP members and short-table pagination passed.')


if __name__ == '__main__':
    check()
