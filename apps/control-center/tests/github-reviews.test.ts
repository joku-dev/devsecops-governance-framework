import assert from 'node:assert/strict';
import test from 'node:test';
import { reviewLifetimeMs, validateGitHubReviews } from '../src/github-review-types.ts';
import { RuntimeApiError, runtimeApi } from '../src/runtime-api.ts';

// Synthetic observations, including historical approvals and a current review.
const repository = 'repo_' + 'b'.repeat(128);
const row = { number: 31, head: 'a'.repeat(40), base: 'c'.repeat(40), draft: true,
  states: { APPROVED: 2, COMMENTED: 1 }, participants: 1 };
const checked_at = '2026-12-27T18:12:07.345678+00:00';
const now = Date.parse(checked_at);
const snapshot = { repository_id: repository, checked_at, partial: false, rows: [row] };

test('GitHub snapshots require the selected repository, strict UTC freshness and a bounded projection', () => {
  const valid = validateGitHubReviews(snapshot, repository, now + reviewLifetimeMs - 1);
  assert.equal(valid.rows[0].participants, 1);
  assert.equal(valid.rows[0].states.APPROVED, 2);
  assert.throws(() => validateGitHubReviews(snapshot, repository, now + reviewLifetimeMs));
  assert.throws(() => validateGitHubReviews(snapshot, repository, now - 1));
  assert.throws(() => validateGitHubReviews(snapshot, 'other', now));
  for (const change of [{ authority: true }, { checked_at: '2026-12-27' }, { partial: 1 }, { rows: [row, row] },
    { rows: Array.from({ length: 6 }, (_, index) => ({ ...row, number: index + 1 })) }]) {
    assert.throws(() => validateGitHubReviews({ ...snapshot, ...change }, repository, now));
  }
  for (const change of [{ subject: 'synthetic' }, { number: -1 }, { draft: 'true' }, { head: '0'.repeat(40) }, { base: 'main' },
    { states: { IDENTITY: 1 } }, { states: { APPROVED: 0 } }, { states: { APPROVED: 1000, PENDING: 1 } },
    { states: { COMMENTED: 0 }, participants: 0 }, { states: { APPROVED: -1 } }, { participants: 3 }, { participants: 0.1 }]) {
    assert.throws(() => validateGitHubReviews({ ...snapshot, rows: [{ ...row, ...change }] }, repository, now));
  }
});

test('GitHub review transport uses the scoped read API and rejects oversized and malformed responses', async t => {
  const signal = new AbortController().signal;
  let response = Response.json({ ...snapshot, checked_at: new Date().toISOString() });
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    assert.equal(url, '/api/runtime/v1/repositories/' + repository + '/github-reviews');
    assert.equal(init.method ?? 'GET', 'GET');
    assert.equal(init.credentials, 'same-origin');
    assert.equal(init.cache, 'no-store');
    assert.equal(init.signal, signal);
    return response;
  });
  const read = () => runtimeApi.githubReviews(repository, signal);
  assert.equal((await read()).rows[0].number, 31);
  response = Response.json('x'.repeat(16384));
  await assert.rejects(read, error => error instanceof RuntimeApiError && error.status === 413);
  response = new Response(JSON.stringify(snapshot), { headers: { 'Content-Type': 'text/html' } });
  await assert.rejects(read, error => error instanceof RuntimeApiError && error.status === 502);
  for (const status of [401, 403, 404, 503]) {
    response = Response.json({}, { status });
    await assert.rejects(read, error => error instanceof RuntimeApiError && error.status === status);
  }
});
