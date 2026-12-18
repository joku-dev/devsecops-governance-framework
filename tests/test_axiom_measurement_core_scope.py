"""Synthetic tests for the revised measurement scope. No provider or approval."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.lib.axiom_measurements.capture import Capture
from scripts.lib.axiom_measurements.core import Store, digest, now, profile_input, validate_baseline
from scripts.lib.axiom_measurements.core_scope import CORE_DIGEST, DECISION, core_baseline

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/axiom_measurements.py'
BOUNDARY = ROOT / 'measurements/axiom-v2.1/capture-boundary.json'


class CoreScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = core_baseline(ROOT)
        cls.parent = json.loads((ROOT / cls.core['parent_baseline']['path']).read_bytes())

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-core-scope-')
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.path = self.folder / 'ledger.sqlite3'

    def cli(self, *args, error=None):
        p = subprocess.run([sys.executable, '-B', CLI, '--store', self.path, *args],
                           cwd=self.folder, capture_output=True, text=True, timeout=30)
        if error:
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertIn(error, p.stderr)
        else:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)

    def store(self):
        store = Store(self.path)
        store.initialize(self.core, {'window_start': now(), 'synthetic': True})
        return store

    def test_exact_profiles_and_eight_explicit_exclusions_preserve_original_ids(self):
        self.assertEqual(digest(validate_baseline(self.core)), CORE_DIGEST)
        self.assertEqual(self.parent['criterion_assessments'], self.core['criterion_assessments'])
        for profile, count, criteria in [('local', 29, 58), ('full', 31, 63)]:
            data = profile_input(self.core, profile)
            self.assertEqual(len(data['original_outcome_ids']), 32)
            self.assertEqual(len(data['required_outcome_ids']), count)
            self.assertEqual([o['id'] for o in data['outcomes'] if o['required_in_endpoint']],
                             data['required_outcome_ids'])
            relevant = [c['id'] for o in data['outcomes'] for c in o['criteria'] if profile in c['in_profiles']]
            self.assertEqual(len(relevant), criteria)
            self.assertEqual('AX21-O19-C3-FULL' in relevant, profile == 'full')
            self.assertNotIn('AX21-O32', data['required_outcome_ids'])
        subjects = self.core['inventory_traceability']
        self.assertEqual(len(subjects), 210)
        self.assertEqual({s['subject_id'] for s in subjects if not s['in_core_scope']},
                         {'EP-005', 'EP-048', 'EP-049', 'EP-053', 'EP-054', 'EP-103', 'EP-104', 'EP-105'})
        self.assertEqual(self.parent['profiles']['full']['outcome_count'], 32)

    def test_missing_aliased_or_changed_decision_is_refused(self):
        p = self.folder / DECISION
        p.parent.mkdir(parents=True)
        with self.assertRaises(ValueError):
            core_baseline(self.folder)
        p.symlink_to(ROOT / DECISION)
        with self.assertRaises(ValueError):
            core_baseline(self.folder)
        p.unlink()
        shutil.copyfile(ROOT / DECISION, p)
        p.write_bytes(p.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'input changed'):
            core_baseline(self.folder)

    def test_swapping_required_outcomes_or_rewriting_criteria_cannot_pass_by_count(self):
        for section in ('roster', 'gate', 'credit'):
            b = deepcopy(self.core)
            if section == 'roster':
                b['profiles']['full']['required_outcome_ids'][-1] = 'AX21-O32'
            elif section == 'gate':
                b['gates'][5]['criterion_specs'][1]['required'] = False
            else:
                b['inventory_traceability'][0]['accepted'] = True
            with self.assertRaisesRegex(ValueError, 'versioned definition'):
                validate_baseline(b)

    def test_command_refuses_cross_scope_reads_and_initialization_in_both_directions(self):
        for core, other in [([], ['--core']), (['--core'], [])]:
            self.path = self.folder / ('old.db' if not core else 'new.db')
            self.cli(*core, 'init', '--boundary', BOUNDARY)
            before = Store(self.path).records('boundary')
            self.cli(*other, 'init', '--boundary', BOUNDARY, error='already frozen')
            self.cli(*other, 'usage-report', error='scope does not match')
            self.cli(*core, 'init', '--boundary', BOUNDARY)
            self.assertEqual(Store(self.path).records('boundary'), before)

    def test_empty_store_cannot_inherit_credit_or_lose_gates(self):
        store = self.store()
        for profile, expected in [('local', 13), ('full', 15)]:
            report = store.snapshot(ROOT, profile, now(), 'SYNTHETIC-' + profile)
            self.assertEqual(len(report['gates']), expected)
            self.assertEqual(report['current_verified_outcomes'], 0)
            self.assertEqual(report['criterion_evidence'], {})
            self.assertFalse(report['milestone_ready'])
            self.assertIsNone(report['readiness']['numeric_forecast'])
            self.assertIsNone(report['whole_goal_percent'])
            self.assertTrue(report['historical_reference']['scope_changed'])
        with self.assertRaises(ValueError):
            store.criterion('AX21-O32', None, 'full')
        with self.assertRaises(ValueError):
            store.criterion('AX21-O30', 'AX21-O30-C1', 'local')

    def test_provider_and_real_authority_boundaries_remain_mandatory(self):
        store = self.store()
        for oid, cid, err in [('AX21-O30', 'C1', 'requires provider github'),
                              ('AX21-O31', 'C2', 'requires provider github-actions'),
                              ('AX21-O32', 'C1', 'outside selected profile'),
                              ('AX21-O19', 'C3-FULL', 'real scoped resources'),
                              ('H01', 'C1', 'human acceptance')]:
            # Deliberately false real-world claim in an isolated negative fixture.
            with self.subTest(oid), self.assertRaisesRegex(ValueError, err):
                store.evidence(dict(evidence_id='SYNTHETIC-' + oid, outcome_id=oid, criterion_id=oid+'-'+cid,
                    profile='full', result='pass', observed_at=now(), actual_tested_sha='a'*40, tested_tree='b'*40,
                    applies_to_sha='a'*40, environment=dict(platform='test', provider='gitlab', auth_mode='test',
                    test_scope='real_target'), source_ref='synthetic://untrusted', applicability_basis='negative',
                    execution_id='SYNTHETIC-claim', change_kind='execution', synthetic=False))
        self.assertEqual(store.records('evidence'), [])

    def test_capture_is_bound_to_the_actual_parent_ledger(self):
        store = self.store()
        ctx = dict(capture_id='SYNTHETIC-run', execution_id='SYNTHETIC-run', central_store=str(self.path),
                   synthetic=True, baseline_digest=digest(self.parent), started_at=now())
        with self.assertRaisesRegex(ValueError, 'baseline mismatch'):
            Capture(self.folder/'bad', ctx)
        self.assertEqual(store.records('launch'), [])
        capture = Capture(self.folder/'good', {**ctx, 'baseline_digest': CORE_DIGEST})
        self.assertEqual(capture.store.baseline(), store.baseline())

    def test_vscode_measurement_tasks_select_core_without_automatic_launch(self):
        tasks = json.loads((ROOT / '.vscode/tasks.json').read_bytes())['tasks']
        measurement = [task for task in tasks if any(
            str(arg).endswith('axiom_measurements.py') for arg in task.get('args', []))]
        self.assertCountEqual([task['args'] for task in measurement], [
            ['scripts/axiom_measurements.py', '--core', 'init', '--boundary',
             'measurements/axiom-v2.1/capture-boundary.json'],
            ['scripts/axiom_measurements.py', '--core', 'checkpoint'],
            ['scripts/qualify_axiom_measurements.py', '--core'],
        ])
        for task in measurement:
            self.assertIn('Messbaseline 1.1', task['label'])
            self.assertEqual(task['options']['cwd'], '${workspaceFolder}')
            self.assertNotIn('runOn', task.get('runOptions', {}))

    def test_comparison_never_counts_a_scope_change_as_progress(self):
        paths = [self.folder / name for name in ('before.json', 'after.json')]
        for p, baseline, count in zip(paths, (self.parent, self.core), (22, 23)):
            p.write_text(json.dumps(dict(baseline_digest=digest(baseline), end_point='full',
                source='SYNTHETIC', current_verified_outcomes=count, comparison_causes={})))
        result = self.cli('compare', *paths)
        self.assertTrue(result['scope_changed'])
        self.assertIsNone(result['current_verified_delta'])
        self.assertEqual(self.cli('compare', paths[1], paths[1])['current_verified_delta'], 0)
