"""Pure index differential proof; history authentication/eligibility stays outside.

Generated rows are SYNTHETIC. The separate pinned90-original Git comparison
reads real historical bytes without root/actor/model reevaluation or rewrites.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime import assurance_replay_index as index
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault
from lib.result_ledger import (REPLAY_CONTEXT_FIELDS, apply_replay_assessment,
                               replay_context)

REVISION = '6d9cddc329e523d747b5a91472bf9cba0cf3609f'
KERNEL_SHA = 'b16ec64a034326e92fb44dea365903f3bf8b7309c00dd6d6d1d01dbe4c099f1c'


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def trust(*, repo='SYN/team', commit='a' * 40, workflow='SYN workflow', run='1',
          attempt=1, artifact='SYN artifact', archive='b' * 64,
          subjects=(('scan', 'c' * 64),), evidence_type='vulnerability_scan'):
    source = dict(zip(REPLAY_CONTEXT_FIELDS, (repo, commit, workflow, run, attempt, artifact)))
    if archive is not None:
        source['artifact_digest'] = archive
    return {'model_id': 'evidence-trust-model-v1', 'capture': {
        'evidence_type': evidence_type, 'source': source,
        'subjects': [{'id': name, 'algorithm': 'sha256', 'digest': value}
                     for name, value in subjects]}}


def row(number, value, **kw):
    return index.FrozenReplayRow(identity='SYN-row-' + str(number), sequence=number + 1,
        recorded_at='2026-12-13T00:00:00Z', origin_reference='SYN-origin-' + str(number),
        trust_json=encoded(value), **kw)


def typed(current, prior, domain):
    left = current['capture'].get('evidence_type')
    right = prior['capture'].get('evidence_type')
    return (bool(left and left == right) if domain == 'container_typed' else
            not (left and right and left != right and replay_context(current) == replay_context(prior)))


def core(value):
    value = deepcopy(value)
    value['capture']['source'].pop('artifact_digest', None)
    return value


def check(value, prior):
    answer = apply_replay_assessment(value, prior)
    return next(c for c in answer['checks'] if c['id'] == 'replay_key_unique')


def minimal(value):
    # Transparent known Trust field projection only: no inferred identity,
    # signature/context status, eligibility, roots or model interpretation.
    capture = value['capture']; source = capture['source']
    return {'model_id': value['model_id'], 'capture': {
        'evidence_type': capture.get('evidence_type'),
        'source': {k: source[k] for k in (*REPLAY_CONTEXT_FIELDS, 'artifact_digest') if k in source},
        'subjects': [{k: s[k] for k in ('id', 'algorithm', 'digest')}
                     for s in capture['subjects']]}}


class ReplayIndexTests(unittest.TestCase):
    def assert_differential(self, candidate, originals, rows, selected_index=None):
        selected_index = selected_index or index.build_index(rows)
        reports = []
        for domain in ('generic', 'container_typed'):
            all_prior = [p for p in originals if typed(candidate, p, domain)]
            selected = selected_index.relevant(encoded(minimal(candidate)), domain=domain)
            actual_prior = [json.loads(r.trust_json) for r in selected]
            self.assertEqual(len(selected), len({r.identity for r in selected}))
            expected_order = [r.identity for r in rows if r.identity in {s.identity for s in selected}]
            self.assertEqual([r.identity for r in selected], expected_order)
            expected = check(candidate, all_prior)
            actual = check(candidate, actual_prior)
            self.assertEqual(actual, expected)  # WHOLE protected check, including exact reason/keys.
            candidate_core = core(candidate)
            full_core = [core(p) for p in all_prior
                         if replay_context(core(p)) == replay_context(candidate_core)]
            chosen_core = [core(p) for p in actual_prior
                           if replay_context(core(p)) == replay_context(candidate_core)]
            expected_core, actual_core = check(candidate_core, full_core), check(candidate_core, chosen_core)
            self.assertEqual(actual_core, expected_core)
            reports.append({'domain': domain, 'full_check': expected, 'indexed_check': actual,
                            'full_core_check': expected_core, 'indexed_core_check': actual_core,
                            'full_rows': len(all_prior), 'indexed_rows': len(selected)})
        return reports

    def test_exact_v1_idempotent_pass_conflict_and_legacy_repackaging_reasons(self):
        candidate = trust()
        scenarios = [
            ([trust()], 'pass', 'An identical replay key already exists; intake is idempotent.'),
            ([trust(subjects=(('scan', 'd' * 64),))], 'fail',
             'The same run context was previously recorded with different subject digests.'),
            ([trust(repo='SYN/foreign')], 'fail',
             'A subject digest was reused across an incompatible repository, commit, or artifact context.'),
        ]
        for prior, result, reason in scenarios:
            with self.subTest(reason=reason):
                rows = tuple(row(i, p) for i, p in enumerate(prior))
                checks = self.assert_differential(candidate, prior, rows)
                self.assertEqual((checks[0]['full_check']['result'], checks[0]['full_check']['reason']), (result, reason))
        candidate = trust(subjects=(('control_evaluation_report', 'c' * 64),))
        for prior in (trust(repo='SYN/foreign', archive='d' * 64), trust(repo='SYN/foreign', archive=None)):
            prior['capture']['subjects'] = deepcopy(candidate['capture']['subjects'])
            reports = self.assert_differential(candidate, [prior], (row(0, prior),))
            self.assertEqual(reports[0]['full_check']['result'], 'pass')
            self.assertEqual(reports[0]['full_check']['reason'],
                'Digest reuse is confined to the same repository, commit, and artifact context.')

    def test_generated_broad_corpus_differential_with_incomplete_mixed_and_multiple_collisions(self):
        rng = random.Random(21705)
        values = []
        for i in range(280):
            value = trust(repo='SYN/repo' + str(rng.randrange(5)), commit=str(rng.randrange(4)) * 40,
                workflow='workflow' + str(rng.randrange(3)), run=str(rng.randrange(9)),
                attempt=rng.randrange(1, 4), artifact='artifact' + str(rng.randrange(3)),
                archive=None if i % 4 == 0 else str(rng.randrange(10)) * 64,
                evidence_type=(None, 'vulnerability_scan', 'sbom', 'governance_result')[i % 4],
                subjects=tuple((name, str(rng.randrange(10)) * 64) for name in ('scan', 'document')))
            if i % 11 == 0: value['capture']['source'].pop('workflow_name')
            if i % 17 == 0: value['capture']['source']['run_attempt'] = None
            if i % 23 == 0: value['capture']['subjects'] = []
            values.append(value)
        rows = tuple(row(i, value) for i, value in enumerate(values))
        selected = index.build_index(rows)
        for candidate in values + [trust(), trust(subjects=()), trust(evidence_type=None)]:
            self.assert_differential(candidate, values, rows, selected)

    def test_selection_preserves_incomplete_rows_subject_value_reuse_and_unsorted_input_order(self):
        candidate = trust()
        missing = trust(); missing['capture']['source'].pop('run_id')
        different_id = trust(subjects=(('different_subject_id', 'c' * 64),))
        raw = trust(subjects=())
        repack = trust(archive='d' * 64, subjects=(('other', 'e' * 64),))
        unrelated = trust(repo='else', run='unrelated', subjects=(('unused', 'f' * 64),))
        values = [repack, missing, unrelated, raw, different_id]
        rows = tuple(replace(row(i, v), sequence=8-i) for i, v in enumerate(values))
        answer = index.build_index(rows).relevant(encoded(candidate), domain='generic')
        self.assertEqual(answer, (rows[0], rows[1], rows[3], rows[4]))
        self.assert_differential(candidate, values, rows)

    def test_typed_domain_filter_preserves_raw_vs_core_distinction_and_missing_type(self):
        candidate = trust()
        other_type = trust(evidence_type='sbom')
        other_archive = trust(evidence_type='sbom', archive='d' * 64)
        no_type = trust(evidence_type=None)
        rows = tuple(row(i, p) for i, p in enumerate([other_type, other_archive, no_type]))
        selected = index.build_index(rows)
        self.assertEqual(selected.relevant(encoded(candidate), domain='generic'), (rows[1], rows[2]))
        self.assertEqual(selected.relevant(encoded(candidate), domain='container_typed'), ())
        self.assert_differential(candidate, [other_type, other_archive, no_type], rows)

    def test_all_rows_prevalidated_before_pruning_including_unrelated_and_incomplete(self):
        valid = row(0, trust())
        malformed = trust(repo='unrelated', subjects=()); malformed['capture']['source']['run_attempt'] = True
        with self.assertRaisesRegex(RuntimeFault, 'assurance_replay_index_integer_invalid'):
            index.build_index((valid, row(1, malformed)))
        with self.assertRaisesRegex(RuntimeFault, 'duplicate_identity'):
            index.build_index((valid, replace(row(1, trust(repo='else')), identity=valid.identity)))
        with self.assertRaises(RuntimeFault): index.build_index([valid])
        with self.assertRaises(RuntimeFault): index.build_index((object(),))

    def test_strict_json_noncanonical_duplicates_nonfinite_utf8_depth_and_unknown_shapes(self):
        good = encoded(trust()); variants = [good+b' ', b'\xff', b'{"x":0,"x":1}', b'{"x":NaN}',
            b'{"x":Infinity}', b'{"x":1e9999}', b'['*66+b'0'+b']'*66,
            encoded({'model_id': 'evidence-trust-model-v1', 'capture': {}})]
        wrong = trust(); wrong['approval'] = True; variants.append(encoded(wrong))
        wrong = trust(); wrong['capture']['source']['root_trusted'] = True; variants.append(encoded(wrong))
        wrong = trust(); wrong['capture']['subjects'][0]['extra'] = None; variants.append(encoded(wrong))
        wrong = trust(); wrong['capture']['subjects'] *= 2; variants.append(encoded(wrong))
        wrong = trust(); wrong['capture']['subjects'][0]['digest'] = 'A'*64; variants.append(encoded(wrong))
        wrong = trust(); wrong['capture']['subjects'][0]['algorithm'] = 'sha512'; variants.append(encoded(wrong))
        selected = index.build_index(())
        for raw in variants:
            with self.subTest(raw=raw[:80]):
                with self.assertRaisesRegex(RuntimeFault, '^assurance_replay_index_'):
                    index.build_index((replace(row(0, trust()), trust_json=raw),))
                with self.assertRaisesRegex(RuntimeFault, '^assurance_replay_index_'):
                    selected.relevant(raw, domain='generic')
        for domain in ('unknown', None, True):
            with self.assertRaisesRegex(RuntimeFault, 'domain_invalid'):
                selected.relevant(good, domain=domain)

    def test_metadata_safe_integer_aware_time_and_multibyte_limits(self):
        valid = row(0, trust())
        for field in ('sequence',):
            for bad in (True, False, 0, -1, 1.0, 1 << 53):
                with self.subTest(field=field, bad=bad), self.assertRaises(RuntimeFault):
                    index.build_index((replace(valid, **{field: bad}),))
        for attempt in (True, False, 0, -1, 1.0, 1 << 53):
            with self.subTest(attempt=attempt), self.assertRaises(RuntimeFault):
                index.build_index((row(0, trust(attempt=attempt)),))
        for timestamp in ('2026-12-13', '2026-12-13T01:02:03', 'bad', '2026-02-31T00:00:00Z'):
            with self.subTest(timestamp=timestamp), self.assertRaises(RuntimeFault):
                index.build_index((replace(valid, recorded_at=timestamp),))
        index.build_index((replace(valid, identity='ä'*512, sequence=(1 << 53)-1,
                                  recorded_at='2026-12-13T01:00:00+01:00'),))
        for field in ('identity', 'origin_reference', 'recorded_at'):
            for bad in ('', None, 1, 'ä'*513, '\ud800'):
                with self.subTest(field=field, bad=repr(bad)), self.assertRaises(RuntimeFault):
                    index.build_index((replace(valid, **{field: bad}),))

    def test_actual_per_row_size_boundary_and_query_boundary(self):
        item = row(0, trust(workflow=''))
        metadata = sum(len(v.encode()) for v in (item.identity, item.recorded_at, item.origin_reference)) + len(str(item.sequence))
        value = json.loads(item.trust_json); overhead = len(encoded(value))
        value['capture']['source']['workflow_name'] = 'x'*(index.MAX_ROW_BYTES-metadata-overhead)
        raw = encoded(value); self.assertEqual(len(raw)+metadata, index.MAX_ROW_BYTES)
        selected = index.build_index((replace(item, trust_json=raw),))
        self.assertEqual(len(selected.relevant(raw, domain='generic')), 1)
        value['capture']['source']['workflow_name'] += 'x'
        large_row = encoded(value)
        with self.assertRaisesRegex(RuntimeFault, 'row_size'):
            index.build_index((replace(item, trust_json=large_row),))
        # Candidates have no row metadata; their canonical Trust itself is bounded.
        value['capture']['source']['workflow_name'] += 'x'*(metadata-1)
        exact_candidate = encoded(value); self.assertEqual(len(exact_candidate), index.MAX_ROW_BYTES)
        self.assertEqual(len(selected.relevant(exact_candidate, domain='generic')), 1)
        value['capture']['source']['workflow_name'] += 'x'
        with self.assertRaisesRegex(RuntimeFault, 'trust_size'):
            selected.relevant(encoded(value), domain='generic')

    def test_actual_64MiB_aggregate_boundary_accounts_for_metadata_before_index_creation(self):
        remaining = index.MAX_BYTES; rows = []
        for i in range(1000):
            item = row(i, trust(workflow=''))
            metadata = sum(len(v.encode()) for v in (item.identity, item.recorded_at, item.origin_reference)) + len(str(item.sequence))
            empty = json.loads(item.trust_json); overhead = len(encoded(empty))
            budget = min(index.MAX_ROW_BYTES-metadata, remaining-metadata)
            self.assertGreaterEqual(budget, overhead)
            empty['capture']['source']['workflow_name'] = 'x'*(budget-overhead)
            item = replace(item, trust_json=encoded(empty)); rows.append(item)
            remaining -= metadata+len(item.trust_json)
            if remaining == 0: break
        self.assertEqual(remaining, 0)
        self.assertGreater(len(rows), 200)
        selected = index.build_index(tuple(rows))
        self.assertEqual(len(selected.relevant(encoded(trust()), domain='generic')), len(rows))
        extra = row(len(rows), trust())
        extra_size = len(extra.trust_json) + sum(len(v.encode()) for v in
            (extra.identity, extra.recorded_at, extra.origin_reference)) + len(str(extra.sequence))
        last = json.loads(rows[-1].trust_json)
        last['capture']['source']['workflow_name'] = last['capture']['source']['workflow_name'][:-(extra_size-1)]
        rows[-1] = replace(rows[-1], trust_json=encoded(last))
        # Exactly64MiB+1, every individual row remains within256KiB.
        rows.append(extra)
        with self.assertRaisesRegex(RuntimeFault, 'aggregate_size'): index.build_index(tuple(rows))

    def test_actual_100000_row_boundary_and_duplicate_identity_not_hidden_by_count(self):
        payload = encoded(trust(subjects=()))
        rows = tuple(replace(row(i, trust()), trust_json=payload) for i in range(index.MAX_ROWS))
        selected = index.build_index(rows)
        self.assertEqual(len(selected.relevant(payload, domain='generic')), index.MAX_ROWS)
        with self.assertRaisesRegex(RuntimeFault, 'rows_invalid'):
            index.build_index(rows + (replace(rows[0], identity='extra'),))
        with self.assertRaisesRegex(RuntimeFault, 'duplicate_identity'):
            index.build_index(rows[:-1] + (replace(rows[-1], identity=rows[0].identity),))

    def test_immutable_concurrent_queries_and_cancelled_queries_leave_index_unchanged(self):
        values = [trust(run=str(i), subjects=(('scan', str(i % 10)*64),)) for i in range(80)]
        rows = tuple(row(i, value) for i, value in enumerate(values)); selected = index.build_index(rows)
        expected = [selected.relevant(encoded(v), domain='generic') for v in values]
        with ThreadPoolExecutor(max_workers=8) as pool:
            actual = list(pool.map(lambda value: selected.relevant(encoded(value), domain='generic'), values))
        self.assertEqual(actual, expected)
        with self.assertRaises(FrozenInstanceError): rows[0].identity = 'changed'
        with self.assertRaises(FrozenInstanceError): selected._rows = ()
        with self.assertRaises(TypeError): selected._raw[next(iter(selected._raw))] = ()
        with self.assertRaises(TypeError): index.ReplayIndex()
        for operation in (lambda: index.build_index(rows, check=lambda: True),
                          lambda: selected.relevant(encoded(values[0]), domain='generic', check=lambda: True)):
            with self.assertRaises(JobCancelled) as caught: operation()
            self.assertTrue(caught.exception.cleanup_confirmed)
        count = [0]
        def later(): count[0] += 1; return count[0] > 45
        with self.assertRaises(JobCancelled): index.build_index(rows, check=later)
        self.assertEqual([selected.relevant(encoded(v), domain='generic') for v in values], expected)

    def test_maximum_bounded_many_subject_row_has_constant_callback_count(self):
        value=trust(subjects=tuple(('subject'+str(i),f'{i:064x}') for i in range(1200)))
        sample=row(1,value)
        metadata=sum(len(text.encode()) for text in (sample.identity,sample.recorded_at,sample.origin_reference))+len(str(sample.sequence))
        padding=index.MAX_ROW_BYTES-metadata-len(encoded(value))
        self.assertGreater(padding,0)
        value['capture']['source']['workflow_name']+='x'*padding
        sample=replace(sample,trust_json=encoded(value))
        self.assertEqual(len(sample.trust_json)+metadata,index.MAX_ROW_BYTES)
        calls=[]
        selected=index.build_index((sample,),check=lambda:calls.append('check') or False)
        self.assertLessEqual(len(calls),6)
        calls.clear();self.assertEqual(selected.relevant(sample.trust_json,domain='generic',check=lambda:calls.append('check') or False),(sample,))
        self.assertLessEqual(len(calls),6)

    def test_row_boundary_cancel_and_external_callback_errors_preserve_exact_types(self):
        from lib.axiom_runtime.backups import BackupError
        payload=encoded(trust(subjects=tuple(('subject'+str(i),f'{i:064x}') for i in range(700))))
        for at in (1,2):
            calls=[0]
            def cancel():calls[0]+=1;return calls[0]>=at
            with self.assertRaises(JobCancelled):index._trust(payload,cancel)
        for failure in (BackupError('snapshot_lease_closed'),RuntimeFault('worker_lease_lost',409),JobCancelled(cleanup_confirmed=True)):
            calls=[0]
            def check():
                calls[0]+=1
                if calls[0]==2:raise failure
                return False
            try:index._trust(payload,check)
            except BaseException as actual:self.assertIs(actual,failure)
            else:self.fail('external cancellation/lease callback failure swallowed')
        calls=[0]
        def later():calls[0]+=1;return calls[0]>=5
        with self.assertRaises(JobCancelled):index.build_index(tuple(row(i,trust(run=str(i))) for i in range(3)),check=later)

    def test_pinned90_actual_originals64Trust25opaque_full_and_core_differential(self):
        self.assertEqual(hashlib.sha256((ROOT/'scripts/lib/result_ledger.py').read_bytes()).hexdigest(), KERNEL_SHA)
        roots = ['status/results', 'status/architecture-results', 'status/typed-evidence-results',
                 'status/measured-results', 'status/consolidated-results']
        listing = subprocess.check_output(['git', 'ls-tree', '-r', '-z', REVISION, '--', *roots], cwd=ROOT)
        originals, rows, files, opaque, auxiliary = [], [], [], [], []
        for record in listing.split(b'\0'):
            if not record: continue
            metadata, name = record.split(b'\t'); mode, kind, oid = metadata.decode().split(); name = name.decode()
            raw = subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=ROOT)
            self.assertEqual((ROOT/name).read_bytes(), raw)
            files.append({'path': name, 'git_mode': mode, 'git_blob': oid, 'size': len(raw),
                          'sha256': hashlib.sha256(raw).hexdigest(), 'sha512': hashlib.sha512(raw).hexdigest()})
            if not name.endswith('.json'):
                auxiliary.append(name); continue
            body = json.loads(raw)
            actual = body if body.get('model_id') == 'evidence-trust-model-v1' else body.get('trust')
            if actual is None:
                opaque.append(name); continue
            self.assertEqual(actual['model_id'], 'evidence-trust-model-v1')
            value = minimal(actual)
            originals.append(actual)
            rows.append(index.FrozenReplayRow(identity='pinned:'+name, sequence=len(rows)+1,
                recorded_at=actual.get('verified_at') or actual['capture']['captured_at'],
                origin_reference='pinned:'+name, trust_json=encoded(value)))
        self.assertEqual((len(files), len(originals), len(opaque), len(auxiliary)), (90, 64, 25, 1))
        selected = index.build_index(tuple(rows)); checks = []
        for i, candidate in enumerate(originals):
            checks.append({'origin': rows[i].origin_reference,
                           'comparisons': self.assert_differential(candidate, originals, tuple(rows), selected)})
        destination = os.environ.get('AXIOM_REPLAY_INDEX_QUALIFICATION_DIR')
        if destination:
            path = Path(destination); path.mkdir(mode=0o700, parents=True, exist_ok=True)
            report = {'source_revision': REVISION, 'source_tree': subprocess.check_output(
                ['git', 'rev-parse', REVISION+'^{tree}'], cwd=ROOT, text=True).strip(),
                'kernel_sha256': KERNEL_SHA, 'original_files': files, 'trust_records': 64,
                'opaque_records': opaque, 'auxiliary_records': auxiliary,
                'absent_roots': ['status/measured-results', 'status/consolidated-results'],
                'normalization': 'Known top-level model_id or exact top-level trust only; project actual evidence_type/source sixfields/optionalarchive and actual subject id/algorithm/digest. No identity defaults, time/root/actor/model/signature eligibility or invented context. Original64 Trust bytes retained unchanged in pinnedGit; all25opaque gaps retained outsideindex.',
                'row_metadata': 'Caller order is pinnedGit listing; row sequence is synthetic ordinal only, verified_at/captured_at from actualTrust. No source authorization or accepted-frontier claim.',
                'exact_full_check_differentials': checks, 'synthetic': False,
                'whole_history_family_qualification': False, 'opaque_completeness_promoted': False}
            (path/'ACTUAL-PINNED-CORPUS-DIFFERENTIAL.json').write_text(json.dumps(report,indent=2)+'\n')
