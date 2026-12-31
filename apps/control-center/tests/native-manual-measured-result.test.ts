import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { nativeManualProfile } from '../src/native-manual-result-types.ts';
import { nativeManualMeasuredProfile, nativeManualMeasuredHistoryBytes, validateNativeManualMeasuredHistory } from '../src/native-manual-measured-result-types.ts';

// SYNTHETIC UI/transport fixtures. They are not native/producer qualification.
type Mutable = Record<string, any>;
const identity = { instance: 'https://api.github.com', native_id: '1236254434', provider: 'github' };
const repo = 'repo_' + createHash('sha512').update(JSON.stringify(identity)).digest('hex');
const other = 'repo_' + 'b'.repeat(128), hash = 'c'.repeat(128), at = '2026-12-13T04:00:00Z';
const digest = { algorithm: 'sha512', value: hash };
const controlIds = Array.from({ length: 16 }, (_, i) => 'DSCB-L1-REQ-' + String(i + 1).padStart(3, '0'));
const job = (id: number) => 'job_' + id.toString(16).padStart(32, '0');
function page(size = 2): Mutable {
  const entries = Array.from({ length: size }, (_, index) => {
    const consolidated = index % 2 === 1;
    const technical = controlIds.map((control_id, i) => ({ control_id, assessment: ['partial', 'findings', 'gap'][i] || 'measured' }));
    const facets = { content_integrity: 'pass', provenance: 'not_evaluated', replay: 'not_evaluated', custody: 'pass', attestation: 'not_evaluated',
      recorded_effective_level: 'integrity_verified', freshness: { result: 'pass', recorded_evaluated_at: at, recorded_produced_at: at,
        age_seconds: 120.125, maximum_age_seconds: 86400 } };
    const assurance = technical.map(row => ({ ...row, coverage: 'complete', ...structuredClone(facets), decision_context: 'mainline',
      subject_binding: 'commit', missing_scope_count: 0, evidence: [{ ordinal: 1, status: 'present', required: true, ...structuredClone(facets) }] }));
    const projection = { schema_version: 1, record_type: 'axiom-native-assessment-candidate', export_profile: 'ha-cpswms-l1-native-report-v1',
      export_id: hash, projection: 'redacted_recorded_assessment', source_kind: consolidated ? 'assess_consolidated' : 'assess_measured',
      source_profile: consolidated ? 'ha-cpswms-l1-staging-consolidated-v1' : 'ha-cpswms-l1-measured-v2',
      source_scope: consolidated ? 'container_verified' : 'selected_measured', repository: { ...identity, path: 'joku-dev/ha-CPsWMS' },
      parent_result_digest: hash, assessment_content_digest: { ...digest }, native_result_digest: hash,
      recorded_assessed_at: at, recorded_context: { id: '35428987714', attempt: 1, commit: 'a'.repeat(40), branch: 'main', event: 'push' },
      context_authority: 'recorded_assessment', baseline_ref: 'l1-baseline-v1.1.3', baseline_binding_digest: hash,
      coverage: { technical_controls: 16, assurance_rows: 16, measured_original_count: consolidated ? 105 : 94,
        staging_original_count: consolidated ? 13 : 0, compose_original_count: consolidated ? 1 : 0 }, technical, assurance,
      summary: { technical: { measured: 13, partial: 1, findings: 1, gap: 1 }, coverage: { complete: 16, partial: 0, missing: 0 },
        recorded_effective_levels: { unverified: 0, integrity_verified: 16, provenance_verified: 0, attested: 0 } },
      scope_unknown_count: 3, enforcement: 'report-only', governance_acceptance: false, blocking_authorized: false,
      official_compliance_result: false, production_approval: false, risk_acceptance: false, producer_authority: false, freshness_renewed: false };
    return { entry_kind: 'recorded_manual', repository_id: repo, intake_job_id: job(index + 1),
      record_reference: { profile: 'axiom-evidence-v1', id: (index + 1).toString(16).padStart(32, '0'), content_digest: { ...digest }, receipt_digest: hash },
      conflict_reference: null, recorded_report_at: at, source_report_job_id: job(index + 30), source_parent_job_id: job(index + 60),
      baseline_id: 'l1-baseline-v1.1.3', recorded_projection: projection, source_graph_verification: 'recorded_at_intake',
      commitments: { semantic_digest: hash, report_result_digest: hash, parent_result_digest: hash, native_result_digest: hash,
        assessment_content_digest: { ...digest }, projection_sha512: hash, input_binding_digest: hash, model_source_digest: hash } };
  });
  return { schema_version: 1, profile: 'axiom-native-manual-measured-history-v1', repository_id: repo, entries, next_cursor: null,
    scope: 'retained_manual_candidates', history_completeness: 'not_established', official_latest: false,
    governance_acceptance: false, blocking_authorized: false, freshness_renewed: false };
}

test('typed measured history preserves both16+16 families and fractional recorded freshness', async () => {
  const value = page(), checked = await validateNativeManualMeasuredHistory(value, repo);
  assert.equal(checked, value);
  assert.deepEqual(checked.entries.map(row => row.recorded_projection.source_kind), ['assess_measured', 'assess_consolidated']);
  for (const entry of checked.entries) {
    assert.equal(entry.recorded_projection.technical.length, 16); assert.equal(entry.recorded_projection.assurance.length, 16);
    assert.equal(entry.recorded_projection.assurance[0].freshness.age_seconds, 120.125);
    assert.equal(entry.recorded_projection.assurance[0].provenance, 'not_evaluated');
  }
  const conflict = page(1); conflict.entries[0].entry_kind = 'conflict';
  conflict.entries[0].conflict_reference = structuredClone(conflict.entries[0].record_reference);
  assert.equal((await validateNativeManualMeasuredHistory(conflict, repo)).entries[0].entry_kind, 'conflict');
});

test('typed measured history rejects corruption, foreign identity, downcasts and authority changes', async () => {
  const changes: ((v: Mutable) => void)[] = [
    v => { v.repository_id = other; }, v => { v.profile = 'axiom-native-manual-domain-history-v1'; },
    v => { v.official_latest = true; }, v => { v.governance_acceptance = true; }, v => { v.blocking_authorized = true; },
    v => { v.freshness_renewed = true; }, v => { v.history_completeness = 'complete'; },
    v => { v.entries[0].raw_private = 'PRIVATE_CANARY'; }, v => { v.entries[0].repository_id = other; },
    v => { v.entries[1].intake_job_id = v.entries[0].intake_job_id; },
    v => { v.entries[1].record_reference.id = v.entries[0].record_reference.id; },
    v => { v.entries[0].record_reference.content_digest.value = 'bad'; },
    v => { v.entries[0].conflict_reference = v.entries[0].record_reference; },
    v => { v.entries[0].entry_kind = 'conflict'; },
    v => { v.entries[0].baseline_id = 'working-model'; },
    v => { v.entries[0].commitments.parent_result_digest = 'd'.repeat(128); },
    v => { v.entries[0].commitments.native_result_digest = 'd'.repeat(128); },
    v => { v.entries[0].commitments.assessment_content_digest.value = 'd'.repeat(128); },
    v => { v.entries[0].recorded_projection.source_profile = 'ha-cpswms-l1-staging-consolidated-v1'; },
    v => { v.entries[0].recorded_projection.repository.native_id = '765'; },
    v => { v.entries[0].recorded_projection.technical.pop(); },
    v => { v.entries[0].recorded_projection.technical[1].control_id = controlIds[0]; },
    v => { v.entries[0].recorded_projection.assurance[1].control_id = controlIds[0]; },
    v => { v.entries[0].recorded_projection.assurance[0].assessment = 'measured'; },
    v => { v.entries[0].recorded_projection.summary.technical.measured++; },
    v => { v.entries[0].recorded_projection.summary.coverage.complete--; },
    v => { v.entries[0].recorded_projection.summary.recorded_effective_levels.attested++; },
    v => { v.entries[0].recorded_projection.official_compliance_result = true; },
    v => { v.entries[0].recorded_projection.producer_authority = true; },
    v => { v.entries[0].recorded_projection.risk_acceptance = true; },
    v => { v.entries[0].recorded_projection.enforcement = 'block-on-error'; },
    v => { v.entries[0].recorded_projection.coverage.staging_original_count = 13; },
    v => { v.entries[0].recorded_projection.assurance[0].evidence[0].required = false; },
    v => { v.entries[0].recorded_projection.assurance[0].evidence.push(structuredClone(v.entries[0].recorded_projection.assurance[0].evidence[0])); },
    v => { v.entries[0].recorded_projection.assurance[0].freshness.age_seconds = Infinity; },
    v => { v.entries[0].recorded_projection.assurance[0].freshness.maximum_age_seconds = 0; },
    v => { v.entries[0].recorded_projection.recorded_context.attempt = true; },
    v => { v.entries[0].recorded_projection.recorded_context.event = 'workflow_dispatch'; },
    v => { v.next_cursor = 'ü'.repeat(2049); }, v => { v.entries = Array.from({ length: 21 }, () => v.entries[0]); },
  ];
  for (const [index, change] of changes.entries()) { const value = page(); change(value); await assert.rejects(() => validateNativeManualMeasuredHistory(value, repo), 'tamper ' + index); }
});

test('measured transport has its own5MiB bound and keeps existing128KiB profiles bounded', async () => {
  const original = globalThis.fetch;
  try {
    const signal = new AbortController().signal;
    globalThis.fetch = async (input, init) => {
      const url = new URL(String(input), 'https://control.example');
      assert.equal(url.searchParams.get('profile'), nativeManualMeasuredProfile); assert.equal(url.searchParams.get('cursor'), 'a+b/=');
      assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); assert.equal(init?.signal, signal);
      return Response.json(page(20));
    };
    assert.ok(new TextEncoder().encode(JSON.stringify(page(20))).length > 128 * 1024);
    assert.equal((await runtimeApi.nativeManualMeasuredResults(repo, 'a+b/=', signal)).entries.length, 20);
    let cancelled = false;
    globalThis.fetch = async () => new Response(new ReadableStream({ cancel() { cancelled = true; } }), {
      headers: { 'Content-Type': 'application/json', 'Content-Length': String(nativeManualMeasuredHistoryBytes + 1) } });
    await assert.rejects(() => runtimeApi.nativeManualMeasuredResults(repo), (e: unknown) => e instanceof RuntimeApiError && e.status === 413);
    assert.equal(cancelled, true);
    globalThis.fetch = async () => new Response(new ReadableStream({ start(controller) { controller.enqueue(new Uint8Array(nativeManualMeasuredHistoryBytes + 1)); } }), { headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(() => runtimeApi.nativeManualMeasuredResults(repo), (e: unknown) => e instanceof RuntimeApiError && e.status === 413);
    globalThis.fetch = async () => Response.json(page(20));
    await assert.rejects(() => runtimeApi.nativeManualDomainResults(repo), (e: unknown) => e instanceof RuntimeApiError && e.status === 413);
    await assert.rejects(() => runtimeApi.nativeManualResults(repo), (e: unknown) => e instanceof RuntimeApiError && e.status === 413);
    globalThis.fetch = async () => new Response('PRIVATE_CANARY', { headers: { 'Content-Type': 'text/html' } });
    await assert.rejects(() => runtimeApi.nativeManualMeasuredResults(repo));
    globalThis.fetch = async () => new Response('{', { headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(() => runtimeApi.nativeManualMeasuredResults(repo));
    globalThis.fetch = async () => Response.json({ detail: { code: 'login_required', private: 'PRIVATE_CANARY' } }, { status: 401 });
    await assert.rejects(() => runtimeApi.nativeManualMeasuredResults(repo), (e: unknown) => e instanceof RuntimeApiError && e.status === 401 && !e.message.includes('PRIVATE_CANARY'));
  } finally { globalThis.fetch = original; }
});

async function withDom(run: (context: any) => Promise<void>) {
  const { JSDOM } = await import('jsdom'), { createServer } = await import('vite'), { resolve } = await import('node:path');
  const original = globalThis.fetch, saved = new Map<string, PropertyDescriptor | undefined>();
  const dom = new JSDOM('<div id="root"></div>', { url: 'https://control.example', pretendToBeVisual: true });
  const define = (name: string, value: unknown) => { saved.set(name, Object.getOwnPropertyDescriptor(globalThis, name)); Object.defineProperty(globalThis, name, { value, configurable: true, writable: true }); };
  let vite: any, root: any, act: any;
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'HTMLSelectElement', 'Element', 'Node', 'Event', 'MouseEvent', 'MutationObserver', 'getComputedStyle']) define(key, (dom.window as any)[key]);
    define('IS_REACT_ACT_ENVIRONMENT', true); define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window)); define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; } })) as any;
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true, hmr: false }, appType: 'custom' });
    const React = await import('react'); act = React.act;
    const { createRoot } = await import('react-dom/client'); root = createRoot(dom.window.document.getElementById('root')!);
    const wait = async (predicate: () => boolean) => { for (let i = 0; i < 200; i++) { if (predicate()) return; await act(async () => { await new Promise(resolve => setTimeout(resolve, 10)); }); } assert.fail('domain panel did not reach expected state'); };
    const click = async (text: string) => {
      const button = [...dom.window.document.querySelectorAll('button')].find(v => v.textContent === text);
      assert.ok(button, text); await act(async () => button.click());
    };
    await run({ dom, document: dom.window.document, React, act, root, wait, click, load: (path: string) => vite.ssrLoadModule(path) });
  } finally {
    if (root && act) await act(async () => root.unmount()); await vite?.close(); dom.window.close(); globalThis.fetch = original;
    for (const [key, descriptor] of saved) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else Reflect.deleteProperty(globalThis, key); }
  }
}

test('mounted measured history renders both16+16 families and keeps recorded context and freshness explicit', async () => withDom(async ({ React, act, root, document, load, wait, click }) => {
  const { NativeManualMeasuredResultView } = await load('/src/NativeManualMeasuredResultView.tsx');
  const session = { subject: 'reader', service_identity: false, csrf: 'session', repository_roles: { [repo]: ['viewer'] } };
  globalThis.fetch = async () => Response.json(page());
  await act(async () => root.render(React.createElement(NativeManualMeasuredResultView, { repository: repo, session })));
  await click('Aufgenommene Messbewertungen laden');
  await wait(() => document.querySelectorAll('table[aria-label="Aufgezeichnete technische Messbewertungen"] tbody tr').length === 32);
  assert.equal(document.querySelectorAll('table[aria-label="Aufgezeichnete Nachweisbewertungen"] tbody tr').length, 32);
  assert.match(document.body.textContent, /Konsolidierte L1-\/Staging-Bewertung/);
  assert.match(document.body.textContent, /L1-Messbewertung aufgenommen/);
  assert.match(document.body.textContent, /damaliges Alter 120.125 s/);
  assert.match(document.body.textContent, /kein offizielles aktuelles Ergebnis/);
  assert.match(document.body.textContent, /keine neue unabhängige Bestätigung/);
  assert.match(document.body.textContent, /3 unbekannte Prüfumfänge bleiben unbekannt/);
  globalThis.fetch = async () => { const value = page(); value.entries[0].recorded_projection.producer_authority = true; return Response.json(value); };
  await click('Messbewertungen aktualisieren');
  await wait(() => document.body.textContent.includes('Messbewertungen nicht verfügbar'));
  assert.equal(document.querySelectorAll('table[aria-label="Aufgezeichnete technische Messbewertungen"]').length, 0);
}));

test('mounted measured history ignores late responses and401 after a session change', async () => withDom(async ({ React, act, root, document, load, wait, click }) => {
  const { NativeManualMeasuredResultView } = await load('/src/NativeManualMeasuredResultView.tsx');
  const session = { subject: 'reader', service_identity: false, csrf: 'first', repository_roles: { [repo]: ['viewer'] } };
  let unauthorized = 0;
  const scope = { isCurrent: () => true, unauthorized: () => { unauthorized++; } };
  const render = (csrf: string) => act(async () => root.render(React.createElement(NativeManualMeasuredResultView, { repository: repo, session: { ...session, csrf }, scope })));
  for (const status of [200, 401]) {
    let finish: (value: Response) => void = () => {};
    globalThis.fetch = () => new Promise(resolve => { finish = resolve; });
    await render('old-' + status); await click('Aufgenommene Messbewertungen laden');
    await render('new-' + status); globalThis.fetch = async () => Response.json(page());
    await click('Aufgenommene Messbewertungen laden');
    await wait(() => document.querySelectorAll('table[aria-label="Aufgezeichnete technische Messbewertungen"] tbody tr').length === 32);
    await act(async () => { finish(Response.json(status === 200 ? { ...page(), entries: [] } : { detail: { code: 'login_required' } }, { status })); await new Promise(resolve => setTimeout(resolve, 10)); });
    assert.equal(unauthorized, 0);
    assert.equal(document.querySelectorAll('table[aria-label="Aufgezeichnete technische Messbewertungen"] tbody tr').length, 32);
  }
  globalThis.fetch = async () => Response.json({ detail: { code: 'login_required' } }, { status: 401 });
  await click('Messbewertungen aktualisieren');
  await wait(() => unauthorized === 1);
}));

test('actual RuntimeView selects measured intake payload and measured history through existing routes', async () => withDom(async ({ React, act, root, document, dom, load, wait, click }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx');
  let submitted: Mutable | null = null, historyRequests = 0;
  const session = { subject: 'operator', service_identity: false, csrf: 'test-csrf', repository_roles: { [repo]: ['viewer', 'operator'] } };
  globalThis.fetch = async (input, init) => {
    const url = new URL(String(input), 'https://control.example'), path = url.pathname;
    if (path.endsWith('/session')) return Response.json(session);
    if (path.endsWith('/repositories')) return Response.json({ repositories: [{ repository_id: repo, provider: 'github', path: 'joku-dev/ha-CPsWMS' }] });
    if (path.endsWith('/evidence')) return Response.json({ evidence: [] });
    if (path.endsWith('/native-manual-results')) { historyRequests++; assert.equal(url.searchParams.get('profile'), nativeManualMeasuredProfile); return Response.json(page()); }
    if (path.endsWith('/jobs') && init?.method === 'POST') {
      submitted = JSON.parse(String(init.body)); assert.equal((init.headers as Record<string, string>)['X-AXIOM-CSRF'], 'test-csrf');
      return Response.json({ job: { id: job(500), repository_id: repo, kind: 'intake_native_result', state: 'queued', actor: 'operator', plan_digest: hash,
        created_at: at, updated_at: at, result: null, error: null, cancellation_requested: false } }, { status: 202 });
    }
    if (path.endsWith('/jobs')) return Response.json({ jobs: [] });
    throw new Error('Unexpected mocked route: ' + path);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await wait(() => !!document.querySelector('form.runtime-form'));
  const kind = document.querySelector('form.runtime-form select') as HTMLSelectElement;
  await act(async () => { kind.value = 'intake_native_result'; kind.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const selected = document.querySelector('[aria-label="Bewertungsumfang der Aufnahme"]') as HTMLSelectElement;
  assert.equal(selected.value, nativeManualProfile);
  await act(async () => { selected.value = nativeManualMeasuredProfile; selected.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const reference = document.querySelector('form.runtime-form input[required]') as HTMLInputElement;
  await act(async () => { Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(reference, job(700)); reference.dispatchEvent(new dom.window.Event('input', { bubbles: true })); });
  await act(async () => { document.querySelector('form.runtime-form')!.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })); });
  await wait(() => submitted !== null);
  assert.deepEqual(submitted, { kind: 'intake_native_result', repository_id: repo, payload: { profile: nativeManualMeasuredProfile, report_job_id: job(700) } });
  const history = document.querySelector('[aria-label="Bewertungsumfang im Verlauf"]') as HTMLSelectElement;
  await act(async () => { history.value = nativeManualMeasuredProfile; history.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  await click('Aufgenommene Messbewertungen laden');
  await wait(() => document.querySelectorAll('table[aria-label="Aufgezeichnete Nachweisbewertungen"] tbody tr').length === 32);
  assert.equal(historyRequests, 1);
  await act(async () => { history.value = nativeManualProfile; history.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  assert.equal(document.querySelectorAll('table[aria-label="Aufgezeichnete Nachweisbewertungen"]').length, 0);
}));
