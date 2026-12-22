"""SYNTHETIC sources/keys: actual formal CLI using the existing native v2 port."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import unittest

from tests import test_requirement_lifecycle_operator as fixture
from tests.test_explicit_requirement_blocks_v2 import docx, paragraph, numbering

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime.sources import DocumentSourceAdapterV2, SourceReference, import_source
from lib.axiom_runtime.crypto import canonical_bytes

RAW = b'[DSCB-L1-REQ-003] Branch protection MUST retain:\n- two reviewers\n- an immutable receipt\n'


class RequirementStructuralImportTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.RequirementLifecycleOperatorTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        for name in ('scripts/lib/axiom_runtime/sources.py', 'scripts/lib/axiom_runtime/crypto.py',
                     'scripts/lib/explicit_requirement_blocks_v2.py'):
            target = self.f.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.old_case_bytes = (self.f.root / self.f.case).read_bytes()
        self.case_id = 'RLC-SYNTHETIC-STRUCTURAL'
        self.case_path = 'model/requirements/lifecycle-cases/' + self.case_id + '.json'
        self.source_id = 'SYNTHETIC-REQ-002'

    def register(self, raw=RAW, suffix='.md', status='approved'):
        path = 'docs/governance/source-documents/SYNTHETIC-structural' + suffix
        target = self.f.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        register = self.f.load(self.f.register)
        register['documents'] = [r for r in register['documents'] if r['id'] != self.source_id]
        register['documents'].append({'id': self.source_id, 'status': status, 'source_path': path,
            'owner': 'SYNTHETIC-owner', 'version': '1', 'governance_domains': ['devsecops']})
        self.f.save(self.f.register, register)
        return path

    def import_args(self, adapter='documents-v2'):
        args = ['import-source', '--case-id', self.case_id, '--source-id', self.source_id]
        return args if adapter is None else [*args, '--source-adapter', adapter]

    def decision_args(self):
        return ['decide', '--case-id', self.case_id, '--proposal-id', self.case_id + '-P0001',
            '--disposition', 'approve', '--classification', 'change', '--target', 'GRQ-000001',
            '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
            '--rationale', 'SYNTHETIC complete structural clauses', '--decision-ref', self.f.decision,
            '--authorized-derivation', 'policies']

    def test_native_and_formal_markdown_text_docx_have_identical_complete_parsed_binding(self):
        raw_docx = docx(paragraph('[DSCB-L1-REQ-003] Branch protection MUST retain:') +
            paragraph('two reviewers', number=1) + paragraph('an immutable receipt', number=1),
            nums=numbering())
        for suffix, raw in [('.md', RAW), ('.txt', RAW), ('.docx', raw_docx)]:
            with self.subTest(format=suffix):
                # Each admission is a different explicitly registered source and case.
                self.case_id = 'RLC-SYNTHETIC-STRUCTURAL-' + suffix[1:].upper()
                self.case_path = 'model/requirements/lifecycle-cases/' + self.case_id + '.json'
                self.source_id = 'SYNTHETIC-REQ-' + suffix[1:].upper()
                path = self.register(raw, suffix)
                self.f.call(*self.import_args())
                case = self.f.load(self.case_path)
                native = import_source(SourceReference(self.source_id, path, '1', 'candidate'),
                                       raw, DocumentSourceAdapterV2()).as_dict()
                self.assertEqual(case['source']['source_sha256'], native['source_sha256'])
                self.assertEqual(case['source']['extraction']['parsed_sha256'],
                                 hashlib.sha256(canonical_bytes(native['parsed'])).hexdigest())
                statement = case['proposals'][0]['statement']
                self.assertEqual(statement, native['parsed']['requirements'][0]['statement'])
                self.assertIn('two reviewers', statement)
                self.assertIn('an immutable receipt', statement)
                self.assertIsNone(case['proposals'][0]['decision'])
                self.assertIsNone(case['proposals'][0]['activation'])
                structure = json.loads(native['parsed']['structured_json'])
                self.assertEqual(len(structure['requirements'][0]['segments']), 3)
                if suffix == '.docx':
                    self.assertIn('numbering', [part['role'] for part in structure['source_parts']])
        self.assertEqual((self.f.root / self.f.case).read_bytes(), self.old_case_bytes)

    def test_default_and_explicit_v1_keep_old_statement_and_do_not_add_bindings(self):
        self.register()
        self.f.call(*self.import_args(None))
        case = self.f.load(self.case_path)
        self.assertNotIn('extraction', case['source'])
        self.assertEqual(case['proposals'][0]['statement'], 'Branch protection MUST retain:')
        self.assertEqual((self.f.root / self.f.case).read_bytes(), self.old_case_bytes)

    def test_candidate_duplicate_pdf_and_malformed_structures_publish_nothing(self):
        for label, raw, suffix, status in [
            ('candidate', RAW, '.md', 'candidate'),
            ('duplicate', RAW + RAW, '.md', 'approved'),
            ('pdf', b'SYNTHETIC not a PDF', '.pdf', 'approved'),
            ('docx', b'SYNTHETIC invalid OPC', '.docx', 'approved'),
            ('html', b'<div>[DSCB-L1-REQ-003] Not supported</div>', '.md', 'approved'),
            ('unlabelled', b'The system MUST retain evidence.', '.md', 'approved'),
        ]:
            with self.subTest(refusal=label):
                self.register(raw, suffix, status)
                before = self.f.state()
                self.f.call(*self.import_args(), expected=1)
                self.assertEqual(self.f.state(), before)
                self.assertFalse((self.f.root / self.case_path).exists())

    def test_unknown_adapter_refuses_before_creating_a_case(self):
        self.register()
        before = self.f.state()
        result = self.f.raw_call(self.import_args('os.system'))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.f.state(), before)

    def test_shortened_statement_or_changed_binding_refuses_even_unsigned_preview(self):
        self.register()
        self.f.call(*self.import_args())
        original = self.f.load(self.case_path)
        for mutation in ('statement', 'digest', 'profile', 'warnings', 'null'):
            case = deepcopy(original)
            if mutation == 'statement': case['proposals'][0]['statement'] = 'Branch protection MUST retain:'
            elif mutation == 'digest': case['source']['extraction']['parsed_sha256'] = '0' * 64
            elif mutation == 'profile': case['source']['extraction']['adapter_id'] = 'documents-v3'
            elif mutation == 'warnings': case['source']['extraction']['warnings'] = ['SYNTHETIC hidden warning']
            else: case['source']['extraction'] = None
            self.f.write(self.case_path, json.dumps(case))
            before = self.f.state()
            args = self.decision_args()
            result = self.f.raw_call(['prepare-decision', *args[1:]])
            self.assertEqual(result.returncode, 1, (mutation, result.stdout, result.stderr))
            self.assertEqual(self.f.state(), before)

    def test_signature_cannot_move_from_structural_case_to_a_shortened_v1_case(self):
        self.register()
        self.f.call(*self.import_args())
        signed = self.f.signed_arguments(self.decision_args())
        case = self.f.load(self.case_path)
        del case['source']['extraction']
        case['proposals'][0]['statement'] = 'Branch protection MUST retain:'
        self.f.write(self.case_path, json.dumps(case))
        before = self.f.state()
        result = self.f.raw_call(signed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(self.f.state(), before)

    def test_review_queue_reuses_the_bound_adapter_and_retains_all_clauses(self):
        self.register()
        self.f.call(*self.import_args())
        args = ('next-decision', '--case-id', self.case_id, '--queue-json')
        case = self.f.load(self.case_path)
        before = self.f.state()
        queue = json.loads(self.f.call(*args).stdout)
        self.assertEqual(queue['warnings'], case['source']['extraction']['warnings'])
        self.assertEqual(queue['open_proposals'][0]['source_basis'], 'documents-v2')
        self.assertEqual(queue['open_proposals'][0]['statement'], case['proposals'][0]['statement'])
        self.assertEqual(self.f.state(), before)
        case['proposals'][0]['statement'] = 'Shortened'
        self.f.write(self.case_path, json.dumps(case))
        self.assertEqual(self.f.call(*args, expected=1).stdout, '')

    def test_signed_decision_activation_preserve_full_clauses_and_bound_owner_receipts(self):
        self.register()
        self.f.call(*self.import_args())
        self.f.call(*self.decision_args())
        self.f.call('activate', '--case-id', self.case_id, '--effective-from', '2026-12-14',
                    '--commit', 'b' * 40, '--owner', 'SYNTHETIC-owner')
        case = self.f.load(self.case_path)
        active = self.f.load(self.f.catalog)['requirements'][0]['revisions'][-1]
        self.assertEqual(active['statement'], case['proposals'][0]['statement'])
        self.assertIn('an immutable receipt', active['statement'])
        receipts = [json.loads(p.read_text()) for p in
                    (self.f.root / 'model/requirements/owner-approvals').glob('*.json')]
        self.assertEqual({r['payload']['purpose'] for r in receipts}, {'decide', 'activate'})
        for receipt in receipts:
            self.assertEqual(receipt['payload']['context']['source']['extraction'], case['source']['extraction'])
        self.assertEqual((self.f.root / self.f.case).read_bytes(), self.old_case_bytes)

    def test_parser_review_warnings_remain_visible_and_bound(self):
        self.register(RAW + b'```\nSYNTHETIC unclosed example\n')
        self.f.call(*self.import_args())
        case = self.f.load(self.case_path)
        self.assertEqual(case['source']['extraction']['warnings'], ['markdown_unclosed_fence_review_required'])
        args = self.decision_args()
        preview = self.f.raw_call(['prepare-decision', *args[1:]])
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)['context']['source']['extraction'], case['source']['extraction'])

    def test_cross_proposal_target_checks_v2_clauses_without_reapproving_historical_admission(self):
        self.register()
        self.f.call(*self.import_args())
        self.f.call(*self.decision_args())
        self.f.call('activate', '--case-id', self.case_id, '--effective-from', '2026-12-14',
                    '--commit', 'b' * 40, '--owner', 'SYNTHETIC-owner')
        register = self.f.load(self.f.register)
        register['documents'][-1]['status'] = 'candidate'
        self.f.save(self.f.register, register)
        # A distinct original case may refer to this already activated proposal.
        # Today's candidate register status must not revoke its retained content.
        args = ['prepare-decision', '--case-id', 'RLC-SYNTHETIC',
            '--proposal-id', 'RLC-SYNTHETIC-P0001', '--disposition', 'approve',
            '--classification', 'duplicate', '--target', self.case_id + '-P0001',
            '--decided-by', 'SYNTHETIC-owner', '--decision-role', 'governance-owner',
            '--rationale', 'SYNTHETIC historical duplicate target', '--decision-ref', self.f.decision]
        preview = self.f.raw_call(args)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        target = json.loads(preview.stdout)['context']['proposal_targets'][0]
        self.assertIn('an immutable receipt', target['proposal']['statement'])
        case = self.f.load(self.case_path)
        case['proposals'][0]['statement'] = 'Branch protection MUST retain:'
        self.f.write(self.case_path, json.dumps(case))
        before = self.f.state()
        refused = self.f.raw_call(args)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn('bound structural source', refused.stderr)
        self.assertEqual(self.f.state(), before)
