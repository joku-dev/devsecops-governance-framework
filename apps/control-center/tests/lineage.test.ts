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
