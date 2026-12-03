import assert from 'node:assert/strict';
import test from 'node:test';
import { ApiError, api, parseControl, parseRepositories, parseRepository, repositoryPath } from '../src/api.ts';
import { measuredStatus, parseRoute, resultStatus, routeHash, safeSourceUrl, trustLabel } from '../src/presentation.ts';
import { controlResponseFixture, metaFixture, repositoryFixture } from './contract-fixtures.ts';

test('accepts the read-only public contract and preserves independent result and replay', () => {
  const response = parseRepositories({ meta: metaFixture, repositories: [repositoryFixture] });
  assert.equal(response.repositories[0].official_results.devsecops?.status, 'pass');
  assert.equal(response.repositories[0].official_results.devsecops?.trust?.replay, 'fail');
  assert.notEqual(response.repositories[0].official_results.devsecops?.commit_id, response.repositories[0].measured_l1?.run.commit);
});

test('refuses an unexpected live or writable source instead of relabelling it', () => {
  assert.throws(() => parseRepositories({ meta: { ...metaFixture, live: true }, repositories: [] }), ApiError);
  assert.throws(() => parseRepositories({ meta: { ...metaFixture, read_only: false }, repositories: [] }), ApiError);
});

test('accepts a legitimate empty directory but rejects missing data', () => {
  assert.deepEqual(parseRepositories({ meta: metaFixture, repositories: [] }).repositories, []);
  assert.throws(() => parseRepositories({ meta: metaFixture }), ApiError);
});

test('repository and control requests cannot silently return another subject', () => {
  assert.throws(() => parseRepository({ meta: metaFixture, repository: repositoryFixture }, 'different/repository'), ApiError);
  assert.throws(() => parseControl(controlResponseFixture, repositoryFixture.repository_id, 'TEST-002'), ApiError);
  assert.throws(() => parseControl(controlResponseFixture, 'different/repository', 'TEST-001'), ApiError);
});

test('only evidence references belonging to the selected control are accepted', () => {
  const value = structuredClone(controlResponseFixture);
  value.evidence_sources[0].ref = 'unrelated/evidence.xml';
  assert.throws(() => parseControl(value, repositoryFixture.repository_id, 'TEST-001'), ApiError);
  const valid = parseControl(controlResponseFixture, repositoryFixture.repository_id, 'TEST-001');
  assert.equal(valid.assurance, null);
  assert.equal(valid.assessment.run.attempt, 2);
});

test('assurance for a different control is rejected', () => {
  assert.throws(() => parseControl({ ...controlResponseFixture, assurance: { control_id: 'TEST-002', effective_level: 'attested' } }, repositoryFixture.repository_id, 'TEST-001'), ApiError);
});

test('missing, unknown, measured and report-only findings do not become PASS', () => {
  assert.equal(resultStatus(undefined).label, 'Nicht erfasst');
  assert.equal(resultStatus('not_evaluated').tone, 'neutral');
  assert.equal(resultStatus('unexpected-status').tone, 'neutral');
  assert.equal(measuredStatus('measured').label, 'Technisch belegt');
  assert.equal(measuredStatus('gap').label, 'Nachweis fehlt');
  assert.equal(trustLabel(undefined), 'Nicht erfasst');
  assert.equal(resultStatus('FAIL').label, 'FAIL');
});

test('deep links round-trip repository and control context', () => {
  const route = { repositoryId: 'owner/a-repository', section: 'controls' as const, controlId: 'DSCB-L1-REQ-001' };
  assert.deepEqual(parseRoute(routeHash(route)), route);
  assert.equal(parseRoute('#repository/%broken/controls').repositoryId, null);
  assert.equal(repositoryPath('owner/a-repository'), '/api/v1/repositories/owner/a-repository');
  assert.throws(() => repositoryPath('../repository'), ApiError);
});

test('source links use HTTPS without embedded credentials', () => {
  assert.equal(safeSourceUrl(null), null);
  assert.equal(safeSourceUrl('javascript:alert(1)'), null);
  assert.equal(safeSourceUrl('https://user:secret@example.test/'), null);
  assert.equal(safeSourceUrl('https://example.test/source'), 'https://example.test/source');
});

test('503 is a source error and does not turn into an empty repository list', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 503 }));
  await assert.rejects(api.repositories(), error => error instanceof ApiError && error.status === 503);
});

test('404 remains a missing object; request is GET and uses no remote base URL', async t => {
  let requested = '';
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, options?: RequestInit) => {
    requested = String(input);
    assert.equal(options?.method, undefined);
    assert.equal(options?.credentials, 'same-origin');
    return new Response('{}', { status: 404 });
  });
  await assert.rejects(api.control('test-owner/test-repository', 'TEST-001'), error => error instanceof ApiError && error.status === 404);
  assert.equal(requested, '/api/v1/repositories/test-owner/test-repository/controls/TEST-001');
});
