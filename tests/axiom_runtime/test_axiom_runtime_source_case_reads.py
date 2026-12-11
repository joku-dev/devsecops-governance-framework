"""Real encrypted source/review closure; no fabricated approval or model write."""
from copy import deepcopy
import base64
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, digest, principal_key, repository_identity
from lib.axiom_runtime import source_case_reads as reader
from lib.axiom_runtime.evidence import EvidenceError


class SourceCaseFixture:
    def initialize(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-source-case-')
        self.addCleanup(temporary.cleanup); self.folder = Path(temporary.name)
        self.repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': 'source-case', 'path': 'team/source'}
        self.repo = repository_identity(self.repository)[0]
        issuer = 'https://identity.example'
        self.config = {'state_root': str(self.folder / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [self.repository],
            'oidc': {'issuer': issuer, 'audience': 'axiom', 'jwks_url': issuer + '/jwks',
                'grants': {'operator': {self.repo: ['operator']}, 'reviewer': {self.repo: ['reviewer']}}}}
        self.app = create_runtime(self.config); self.addCleanup(self.app.close)
        self.operator, self.reviewer = principal_key(issuer, 'operator'), principal_key(issuer, 'reviewer')
        self.counter = 0

    def run_job(self, kind, payload, actor=None):
        actor = actor or self.operator; self.counter += 1
        prepared = self.app.prepare_submission(kind, self.repo, payload, actor=actor)
        job = self.app.jobs.submit(kind, self.repo, prepared, actor=actor, idempotency_key='case-' + str(self.counter))
        self.app.jobs.run_one(self.app.handlers)
        saved = self.app.jobs.get(job['id']); self.assertEqual('succeeded', saved['state'], saved.get('error'))
        return saved

    def chain(self):
        sources = []
        for version, days in (('1', '30'), ('2', '90')):
            sources.append(self.run_job('intake_source', {'source_id': 'DECLARED-POLICY', 'source_path': 'untrusted/label.txt',
                'format': 'text', 'version': version, 'content_base64': base64.b64encode(
                    ('[DSCB-L1-REQ-001] Retain authenticated evidence for ' + days + ' days.\n').encode()).decode()}))
        compared = self.run_job('compare_sources', {'old_source_job_id': sources[0]['id'], 'new_source_job_id': sources[1]['id']})
        reviewed = self.run_job('record_source_review', {'comparison_job_id': compared['id'],
            'comparison_digest': compared['result']['comparison']['comparison_digest'],
            'decision': 'request_changes', 'rationale': 'An accountable source owner must decide retention.'}, self.reviewer)
        return *sources, compared, reviewed


class SourceCaseReadTests(SourceCaseFixture, unittest.TestCase):
    def setUp(self): self.initialize()

    def test_real_two_originals_comparison_and_independent_review_bind_all_receipts(self):
        before, after, compared, reviewed = self.chain()
        saved = {job['id']: (deepcopy(job), self.app.jobs.events(job['id'])) for job in self.app.jobs.list_jobs(self.repo)}
        graph, comparison, review, sources = reader._closure(self.app, reviewed, self.app.assert_operating_lease)
        self.assertEqual(graph['review_result_digest'], digest(reviewed['result']))
        self.assertEqual(graph['comparison_result_digest'], digest(compared['result']))
        self.assertEqual(comparison, compared['result']['comparison']); self.assertEqual(review, reviewed['result']['review'])
        self.assertEqual([x['version'] for x in sources], ['1', '2'])
        for side, source in (('before', before), ('after', after)):
            binding = graph['originals'][side]
            self.assertEqual(binding['job_id'], source['id']); self.assertEqual(binding['content_digest'], source['result']['original_content_digest'])
            self.assertEqual(binding['result_digest'], digest(source['result']))
        self.assertEqual(saved, {job['id']: (job, self.app.jobs.events(job['id'])) for job in self.app.jobs.list_jobs(self.repo)})

    def test_nonreview_cross_repository_and_changed_supplied_review_are_rejected(self):
        before, after, compared, reviewed = self.chain()
        for value in (before, compared, {**reviewed, 'state': 'running'}, {**reviewed, 'repository_id': 'repo_' + '0' * 128},
                      {**reviewed, 'result': {**reviewed['result'], 'derivation_authorized': True}}):
            with self.subTest(id=value['id']), self.assertRaises(RuntimeFault):
                reader._closure(self.app, value, self.app.assert_operating_lease)

    def test_actual_missing_original_comparison_and_review_receipts_fail_closed(self):
        before, after, compared, reviewed = self.chain()
        for job, field in ((before, 'original_evidence_id'), (compared, 'comparison_evidence_id'), (reviewed, 'review_evidence_id')):
            receipt = self.app.evidence.root / 'receipts' / self.app.evidence._repo(self.repo) / (job['result'][field] + '.receipt')
            withheld = self.folder / 'withheld.receipt'; receipt.rename(withheld)
            try:
                with self.assertRaises((RuntimeFault, EvidenceError, OSError)):
                    reader._closure(self.app, reviewed, self.app.assert_operating_lease)
            finally: withheld.rename(receipt)

    def test_real_original_comparison_and_review_ciphertext_changes_are_rejected(self):
        before, after, compared, reviewed = self.chain()
        for job, field in ((before, 'original_evidence_id'), (compared, 'comparison_evidence_id'), (reviewed, 'review_evidence_id')):
            _, receipt = self.app.evidence.get(self.repo, job['result'][field])
            path = self.app.evidence.root / 'blobs' / (receipt['content_digest']['value'] + '.blob')
            raw = path.read_bytes(); path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            try:
                with self.assertRaises((RuntimeFault, EvidenceError)):
                    reader._closure(self.app, reviewed, self.app.assert_operating_lease)
            finally: path.write_bytes(raw); path.chmod(0o600)

    def test_current_adapter_revalidation_is_real_and_operating_lease_checked_between_phases(self):
        *_, reviewed = self.chain()
        with patch('lib.axiom_runtime.source_lifecycle.validate_version', side_effect=RuntimeFault('actual_current_adapter_refusal', 409)) as called:
            with self.assertRaisesRegex(RuntimeFault, 'actual_current_adapter_refusal'):
                reader._closure(self.app, reviewed, self.app.assert_operating_lease)
            self.assertTrue(called.called)
        visits = []
        def check():
            visits.append(True)
            if len(visits) == 3: raise RuntimeFault('runtime_lease_lost', 409)
        with self.assertRaisesRegex(RuntimeFault, 'runtime_lease_lost'): reader._closure(self.app, reviewed, check)
        self.assertEqual(len(visits), 3)
