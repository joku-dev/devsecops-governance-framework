"""Synthetic pure join fixtures; real V1 analysis, no native authentication claim."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from lib import source_case_support as support, requirement_lifecycle
from lib.axiom_runtime.source_lifecycle import import_version,compare_sources,record_source_review
from lib.axiom_runtime.sources import SourceReference
from lib.axiom_runtime.crypto import canonical_bytes


def catalog(count=2,statement='Keep evidence.'):
    return {'requirements':[{'id':'GRQ-'+str(i).zfill(6),'active_revision':1,
        'revisions':[{'revision':1,'status':'effective','statement':statement}]} for i in range(1,count+1)]}


def inputs(before=None,after=None,decision='request_changes'):
    before=before or b'[DSCB-L1-REQ-001] Keep evidence.\n\n[DSCB-L1-REQ-002] Review findings.\n'
    after=after or b'[DSCB-L1-REQ-001] Keep evidence.\n\n[DSCB-L1-REQ-003] Review releases.\n'
    source=SourceReference('DECLARED-NATIVE','declared.md',None,'candidate','unverified')
    left=import_version(source,before);right=import_version(source,after)
    comparison=compare_sources(left,right)
    review=record_source_review(comparison,comparison_digest=comparison['comparison_digest'],decision=decision,
        rationale='Explicit synthetic recommendation, never owner adoption',reviewer_actor='synthetic-reviewer')
    graph={'repository_id':'repo_'+'1'*128,'review_job_id':'job_'+'1'*32,'review_result_digest':'2'*128,
        'comparison_job_id':'job_'+'2'*32,'comparison_result_digest':'3'*128,'comparison_digest':comparison['comparison_digest'],
        'originals':{side:{'job_id':'job_'+digit*32,'result_digest':digit*128,'original_evidence_id':digit*32,
            'receipt_digest':digit*128,'content_digest':version.source_digest} for side,digit,version in (('before','3',left),('after','4',right))}}
    registrations=[{'side':side,'source_id':source.source_id,'version':None,'sha256':hashlib.sha256(version.original_bytes).hexdigest(),
        'state':'unknown','version_state':'unspecified','matches':[],'formal_grq_import_eligible':False,'owner_decision_verified':False}
        for side,version in (('before',left),('after',right))]
    binding={'profile':'axiom-governance-context-observation-v1','source_kind':'trusted_controlled_root',
        **{key:'a'*64 for key in ('register_sha256','catalog_sha256','inventory_digest','helper_digest','schema_digest')},
        'registered_sources_scanned':0,'source_bytes_scanned':0,'git':{'availability':'unavailable_or_dirty','reviewed_commit':None},
        'observation_boundary':'before_after_not_atomic_snapshot','package_manifest_sha256':None}
    context=SimpleNamespace(catalog=catalog(),registrations=registrations,binding=binding,
        dcr={'execution':'not_run','reason':'no_representable_registered_scope','selected_ids':[],'report':None},assert_unchanged=lambda:None)
    return graph,comparison,review,context


class SourceCaseSupportTests(unittest.TestCase):
    def build(self,values):return support.build(*values,generated_at='2026-12-11T12:00:00Z')

    def test_real_catalog_analysis_for_each_explicit_delta_side_preserves_v1_results(self):
        values=inputs();before=deepcopy(values[:3]);result=self.build(values)
        self.assertEqual(len(result['grq']['rows']),4)
        for row in result['grq']['rows']:
            self.assertEqual(row['analysis'],requirement_lifecycle.analyze_statement(row['statement'],values[3].catalog))
            self.assertIn(row['side'],('before','after'));self.assertIn(row['source_requirement_id'],row['source_requirement_id'])
        self.assertEqual(values[:3],before)
        self.assertEqual(result['classification'],'current_decision_support');self.assertTrue(all(result[name] is False for name in support.FLAGS))
        self.assertIsNone(result['dcr']['report']);self.assertEqual(result['recorded_review']['decision'],'request_changes')

    def test_reject_recommend_and_changes_all_remain_nonadopting_decision_support(self):
        for decision in ('reject_candidate','recommend_approval','request_changes'):
            result=self.build(inputs(decision=decision));self.assertEqual(result['recorded_review']['decision'],decision)
            self.assertFalse(result['formal_grq_case_created']);self.assertFalse(result['source_adoption_verified'])

    def test_graph_review_original_and_context_mismatch_refused(self):
        for mutation in ('review','comparison','original','registration'):
            g,c,r,ctx=inputs()
            if mutation=='review':r['decision']='reject_candidate'
            elif mutation=='comparison':c['deltas'][0]['status']='removed'
            elif mutation=='original':g['originals']['after']['content_digest']['value']='0'*128
            else:ctx.registrations[0]['sha256']='0'*64
            with self.subTest(mutation=mutation),self.assertRaises(support.SourceCaseError):self.build((g,c,r,ctx))

    def test_actual_rows_times_catalog_budget_refuses_before_sequence_matcher(self):
        raw=lambda start:b'\n\n'.join(('[DSCB-L1-REQ-'+str(i).zfill(3)+'] Keep records.').encode() for i in range(start,start+15))
        g,c,r,ctx=inputs(raw(1),raw(31));ctx.catalog=catalog(5000)
        with patch.object(requirement_lifecycle,'analyze_statement',side_effect=AssertionError('expensive work began')):
            with self.assertRaisesRegex(support.SourceCaseError,'analysis_comparison_limit'):self.build((g,c,r,ctx))

    def test_actual_normalized_text_work_budget_refuses_before_sequence_matcher(self):
        g,c,r,ctx=inputs(b'[DSCB-L1-REQ-001] '+b'x'*4000,b'[DSCB-L1-REQ-001] '+b'y'*4000);ctx.catalog=catalog(100,'z'*20000)
        with patch.object(requirement_lifecycle,'analyze_statement',side_effect=AssertionError('expensive work began')):
            with self.assertRaisesRegex(support.SourceCaseError,'analysis_text_limit'):self.build((g,c,r,ctx))

    def test_strict_schema_flags_unknown_fields_and_preflight_dto_cap(self):
        value=self.build(inputs())
        for key in support.FLAGS:
            changed=deepcopy(value);changed[key]=True
            with self.assertRaises(support.SourceCaseError):support.validate(changed)
        value['private_server_path']='secret'
        with self.assertRaises(support.SourceCaseError):support.validate(value)
        with patch.object(support.json,'dumps',side_effect=AssertionError('unbounded serialization')):
            with self.assertRaisesRegex(support.SourceCaseError,'dto_byte_limit'):support.encoded(['x'*600000,'y'*600000])
