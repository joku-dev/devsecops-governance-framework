"""SYNTHETIC mapping history; no real source, policy or owner decision changes."""
from copy import deepcopy
import hashlib
import json
import tempfile
import subprocess
from pathlib import Path
import unittest
from unittest.mock import patch
from jsonschema import Draft202012Validator

from tests.test_requirement_artifact_register import entry, catalog
from scripts import validate_requirement_lifecycle as validator


class RequirementArtifactHistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-SYNTHETIC-mapping-history-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = 'policies/opa/SYNTHETIC.rego'
        p = self.root / self.path
        p.parent.mkdir(parents=True)
        p.write_text('# SYNTHETIC revised policy\n')
        self.new_hash = hashlib.sha256(p.read_bytes()).hexdigest()
        self.old = entry('a' * 64, artifact_type='policies')
        self.old['artifact']['path'] = self.path
        self.old['decision']['decision_ref'] = 'docs/governance/change-requests/GCR-SYNTHETIC-old.md'
        self.new = deepcopy(self.old)
        self.new.update(id='RTA-000002', requirement_ref='GRQ-000001@rev2', supersedes=['RTA-000001'])
        self.new['artifact']['sha256'] = self.new_hash
        self.new['decision'].update(kind='derivation',
            decision_ref='docs/governance/change-requests/GCR-SYNTHETIC-new.md')
        for row in (self.old, self.new):
            p = self.root / row['decision']['decision_ref']
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('# SYNTHETIC decision\n')
        self.catalog = catalog(('policies',))
        requirement = self.catalog['requirements'][0]
        requirement['active_revision'] = 2
        revised = deepcopy(requirement['revisions'][0])
        revised['revision'] = 2
        requirement['revisions'].append(revised)

    def validate(self, rows, ledger=None, base=None):
        errors = []
        with patch.object(validator, 'ROOT', self.root):
            validator.validate_artifact_register({'entries': rows}, self.catalog,
                ledger or {'sources': []}, base, errors)
        return errors

    def test_terminal_projection_preserves_independent_links_and_refuses_ambiguous_history(self):
        from lib.requirement_artifacts import effective_artifact_entries
        last = dict(self.new, id='RTA-000003', supersedes=[self.new['id']])
        independent = dict(self.old, id='RTA-000004')
        proposed = deepcopy(independent)
        proposed['id'] = 'RTA-000005'
        proposed['decision']['status'] = 'approved'
        rows = [last, self.old, independent, proposed, self.new]
        before = deepcopy(rows)
        self.assertEqual(effective_artifact_entries(rows), [last, independent])
        self.assertEqual(rows, before)
        for ref, reason in [('RTA-999999', 'unknown'), (self.old['id'], 'forks')]:
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, reason):
                effective_artifact_entries(rows + [dict(last, id='RTA-000006', supersedes=[ref])])

    def test_explicit_successor_preserves_old_decision_and_allows_exact_new_active_mapping(self):
        rows = [deepcopy(self.old), deepcopy(self.new)]
        original = deepcopy(rows)
        self.assertEqual(self.validate(rows), [])
        self.assertEqual(rows, original)
        schema = json.loads((Path(__file__).resolve().parents[1] /
                             'schemas/requirement-artifact-register.schema.json').read_text())
        Draft202012Validator(schema).validate({'schema_version':'1.0.0',
            'register_id':'REQUIREMENT-TO-ARTIFACT-REGISTER','version':'1.0.0','entries':rows})
        # A plain old mapping cannot claim to implement the new revision.
        self.assertTrue(self.validate([self.old]))
        wrong = deepcopy(self.new)
        wrong['artifact']['sha256'] = 'b' * 64
        self.assertTrue(any('hash changed' in e for e in self.validate([self.old, wrong])))

    def test_invalid_or_non_effective_supersession_never_retires_an_effective_mapping(self):
        for fault in ('unknown', 'self', 'cycle', 'fork', 'path', 'type', 'rejected', 'partial', 'duplicate'):
            with self.subTest(fault=fault):
                old, new = deepcopy(self.old), deepcopy(self.new)
                rows = [old, new]
                if fault == 'unknown': new['supersedes'] = ['RTA-999999']
                elif fault == 'self': new['supersedes'] = [new['id']]
                elif fault == 'cycle': old['supersedes'] = [new['id']]
                elif fault == 'fork':
                    fork = deepcopy(new); fork['id'] = 'RTA-000003'; rows.append(fork)
                elif fault == 'path': new['artifact']['path'] = 'policies/opa/other.rego'
                elif fault == 'type': new['artifact']['type'] = 'controls'
                elif fault == 'rejected': new['decision']['status'] = 'rejected'
                elif fault == 'partial': new['decision']['equivalence'] = 'partial'
                else: new['supersedes'] = [old['id'], old['id']]
                self.assertTrue(any('supersession' in e for e in self.validate(rows)))

    def test_retired_mapping_retains_its_recorded_requirement_and_approval_checks(self):
        original_catalog = deepcopy(self.catalog)
        for fault in ('missing_revision', 'unauthorized_type', 'decision_missing', 'never_effective'):
            with self.subTest(fault=fault):
                self.catalog = deepcopy(original_catalog)
                old = deepcopy(self.old)
                if fault == 'missing_revision': old['requirement_ref'] = 'GRQ-999999@rev1'
                elif fault == 'unauthorized_type':
                    self.catalog['requirements'][0]['revisions'][0]['authorized_derivations'] = []
                elif fault == 'decision_missing':
                    old['decision']['decision_ref'] = 'docs/governance/change-requests/MISSING.md'
                else: self.catalog['requirements'][0]['revisions'][0]['status'] = 'approved'
                self.assertTrue(self.validate([old, self.new]))

    def test_old_adoption_can_be_historical_after_git_authority_but_current_adoption_cannot(self):
        ledger = {'sources': [{'source_id': 'SRC-1', 'authority_mode': 'git_authoritative'}]}
        self.assertEqual(self.validate([self.old, self.new], ledger), [])
        new = deepcopy(self.new); new['decision']['kind'] = 'adoption'
        self.assertTrue(any('legacy adoption' in e for e in self.validate([self.old, new], ledger)))

    def test_recorded_policy_review_uses_exact_retired_mapping_not_current_policy_bytes(self):
        review = {'review_id': 'OPA-SYNTHETIC-OLD', 'status': 'decided',
            'mappings': [{'requirement_ref': self.old['requirement_ref'], 'policy_path': self.path,
                'policy_sha256': self.old['artifact']['sha256'], 'assessment': 'equivalent'}],
            'summary': {'mapping_count': 1, 'policy_file_count': 1, 'equivalent': 1,
                'partial': 0, 'not_equivalent': 0, 'effective_register_entries': 1},
            'decision': {'decision_ref': self.old['decision']['decision_ref'],
                'approved': [self.old['requirement_ref']], 'withheld': [], 'rejected': [],
                'correction_required': []}}
        path = self.root / 'docs/governance/review-packets/OPA-SYNTHETIC-OLD/review.json'
        path.parent.mkdir(parents=True); path.write_text(json.dumps(review))
        def checked(value):
            path.write_text(json.dumps(value)); errors = []
            with patch.object(validator, 'ROOT', self.root), \
                    patch.object(validator, 'POLICY_REVIEW_ROOT', path.parents[1]), \
                    patch.object(validator, 'validate_schema'):
                validator.validate_policy_reviews(self.catalog, {'entries': [self.old, self.new]}, errors)
            return errors
        self.assertEqual(checked(review), [])
        bad = deepcopy(review); bad['mappings'][0]['policy_sha256'] = 'b' * 64
        self.assertTrue(checked(bad))
        bad = deepcopy(review); bad['decision']['decision_ref'] = self.new['decision']['decision_ref']
        self.assertTrue(checked(bad))
        bad = deepcopy(review); bad.update(status='decision_required', decision=None)
        self.assertTrue(checked(bad))

    def test_committed_mapping_entries_cannot_be_rewritten_or_deleted(self):
        before = {'entries': [self.old]}
        review_path = self.root / 'docs/governance/review-packets/OPA-SYNTHETIC-OLD/review.json'
        review_path.parent.mkdir(parents=True)
        old_review = {'status':'decided','decision':{'decided_by':'SYNTHETIC-owner'}}
        for mutation in ('unchanged', 'changed', 'deleted', 'review_changed', 'review_deleted'):
            rows = [deepcopy(self.old), deepcopy(self.new)]
            if mutation == 'changed': rows[0]['decision']['decided_by'] = 'SYNTHETIC-forged-history'
            elif mutation == 'deleted': rows.pop(0)
            p = self.root / 'model/requirements/requirement-to-artifact-register.yaml'
            p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({'entries': rows}))
            review_path.write_text(json.dumps(old_review))
            if mutation == 'review_changed':
                review_path.write_text(json.dumps({'status':'decision_required','decision':None}))
            elif mutation == 'review_deleted': review_path.unlink()
            errors = []
            def previous(base, path):
                return before if path == p else old_review if path == review_path else None
            def listing(args, **kwargs):
                names = str(review_path.relative_to(self.root)) if args[-1] == 'docs/governance/review-packets' else ''
                return subprocess.CompletedProcess(args, 0, stdout=names, stderr='')
            with patch.object(validator, 'ROOT', self.root), patch.object(validator, 'ARTIFACT_REGISTER', p), \
                    patch.object(validator, 'git_value', side_effect=previous), \
                    patch.object(validator.subprocess, 'run', side_effect=listing):
                validator.validate_immutable_history('SYNTHETIC-base', {'requirements': []}, [], errors)
            self.assertEqual(bool(errors), mutation != 'unchanged', errors)


if __name__ == '__main__':
    unittest.main()
