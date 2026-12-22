"""Actual CLI from canonical models, with explicit missing metadata and no authority."""
from copy import deepcopy
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[1]


class AutomationReportOutputTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='axiom-SYN-automation-')
        self.addCleanup(temporary.cleanup);self.root=Path(temporary.name)
        for name in ('scripts/generate_automation_report.py','schemas/control.schema.json',
                     'governance/policy-requirements.yaml','governance/directive-requirements.yaml'):
            target=self.root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
        shutil.copytree(ROOT/'model/controls',self.root/'model/controls')
        self.output=self.root/'generated/html/automation_report.md';self.output.parent.mkdir(parents=True)
        self.output.write_text('SYNTHETIC prior sentinel\n')

    def run_cli(self):
        before={str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*')if p.is_file()and not p.is_relative_to(self.root/'generated')}
        p=subprocess.run([sys.executable,'-B',str(self.root/'scripts/generate_automation_report.py')],
                         cwd=self.root,capture_output=True,text=True)
        self.assertEqual(before,{str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*')if p.is_file()and not p.is_relative_to(self.root/'generated')})
        return p

    def change(self,edit):
        path=self.root/'model/controls/dscb-l1.yaml';value=yaml.safe_load(path.read_text());edit(value)
        path.write_text(yaml.safe_dump(value,sort_keys=False))

    def assert_refused(self):
        result=self.run_cli();self.assertEqual(result.returncode,1,result.stdout+result.stderr)
        self.assertIn('Automation report input invalid:',result.stderr)
        self.assertNotIn('Traceback',result.stderr);self.assertEqual(self.output.read_text(),'SYNTHETIC prior sentinel\n')

    def test_real_canonical_control_ids_counts_and_unknown_metadata_without_alias(self):
        self.assertFalse((self.root/'controls').exists())
        result=self.run_cli();self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        text=self.output.read_text();controls=[]
        for path in (self.root/'model/controls').glob('dscb-*.yaml'):controls.extend(yaml.safe_load(path.read_text())['requirements'])
        self.assertEqual(len(controls),46)
        self.assertIn('- Total controls: 46',text)
        self.assertIn('- Controls with recorded classification: 5',text)
        self.assertIn('- Controls without recorded classification: 41',text)
        self.assertIn('| `not_recorded` | 41 |',text)
        self.assertIn('Recorded classifications do not authorize blocking',text)
        self.assertIn('- Total Policy/Directive requirements: 43',text)
        for item in controls:self.assertEqual(text.count('| `'+item['id']+'` |'),2)
        self.assertIn('| L1 | 0 | 0 | 0 | 0 | 16 |',text)
        self.assertIn('| L2 | 0 | 0 | 0 | 0 | 14 |',text)
        self.assertIn('| L3 | 0 | 0 | 0 | 0 | 11 |',text)

    def test_empty_canonical_inventory_refuses_before_replacing_report_even_with_legacy_alias(self):
        for p in (self.root/'model/controls').glob('dscb-*.yaml'):p.unlink()
        (self.root/'controls').mkdir();(self.root/'controls/dscb-SYN.yaml').write_text('legacy: decoy')
        self.assert_refused()

    def test_malformed_model_duplicate_ids_and_partial_or_unknown_metadata_refuse(self):
        original=yaml.safe_load((self.root/'model/controls/dscb-l1.yaml').read_text())
        edits=[lambda d:d.update(requirements=None),lambda d:d['requirements'].append(deepcopy(d['requirements'][0])),
               lambda d:d['requirements'][0].update(id='SYN-unknown-control'),
               lambda d:d['requirements'][0].update(automation={'type':'review_check'}),
               lambda d:d['requirements'][0].update(automation={'type':'SYN-invented','maturity':'immediate','check_type':'review'}),
               lambda d:d['requirements'][0].update(automation=True)]
        for edit in edits:
            with self.subTest(edit=edit):
                path=self.root/'model/controls/dscb-l1.yaml';value=deepcopy(original);edit(value);path.write_text(yaml.safe_dump(value))
                self.assert_refused()

    def test_missing_governance_source_refuses_instead_of_silent_partial_report(self):
        (self.root/'governance/directive-requirements.yaml').unlink();self.assert_refused()

    def test_one_missing_or_extra_canonical_model_refuses_partial_inventory(self):
        for name in ('dscb-l1.yaml','dscb-l2.yaml','dscb-l3.yaml','dscb-gov.yaml'):
            with self.subTest(missing=name):
                path=self.root/'model/controls'/name;original=path.read_bytes()
                path.unlink();self.assert_refused();path.write_bytes(original)
        extra=self.root/'model/controls/dscb-SYN-extra.yaml'
        extra.write_bytes((self.root/'model/controls/dscb-l1.yaml').read_bytes())
        self.assert_refused()

    def test_all_unclassified_remains_unknown_and_does_not_infer_from_gate_candidates(self):
        for path in (self.root/'model/controls').glob('dscb-*.yaml'):
            value=yaml.safe_load(path.read_text())
            for row in value['requirements']:row.pop('automation',None)
            path.write_text(yaml.safe_dump(value))
        result=self.run_cli();self.assertEqual(result.returncode,0,result.stderr)
        text=self.output.read_text();self.assertIn('Controls without recorded classification: 46',text)
        self.assertIn('Recorded blocking-gate classifications: 0',text)
        self.assertIn('unclassified controls remain unknown',text)

    def test_markdown_preserves_titles_without_table_or_row_injection(self):
        self.change(lambda d:d['requirements'][0].update(title='SYN | title\nSecond line',verification_requirement='SYN | check\nNext'))
        result=self.run_cli();self.assertEqual(result.returncode,0,result.stderr)
        text=self.output.read_text();self.assertIn('SYN \\| title Second line',text);self.assertIn('SYN \\| check Next',text)
