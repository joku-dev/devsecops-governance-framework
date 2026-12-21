import assert from 'node:assert/strict';
import test from 'node:test';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { hasNativeReport, nativeReportProfile, domainReportProfile } from '../src/runtime-types.ts';
import type { RuntimeJob, RuntimeReportArtifact } from '../src/runtime-types.ts';

import { assessmentLineage } from '../src/assessment-lineage.ts';

const reportJob = { id: 'job_' + 'a'.repeat(32), repository_id: 'repo-one', kind: 'prepare_proposal', state: 'succeeded',
  result: { native_export: { profile: nativeReportProfile } } } as RuntimeJob;

// Synthetic job data. Two selected items, no inference from aggregate gate results.
const lineage = { profile: 'axiom-native-source-lineage-v1', selected_items: 2, mapped_items: 0,
  manifest_reference: 'c'.repeat(32), manifest_sha256: 'a'.repeat(64), lineage_digest: 'a'.repeat(64), completeness: 'incomplete' };
const binding = { version: 2, repository_id: 'repo-one', domain: 'architecture', profile: 'repository-model',
  baseline: null, authority: 'repository_source_snapshot_not_released_baseline', selected_item_count: 2, lineage };
const assessment = { schema_version: 1, execution: 'complete', domain: binding.domain, profile: binding.profile, binding,
  scope_coverage: { selected_requirements: 2, individually_assessed_requirements: 0 }, requirements: [{}, {}] };
function assessmentJob(overrides = {}) {
  return { ...reportJob, id: 'job_' + 'b'.repeat(32), kind: 'assess_evidence', result: { evaluation: { ...assessment, ...overrides } } };
}

test('lineage reports recorded mappings separately from completeness, evaluation and approval', () => {
  const describe = (changes = {}) => assessmentLineage(assessmentJob({ binding: { ...binding, lineage: { ...lineage, ...changes } } }), 'repo-one')!;
  assert.match(describe(), /unvollständig.*0 von 2 Anforderungen.*nicht einzeln/);
  assert.match(describe({ mapped_items: 2 }), /unvollständig.*2 von 2/);
  assert.match(describe({ mapped_items: 2, completeness: 'complete' }), /Zuordnung vollständig.*keine Freigabe/i);
  const controls = assessmentJob({ domain: 'devsecops', binding: { ...binding, domain: 'devsecops', lineage: { ...lineage, mapped_items: 1 } },
    scope_coverage: { selected_controls: 2 }, controls: [{}, {}], requirements: undefined });
  assert.match(assessmentLineage(controls, 'repo-one')!, /1 von 2 Controls.*Prüfergebnis/);
});

test('older assessments and released snapshots have no inferred zero count', () => {
  const { lineage: ignored, ...old } = { ...binding, version: 1 };
  assert.match(assessmentLineage(assessmentJob({ binding: old }), 'repo-one')!, /nicht erfasst/);
  const released = { ...old, profile: 'released-l1', authority: 'released_snapshot', baseline: { id: 'architecture-baseline-l1-v0.1.0' } };
  const display = assessmentLineage(assessmentJob({ binding: released, profile: released.profile }), 'repo-one')!;
  assert.match(display, /L1-Paket architecture-baseline-l1-v0.1.0/);
  assert.doesNotMatch(display, /0 von/);
});

test('unrelated jobs and inconsistent bindings cannot present a mapping count', () => {
  const job = assessmentJob();
  assert.equal(assessmentLineage(reportJob, 'repo-one'), null);
  assert.equal(assessmentLineage(job, 'repo-two'), null);
  for (const state of ['running', 'cancelled', 'failed']) assert.equal(assessmentLineage({ ...job, state }, 'repo-one'), null);
  const invalid = [{ unexpected: true }, { completeness: 'complete' }, { completeness: 'other' }, { selected_items: 1 }, { profile: 'unknown' },
    { manifest_reference: 'bad' }, { lineage_digest: 'b'.repeat(64) }, { manifest_sha256: 'x', lineage_digest: 'x' },
    ...[-1, 0.5, 3, '1'].map(mapped_items => ({ mapped_items }))];
  for (const change of [{ requirements: [] }, { scope_coverage: {} }, { execution: 'partial' }, { domain: 'devsecops' },
    { profile: 'released-l1' }, { binding: null }, ...[{ repository_id: 'repo-two' }, { lineage: null }, { version: 1 },
      { version: 3 }, { selected_item_count: 1 }, ...invalid.map(change => ({ lineage: { ...lineage, ...change } }))]
      .map(change => ({ binding: { ...binding, ...change } }))]) {
    assert.equal(assessmentLineage(assessmentJob(change), 'repo-one'), 'Quellenzuordnung nicht auswertbar.');
  }
});

test('private report downloads use same-origin named attachments and preserve exact bytes', async () => {
  const previous = globalThis.fetch; const calls: { url: string; init?: RequestInit }[] = [];
  const bytes = new TextEncoder().encode('Vollständiger Bericht\n<private-link>\n');
  globalThis.fetch = async (input, init) => { calls.push({ url: String(input), init }); return new Response(bytes,
    { headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Content-Length': String(bytes.length) } }); };
  try {
    const blob = await runtimeApi.reportArtifact('opaque/job', 'report.md');
    assert.deepEqual(new Uint8Array(await blob.arrayBuffer()), bytes);
    assert.equal(blob.type, 'text/plain');
    assert.equal(calls[0].url, '/api/runtime/v1/jobs/opaque%2Fjob/artifacts/report.md');
    assert.equal(calls[0].init?.credentials, 'same-origin'); assert.equal(calls[0].init?.cache, 'no-store');
    assert.equal(new Headers(calls[0].init?.headers).get('Authorization'), null);
    await assert.rejects(() => runtimeApi.reportArtifact('job', '../private' as RuntimeReportArtifact),
      (e: unknown) => e instanceof RuntimeApiError && e.code === 'report_artifact_name_invalid');
    assert.equal(calls.length, 1);
  } finally { globalThis.fetch = previous; }
});

test('report client rejects active HTML, truncation and streamed byte overflow without saving content', async () => {
  const previous = globalThis.fetch; let cancelled = false;
  try {
    globalThis.fetch = async () => new Response('<script>private</script>', { headers: { 'Content-Type': 'text/html' } });
    await assert.rejects(() => runtimeApi.reportArtifact('job', 'report.md'), (e: unknown) => e instanceof RuntimeApiError && e.code === 'report_artifact_response_invalid');
    globalThis.fetch = async () => new Response('{}', { headers: { 'Content-Type': 'application/json', 'Content-Length': '20' } });
    await assert.rejects(() => runtimeApi.reportArtifact('job', 'assessment.json'), (e: unknown) => e instanceof RuntimeApiError && e.code === 'report_artifact_response_invalid');
    globalThis.fetch = async () => new Response(new ReadableStream({ start(c) { c.enqueue(new Uint8Array(17 * 1024 * 1024 + 1)); }, cancel() { cancelled = true; } }), { headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(() => runtimeApi.reportArtifact('job', 'assessment.json'), (e: unknown) => e instanceof RuntimeApiError && e.code === 'report_artifact_too_large');
    assert.equal(cancelled, true);
    globalThis.fetch = async () => Response.json({ detail: { code: 'job_not_found', private_message: 'must-stay-private' } }, { status: 404 });
    await assert.rejects(() => runtimeApi.reportArtifact('job', 'report.md'), (e: unknown) => e instanceof RuntimeApiError && e.code === 'job_not_found' && !e.message.includes('must-stay-private'));
  } finally { globalThis.fetch = previous; }
});

test('only successful native proposals offer reports; an apply or unknown profile does not', () => {
  assert.equal(hasNativeReport(reportJob), true);
  assert.equal(hasNativeReport({ ...reportJob, result: { native_export: { profile: domainReportProfile } } }), true);
  for (const change of [{ state: 'running' }, { kind: 'apply_proposal' }, { result: null },
    { result: { native_export: { profile: 'unrecognized' } } }]) assert.equal(hasNativeReport({ ...reportJob, ...change }), false);
});

for (const [choice, profile] of [['native', nativeReportProfile], ['domain', domainReportProfile]] as const) test(`${choice} report form selects its exact profile and downloads private content as an inert file`, { timeout: 60000 }, async () => {
  const selectedJob = { ...reportJob, result: { native_export: { profile } } };
  const { JSDOM } = await import('jsdom'); const { createServer } = await import('vite'); const { resolve } = await import('node:path');
  const oldFetch = globalThis.fetch; const descriptors = new Map<string, PropertyDescriptor | undefined>();
  const define = (key: string, value: unknown) => { descriptors.set(key, Object.getOwnPropertyDescriptor(globalThis, key)); Object.defineProperty(globalThis, key, { value, configurable: true, writable: true }); };
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  let vite: Awaited<ReturnType<typeof createServer>> | undefined; let root: ReturnType<typeof import('react-dom/client')['createRoot']> | undefined; let act: typeof import('react')['act'] | undefined;
  const writes: unknown[] = []; const downloads: string[] = []; const privateText = '<img src="https://private.invalid/image">\nPRIVATE_REPORT_CANARY';
  const previousCreate = URL.createObjectURL; const previousRevoke = URL.revokeObjectURL; const blobs: Blob[] = [];
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'KeyboardEvent', 'MutationObserver', 'SVGElement']) define(key, key === 'window' ? dom.window : key === 'document' ? dom.window.document : (dom.window as unknown as Record<string, unknown>)[key]);
    define('getComputedStyle', dom.window.getComputedStyle.bind(dom.window)); define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window)); define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window)); define('IS_REACT_ACT_ENVIRONMENT', true); define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} })) as typeof dom.window.matchMedia;
    dom.window.HTMLElement.prototype.scrollIntoView = function () {};
    dom.window.HTMLAnchorElement.prototype.click = function () { downloads.push(this.download); };
    URL.createObjectURL = (blob: Blob) => { blobs.push(blob); return 'blob:private-report'; }; URL.revokeObjectURL = () => {};
    globalThis.fetch = async (input, init) => {
      const url = String(input);
      if (url.endsWith('/session')) return Response.json({ subject: 'operator', service_identity: false, csrf: 'csrf-fixture', repository_roles: { 'repo-one': ['operator', 'viewer'] } });
      if (url.endsWith('/repositories')) return Response.json({ repositories: [{ id: 'repo-one', path: 'group/repo', provider: 'gitlab' }] });
      if (url.endsWith('/jobs') && init?.method === 'POST') { writes.push(JSON.parse(String(init.body))); return Response.json({ job: selectedJob }, { status: 202 }); }
      if (url.endsWith('/jobs')) return Response.json({ jobs: [selectedJob, assessmentJob()] });
      if (url.endsWith('/evidence')) return Response.json({ evidence: [] });
      if (url.endsWith('/artifacts/report.md')) return new Response(privateText, { headers: { 'Content-Type': 'text/plain' } });
      throw new Error('Unexpected request: ' + url);
    };
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error' });
    const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx'); const React = await import('react'); act = React.act;
    root = (await import('react-dom/client')).createRoot(dom.window.document.getElementById('root')!); await act(async () => root!.render(React.createElement(RuntimeView)));
    const waitFor = async (predicate: () => boolean) => { for (let i = 0; i < 150; i++) { if (predicate()) return; await act!(async () => { await new Promise(resolveWait => setTimeout(resolveWait, 20)); }); } throw new Error('Expected native report UI state did not render'); };
    const labelled = (text: string) => [...dom.window.document.querySelectorAll('label')].find(e => e.textContent?.startsWith(text));
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(e => e.textContent === text) as HTMLButtonElement | undefined;
    await waitFor(() => Boolean(labelled('Vorgang')));
    const summary = () => dom.window.document.querySelector('.runtime-job [aria-label="Quellenzuordnung"]');
    await waitFor(() => Boolean(summary()));
    assert.match(summary()!.textContent!, /0 von 2 Anforderungen.*nicht einzeln/);
    assert.equal(writes.length, 0);
    await act(async () => { const select = labelled('Vorgang')!.querySelector('select')!; select.value = 'prepare_proposal'; select.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
    await act(async () => { const select = labelled('Berichtsart')!.querySelector('select')!; select.value = choice; select.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
    assert.equal(labelled('Maßnahmenbeschreibung'), undefined);
    await act(async () => { const input = labelled('Kennung des Bewertungsauftrags')!.querySelector('input')!; Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(input, 'job_parent'); input.dispatchEvent(new dom.window.Event('input', { bubbles: true })); });
    await act(async () => { dom.window.document.querySelector('form')!.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })); });
    await waitFor(() => writes.length === 1);
    assert.deepEqual(writes[0], { kind: 'prepare_proposal', repository_id: 'repo-one', payload: { evaluation_job_id: 'job_parent', export_profile: profile } });
    await waitFor(() => Boolean(button('Vollständigen Bericht herunterladen')) && !button('Vollständigen Bericht herunterladen')!.disabled);
    await act(async () => { button('Vollständigen Bericht herunterladen')!.click(); }); await waitFor(() => downloads.length === 1);
    assert.deepEqual(downloads, [selectedJob.id + '-report.md']); assert.equal(blobs[0].type, 'text/plain'); assert.equal(await blobs[0].text(), privateText);
    assert.equal(dom.window.document.body.textContent?.includes('PRIVATE_REPORT_CANARY'), false); assert.equal(dom.window.document.querySelector('img[src*="private.invalid"]'), null);
  } finally {
    if (root && act) await act(async () => root!.unmount()); await vite?.close(); dom.window.close(); globalThis.fetch = oldFetch; URL.createObjectURL = previousCreate; URL.revokeObjectURL = previousRevoke;
    for (const [key, descriptor] of descriptors) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key]; }
  }
});
