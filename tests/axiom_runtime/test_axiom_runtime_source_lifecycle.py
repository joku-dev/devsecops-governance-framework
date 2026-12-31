"""Original-source custody, V1 declaration/delta semantics and bound review records."""
from dataclasses import FrozenInstanceError, replace
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

from scripts.lib.axiom_runtime.contracts import JobCancelled
from scripts.lib.axiom_runtime.crypto import canonical_bytes
from scripts.lib.axiom_runtime.sources import ImportedRequirement, ParsedSource, SourceError, SourceReference
from scripts.lib.axiom_runtime.source_lifecycle import (
    MAX_FUZZY_COMPARISONS, SourceVersion, compare_sources, import_version,
    record_source_review, validate_version,
)


class SourceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.source = SourceReference('DSCB-STD', 'operator-labelled/original-source.txt', '1', 'candidate', 'unverified')
        self.raw = b'[DSCB-L1-REQ-001] Retain authenticated evidence.\n\n[DSCB-L1-REQ-002] Review findings.\n'

    def version(self, raw=None, **changes):
        return import_version(replace(self.source, **changes), self.raw if raw is None else raw)

    def comparison(self):
        return compare_sources(self.version(), self.version(self.raw.replace(b'Review findings.', b'Review critical findings.'), version='2'))

    def review(self, comparison=None, **changes):
        comparison = self.comparison() if comparison is None else comparison
        arguments = {'comparison_digest': comparison['comparison_digest'], 'decision': 'recommend_approval',
                     'rationale': 'Ready for source owner review; not an adoption decision.', 'reviewer_actor': 'oidc:server-verified-reviewer'}
        return record_source_review(comparison, **{**arguments, **changes})

    def test_exact_original_bytes_metadata_and_frozen_projection_are_retained(self):
        metadata = {'id': self.source.source_id, 'source_path': self.source.source_path, 'version': '1', 'notes': ['caller claim']}
        version = import_version(self.source, self.raw, source_metadata=metadata)
        metadata['notes'].append('later mutation')
        self.assertEqual(version.original_bytes, self.raw)
        self.assertEqual(json.loads(version.as_dict()['source_metadata_json'])['notes'], ['caller claim'])
        self.assertEqual(version.source, self.source)
        self.assertEqual(version.as_dict()['parsed']['requirements'][1]['locator'], 'line:3')
        self.assertNotIn('original_bytes', version.as_dict())
        with self.assertRaises(FrozenInstanceError): version.original_bytes = b'changed'
        self.assertEqual(validate_version(version)['source_digest']['algorithm'], 'sha512')

    def test_original_path_is_descriptive_and_never_opened(self):
        version = self.version(source_path='/not/opened/secret-file.txt')
        self.assertEqual(version.source.source_path, '/not/opened/secret-file.txt')
        self.assertEqual(len(version.as_dict()['parsed']['requirements']), 2)

    def test_added_changed_removed_and_equivalent_use_explicit_declarations(self):
        before = self.version(b'[DSCB-L1-REQ-001] Keep evidence.\n\n[DSCB-L1-REQ-002] Scan builds.\n\n[DSCB-L1-REQ-003] Review findings.\n')
        after = self.version(b'[DSCB-L1-REQ-001] Keep evidence.\n\n[DSCB-L1-REQ-002] Scan deployments.\n\n[DSCB-L1-REQ-004] Record releases.\n', version='2')
        result = compare_sources(before, after)
        self.assertEqual(result['summary'], {'added':1,'changed':1,'removed':1,'equivalent':1})
        self.assertEqual(result['before']['source']['version'], '1')
        self.assertEqual(result['after']['source']['version'], '2')
        self.assertEqual(result['after']['source_digest'], after.source_digest)
        self.assertFalse(result['derivation_authorized'])
        self.assertTrue(result['review_brief']['source_owner_decision_required'])

    def test_numbers_negation_and_hierarchy_are_not_hidden_by_similarity(self):
        for old, new in [
            (b'[DSCB-L1-REQ-001] The system SHALL retain evidence for 30 days.', b'[DSCB-L1-REQ-001] The system SHALL retain evidence for 90 days.'),
            (b'[DSCB-L1-REQ-001] The system SHALL retain evidence.', b'[DSCB-L1-REQ-001] The system SHALL NOT retain evidence.'),
            (b'# Production\n\n[DSCB-L1-REQ-001] Retain evidence.', b'# Sandbox\n\n[DSCB-L1-REQ-001] Retain evidence.'),
        ]:
            with self.subTest(old=old):
                result = compare_sources(self.version(old), self.version(new, version='2'))
                self.assertEqual(result['summary']['changed'], 1)
                self.assertEqual(result['summary']['equivalent'], 0)
        result = compare_sources(self.version(b'[DSCB-L1-REQ-001] The system SHALL retain evidence for 30 days.'),
            self.version(b'[DSCB-L1-REQ-001] The system SHALL retain evidence for 90 days.', version='2'))
        self.assertEqual(result['deltas'][0]['v1_suggested_status'], 'equivalent')

    def test_case_sensitive_paths_link_targets_and_comparison_operators_remain_visible(self):
        for old,new in [
            (b'[DSCB-L1-REQ-001] Retain records in /Evidence.', b'[DSCB-L1-REQ-001] Retain records in /evidence.'),
            (b'[DSCB-L1-REQ-001] Follow [policy](https://policy.example/v1).', b'[DSCB-L1-REQ-001] Follow [policy](https://policy.example/v2).'),
            (b'[DSCB-L1-REQ-001] Set the limit to <=30.', b'[DSCB-L1-REQ-001] Set the limit to <30.'),
        ]:
            with self.subTest(old=old):
                result=compare_sources(self.version(old),self.version(new,version='2'))
                self.assertEqual(result['summary']['changed'],1)
                self.assertEqual(result['summary']['equivalent'],0)
                self.assertEqual(result['deltas'][0]['candidate_requirement']['statement'],new.decode().split('] ',1)[1])

    def test_table_declared_strength_change_is_visible_even_with_unchanged_shall_text(self):
        raw=b'| ID | Strength | Context | Requirement |\n| --- | --- | --- | --- |\n| DSCB-L1-REQ-001 | MUST | Operations | The service SHALL retain evidence. |\n'
        result=compare_sources(self.version(raw),self.version(raw.replace(b'| MUST |',b'| SHOULD |'),version='2'))
        self.assertEqual(result['summary']['changed'],1)
        self.assertEqual(result['summary']['equivalent'],0)
        self.assertEqual(result['deltas'][0]['candidate_requirement']['declared_strength'],'SHOULD')
        self.assertEqual(result['deltas'][0]['target_requirement']['declared_strength'],'MUST')

    def test_cancelled_comparison_stops_before_and_between_bounded_phases(self):
        before=self.version();after=self.version(version='2')
        with self.assertRaises(JobCancelled):compare_sources(before,after,cancelled=lambda:True)
        visits=[]
        def cancelled():visits.append(True);return len(visits)>=3
        with self.assertRaises(JobCancelled):compare_sources(before,after,cancelled=cancelled)
        self.assertEqual(len(visits),3)

    def test_stable_ids_are_reserved_before_new_id_similarity_matches(self):
        before=self.version(b'[DSCB-L1-REQ-001] Retain authenticated evidence.')
        after=self.version(b'[DSCB-L1-REQ-777] Retain authenticated evidence.\n\n[DSCB-L1-REQ-001] Retire superseded policy.',version='2')
        result=compare_sources(before,after)
        self.assertEqual(result['summary'],{'added':1,'changed':1,'removed':0,'equivalent':0})
        changed=next(row for row in result['deltas'] if row['status']=='changed')
        self.assertEqual(changed['matched_identifier'],'DSCB-L1-REQ-001')

    def test_excess_matching_work_is_rejected_before_v1_similarity_execution(self):
        before=self.version(b'[DSCB-L1-REQ-001] '+b'a'*20000)
        after=self.version(b'[DSCB-L1-REQ-001] '+b'b'*20000,version='2')
        with patch('scripts.lib.axiom_runtime.source_lifecycle.compare_requirements') as matching:
            with self.assertRaisesRegex(SourceError,'matching_budget'):compare_sources(before,after)
            matching.assert_not_called()

    def test_multiline_rationale_preserves_allowed_whitespace_and_rejects_controls(self):
        rationale='Owner review follows.\n\n- Retain the source.\r\n\t- Resolve remaining authority.'
        self.assertEqual(self.review(rationale=rationale)['rationale'],rationale)
        for value in ('invalid\x00reason','invalid\x1breason','invalid\x7freason',' \n\t'):
            with self.subTest(value=value),self.assertRaises(SourceError):self.review(rationale=value)

    def test_duplicate_explicit_ids_fail_without_losing_any_declaration(self):
        raw = b'[DSCB-L1-REQ-001] First statement.\n\n[DSCB-L1-REQ-001] Different statement.\n'
        version = self.version(raw)
        self.assertEqual(len(version.as_dict()['parsed']['requirements']), 2)
        with self.assertRaisesRegex(SourceError, 'duplicate_requirement_identifier'):
            compare_sources(version, self.version(raw.replace(b'First', b'Changed'), version='2'))

    def test_prose_references_and_synthetic_row_ids_create_no_requirements(self):
        raw = b'The system MUST retain evidence.\n\nSee DSCB-L1-REQ-001 for details.\n\nDSCB-STD-SRC-001-REQ-001 Retain evidence.\n'
        version = self.version(raw)
        self.assertEqual(version.as_dict()['parsed']['requirements'], [])
        self.assertEqual(compare_sources(version, self.version(raw, version='2'))['summary'], dict.fromkeys(('added','changed','removed','equivalent'), 0))

    def test_changed_originals_without_declarations_require_manual_review(self):
        old = b'| `SYN-STD-SRC-001-REQ-035` | MUST | Levels | Level three extends level two. |'
        new = old.replace(b'two.', b'one.')
        before = self.version(old)
        value = compare_sources(before, self.version(new, version='2'))
        self.assertEqual(value['deltas'], [])
        self.assertNotEqual(value['before']['source_sha256'], value['after']['source_sha256'])
        self.assertFalse(value['review_brief']['complete_extraction'])
        self.assertIn('changed_originals_without_explicit_declarations', value['review_brief']['extraction_warnings'])
        for decision in ('request_changes', 'reject_candidate'):
            self.assertFalse(self.review(value, decision=decision)['derivation_authorized'])
        with self.assertRaisesRegex(SourceError, 'incomplete_extraction'):
            self.review(value)
        # Reconstruct the persisted pre-guard comparison with its original digest.
        value['review_brief'].update(complete_extraction=True, extraction_warnings=[])
        del value['comparison_digest']
        import hashlib
        value['comparison_digest'] = hashlib.sha512(canonical_bytes(value)).hexdigest()
        snapshot = canonical_bytes(value)
        with self.assertRaisesRegex(SourceError, 'incomplete_extraction'):
            self.review(value)
        self.assertEqual(self.review(value, decision='request_changes')['decision'], 'request_changes')
        self.assertEqual(canonical_bytes(value), snapshot)
        same = compare_sources(before, self.version(old, version='2'))
        self.assertEqual(same['review_brief']['extraction_warnings'], [])
        self.assertEqual(self.review(same)['review_semantics'], 'recommendation_only')

    def test_caller_author_and_approved_claims_do_not_grant_priority_or_authority(self):
        source = replace(self.source, status='approved', identifier_origin='author_provided')
        before = import_version(source, self.raw, source_metadata={'status':'approved','identifier_origin':'author_provided','verified':True})
        result = compare_sources(before, import_version(replace(source, version='2'), self.raw))
        for row in result['deltas']:
            self.assertEqual(row['candidate_requirement']['identification_class'], 'explicit_identifier')
            self.assertEqual(row['candidate_requirement']['intake_priority'], 'unassigned')
        self.assertFalse(result['governance_source_decision_verified'])
        self.assertFalse(result['derivation_authorized'])
        self.assertEqual(result['after']['identifier_provenance'], 'declared_unverified')

    def test_markdown_text_and_docx_keep_the_same_explicit_semantics(self):
        raw = b'[DSCB-L1-REQ-001] Retain authenticated evidence.'
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as archive:
            archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>[DSCB-L1-REQ-001] Retain authenticated evidence.</w:t></w:r></w:p></w:body></w:document>')
        text = self.version(raw)
        markdown = self.version(raw, version='2', source_path='source.md')
        docx = self.version(data.getvalue(), version='3', source_path='source.docx')
        self.assertEqual(compare_sources(text, markdown)['summary']['equivalent'], 1)
        result = compare_sources(markdown, docx)
        self.assertEqual(result['summary']['equivalent'], 1)
        self.assertEqual(result['deltas'][0]['candidate_requirement']['source_locator'], 'paragraph:1')
        self.assertNotEqual(result['before']['source_digest'], result['after']['source_digest'])

    def test_docx_hidden_hyperlink_targets_do_not_create_false_complete_equivalence(self):
        def document(target):
            data=io.BytesIO()
            with zipfile.ZipFile(data,'w') as archive:
                archive.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body><w:p><w:r><w:t>[DSCB-L1-REQ-001] Follow </w:t></w:r><w:hyperlink r:id="r1"><w:r><w:t>policy</w:t></w:r></w:hyperlink></w:p></w:body></w:document>')
                archive.writestr('word/_rels/document.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="'+target+'" TargetMode="External"/></Relationships>')
            return data.getvalue()
        before=self.version(document('https://policy.example/v1'),source_path='source.docx')
        after=self.version(document('https://policy.example/v2'),source_path='source.docx',version='2')
        comparison=compare_sources(before,after)
        self.assertFalse(comparison['review_brief']['complete_extraction'])
        self.assertEqual(comparison['summary']['equivalent'],0)
        self.assertEqual(comparison['summary']['changed'],1)
        with self.assertRaisesRegex(SourceError,'incomplete_extraction'):self.review(comparison)
        self.assertEqual(self.review(comparison,decision='request_changes')['decision'],'request_changes')

    def test_new_trusted_structured_adapter_connects_without_document_branches(self):
        class Adapter:
            adapter_id = 'synthetic-structured-source'
            def parse(self, payload, source):
                body = json.loads(payload)
                return ParsedSource('structured-fixture', tuple(ImportedRequirement(row['id'], row['statement'], 'item:'+str(n), n)
                    for n,row in enumerate(body['requirements'], 1)), structured_json=payload.decode())
        first = b'{"requirements":[{"id":"DSCB-L1-REQ-001","statement":"Retain evidence."}]}'
        second = first.replace(b'Retain evidence.', b'Retain signed evidence.')
        before = import_version(replace(self.source, source_path='source.json'), first, Adapter())
        after = import_version(replace(self.source, source_path='source.json', version='2'), second, Adapter())
        result = compare_sources(before, after)
        self.assertEqual(result['summary']['changed'], 1)
        self.assertEqual(result['after']['adapter_id'], Adapter.adapter_id)
        with self.assertRaisesRegex(SourceError, 'adapter_verification_required'):
            validate_version(SourceVersion(before.original_bytes, before.import_json))

    def test_mutated_original_or_fabricated_projection_is_rejected(self):
        version = self.version()
        with self.assertRaisesRegex(SourceError, 'version_binding_invalid'):
            validate_version(replace(version, original_bytes=self.raw+b'changed'))
        projection = version.as_dict(); projection['parsed']['requirements'][0]['statement'] = 'Fabricated content.'
        forged = SourceVersion(version.original_bytes, canonical_bytes(projection).decode())
        with self.assertRaisesRegex(SourceError, 'projection_mismatch'): validate_version(forged)

    def test_same_version_label_with_different_originals_is_visible(self):
        result = compare_sources(self.version(), self.version(self.raw.replace(b'Review', b'Retain')))
        self.assertTrue(result['version_label_reused_with_different_bytes'])
        self.assertNotEqual(result['before']['source_digest'], result['after']['source_digest'])

    def test_recommendation_is_bound_to_both_versions_and_is_never_source_adoption(self):
        comparison = self.comparison()
        review = self.review(comparison, decision_ref='GCR-2026-195')
        self.assertEqual(review['comparison_digest'], comparison['comparison_digest'])
        self.assertEqual(review['before'], comparison['before'])
        self.assertEqual(review['after'], comparison['after'])
        self.assertEqual(review['review_semantics'], 'recommendation_only')
        self.assertTrue(review['source_owner_decision_required'])
        self.assertFalse(review['source_register_updated'])
        self.assertFalse(review['governance_source_decision_verified'])
        self.assertFalse(review['derivation_authorized'])

    def test_altered_comparison_or_stale_expected_digest_prevents_review(self):
        comparison = self.comparison()
        changed = json.loads(json.dumps(comparison)); changed['after']['source']['version'] = 'replacement'
        with self.assertRaisesRegex(SourceError, 'review_binding_mismatch'): self.review(changed)
        with self.assertRaisesRegex(SourceError, 'review_binding_mismatch'):
            self.review(comparison, comparison_digest='0'*128)

    def test_decision_fields_are_typed_and_no_promotion_decision_is_accepted(self):
        for decision in ('approve', 'replacement_confirmed', 'activate', [], None):
            with self.subTest(decision=decision), self.assertRaises(SourceError): self.review(decision=decision)
        for actor in ('', 'bad\nactor', True):
            with self.subTest(actor=actor), self.assertRaises(SourceError): self.review(reviewer_actor=actor)

    def test_original_bytes_can_reconstruct_a_stored_document_version(self):
        version = self.version()
        restored = SourceVersion(version.original_bytes, version.import_json)
        self.assertEqual(validate_version(restored), validate_version(version))


if __name__ == '__main__': unittest.main()
