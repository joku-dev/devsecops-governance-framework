import assert from 'node:assert/strict';
import test from 'node:test';
import { canReviewRecoveredJob, recoveryStateLabel, jobStateLabel, repositoryIdentity, runtimeJobLabels, validateProposalReview } from '../src/runtime-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';
import { RuntimeApiError, runtimeApi } from '../src/runtime-api.ts';

test('opaque repository identities do not collapse to owner or path', () => {
  assert.equal(repositoryIdentity({ id: 'opaque-a', path: 'group/repo' }), 'opaque-a');
  assert.equal(repositoryIdentity({ repository_id: 'opaque-b', path: 'group/repo' }), 'opaque-b');
  assert.equal(repositoryIdentity({ path: 'group/repo' }), '');
});

test('uncertain outcomes and cancellation requests never imply success', () => {
  assert.match(jobStateLabel('outcome_unknown'), /ungewiss/);
  assert.match(jobStateLabel('cancellation_requested'), /angefordert/);
  assert.match(jobStateLabel('cancelled'), /bestätigt/);
  assert.equal(Object.keys(runtimeJobLabels).length, 20);
  assert.equal(Object.hasOwn(runtimeJobLabels, 'verify_assurance_proof'), true);
  assert.equal(runtimeJobLabels.inspect_ci, 'CI-Lauf prüfen');
  assert.equal(runtimeJobLabels.intake_native_result, 'L1-Bewertungsbericht dauerhaft aufnehmen');
});

test('same-origin submission carries CSRF and idempotency but no bearer token', async () => {
  const oldFetch = globalThis.fetch;
  const calls: { url: string; init: RequestInit }[] = [];
  globalThis.fetch = async (input, init) => {
    calls.push({ url: String(input), init: init || {} });
    return new Response(JSON.stringify({ job: { id: 'job-1' } }), { status: 202 });
  };
  try {
    await runtimeApi.submit('evaluate', 'opaque-1', { evidence_id: 'evidence-1' }, 'csrf-1', 'request-1');
    assert.equal(calls[0].url, '/api/runtime/v1/jobs');
    assert.equal(calls[0].init.credentials, 'same-origin');
    const headers = calls[0].init.headers as Record<string, string>;
    assert.equal(headers['X-AXIOM-CSRF'], 'csrf-1');
    assert.equal(headers['Idempotency-Key'], 'request-1');
    assert.equal(headers.Authorization, undefined);
    assert.deepEqual(JSON.parse(String(calls[0].init.body)), {
      kind: 'evaluate', repository_id: 'opaque-1', payload: { evidence_id: 'evidence-1' },
    });
  } finally { globalThis.fetch = oldFetch; }
});

test('API errors expose stable codes without rendering untrusted server details', async () => {
  const oldFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: { code: 'job_not_found', secret: 'private' } }), { status: 404 });
  try {
    await assert.rejects(() => runtimeApi.jobs('foreign'), error => error instanceof RuntimeApiError
      && error.status === 404 && error.message === 'job_not_found' && !error.message.includes('private'));
  } finally { globalThis.fetch = oldFetch; }
});

const reviewJob: RuntimeJob = {
  id: 'job_' + 'a'.repeat(32), repository_id: 'repo-one', kind: 'apply_proposal', state: 'awaiting_approval',
  actor: 'different-operator', plan_digest: 'b'.repeat(128), created_at: '2026-12-04T00:00:00Z',
  updated_at: '2026-12-04T00:00:00Z', result: null, error: null, cancellation_requested: false,
};

function reviewFixture() {
  return {
    version: 1, job_id: reviewJob.id, repository_id: reviewJob.repository_id, proposal_job_id: 'job_' + 'd'.repeat(32),
    approval_plan_digest: reviewJob.plan_digest, provider_plan_digest: 'c'.repeat(128),
    title: 'Review candidate', description: 'Exact stored candidate', base_revision: 'a'.repeat(40),
    source_branch: 'axiom/v2/' + 'c'.repeat(64), source_revision: null, target_branch: 'main', target_revision: 'a'.repeat(40),
    revision_observation: 'prepared_snapshot', provider_refreshed: false, approval_allowed: true,
    files: [{ path: 'axiom-candidates/report.json', sha512: 'e'.repeat(128), size_bytes: 19,
      content_utf8: '{"candidate":true}\n', diff: '--- /dev/null\n+++ b/axiom-candidates/report.json\n@@ -0,0 +1 @@\n+{"candidate":true}\n' }],
  };
}

test('proposal review must bind this job, repository, digest and complete readable files', () => {
  const good = reviewFixture();
  assert.equal(validateProposalReview(good, reviewJob).files[0].path, 'axiom-candidates/report.json');
  for (const change of [ { job_id: 'another' }, { repository_id: 'foreign' }, { approval_plan_digest: '0'.repeat(128) },
    { files: [] }, { files: [{ ...good.files[0], content_utf8: undefined }] }, { provider_refreshed: true },
    { target_revision: 'f'.repeat(40) }, { approval_allowed: 'yes' } ]) {
    assert.throws(() => validateProposalReview({ ...good, ...change }, reviewJob), /nicht vollständig/);
  }
});

test('proposal review fetch addresses its stored parent independently of job-list entries', async () => {
  const oldFetch = globalThis.fetch;
  const urls: string[] = [];
  globalThis.fetch = async (input, init) => {
    urls.push(String(input));
    assert.equal(init?.credentials, 'same-origin');
    assert.equal(init?.method || 'GET', 'GET');
    return new Response(JSON.stringify(reviewFixture()));
  };
  try {
    const result = await runtimeApi.proposalReview(reviewJob);
    assert.equal(result.proposal_job_id, 'job_' + 'd'.repeat(32));
    assert.deepEqual(urls, [`/api/runtime/v1/jobs/${reviewJob.id}/proposal-review`]);
  } finally { globalThis.fetch = oldFetch; }
});

test('React runtime approval stays disabled until the bound plan and readable diff are visible (fixture contract)', { timeout: 60000 }, async () => {
  const { JSDOM } = await import('jsdom');
  const { createServer } = await import('vite');
  const { resolve } = await import('node:path');
  const oldFetch = globalThis.fetch;
  const descriptors = new Map<string, PropertyDescriptor | undefined>();
  const define = (key: string, value: unknown) => {
    descriptors.set(key, Object.getOwnPropertyDescriptor(globalThis, key));
    Object.defineProperty(globalThis, key, { value, configurable: true, writable: true });
  };
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  let vite: Awaited<ReturnType<typeof createServer>> | undefined;
  let root: ReturnType<typeof import('react-dom/client')['createRoot']> | undefined;
  let act: typeof import('react')['act'] | undefined;
  let releaseReview: (() => void) | undefined;
  const pendingReview = new Promise<Response>(resolveReview => { releaseReview = () => resolveReview(new Response(JSON.stringify(reviewFixture()))); });
  const writes: { url: string; init: RequestInit }[] = [];
  let job = { ...reviewJob };
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'KeyboardEvent', 'MutationObserver', 'SVGElement']) {
      define(key, key === 'window' ? dom.window : key === 'document' ? dom.window.document : (dom.window as unknown as Record<string, unknown>)[key]);
    }
    define('getComputedStyle', dom.window.getComputedStyle.bind(dom.window));
    define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window));
    define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    define('IS_REACT_ACT_ENVIRONMENT', true);
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} })) as typeof dom.window.matchMedia;
    dom.window.HTMLElement.prototype.scrollIntoView = function () {};
    globalThis.fetch = async (input, init) => {
      const url = String(input);
      if (url.endsWith('/session')) return new Response(JSON.stringify({ subject: 'reviewer', service_identity: false, csrf: 'csrf-fixture', repository_roles: { 'repo-one': ['reviewer'] } }));
      if (url.endsWith('/repositories')) return new Response(JSON.stringify({ repositories: [{ id: 'repo-one', provider: 'gitlab', path: 'group/repo' }] }));
      if (url.endsWith('/jobs')) return new Response(JSON.stringify({ jobs: [job] }));
      if (url.endsWith('/evidence')) return new Response(JSON.stringify({ evidence: [] }));
      if (url.endsWith('/proposal-review')) return pendingReview;
      if (url.endsWith('/approve')) {
        writes.push({ url, init: init || {} }); job = { ...job, state: 'queued' };
        return new Response(JSON.stringify({ job }));
      }
      throw new Error('Unexpected fixture request: ' + url);
    };
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' });
    const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
    const React = await import('react'); act = React.act;
    root = (await import('react-dom/client')).createRoot(dom.window.document.getElementById('root')!);
    await act(async () => { root!.render(React.createElement(RuntimeView)); });
    const waitFor = async (predicate: () => boolean) => {
      for (let attempt = 0; attempt < 150; attempt++) {
        if (predicate()) return;
        await act!(async () => { await new Promise(resolveWait => setTimeout(resolveWait, 20)); });
      }
      throw new Error('Runtime fixture did not render expected state: ' + dom.window.document.body.textContent?.slice(0, 2000));
    };
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(item => item.textContent === text) as HTMLButtonElement | undefined;
    await waitFor(() => Boolean(button('Geprüften Plan freigeben')));
    assert.equal(button('Geprüften Plan freigeben')!.disabled, true);
    await act(async () => { button('Änderungsplan prüfen')!.click(); });
    await waitFor(() => Boolean(dom.window.document.body.textContent?.includes('Gespeicherter Änderungsplan wird geprüft')));
    assert.equal(button('Geprüften Plan freigeben')!.disabled, true);
    releaseReview!();
    await waitFor(() => Boolean(dom.window.document.querySelector('pre[aria-label="Änderung für axiom-candidates/report.json"]')));
    assert.ok(dom.window.document.body.textContent?.includes('+{"candidate":true}'));
    assert.ok(dom.window.document.body.textContent?.includes('e'.repeat(128)));
    assert.equal(button('Geprüften Plan freigeben')!.disabled, false);
    await act(async () => { button('Geprüften Plan freigeben')!.click(); });
    await waitFor(() => writes.length === 1);
    assert.deepEqual(JSON.parse(String(writes[0].init.body)), { plan_digest: reviewJob.plan_digest });
    assert.equal((writes[0].init.headers as Record<string, string>)['X-AXIOM-CSRF'], 'csrf-fixture');
  } finally {
    if (root && act) await act(async () => root!.unmount());
    await vite?.close();
    dom.window.close();
    globalThis.fetch = oldFetch;
    for (const [key, descriptor] of descriptors) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key];
    }
  }
});


test('original upload sends the browser File directly with scoped recovery and CSRF', async () => {
  const oldFetch = globalThis.fetch;
  const calls: { url: string; init: RequestInit }[] = [];
  const file = new File(['actual original'], 'original.tar');
  Object.defineProperty(file, 'arrayBuffer', { value: () => { throw new Error('must not buffer large original'); } });
  globalThis.fetch = async (input, init) => {
    calls.push({ url: String(input), init: init || {} });
    return Response.json({ staged_facts: { staged_id: 'a'.repeat(32) }, staged_inputs: [] });
  };
  try {
    await runtimeApi.stageOriginal('repo/opaque', file, 'csrf-original', 'original-key');
    assert.equal(calls[0].url, '/api/runtime/v1/repositories/repo%2Fopaque/originals/stages');
    assert.equal(calls[0].init.body, file);
    assert.equal(new Headers(calls[0].init.headers).get('Content-Type'), 'application/octet-stream');
    assert.equal(new Headers(calls[0].init.headers).get('X-AXIOM-CSRF'), 'csrf-original');
    assert.equal(new Headers(calls[0].init.headers).get('Idempotency-Key'), 'original-key');
    assert.equal(calls[0].init.credentials, 'same-origin');
    assert.equal(new Headers(calls[0].init.headers).get('Authorization'), null);
    await runtimeApi.recoverOriginals('repo/opaque', 'csrf-original', 'original-key');
    assert.deepEqual(JSON.parse(String(calls[1].init.body)), { idempotency_key: 'original-key' });
    assert.equal(new Headers(calls[1].init.headers).get('X-AXIOM-CSRF'), 'csrf-original');
  } finally { globalThis.fetch = oldFetch; }
});


test('recovery holds preserve fresh-review availability without exposing unknown metadata', () => {
  const job = { kind: 'apply_proposal', state: 'awaiting_approval' } as RuntimeJob;
  assert.equal(canReviewRecoveredJob(job), true);
  for (const reason of ['recovery_resume_required', 'recovery_source_retired', 'recovery_human_decision_required', 'recovery_uncertain_outcome', 'private-untrusted-detail']) {
    const held = { ...job, recovery: { state: 'blocked' as const, reason, checkpoint_id: 'test-checkpoint' } };
    assert.equal(canReviewRecoveredJob(held), false);
    assert.ok(recoveryStateLabel(held.recovery));
    assert.equal(recoveryStateLabel(held.recovery)?.includes('private-untrusted-detail'), false);
  }
  const fresh = { ...job, recovery: { state: 'held' as const, reason: 'recovery_fresh_review_required', checkpoint_id: 'test-checkpoint' } };
  assert.equal(canReviewRecoveredJob(fresh), true);
  assert.equal(recoveryStateLabel(fresh.recovery), 'Erneute unabhängige Freigabe erforderlich');
  assert.equal(recoveryStateLabel(undefined), null);
});
