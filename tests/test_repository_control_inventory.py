"""Real report entry points over isolated copies of the current control model."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class RepositoryControlInventoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.models = self.root / 'model/controls'
        shutil.copytree(ROOT / 'model/controls', self.models)
        (self.root / 'scripts').mkdir()
        for name in ('control_evaluation', 'generate_control_coverage_report', 'generate_control_evaluation_report'):
            shutil.copyfile(ROOT / 'scripts' / (name + '.py'), self.root / 'scripts' / (name + '.py'))
        self.reports = [self.root / 'generated/reports' / ('control-coverage-report.' + ext)
                        for ext in ('json', 'md')]

    def run_report(self, script='generate_control_coverage_report', *args):
        return subprocess.run([sys.executable, '-B', self.root / 'scripts' / (script + '.py'), *args],
                              cwd=self.root, capture_output=True, text=True, timeout=30)

    def test_complete_inventory_and_missing_levels_preserve_both_reports(self):
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        original = [path.read_bytes() for path in self.reports]
        self.assertEqual(json.loads(original[0])['summary']['total_controls'], 46)
        for level in ('l1', 'l2', 'l3', 'gov'):
            with self.subTest(level=level):
                path = self.models / f'dscb-{level}.yaml'
                hidden = path.rename(self.root / path.name)
                try:
                    refused = self.run_report()
                    self.assertNotEqual(refused.returncode, 0)
                    self.assertIn('inventory', refused.stderr.lower())
                    self.assertEqual([path.read_bytes() for path in self.reports], original)
                finally:
                    hidden.rename(path)

    def test_missing_control_is_refused_before_any_policy_evaluation_or_output(self):
        path = self.models / 'dscb-l1.yaml'
        model = yaml.safe_load(path.read_text())
        model['requirements'].pop(0)
        path.write_text(yaml.safe_dump(model))
        source = self.root / 'SYNTHETIC.json'
        source.write_text('{}')
        output = self.root / 'control.json'
        for process in (self.run_report(), self.run_report('generate_control_evaluation_report',
                                                            '--input-file', source, '--output-file', output)):
            self.assertNotEqual(process.returncode, 0)
            self.assertIn('inventory', process.stderr.lower())
            self.assertNotIn('Traceback', process.stderr)
        self.assertFalse(any(f.exists() for f in [*self.reports, output, output.with_suffix('.md')]))
