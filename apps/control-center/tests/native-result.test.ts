import assert from 'node:assert/strict';
import test from 'node:test';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { validateNativeResult } from '../src/runtime-types.ts';
import { fixture } from './native-result-fixture.ts';

test('synthetic measured reports require matching technical and assurance rows even with matching bytes', async () => {
  const good = fixture('measured', false, p => p.assurance.reverse());
  assert.deepEqual(await validateNativeResult(good.model, good.job), good.candidate);
  const changes: ((p: Record<string, any>) => void)[] = [
    p => { p.technical[0].assessment = 'findings'; },
    p => { p.assurance[0].control_id = p.technical[0].control_id = 'DSCB-L1-REQ-017'; },
    p => { p.assurance[0].evidence[1].ordinal = 1; },
    p => { p.assurance[0].evidence[1].status = 'unknown'; },
    p => { p.assurance[0].evidence[0].provenance = 'present'; },
    p => { p.assurance[0].missing_scope_count = -1; },
    p => { p.assurance[0].missing_scope_count = 0; },
    p => { p.assurance[0].evidence[1].status = 'present'; },
    p => { p.assurance[1].evidence[0].status = 'missing'; },
    p => { p.assurance[0].evidence[1].ordinal = 3; },
    p => { p.summary.coverage.complete++; },
    p => { p.repository.native_id = '99'; },
  ];
  for (const change of changes) {
    const { model, job } = fixture('measured', false, change);
    await assert.rejects(() => validateNativeResult(model, job));
  }
});

test('native result binds one complete candidate to exact selected report/repo/parent and recorded scope', async () => {
  for (const [kind, working] of [['devsecops', false], ['devsecops', true], ['architecture', false], ['architecture', true], ['measured', false]] as const) {
    const { job, model, candidate } = fixture(kind, working);
    assert.deepEqual(await validateNativeResult(model, job), candidate);
    for (const patch of [{ repository_id: 'foreign' }, { report_job_id: 'job_' + 'c'.repeat(32) }, { parent_job_id: 'job_' + 'd'.repeat(32) },
      { official_latest: true }, { freshness_renewed: true }, { history_completeness: 'complete' }, { report_recorded_at: '2099-01-01T00:00:00Z' }]) {
      await assert.rejects(async () => await validateNativeResult({ ...model, native_result_candidates: [{ ...candidate, ...patch }] }, job));
    }
    await assert.rejects(async () => await validateNativeResult({ ...model, native_result_candidates: [candidate, candidate] }, job));
    await assert.rejects(async () => await validateNativeResult(model, { ...job, state: 'running' }));
    for (const tamper of ['inner-repository', 'control-status', 'result-digest', 'projection-digest']) {
      const changed = structuredClone(model); const value = changed.native_result_candidates[0];
      if (tamper === 'inner-repository') value.recorded_projection.repository.native_id = 'foreign';
      if (tamper === 'control-status') {
        const projection = value.recorded_projection as Record<string, unknown>;
        if (Array.isArray(projection.controls)) (projection.controls[0] as Record<string, unknown>).status = 'pass';
        else if (Array.isArray(projection.gates)) (projection.gates[0] as Record<string, unknown>).status = 'pass';
        else if (Array.isArray(projection.technical)) (projection.technical[0] as Record<string, unknown>).assessment = 'measured';
      }
      if (tamper === 'result-digest') value.report_result_digest = '1'.repeat(128);
      if (tamper === 'projection-digest') value.projection_sha512 = '2'.repeat(128);
      await assert.rejects(async () => await validateNativeResult(changed, job), tamper);
    }
  }
  const { job, candidate, model } = fixture();
  const projection = candidate.recorded_projection as Record<string, unknown>;
  await assert.rejects(async () => await validateNativeResult({ ...model, native_result_candidates: [{ ...candidate, recorded_projection: { ...projection, controls: [] } }] }, job));
});

test('native result transport stays same-origin/no-store, bounds streamed JSON and hides server error prose', async () => {
  const previous = globalThis.fetch; const { job, model } = fixture();
  try {
    globalThis.fetch = async (input, init) => {
      assert.equal(String(input), '/api/runtime/v1/jobs/' + job.id + '/native-result');
      assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store');
      return Response.json(model);
    };
    assert.equal((await runtimeApi.nativeResult(job)).report_job_id, job.id);
    for (const response of [new Response('x'.repeat(141 * 1024), { headers: { 'Content-Type': 'application/json' } }),
      new Response('{}', { headers: { 'Content-Type': 'application/json', 'Content-Length': String(141 * 1024) } })]) {
      globalThis.fetch = async () => response;
      await assert.rejects(() => runtimeApi.nativeResult(job), (error: unknown) => error instanceof RuntimeApiError && error.status === 413);
    }
    globalThis.fetch = async () => new Response('private response', { status: 404 });
    await assert.rejects(() => runtimeApi.nativeResult(job), (error: unknown) => error instanceof RuntimeApiError && !error.message.includes('private response'));
  } finally { globalThis.fetch = previous; }
});

test('actual RuntimeView consumes all recorded rows and clears stale session-bound candidate views', { timeout: 60000 }, async () => {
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
    const { NativeResultView } = await vite.ssrLoadModule('/src/NativeResultView.tsx');
    const waitFor = async (predicate: () => boolean) => { for (let i = 0; i < 120; i++) { if (predicate()) return; await act!(async () => { await new Promise(resolve => setTimeout(resolve, 10)); }); } assert.fail(dom.window.document.body.textContent); };
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(value => value.textContent === text) as HTMLButtonElement | undefined;
    for (const [kind, working, rowCount] of [['devsecops', false, 16], ['devsecops', true, 46], ['architecture', false, 8], ['architecture', true, 15], ['measured', false, 32]] as const) {
      const { job, model } = fixture(kind, working); let reads = 0;
      globalThis.fetch = async (input, init) => {
        assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); const url = String(input);
        if (url.endsWith('/session')) return Response.json({ subject: 'reader', service_identity: false, csrf: 'csrf', repository_roles: { [job.repository_id]: ['viewer'] } });
        if (url.endsWith('/repositories')) return Response.json({ repositories: [{ id: job.repository_id, path: model.native_result_candidates[0].recorded_projection.repository.path }] });
        if (url.endsWith('/jobs')) return Response.json({ jobs: [job] });
        if (url.endsWith('/evidence')) return Response.json({ evidence: [] });
        if (url.endsWith('/native-result')) { reads++; return Response.json(model); }
        throw new Error('Unexpected request: ' + url);
      };
      root = createRoot(dom.window.document.getElementById('root'));
      await act!(async () => root!.render(React.createElement(RuntimeView)));
      await waitFor(() => Boolean(button('Bewertung ansehen'))); assert.equal(reads, 0);
      await act!(async () => { button('Bewertung ansehen')!.click(); });
      await waitFor(() => dom.window.document.querySelectorAll('section[aria-label="Gespeicherte Bewertung ansehen"] tbody tr').length === rowCount);
      assert.equal(reads, 1); const text = dom.window.document.body.textContent || '';
      assert.match(text, /Report-only/); assert.match(text, /nicht erneut gehasht/);
      if (kind === 'devsecops') { assert.match(text, /Nicht erfüllt/); assert.match(text, new RegExp('DSCB-L1-REQ-' + String(rowCount).padStart(3, '0'))); assert.match(text, /CI-Lauf, Branch, Ereignis.*nicht erfasst/); }
      if (kind === 'architecture') { assert.match(text, /FIX-01/); assert.match(text, /Nicht einzeln bewertet/); }
      if (kind === 'measured') { assert.match(text, /Versuch 2/); assert.match(text, /Nicht verifiziert/);
        const first = dom.window.document.querySelector('summary[aria-label^="Belege für DSCB-L1-REQ-001"]');
        assert.equal(first?.textContent, 'Teilweise · Pflichtbelege 1/2');
        assert.equal(first?.parentElement?.querySelector('ul'), null);
        await act!(async () => { (first as HTMLElement).click(); });
        await waitFor(() => Boolean(first?.parentElement?.querySelector('ul')));
        assert.match(first?.parentElement?.textContent || '', /Pflichtbeleg 2 · Fehlt/);
      }
      await act!(async () => root!.unmount()); root = undefined;
    }
    const { job, model } = fixture(); let resolvePending: (response: Response) => void = () => {};
    globalThis.fetch = () => new Promise(resolve => { resolvePending = resolve; });
    root = createRoot(dom.window.document.getElementById('root'));
    const session = { subject: 'old-reader', service_identity: false, csrf: 'csrf', repository_roles: { [job.repository_id]: ['viewer'] } };
    await act!(async () => root!.render(React.createElement(NativeResultView, { job, session })));
    await act!(async () => { button('Bewertung ansehen')!.click(); });
    await act!(async () => root!.render(React.createElement(NativeResultView, { job, session: { ...session, subject: 'new-reader' } })));
    await act!(async () => { resolvePending(Response.json(model)); await new Promise(resolve => setTimeout(resolve, 20)); });
    assert.equal(dom.window.document.querySelector('tbody'), null); assert.equal(button('Bewertung ansehen') !== undefined, true);
  } finally {
    if (root && act) await act(async () => root!.unmount()); await vite?.close(); dom.window.close(); globalThis.fetch = oldFetch;
    for (const [key, descriptor] of descriptors) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key]; }
  }
});
