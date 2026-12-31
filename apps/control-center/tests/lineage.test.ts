import assert from 'node:assert/strict';
import test from 'node:test';
import { lineageRequest, readLineage } from '../src/assessment-lineage.ts';
import { lineageFixture } from './lineage-fixture.ts';

test('lineage binds individual control decisions and leaves architectural requirements unassessed', async () => {
  for (const architecture of [true, false]) {
    const { job, repository, response } = lineageFixture(architecture);
    const [mapped, missing] = await readLineage(lineageRequest(job, repository)!, response);
    assert.equal(mapped.result, architecture ? 'Nicht einzeln bewertet' : 'Nicht erfüllt');
    assert.equal(mapped.policyDecision, !architecture);
    assert.equal(mapped.links[0].requirement, 'GRQ-000001@rev3');
    assert.equal(mapped.links[0].sources[0].locator, '§ 2');
    assert.deepEqual(missing.links, []);
    assert.equal(missing.complete, false);
  }
});

test('invalid repository, submission, scope, authority and item identities cannot open a lineage request', () => {
  const { job, repository } = lineageFixture();
  assert.equal(lineageRequest(job, 'repo_' + '2'.repeat(128)), null);
  for (const alter of [
    (j: typeof job) => { j.payload.binding.version = 1; },
    (j: typeof job) => { j.result.evaluation.requested_enforcement = 'blocking'; },
    (j: typeof job) => { j.result.governance_acceptance = true; },
    (j: typeof job) => { j.result.evaluation.controls![0].control_id = 'SYNTHETIC-002'; },
  ]) {
    const copy = structuredClone(job);
    alter(copy);
    assert.equal(lineageRequest(copy, repository), null);
  }
});

test('lineage rejects stale, misbound and modified manifests and rechecks IDs and completeness', async () => {
  const { job, repository, response } = lineageFixture();
  const request = lineageRequest(job, repository)!;
  const receipt = response.evidence;
  for (const variant of [{ id: '0'.repeat(32) }, { repository_id: 'other' },
    { size_bytes: receipt.size_bytes + 1 }, { content_digest: { algorithm: 'sha512', value: 'f'.repeat(128) } }]) {
    await assert.rejects(readLineage(request, { evidence: { ...receipt, ...variant } }));
  }
  await assert.rejects(readLineage({ ...request, mapped: 2 }, response));
  await assert.rejects(readLineage({ ...request, rows: request.rows.slice(1) }, response));
  receipt.metadata.lineage.edges[0].origins[0].locator = '§ 3';
  await assert.rejects(readLineage(request, response));
});

test('source review navigation uses only the exact registered original and the matching recorded edges', async () => {
  const { registeredOriginal, forOriginal } = await import('../src/assessment-lineage.ts');
  const match = { registered_source_id: 'SYNTHETIC-SOURCE', version: '1', status: 'approved', sha256: 'a'.repeat(64) };
  const registration = { side: 'before' as const, source_id: match.registered_source_id, version: match.version,
    sha256: match.sha256, state: 'matched', version_state: 'equal', matches: [match],
    formal_grq_import_eligible: true, owner_decision_verified: false as const };
  assert.deepEqual(registeredOriginal(registration), match);
  for (const change of [
    { source_id: 'ALIAS' }, { state: 'unknown' }, { state: 'ambiguous' }, { version_state: 'unspecified' },
    { version: null }, { version: '2' }, { sha256: '0'.repeat(64) }, { matches: [] }, { matches: [match, match] },
    { matches: [{ ...match, status: 'candidate' }] }, { matches: [{ ...match, registered_source_id: 'OTHER' }] },
    { matches: [{ ...match, version: '2' }] }, { matches: [{ ...match, sha256: 'b'.repeat(64) }] },
  ]) assert.equal(registeredOriginal({ ...registration, ...change }), null);
  for (const architecture of [false, true]) {
    const { job, repository, response } = lineageFixture(architecture);
    const rows = await readLineage(lineageRequest(job, repository)!, response);
    const [item] = rows, [link] = item.links, [origin] = link.sources;
    const unrelated = { ...origin, source: 'OTHER' };
    const mixed = { ...item, links: [
      { ...link, id: 'RTA-000002', sources: [unrelated] },
      { ...link, status: 'legacy_unsigned' as const, sources: [origin, unrelated] },
    ] };
    const filtered = forOriginal([mixed, rows[1]], match);
    assert.deepEqual(filtered, [{ ...item, complete: false, links: [{ ...link, status: 'legacy_unsigned' }] }]);
    assert.equal(filtered[0].result, architecture ? 'Nicht einzeln bewertet' : 'Nicht erfüllt');
    assert.equal(mixed.links[1].sources.length, 2);
    for (const change of [{ registered_source_id: 'ALIAS' }, { version: '2' }, { sha256: 'b'.repeat(64) }])
      assert.deepEqual(forOriginal(rows, { ...match, ...change }), []);
    assert.deepEqual(forOriginal([{ ...item, links: [{ ...link, sources: [{ ...origin, version: null }] }] }], match), []);
  }
});
