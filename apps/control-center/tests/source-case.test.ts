import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { lineageFixture } from './lineage-fixture.ts';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { validateSourceCase } from '../src/source-case-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';

// Synthetic browser transport/DOM fixture; real encrypted jobs and actual V1
// catalog/DCR behavior are exercised by the independent Python tests.
function canonical(value: unknown): string {
  const order = (v: unknown): unknown => Array.isArray(v) ? v.map(order) : v && typeof v === 'object'
    ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([k, x]) => [k, order(x)])) : v;
  return JSON.stringify(order(value));
}
const hash = (raw: string) => createHash('sha512').update(raw).digest('hex');
function fixture(performed = true) {
  const source = (version: string, c: string) => ({ source: { source_id: 'DECLARED-POLICY', version }, source_sha256: c.repeat(64), source_digest: { algorithm: 'sha512', value: c.repeat(128) } });
  const before = source('1', 'a'), after = source('2', 'b');
  const review = { before, after, comparison_digest: 'c'.repeat(128), review_digest: 'd'.repeat(128), decision: 'request_changes', review_semantics: 'recommendation_only' };
  const at = '2026-12-11T03:00:00Z';
  const job = { id: 'job_' + 'e'.repeat(32), repository_id: 'repo-one', kind: 'record_source_review', state: 'succeeded', actor: 'reviewer', plan_digest: 'e'.repeat(128), created_at: at, updated_at: at, result: { review }, error: null, cancellation_requested: false } as RuntimeJob;
  const original = (c: string) => ({ job_id: 'job_' + c.repeat(32), result_digest: c.repeat(128), original_evidence_id: c.repeat(32), receipt_digest: c.repeat(128), content_digest: { algorithm: 'sha512', value: c.repeat(128) } });
  const registration = (side: string, value: typeof before) => ({ side, source_id: value.source.source_id, version: value.source.version, sha256: value.source_sha256, state: 'unknown', version_state: 'unmatched', matches: [], formal_grq_import_eligible: false, owner_decision_verified: false });
  const row = (side: string) => ({ delta_index: 0, delta_status: 'changed', side, source_requirement_id: 'DSCB-L1-REQ-001', statement: side === 'before' ? 'Retain evidence for30days.' : 'Retain evidence for90days.', strength: 'SHALL', declared_strength: null, context: '', hierarchy: [], source_locator: 'line:1', analysis: { suggested_classification: 'change', confidence: 0.9, candidate_matches: [{ requirement_id: 'GRQ-000001', similarity: 0.9 }], method: 'synthetic-browser-fixture' } });
  const dto = { schema_version: 1, profile: 'axiom-source-case-support-v1', classification: 'current_decision_support', generated_at: at,
    graph: { repository_id: job.repository_id, review_job_id: job.id, review_result_digest: hash(canonical(job.result)), comparison_job_id: 'job_' + 'f'.repeat(32), comparison_result_digest: 'f'.repeat(128), comparison_digest: review.comparison_digest, originals: { before: original('a'), after: original('b') } },
    recorded_review: { decision: review.decision, review_digest: review.review_digest, comparison_digest: review.comparison_digest, review_semantics: review.review_semantics },
    current_context: { profile: 'axiom-governance-context-observation-v1', source_kind: 'application_model_root', register_sha256: '1'.repeat(64), catalog_sha256: '2'.repeat(64), inventory_digest: '3'.repeat(64), registered_sources_scanned: 2, source_bytes_scanned: 100, helper_digest: '4'.repeat(64), schema_digest: '5'.repeat(64), git: { availability: 'unavailable_or_dirty', reviewed_commit: null }, observation_boundary: 'before_after_not_atomic_snapshot', package_manifest_sha256: null },
    registrations: [registration('before', before), registration('after', after)],
    grq: { execution: 'performed', active_revision_count: 1, comparisons: 2, matching_text_work: 500, rows: [row('before'), row('after')] },
    dcr: { execution: performed ? 'performed' : 'not_run', reason: performed ? null : 'no_representable_registered_scope', selected_ids: performed ? ['REGISTER-001'] : [], report: performed ? {
      report_version: '1.0.0', reviewed_commit: null, scope: { source_ids: ['REGISTER-001'], source_count: 1 }, overall_status: 'fail', semantic_review: 'not_run',
      rules: Array.from({ length: 10 }, (_, i) => ({ rule_id: 'DCR-' + String(i + 1).padStart(3, '0'), status: i === 8 ? 'fail' : 'not_in_scope', details: i === 8 ? ['No reviewed Git commit.'] : [] })), limitations: ['Structural checks do not prove semantic consistency.'] } : null },
    operator_readiness: { source_owner_decision_required: true, semantic_review: 'not_run', formal_case_creation: 'not_performed', grq_activation: 'not_performed', per_side: ['before', 'after'].map(side => ({ side, formal_grq_import_eligible: false, reason: 'unknown' })) },
    source_register_updated: false, formal_grq_case_created: false, source_adoption_verified: false, derivation_authorized: false, blocking_authorized: false, governance_acceptance: false };
  return { job, dto };
}

test('current source-case binds known review/repository/original versions without turning advice into adoption', async () => {
  for (const performed of [true, false]) {
    const { job, dto } = fixture(performed); assert.deepEqual(await validateSourceCase(dto, job), dto);
    for (const name of ['repo', 'review', 'result-digest', 'comparison', 'original-content', 'registration-bytes', 'owner', 'adoption', 'dcr-missing-rule', 'dcr-false-pass']) {
      const changed = structuredClone(dto);
      if (name === 'repo') changed.graph.repository_id = 'foreign';
      if (name === 'review') changed.graph.review_job_id = 'job_' + '0'.repeat(32);
      if (name === 'result-digest') changed.graph.review_result_digest = '0'.repeat(128);
      if (name === 'comparison') changed.graph.comparison_digest = '0'.repeat(128);
      if (name === 'original-content') changed.graph.originals.before.content_digest.value = '0'.repeat(128);
      if (name === 'registration-bytes') changed.registrations[0].sha256 = '0'.repeat(64);
      if (name === 'owner') changed.registrations[0].owner_decision_verified = true;
      if (name === 'adoption') changed.source_adoption_verified = true;
      if (name === 'dcr-missing-rule') { if (!changed.dcr.report) continue; changed.dcr.report.rules.pop(); }
      if (name === 'dcr-false-pass') { if (!changed.dcr.report) continue; changed.dcr.report.overall_status = 'pass'; }
      await assert.rejects(() => validateSourceCase(changed, job), name);
    }
    await assert.rejects(() => validateSourceCase(dto, { ...job, state: 'running' }));
  }
});

test('source-case transport bounds the actual streamed bytes and keeps the response same-origin/no-store', async () => {
  const old = globalThis.fetch; const { job, dto } = fixture();
  try {
    globalThis.fetch = async (input, init) => { assert.equal(String(input), '/api/runtime/v1/jobs/' + job.id + '/source-case'); assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); return Response.json(dto); };
    assert.equal((await runtimeApi.sourceCase(job)).graph.review_job_id, job.id);
    for (const response of [new Response('x'.repeat(1024 * 1024 + 1), { headers: { 'Content-Type': 'application/json' } }), new Response('{}', { headers: { 'Content-Type': 'application/json', 'Content-Length': String(1024 * 1024 + 1) } })]) {
      globalThis.fetch = async () => response;
      await assert.rejects(() => runtimeApi.sourceCase(job), (error: unknown) => error instanceof RuntimeApiError && error.status === 413);
    }
    globalThis.fetch = async () => new Response('private diagnostics', { status: 409 });
    await assert.rejects(() => runtimeApi.sourceCase(job), (error: unknown) => error instanceof RuntimeApiError && !error.message.includes('private diagnostics'));
  } finally { globalThis.fetch = old; }
});

test('actual RuntimeView renders source decisions and ten DCR rules then discards stale session results', { timeout: 60000 }, async () => {
  const { JSDOM } = await import('jsdom'); const { createServer } = await import('vite'); const { resolve } = await import('node:path');
  const oldFetch = globalThis.fetch; const descriptors = new Map<string, PropertyDescriptor | undefined>();
  const define = (key: string, value: unknown) => { descriptors.set(key, Object.getOwnPropertyDescriptor(globalThis, key)); Object.defineProperty(globalThis, key, { value, configurable: true, writable: true }); };
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  let vite: Awaited<ReturnType<typeof createServer>> | undefined;
  let root: { render: (node: unknown) => void; unmount: () => void } | undefined;
  let act: typeof import('react').act | undefined;
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'MutationObserver', 'SVGElement']) define(key, key === 'window' ? dom.window : key === 'document' ? dom.window.document : (dom.window as unknown as Record<string, unknown>)[key]);
    define('IS_REACT_ACT_ENVIRONMENT', true); define('getComputedStyle', dom.window.getComputedStyle.bind(dom.window));
    define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window)); define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} })) as unknown as typeof dom.window.matchMedia;
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} }); dom.window.HTMLElement.prototype.scrollIntoView = () => {};
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true }, appType: 'custom' });
    const React = await import('react'); act = React.act;
    const { createRoot } = await import('react-dom/client');
    const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
    const { SourceCaseView } = await vite.ssrLoadModule('/src/SourceCaseView.tsx');
    const waitFor = async (predicate: () => boolean) => { for (let i = 0; i < 120; i++) { if (predicate()) return; await act!(async () => { await new Promise(resolve => setTimeout(resolve, 10)); }); } assert.fail(dom.window.document.body.textContent); };
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(value => value.textContent === text) as HTMLButtonElement | undefined;
    for (const performed of [true, false]) {
      const { job, dto } = fixture(performed); let reads = 0;
      globalThis.fetch = async (input, init) => {
        assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); const url = String(input);
        if (url.endsWith('/session')) return Response.json({ subject: 'reader', service_identity: false, csrf: 'csrf', repository_roles: { 'repo-one': ['viewer'] } });
        if (url.endsWith('/repositories')) return Response.json({ repositories: [{ id: 'repo-one', path: 'team/project' }] });
        if (url.endsWith('/jobs')) return Response.json({ jobs: [job] });
        if (url.endsWith('/evidence')) return Response.json({ evidence: [] });
        if (url.endsWith('/source-case')) { reads++; return Response.json(dto); }
        throw new Error('Unexpected request: ' + url);
      };
      root = createRoot(dom.window.document.getElementById('root'));
      await act!(async () => root!.render(React.createElement(RuntimeView)));
      await waitFor(() => Boolean(button('Quellenprüfung ansehen'))); assert.equal(reads, 0);
      await act!(async () => { button('Quellenprüfung ansehen')!.click(); });
      await waitFor(() => dom.window.document.querySelectorAll('section[aria-label="Aktuelle Quellenprüfung"] tbody tr').length === (performed ? 14 : 4));
      assert.equal(reads, 1); const text = dom.window.document.body.textContent || '';
      assert.match(text, /vorübergehende Analyse/); assert.match(text, /Quellenfreigabe und semantische Prüfung stehen aus/);
      assert.match(text, /GRQ-000001/); assert.match(text, /Retain evidence for90days/);
      if (performed) { assert.match(text, /DCR-009/); assert.match(text, /Nicht erfüllt/); }
      else assert.match(text, /nicht ausgeführt/);
      await act!(async () => root!.unmount()); root = undefined;
    }
    const { job, dto } = fixture(); let resolvePending: (response: Response) => void = () => {};
    globalThis.fetch = () => new Promise(resolve => { resolvePending = resolve; });
    root = createRoot(dom.window.document.getElementById('root'));
    const session = { subject: 'old-reader', service_identity: false, csrf: 'csrf', repository_roles: { 'repo-one': ['viewer'] } };
    await act!(async () => root!.render(React.createElement(SourceCaseView, { job, session })));
    await act!(async () => { button('Quellenprüfung ansehen')!.click(); });
    await act!(async () => root!.render(React.createElement(SourceCaseView, { job, session: { ...session, subject: 'new-reader' } })));
    await act!(async () => { resolvePending(Response.json(dto)); await new Promise(resolve => setTimeout(resolve, 20)); });
    assert.equal(dom.window.document.querySelector('tbody'), null); assert.equal(button('Quellenprüfung ansehen') !== undefined, true);

    // Synthetic authenticated responses. Only the selected same-repository job may read a manifest.
    const { job: assessment, response, repository, id } = lineageFixture();
    const item = fixture();
    item.job.repository_id = item.dto.graph.repository_id = repository;
    const before = item.dto.registrations[0];
    before.source_id = 'SYNTHETIC-SOURCE';
    Object.assign(before, { state: 'matched', version_state: 'equal', formal_grq_import_eligible: true,
      matches: [{ registered_source_id: before.source_id, version: before.version, sha256: before.sha256, status: 'approved' }] });
    const recorded = item.job.result!.review as { before: { source: { source_id: string } } };
    recorded.before.source.source_id = before.source_id;
    item.dto.graph.review_result_digest = hash(canonical(item.job.result));
    const viewer = { ...session, repository_roles: { [repository]: ['viewer'] } };
    const other = { ...assessment, repository_id: 'foreign', id: 'job_' + '1'.repeat(32) };
    const jobs = [assessment, other, { ...assessment, state: 'failed', id: 'job_' + '2'.repeat(32) }];
    const render = (current = viewer, loaded = jobs) => act!(async () => root!.render(
      React.createElement(SourceCaseView, { job: item.job, jobs: loaded, session: current })));
    let manifests = 0;
    let pendingSignal: AbortSignal | undefined;
    globalThis.fetch = async (input, init) => {
      if (String(input).endsWith('/source-case')) return Response.json(item.dto);
      assert.equal(String(input), '/api/runtime/v1/repositories/' + repository + '/evidence/' + id);
      manifests++;
      if (manifests === 1) return Response.json(response);
      pendingSignal = init?.signal ?? undefined;
      return new Promise(resolve => { resolvePending = resolve; });
    };
    const area = () => dom.window.document.querySelector('section[aria-label="Prüfergebnisse · Vorher"]');
    const choose = async (value: string) => {
      const field = area()!.querySelector('select')!;
      await act!(async () => { field.value = value; field.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
    };
    await render();
    await act!(async () => { button('Quellenprüfung ansehen')!.click(); });
    await waitFor(() => Boolean(area()));
    assert.equal(dom.window.document.querySelector('section[aria-label="Prüfergebnisse · Nachher"]'), null);
    assert.deepEqual([...area()!.querySelectorAll('option')].map(o => o.value), ['', assessment.id]);
    assert.equal(manifests, 0);
    await choose(assessment.id);
    await waitFor(() => Boolean(area()?.textContent?.includes('GRQ-000001@rev3')));
    assert.match(area()!.textContent!, /SYNTHETIC-001 · Nicht erfüllt/);
    assert.doesNotMatch(area()!.textContent!, /SYNTHETIC-002/);
    // A transiently absent, duplicate or replaced assessment must not resume a read
    // just because a later job-list poll happens to contain the old ID again.
    for (const invalid of [[], [assessment, { ...assessment }], [{ ...assessment, plan_digest: 'b'.repeat(128) }]]) {
      const reads = manifests;
      const previousSignal = pendingSignal;
      await render(viewer, invalid);
      if (previousSignal) assert.equal(previousSignal.aborted, true);
      assert.doesNotMatch(dom.window.document.body.textContent!, /GRQ-000001@rev3/);
      if (invalid.length !== 1) assert.equal(area(), null);
      await render(viewer, jobs);
      assert.equal(area()!.querySelector('select')!.value, '');
      assert.equal(manifests, reads);
      await choose(assessment.id);
      assert.equal(manifests, reads + 1);
    }
    await render({ ...viewer });
    assert.equal(pendingSignal?.aborted, true);
    await act!(async () => { resolvePending(Response.json(response)); });
    assert.equal(area(), null);
    await render({ ...viewer, repository_roles: {} });
    assert.equal(button('Quellenprüfung ansehen'), undefined);
  } finally {
    if (root && act) await act(async () => root!.unmount()); await vite?.close(); dom.window.close(); globalThis.fetch = oldFetch;
    for (const [key, descriptor] of descriptors) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key]; }
  }
});
