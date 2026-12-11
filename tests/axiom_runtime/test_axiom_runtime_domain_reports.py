"""Actual domain-result rendering and strict redacted scope, not producer proof."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_axiom_runtime_assessments as fixture
from lib.axiom_runtime import assessments, domain_reports as reports, native_reports as common
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class DomainReportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                value = fixture.bundle(domain, profile, findings=True)
                cls.results[domain, profile] = assessments.assess(value, fixture.REPOSITORY, opa=OPA)

    def render(self, value):
        return reports.render(value, 'assess_evidence', fixture.REPOSITORY, 'a' * 128)

    def test_all16_46_controls_and4_gates_are_complete_with_full_private_prose(self):
        for (domain, profile), result in self.results.items():
            with self.subTest(domain=domain, profile=profile):
                rendered = self.render(result)
                self.assertEqual(rendered['private']['assessment.json'], canonical_json(result).encode())
                public = json.loads(rendered['public']['assessment.json'])
                self.assertEqual(public['domain'], domain); self.assertEqual(public['source_profile'], profile)
                self.assertEqual(public['summary'], result['evaluation']['summary'])
                if domain == 'devsecops':
                    self.assertEqual(len(public['controls']), 16 if profile == 'released-l1' else 46)
                    self.assertEqual({row['control_id']: row['status'] for row in public['controls']},
                        {row['control_id']: row['status'] for row in result['evaluation']['controls']})
                    self.assertIn(b'Recorded control decisions', rendered['private']['report.md'])
                else:
                    self.assertEqual(len(public['gates']), 4); self.assertTrue(any(row['remediation_ids'] for row in public['gates']))
                    self.assertEqual(sum(row['finding_count'] for row in public['gates']), result['evaluation']['summary']['finding_count'])
                    self.assertIn(b'Complete recorded advice', rendered['private']['report.md'])
                self.assertNotIn('assessment_evidence_id', canonical_json(public))
                for flag in common.AUTHORITY_FLAGS: self.assertFalse(public[flag])

    def test_complete_private_messages_are_inert_and_never_leak_into_public_plan(self):
        value = deepcopy(self.results['devsecops', 'released-l1'])
        canary = '<script>SECRET-OWNER</script> https://private.invalid/a \x1b \n```bad'
        value['evaluation']['controls'][0]['message'] = canary
        rendered = self.render(value)
        self.assertIn(canary, json.loads(rendered['private']['assessment.json'])['evaluation']['controls'][0]['message'])
        self.assertNotIn(b'<script>', rendered['private']['report.md']); self.assertNotIn(b'\x1b', rendered['private']['report.md'])
        self.assertIn(b'\\u003cscript', rendered['private']['report.md'])
        for raw in rendered['public'].values(): self.assertNotIn(b'SECRET-OWNER', raw)

    def test_duplicate_missing_unknown_controls_gates_scope_summary_and_authority_refused(self):
        cases = []
        base = self.results['devsecops', 'repository-model']
        for mutation in ('duplicate', 'missing', 'status', 'summary', 'authority', 'binding', 'baseline', 'bool_count', 'policy'):
            value = deepcopy(base); e = value['evaluation']
            if mutation == 'duplicate': e['controls'][1] = deepcopy(e['controls'][0])
            elif mutation == 'missing': e['controls'].pop()
            elif mutation == 'status': e['controls'][0]['status'] = 'attested'
            elif mutation == 'summary': e['summary']['pass'] += 1
            elif mutation == 'authority': value['governance_acceptance'] = True
            elif mutation == 'baseline': e['binding']['baseline'] = {'id': 'private-baseline'}
            elif mutation == 'bool_count': e['binding']['selected_item_count'] = True
            elif mutation == 'policy': next(iter(e['policy_results'].values()))['deny_count'] += 1
            else: e['binding']['selected_item_count'] = 1
            cases.append(value)
        value = deepcopy(self.results['architecture', 'released-l1']); value['evaluation']['gates'][0]['id'] = 'other_gate'; cases.append(value)
        for value in cases:
            with self.subTest(domain=value['evaluation']['domain']), self.assertRaises(RuntimeFault): self.render(value)

    def test_untrusted_remediation_or_advice_cannot_become_public_vocabulary(self):
        for mutation in ('remediation_id', 'action', 'advice'):
            value = deepcopy(self.results['architecture', 'released-l1']); e = value['evaluation']
            if mutation == 'advice': e['advisories'].append({'severity': 'info', 'mode': 'report_only', 'evidence_type': 'private/path', 'coarse_type': 'security_evidence'})
            else:
                row = next(row for gate in e['gates'] for row in gate['remediations'])
                row['id' if mutation == 'remediation_id' else 'action'] = 'UNTRUSTED-TEXT'
            with self.subTest(mutation=mutation), self.assertRaises(RuntimeFault): self.render(value)

    def test_byte_caps_fail_explicitly_without_truncating_outputs(self):
        value = deepcopy(self.results['devsecops', 'released-l1'])
        with patch.object(common, 'PUBLIC_TOTAL_BYTES', 128), self.assertRaisesRegex(RuntimeFault, 'public_byte_limit'):
            self.render(value)
        value['evaluation']['controls'][0]['message'] = 'x' * common.PRIVATE_JSON_BYTES
        with self.assertRaisesRegex(RuntimeFault, 'private_byte_limit'): self.render(value)

    def test_public_schema_rejects_unknown_fields_context_and_projection_scope(self):
        public = json.loads(self.render(self.results['architecture', 'repository-model'])['public']['assessment.json'])
        for mutation in ('private', 'duplicate', 'authority', 'revision'):
            value = deepcopy(public)
            if mutation == 'private': value['owner'] = 'private'
            elif mutation == 'duplicate': value['gates'][1] = deepcopy(value['gates'][0])
            elif mutation == 'authority': value['producer_authority'] = True
            else: value['revision'] = 'main'
            with self.subTest(mutation=mutation), self.assertRaises(RuntimeFault): reports.validate(value)
