"""SYNTHETIC sources and Pandoc processes; no normative or visual approval."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]


class GovernanceDocumentRenderingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='axiom-render-SYNTHETIC-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        script = self.root/'scripts/render_governance_documents.py'
        script.parent.mkdir()
        shutil.copyfile(ROOT/'scripts/render_governance_documents.py', script)
        spec = importlib.util.spec_from_file_location('synthetic_document_renderer', script)
        self.renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.renderer)
        self.bin = self.root/'bin'; self.bin.mkdir()
        self.documents = []
        profiles = {}
        for suffix in ('FIRST', 'SECOND'):
            identity = 'SYNTHETIC-'+suffix
            source = self.root/('source-'+suffix+'.md')
            source.write_text('# SYNTHETIC source '+suffix+'\n\nPreserved original statement.\n')
            self.documents.append({'id': identity, 'title': 'SYNTHETIC '+suffix,
                'type': 'policy', 'status': 'candidate', 'repository_path': source.name})
            profiles[identity] = {key: 'SYNTHETIC' for key in ('document_number', 'prepared_by',
                'approved_by', 'endorsed_by', 'authorized_by', 'area_of_application',
                'version', 'revision_description', 'revision_date', 'entry_into_force')}
        folder = self.root/'model/documents'; folder.mkdir(parents=True)
        (folder/'governance-documents.yaml').write_text(yaml.safe_dump({'documents': self.documents}))
        (folder/'governance-document-rendering.yaml').write_text(yaml.safe_dump({'render_profiles': profiles}))
        self.output = self.root/'generated/documents'

    def pandoc(self, behavior='valid'):
        script = self.bin/'pandoc'
        script.write_text('#!'+sys.executable+'\n'+'''
import html,re,sys,time
from pathlib import Path
from zipfile import ZipFile
source=Path(sys.argv[1]).read_text()
target=Path(sys.argv[sys.argv.index('-o')+1])
behavior='''+repr(behavior)+'''
if behavior=='fail_second' and 'SYNTHETIC-SECOND' in source:raise SystemExit(7)
if behavior=='timeout':time.sleep(30)
if behavior=='invalid_zip':target.write_bytes(b'not a DOCX');raise SystemExit(0)
identity=re.search(r'Document ID: `([^`]+)`',source)[1]
if behavior=='wrong_identity':identity='SYNTHETIC-unrelated'
xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'+html.escape(identity)+'</w:t></w:r></w:p></w:body></w:document>'
with ZipFile(target,'w') as archive:
 archive.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'+('' if behavior=='invalid_content_types' else '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>')+'</Types>')
 if behavior!='missing_relationship':archive.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
 archive.writestr('word/document.xml',xml if behavior!='invalid_xml' else '<broken>')
 if behavior=='duplicate_members':archive.writestr('word/document.xml',xml)
''')
        script.chmod(0o700)

    def existing(self):
        self.output.mkdir(parents=True)
        for document in self.documents:
            for suffix in ('.rendered.md', '.html', '.docx'):
                (self.output/(document['id'].lower()+suffix)).write_bytes(b'SYNTHETIC retained old output')
        return self.state()

    def state(self):
        return {p.name: p.read_bytes() for p in self.output.glob('*') if p.is_file()}

    def invoke(self, *args, refused=False):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['renderer', *args]), patch.dict(os.environ, {'PATH': str(self.bin)}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if refused:
                with self.assertRaises(SystemExit) as result:self.renderer.main()
                self.assertEqual(result.exception.code, 2)
                self.assertNotIn('Wrote ', out.getvalue())
            else:self.assertEqual(self.renderer.main(), 0)
        return out.getvalue()+err.getvalue()

    def test_selected_sources_generate_readable_markdown_html_and_docx(self):
        self.pandoc()
        self.invoke('--document-id', 'SYNTHETIC-FIRST', '--require-docx')
        self.assertEqual(len(self.state()), 3)
        self.assertIn('Preserved original statement.', (self.output/'synthetic-first.rendered.md').read_text())
        self.assertIn('<html', (self.output/'synthetic-first.html').read_text())

    def test_failed_second_conversion_preserves_entire_preceding_batch(self):
        before = self.existing(); self.pandoc('fail_second')
        message = self.invoke(refused=True)
        self.assertIn('Pandoc', message); self.assertIn('7', message)
        self.assertEqual(self.state(), before)

    def test_successful_exit_with_invalid_or_wrong_document_is_refused(self):
        before = self.existing()
        for mode in ('invalid_zip', 'invalid_xml', 'wrong_identity', 'invalid_content_types',
                     'missing_relationship', 'duplicate_members'):
            with self.subTest(mode=mode):
                self.pandoc(mode)
                self.assertIn('DOCX', self.invoke(refused=True))
                self.assertEqual(self.state(), before)

    def test_missing_optional_pandoc_is_explicit_and_required_docx_refuses(self):
        message = self.invoke('--document-id', 'SYNTHETIC-FIRST')
        self.assertIn('pandoc is not available', message)
        self.assertEqual(len(self.state()), 2)
        before = self.state()
        self.assertIn('DOCX', self.invoke('--require-docx', refused=True))
        self.assertEqual(self.state(), before)

    def test_missing_pandoc_does_not_mix_fresh_text_with_old_docx(self):
        before = self.existing()
        self.assertIn('DOCX', self.invoke(refused=True))
        self.assertEqual(self.state(), before)

    def test_unknown_selection_and_missing_source_refuse_without_outputs(self):
        self.assertIn('UNKNOWN', self.invoke('--document-id', 'UNKNOWN', refused=True))
        (self.root/self.documents[1]['repository_path']).unlink()
        self.assertIn('source', self.invoke(refused=True))
        self.assertEqual(self.state(), {})

    def test_actual_child_timeout_preserves_existing_outputs(self):
        before = self.existing(); self.pandoc('timeout')
        with patch.object(self.renderer, 'DOCX_TIMEOUT_SECONDS', 0.1):
            self.assertIn('timed out', self.invoke(refused=True))
        self.assertEqual(self.state(), before)

    def test_colliding_or_unsafe_identities_cannot_overwrite_other_outputs(self):
        before = self.existing()
        for identity in ('synthetic-first', '../unsafe'):
            with self.subTest(identity=identity):
                documents = [dict(x) for x in self.documents]
                documents[1]['id'] = identity
                (self.root/'model/documents/governance-documents.yaml').write_text(yaml.safe_dump({'documents': documents}))
                self.assertIn('identities', self.invoke(refused=True))
                self.assertEqual(self.state(), before)

    def test_source_and_generated_heading_blocks_keep_markdown_boundaries(self):
        self.invoke('--document-id', 'SYNTHETIC-FIRST')
        text = (self.output/'synthetic-first.rendered.md').read_text()
        self.assertIn('\n\n# SYNTHETIC source FIRST\n\n', text)
        self.assertIn('Preserved original statement.\n\n## Entry Into Force\n', text)

    def test_restrictive_umask_preserves_existing_output_permissions(self):
        self.existing(); self.pandoc()
        for path in self.output.iterdir():path.chmod(0o640)
        previous = os.umask(0o077)
        try:self.invoke('--require-docx')
        finally:os.umask(previous)
        self.assertTrue(all(path.stat().st_mode & 0o777 == 0o640 for path in self.output.iterdir()))
