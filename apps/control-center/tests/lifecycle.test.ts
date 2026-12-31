import assert from 'node:assert/strict';
import test from 'node:test';
import { lifecycleSelection, validateLifecycle } from '../src/lifecycle.ts';

const id = 'repo_' + '1'.repeat(128);
const repo = { id, path: 'synthetic/governance-lifecycle' };
const metadata = { profile: 'axiom-synthetic-lifecycle-v1', repository_id: id,
  finding_id: 'finding:' + '2'.repeat(64), head_digest: '3'.repeat(64) };
const receipt = { metadata, id: 'a'.repeat(32), repository_id: id,
  content_digest: { algorithm: 'sha512', value: '4'.repeat(128) } };
const selected = lifecycleSelection(repo, receipt)!;
const time = '2026-09-13T10:00:00Z';
const opening = { kind: 'finding_opened', recorded_at: time, effective_at: time, detail: 'fail',
  revision: 1, digest: metadata.head_digest, source: '5'.repeat(64) };
const history = { ...metadata, evidence_id: receipt.id, digest: receipt.content_digest.value,
  environment: 'synthetic', enforcement: 'report_only', official_state: false, state: 'open',
  rule: 'GRS-002', as_of: time, events: [opening], decisions: [], actions: [], exceptions: [], coverage: null };

test('only the selected synthetic repository and a bound receipt offer the history', () => {
  assert.ok(selected);
  assert.equal(lifecycleSelection({ ...repo, path: 'other' }, receipt), null);
  assert.equal(lifecycleSelection(repo, { ...receipt, repository_id: 'other' }), null);
  assert.equal(lifecycleSelection(repo, { ...receipt, metadata: { ...metadata, repository_id: 'other' } }), null);
  assert.equal(lifecycleSelection(repo, { ...receipt, content_digest: {} }), null);
  assert.equal(lifecycleSelection(repo, { ...receipt, metadata: {} }), null);
});

test('same finding cannot substitute another receipt, authority, event head or approval', () => {
  assert.equal(validateLifecycle(history, selected).state, 'open');
  for (const change of [{ repository_id: 'other' }, { digest: '5'.repeat(128) }, { evidence_id: 'b'.repeat(32) },
    { head_digest: '6'.repeat(64) }, { finding_id: 'finding:' + '6'.repeat(64) }, { official_state: true },
    { state: 'closed' }, { environment: 'live' }, { enforcement: 'blocking' }, { coverage: 'full' },
    { decisions: [{ status: 'approved', digest: opening.source }] }, { events: [] },
    { events: [{ ...opening, recorded_at: '2026-09-14T00:00:00Z' }] },
    { events: [{ ...opening, digest: '6'.repeat(64) }] }]) {
    assert.throws(() => validateLifecycle({ ...history, ...change }, selected));
  }
});
