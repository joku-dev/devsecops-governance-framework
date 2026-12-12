"""Generated Word navigation, source text and pagination boundaries."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from xml.dom import minidom
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("docx_navigation_publication", ROOT / "doc-as-code/scripts/build_publication.py")
publication = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = publication
SPEC.loader.exec_module(publication)
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TOC = ('<w:sdt><w:sdtPr><w:docPartObj><w:docPartGallery w:val="Table of Contents"/>'
       '</w:docPartObj></w:sdtPr><w:sdtContent><w:p><w:r><w:instrText>TOC</w:instrText>'
       '</w:r></w:p></w:sdtContent></w:sdt>')


def nodes(node, name):
    return list(node.getElementsByTagNameNS(W, name))


def words(node):
    return "".join(c.data for t in nodes(node, "t") for c in t.childNodes if c.nodeType == c.TEXT_NODE)


class DocxNavigationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "fixture.docx"

    def write(self, body, toc=TOC):
        with ZipFile(self.path, "w") as archive:
            archive.writestr("word/document.xml", f'<w:document xmlns:w="{W}" xmlns:custom="urn:preserved"><w:body>{toc}{body}</w:body></w:document>')
            archive.writestr("word/styles.xml", f'<w:styles xmlns:w="{W}"/>')
            archive.writestr("unchanged.bin", b"SYNTHETIC unrelated binary payload\x00\xff")

    def read(self, member="word/document.xml"):
        with ZipFile(self.path) as archive:
            return minidom.parseString(archive.read(member))

    def heading(self, text, level=1):
        return f'<w:p><w:pPr><w:pStyle w:val="Heading{level}"/></w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>'

    def table(self, rows):
        return '<w:tbl>' + ''.join('<w:tr><w:tc><w:p><w:r><w:t>row ' + str(i) + '</w:t></w:r></w:p></w:tc></w:tr>' for i in range(rows)) + '</w:tbl>'

    def test_links_resolve_real_headings_preserve_body_and_existing_bookmarks(self):
        self.write('<w:bookmarkStart w:id="7" w:name="AXIOMContents1"/><w:bookmarkEnd w:id="7"/>'
                   + self.heading('Übersicht &amp; Grenzen') + self.heading('Zweite Ebene', 2)
                   + self.heading('Deep excluded', 4) + '<w:p><w:r><w:t>Unchanged source statement</w:t></w:r></w:p>')
        result = publication.prepare_docx_navigation(self.path, "de-DE")
        document = self.read()
        self.assertEqual(result['heading_links'], 2)
        self.assertFalse(nodes(document, 'instrText'))
        self.assertEqual(words(nodes(document, 'p')[0]), 'Inhaltsverzeichnis')
        links = nodes(document, 'hyperlink')
        anchors = [l.getAttributeNS(W, 'anchor') for l in links]
        bookmarks = nodes(document, 'bookmarkStart')
        names = [b.getAttributeNS(W, 'name') for b in bookmarks]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len({b.getAttributeNS(W, 'id') for b in bookmarks}), len(bookmarks))
        self.assertTrue(set(anchors) <= set(names))
        self.assertNotEqual(anchors[0], 'AXIOMContents1')
        self.assertEqual([words(l) for l in links], ['Übersicht & Grenzen', 'Zweite Ebene'])
        body = [p for p in nodes(document, 'p') if nodes(p, 'pStyle') and nodes(p, 'pStyle')[0].getAttributeNS(W, 'val').startswith('Heading')]
        self.assertEqual([words(p) for p in body], ['Übersicht & Grenzen', 'Zweite Ebene', 'Deep excluded'])
        self.assertIn('Unchanged source statement', words(document))
        self.assertEqual(document.documentElement.getAttribute('xmlns:custom'), 'urn:preserved')
        with ZipFile(self.path) as archive:
            self.assertEqual(archive.read('unchanged.bin'), b'SYNTHETIC unrelated binary payload\x00\xff')

    def test_short_tables_keep_rows_and_table_without_chaining_next_body(self):
        self.write(self.heading('Section') + self.table(5) + '<w:p><w:r><w:t>Statement</w:t></w:r></w:p>')
        result = publication.prepare_docx_navigation(self.path, 'en-US')
        self.assertEqual(result['short_tables_kept_together'], 1)
        document = self.read()
        rows = nodes(document, 'tr')
        self.assertTrue(all(nodes(r, 'cantSplit') for r in rows))
        self.assertEqual([nodes(r, 'keepNext')[0].getAttributeNS(W, 'val') for r in rows], ['1'] * 4 + ['0'])
        self.assertEqual([words(r) for r in rows], ['row ' + str(i) for i in range(5)])
        self.assertEqual(words(nodes(document, 'p')[-1]), 'Statement')
        self.assertFalse(nodes(nodes(document, 'p')[-1], 'keepNext'))

    def test_long_tables_retain_original_pagination_controls(self):
        self.write(self.heading('Section') + self.table(7))
        self.assertEqual(publication.prepare_docx_navigation(self.path, 'en')['short_tables_kept_together'], 0)
        self.assertFalse(nodes(self.read(), 'cantSplit'))

    def test_contents_styles_have_depth_and_allow_page_breaks(self):
        self.write(self.heading('One') + self.heading('Two', 2) + self.heading('Three', 3))
        publication.prepare_docx_navigation(self.path, 'en')
        styles = nodes(self.read('word/styles.xml'), 'style')
        self.assertEqual([nodes(s, 'ind')[0].getAttributeNS(W, 'left') for s in styles], ['0', '240', '480'])
        self.assertTrue(all(nodes(s, 'keepNext')[0].getAttributeNS(W, 'val') == '0' for s in styles))
        document = self.read()
        self.assertEqual(words(nodes(document, 'p')[0]), 'Contents')
        self.assertEqual(len(nodes(document, 'pageBreakBefore')), 1)

    def test_nested_tables_retain_original_pagination_controls(self):
        self.write(self.heading('Section') + '<w:tbl><w:tr><w:tc>' + self.table(2) + '</w:tc></w:tr></w:tbl>')
        self.assertEqual(publication.prepare_docx_navigation(self.path, 'en')['short_tables_kept_together'], 0)
        self.assertFalse(nodes(self.read(), 'cantSplit'))

    def test_inserted_paragraph_properties_respect_ooxml_sequence(self):
        paragraph = ('<w:p><w:pPr><w:pStyle w:val="Heading1"/>'
                     '<w:spacing w:after="20"/><w:ind w:left="10"/></w:pPr>'
                     '<w:r><w:t>Heading</w:t></w:r></w:p>')
        table = self.table(2).replace('<w:p>', '<w:p><w:pPr><w:spacing w:after="10"/></w:pPr>')
        self.write(paragraph + table)
        publication.prepare_docx_navigation(self.path, 'en')
        children = lambda n: [c.localName for c in n.childNodes if c.nodeType == c.ELEMENT_NODE]
        properties = nodes(self.read(), 'pPr')
        heading = next(p for p in properties if nodes(p, 'pStyle') and nodes(p, 'pStyle')[0].getAttributeNS(W, 'val') == 'Heading1')
        self.assertEqual(children(heading), ['pStyle', 'pageBreakBefore', 'spacing', 'ind'])
        for row in nodes(self.read(), 'tr'):
            self.assertEqual(children(nodes(row, 'pPr')[0]), ['keepNext', 'spacing'])
        for style in nodes(self.read('word/styles.xml'), 'style'):
            self.assertEqual(children(nodes(style, 'pPr')[0]), ['keepNext', 'keepLines', 'spacing', 'ind'])

    def test_no_headings_removes_empty_placeholder(self):
        self.write('<w:p><w:r><w:t>Only body</w:t></w:r></w:p>')
        result = publication.prepare_docx_navigation(self.path, 'de')
        self.assertEqual(result['heading_links'], 0)
        self.assertEqual(words(self.read()), 'Only body')
        self.assertFalse(nodes(self.read(), 'sdt'))

    def test_missing_or_duplicate_contents_refuses_without_replacing_file(self):
        for toc in ('', TOC + TOC):
            with self.subTest(toc_count=bool(toc)):
                self.write(self.heading('One'), toc=toc)
                before = self.path.read_bytes()
                with self.assertRaisesRegex(ValueError, 'exactly one'):
                    publication.prepare_docx_navigation(self.path, 'en')
                self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
