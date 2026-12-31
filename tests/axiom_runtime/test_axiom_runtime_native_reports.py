"""Synthetic pure export projections; actual durable parents tested separately."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_consolidated_assurance as fixture
from lib.axiom_runtime import native_reports as reports
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled, canonical_json, digest


def result_wrapper(inner, kind='assess_measured'):
    key = reports.PARENT_PROFILES[kind][1]
    wrapper = {key: deepcopy(inner), **{name: False for name in reports.AUTHORITY_FLAGS}}
    return {'assessment': wrapper, 'assessment_evidence_id': 'e' * 32,
        'assessment_content_digest': {'algorithm': 'sha512', 'value': digest(wrapper)},
        'derivation_authorized': False, 'blocking_authorized': False}


def rehash(result, kind='assess_measured'):
    inner = result['assessment'][reports.PARENT_PROFILES[kind][1]]
    inner['result_digest'] = digest({key: value for key, value in inner.items() if key != 'result_digest'})
    result['assessment_content_digest'] = {'algorithm': 'sha512', 'value': digest(result['assessment'])}
    return result


class NativeReportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.selected = fixture.parent_result(full=False)
        cls.full = fixture.parent_result(full=True)
        inputs, parent, context, _ = fixture.fixture(parent=cls.full)
        cls.consolidated = fixture.service.assess_consolidation(inputs, parent, context, verified_at=fixture.AT)['consolidated_result']

    def render(self, value=None, kind='assess_measured'):
        value = result_wrapper(self.full) if value is None else value
        return reports.render(value, kind, self.full['repository'], 'd' * 128)

    def test_selected_full_and_consolidated_all16_technical_and_assurance_rows_preserve_exact_results(self):
        for kind, inner, count in (('assess_measured', self.selected, 94), ('assess_measured', self.full, 105),
                                   ('assess_consolidated', self.consolidated, 105)):
            with self.subTest(kind=kind, count=count):
                value = result_wrapper(inner, kind); saved = deepcopy(value); rendered = self.render(value, kind)
                self.assertEqual(value, saved)
                self.assertEqual(canonical_json(value).encode(), rendered['private']['assessment.json'])
                public = json.loads(rendered['public']['assessment.json']); reports.validate(public)
                self.assertEqual(list(reports.CONTROL_IDS), [row['control_id'] for row in public['technical']])
                self.assertEqual(list(reports.CONTROL_IDS), [row['control_id'] for row in public['assurance']])
                self.assertEqual(count, public['coverage']['measured_original_count'])
                self.assertEqual(inner['verified_at'], public['recorded_assessed_at'])
                self.assertFalse(public['freshness_renewed']); self.assertFalse(public['producer_authority'])
                for name in reports.AUTHORITY_FLAGS: self.assertFalse(public[name])
                self.assertLessEqual(sum(map(len, rendered['public'].values())), 128 * 1024)
                self.assertIn(b'| DSCB-L1-REQ-016 |', rendered['private']['report.md'])
                self.assertIn(b'| DSCB-L1-REQ-016 |', rendered['public']['report.md'])
                expected = inner['measured_assessment'] if kind == 'assess_measured' else inner['technical_consolidation']
                self.assertEqual({row['control_id']: row['assessment'] for row in expected['controls']},
                                 {row['control_id']: row['assessment'] for row in public['technical']})

    def test_public_noninterference_canaries_and_private_free_text_are_inert(self):
        canary = 'PRIVATE_CANARY <script>bad()</script> [link](https://private.example) ```\n\x1b\u202e'
        changed = result_wrapper(self.full); inner = changed['assessment']['measured_result']
        inner['measured_assessment']['controls'][0]['title'] = canary
        inner['measured_assessment']['controls'][0]['observation'] = canary
        inner['measured_assessment']['controls'][0]['remaining'] = canary
        inner['control_assurance']['controls'][0]['freshness']['reason'] = canary
        inner['control_assurance']['controls'][0]['missing_scope'] = [canary]
        inner['scope_unknowns'] = [canary]
        changed = rehash(changed); rendered = self.render(changed)
        for raw in rendered['public'].values():
            for private in (b'PRIVATE_CANARY', b'private.example', b'<script>', b'remaining', b'observation', b'evidence_refs'):
                self.assertNotIn(private, raw)
        private = rendered['private']['report.md']
        self.assertIn(b'PRIVATE_CANARY', private); self.assertNotIn(b'<script>', private)
        self.assertNotIn(b'\x1b', private); self.assertNotIn('\u202e'.encode(), private)
        # Every untrusted detail is confined to the indented appendix, not a
        # link, HTML node, fence or standalone heading.
        for line in private.splitlines():
            if b'PRIVATE_CANARY' in line: self.assertTrue(line.startswith(b'    '))
        self.assertEqual(changed, json.loads(rendered['private']['assessment.json']))

    def test_bad_shape_duplicate_controls_ratings_selfdigest_and_authority_are_refused(self):
        mutations = [lambda x: x['assessment']['measured_result']['measured_assessment']['controls'].__setitem__(0,
                        deepcopy(x['assessment']['measured_result']['measured_assessment']['controls'][1])),
                     lambda x: x['assessment']['measured_result']['control_assurance']['controls'][0].__setitem__('assessment', 'gap'),
                     lambda x: x['assessment'].__setitem__('production_approval', True),
                     lambda x: x['assessment']['measured_result'].__setitem__('unknown_private_field', 'secret'),
                     lambda x: x['assessment']['measured_result']['measured_assessment']['run'].__setitem__('attempt', True)]
        for index, mutate in enumerate(mutations):
            changed = result_wrapper(self.full); mutate(changed); rehash(changed)
            with self.subTest(index=index), self.assertRaises(RuntimeFault): self.render(changed)
        changed = result_wrapper(self.full); changed['assessment']['measured_result']['scope_unknowns'].append('changed')
        with self.assertRaises(RuntimeFault): self.render(changed)
        changed = result_wrapper(self.full); changed['assessment_content_digest']['value'] = 'f' * 128
        with self.assertRaises(RuntimeFault): self.render(changed)

    def test_private_and_public_limits_are_bytes_and_never_truncate(self):
        rendered = self.render(); total = sum(map(len, rendered['public'].values()))
        with patch.object(reports, 'PUBLIC_TOTAL_BYTES', total): self.assertEqual(rendered, self.render())
        with patch.object(reports, 'PUBLIC_TOTAL_BYTES', total - 1), self.assertRaisesRegex(RuntimeFault, 'public_byte_limit'): self.render()
        for key, limit in (('PUBLIC_FILE_BYTES', max(map(len, rendered['public'].values())) - 1),
                           ('PRIVATE_JSON_BYTES', len(rendered['private']['assessment.json']) - 1),
                           ('PRIVATE_TEXT_BYTES', len(rendered['private']['report.md']) - 1)):
            with self.subTest(key=key), patch.object(reports, key, limit), self.assertRaises(RuntimeFault): self.render()
        unicode_value = result_wrapper(self.full)
        unicode_value['assessment']['measured_result']['measured_assessment']['controls'][0]['observation'] = '\u00e4' * 1000
        rehash(unicode_value); raw = self.render(unicode_value)['private']['assessment.json']
        self.assertGreater(len(raw), len(raw.decode('utf-8')))
        with self.assertRaises(JobCancelled): reports.render(unicode_value, 'assess_measured', self.full['repository'], 'd' * 128, check=lambda: True)

    def test_unknown_projection_fields_bad_enums_ids_counts_and_context_rejected(self):
        view = json.loads(self.render()['public']['assessment.json'])
        changes = [lambda x: x.__setitem__('raw_result', {'private': 'secret'}),
                   lambda x: x['assurance'][0].__setitem__('provenance', 'trusted'),
                   lambda x: x['coverage'].__setitem__('technical_controls', True),
                   lambda x: x['recorded_context'].__setitem__('event', 'pull_request'),
                   lambda x: x['technical'][0].__setitem__('control_id', x['technical'][1]['control_id'])]
        for index, mutate in enumerate(changes):
            changed = deepcopy(view); mutate(changed)
            with self.subTest(index=index), self.assertRaises(RuntimeFault): reports.validate(changed)
