import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';

function canonical(value: unknown): string {
  const ordered = (entry: unknown): unknown => Array.isArray(entry) ? entry.map(ordered)
    : entry && typeof entry === 'object' ? Object.fromEntries(Object.entries(entry).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([key, item]) => [key, ordered(item)])) : entry;
  return JSON.stringify(ordered(value));
}
const sha512 = (raw: string) => createHash('sha512').update(raw, 'utf8').digest('hex');
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { domainReportProfile, nativeReportProfile, validateNativeResult } from '../src/runtime-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';

// Deliberate transport/DOM fixtures. Real assessment/report/receipt joins are
// qualified independently by Python API/runtime tests, not these JSON values.
function fixture(kind = 'devsecops', working = false) {
  const parent = 'job_' + 'b'.repeat(32), id = 'job_' + 'a'.repeat(32), at = '2026-12-11T01:00:00Z';
  const flags = { governance_acceptance: false, blocking_authorized: false, official_compliance_result: false,
    production_approval: false, risk_acceptance: false, producer_authority: false, freshness_renewed: false };
  const repository = { provider: 'github', instance: 'https://github.com', native_id: '42', path: 'team/project' };
  const control = (i: number) => 'DSCB-L1-REQ-' + String(i + 1).padStart(3, '0');
  const common = { export_id: 'a'.repeat(128), parent_result_digest: 'b'.repeat(128), repository, ...flags };
  const projection = kind === 'measured' ? { ...common, export_profile: nativeReportProfile,
    source_profile: 'ha-cpswms-l1-measured-v2', context_authority: 'recorded_assessment',
    recorded_context: { id: '123', attempt: 2, commit: 'c'.repeat(40), branch: 'main', event: 'push' },
    technical: Array.from({ length: 16 }, (_, i) => ({ control_id: control(i), assessment: i ? 'partial' : 'findings' })),
    assurance: Array.from({ length: 16 }, (_, i) => ({ control_id: control(i), assessment: i ? 'partial' : 'findings',
      recorded_effective_level: 'unverified', content_integrity: 'pass', provenance: 'not_evaluated',
      replay: 'not_evaluated', custody: 'pass', attestation: 'not_evaluated' })) }
    : { ...common, export_profile: domainReportProfile, source_profile: working ? 'repository-model' : 'released-l1',
      domain: kind, revision: 'c'.repeat(40), context_authority: 'declared_input', source_evidence_trust: 'unverified',
      ...(kind === 'devsecops' ? { controls: Array.from({ length: working ? 46 : 16 }, (_, i) => ({ control_id: control(i), status: i ? 'not_tested' : 'fail' })) }
        : { gates: Array.from({ length: 4 }, (_, i) => ({ id: 'gate-' + i, status: i ? 'pass' : 'findings', finding_count: i ? 0 : 1, remediation_ids: i ? [] : ['FIX-01'] })),
          advice: [{ severity: 'info', evidence_type: 'runtime_signal', coarse_type: 'runtime' }],
          requirements: Array.from({ length: working ? 11 : 4 }, (_, i) => ({ requirement_id: 'ARCH-' + i, status: 'not_individually_assessed' })) }) };
  const raw = canonical(projection) + '\n';
  const member = { name: 'assessment.json', path: 'axiom-candidates/report/assessment.json',
    size_bytes: Buffer.byteLength(raw), sha256: createHash('sha256').update(raw).digest('hex'),
    content_digest: { algorithm: 'sha512', value: sha512(raw) } };
  const markdown = '# Recorded synthetic candidate\n';
  const textMember = { name: 'report.md', path: 'axiom-candidates/report/report.md',
    size_bytes: Buffer.byteLength(markdown), sha256: createHash('sha256').update(markdown).digest('hex'),
    content_digest: { algorithm: 'sha512', value: sha512(markdown) } };
  const job = { id, repository_id: 'repo-one', kind: 'prepare_proposal', state: 'succeeded', actor: 'actor',
    plan_digest: 'd'.repeat(128), created_at: at, updated_at: at, error: null, cancellation_requested: false,
    result: { evaluation_job_id: parent, parent_result_digest: common.parent_result_digest,
      plan: { files: [{ path: member.path, content_base64: Buffer.from(raw).toString('base64'), size: member.size_bytes, sha512: member.content_digest.value },
        { path: textMember.path, content_base64: Buffer.from(markdown).toString('base64'), size: textMember.size_bytes, sha512: textMember.content_digest.value }] },
      native_export: { profile: projection.export_profile, export_id: projection.export_id, public_manifest: [member, textMember],
        binding: { publication: { repository }, parent: { job_id: parent } } } } } as RuntimeJob;
  const candidate = { schema_version: 1, profile: 'axiom-native-result-view-v1', classification: 'recorded_native_candidate',
    repository_id: job.repository_id, report_job_id: job.id, parent_job_id: parent, report_recorded_at: at,
    report_result_digest: sha512(canonical(job.result)), projection_sha512: sha512(raw), recorded_projection: projection,
    verification_scope: 'retained_parent_and_report_bytes', replay_admission: 'not_performed', history_completeness: 'not_established',
    official_latest: false, governance_acceptance: false, blocking_authorized: false, freshness_renewed: false };
  return { job, candidate, model: { version: 1, repositories: [], native_result_candidates: [candidate] } };
}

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
        if (url.endsWith('/session')) return Response.json({ subject: 'reader', service_identity: false, csrf: 'csrf', repository_roles: { 'repo-one': ['viewer'] } });
        if (url.endsWith('/repositories')) return Response.json({ repositories: [{ id: 'repo-one', path: 'team/project' }] });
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
      if (kind === 'measured') { assert.match(text, /Versuch 2/); assert.match(text, /Nicht verifiziert/); }
      await act!(async () => root!.unmount()); root = undefined;
    }
    const { job, model } = fixture(); let resolvePending: (response: Response) => void = () => {};
    globalThis.fetch = () => new Promise(resolve => { resolvePending = resolve; });
    root = createRoot(dom.window.document.getElementById('root'));
    const session = { subject: 'old-reader', service_identity: false, csrf: 'csrf', repository_roles: { 'repo-one': ['viewer'] } };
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
