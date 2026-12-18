"""Actual optional authoring-runtime probes; SYNTHETIC invalid input mutations.

Run with the documented publishing Python (python-docx). This suite is separate
from governance's dependency-pinned validation environment and needs no Office.
"""
import copy
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT/'scripts/publishing/build_executive_whitepaper.py'
CONTENT = ROOT/'docs/publishing/executive-briefing/content.json'


class ExecutiveWhitepaperTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-whitepaper-SYNTHETIC-')
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.input = self.folder/'content.json'
        self.output = self.folder/'external-output'
        self.output.mkdir()
        self.data = json.loads(CONTENT.read_text())
        self.targets = [self.output/'engineering-governance-whitepaper.docx',
                        self.folder/'whitepaper.md', self.folder/'presentation.md']

    def invoke(self, data):
        self.input.write_text(json.dumps(data))
        return subprocess.run([sys.executable, '-B', str(BUILDER), '--content', str(self.input),
                               '--output', str(self.output)], capture_output=True, text=True)

    def retained(self):
        return {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), stat.S_IMODE(p.stat().st_mode))
                for p in self.targets}

    def seed(self):
        for index, p in enumerate(self.targets):
            p.write_bytes(('SYNTHETIC previous publication '+str(index)).encode())
            p.chmod(0o640)
        return self.retained()

    def test_unknown_reference_in_last_slide_preserves_all_previous_publications(self):
        before = self.seed()
        data = copy.deepcopy(self.data)
        data['slides'][-1]['refs'] = ['SYNTHETIC-UNKNOWN']
        result = self.invoke(data)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.retained(), before)

    def test_malformed_last_slide_preserves_all_previous_publications(self):
        before = self.seed()
        data = copy.deepcopy(self.data)
        del data['slides'][-1]['notes']
        result = self.invoke(data)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.retained(), before)

    def test_actual_historical_input_exports_to_external_directory_without_source_changes(self):
        original = CONTENT.read_bytes()
        result = self.invoke(self.data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(CONTENT.read_bytes(), original)
        self.assertTrue(all(p.is_file() for p in self.targets))
        with ZipFile(self.targets[0]) as package:
            self.assertIsNone(package.testzip())
            root = ET.fromstring(package.read('word/document.xml'))
            text = ' '.join(t.text or '' for t in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'))
        for page in self.data['pages']:
            self.assertIn(page['title'], text)
            for paragraph in page['paragraphs']:self.assertIn(paragraph, text)
        self.assertIn(self.data['source_commit'], self.targets[1].read_text())
        self.assertIn(self.data['source_commit'], self.targets[2].read_text())


if __name__ == '__main__':
    unittest.main()
