import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { validateProposalReferencePage, validateProposalReferenceJob } from '../src/proposal-reference-types.ts';
import type { ProposalReference } from '../src/proposal-reference-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';

// Deliberate browser transport/DOM fixture. The Python API/runtime tests execute
// actual OPA, encrypted receipts and101 genuine later jobs independently.
const repo = 'repo_' + 'a'.repeat(128), at = '2026-12-11T03:00:00+00:00';
const reference = (digit = 'b'): ProposalReference => ({ job_id: 'job_' + digit.repeat(32), repository_id: repo,
  kind: 'prepare_proposal', state: 'succeeded', recorded_created_at: at, recorded_updated_at: at,
  job_metadata_binding: 'authenticated_header_state_events', native_classification: 'not_classified',
  report_body_verification: 'not_performed', recorded_result_ciphertext_digest: 'c'.repeat(128) });
const page = (references = [reference()], next_cursor: string | null = null) => ({ schema_version: 1,
  profile: 'axiom-proposal-reference-page-v1', classification: 'retained_proposal_references', repository_id: repo,
  references, next_cursor, scope: 'retained_live_browse', history_completeness: 'not_established',
  official_latest: false, governance_acceptance: false, blocking_authorized: false, freshness_renewed: false });
const job = (ref = reference()): RuntimeJob => ({ id: ref.job_id, repository_id: ref.repository_id,
  kind: 'prepare_proposal', state: 'succeeded', actor: 'reader', created_at: ref.recorded_created_at,
  updated_at: ref.recorded_updated_at, plan_digest: 'd'.repeat(128), error: null,
  cancellation_requested: false, result: { synthetic_browser_fixture: true } });

function canonical(value: unknown): string {
  const sorted = (v: unknown): unknown => Array.isArray(v) ? v.map(sorted) : v && typeof v === 'object'
    ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([k, x]) => [k, sorted(x)])) : v;
  return JSON.stringify(sorted(value));
}
const sha512 = (s: string) => createHash('sha512').update(s).digest('hex');
function native() {
  const saved = job(), parent = 'job_' + 'e'.repeat(32);
  const projection = { export_id: 'a'.repeat(128), parent_result_digest: 'b'.repeat(128),
    repository: { provider: 'github', instance: 'https://github.com', native_id: '42', path: 'team/project' },
    governance_acceptance: false, blocking_authorized: false, official_compliance_result: false,
    production_approval: false, risk_acceptance: false, producer_authority: false, freshness_renewed: false,
    export_profile: 'governance-domain-native-report-v1', source_profile: 'released-l1', domain: 'devsecops',
    revision: 'f'.repeat(40), context_authority: 'declared_input', source_evidence_trust: 'unverified',
    controls: Array.from({ length: 16 }, (_, i) => ({ control_id: 'DSCB-L1-REQ-' + String(i + 1).padStart(3, '0'), status: i ? 'not_tested' : 'fail' })) };
  const raw = canonical(projection) + '\n', markdown = '# Recorded browser fixture\n';
  const member = (name: string, value: string) => ({ name, path: 'axiom-candidates/report/' + name,
    size_bytes: Buffer.byteLength(value), sha256: createHash('sha256').update(value).digest('hex'), content_digest: { algorithm: 'sha512', value: sha512(value) } });
  const members = [member('assessment.json', raw), member('report.md', markdown)];
  saved.result = { evaluation_job_id: parent, parent_result_digest: projection.parent_result_digest,
    plan: { files: members.map((m, i) => ({ path: m.path, content_base64: Buffer.from(i ? markdown : raw).toString('base64'), size: m.size_bytes, sha512: m.content_digest.value })) },
    native_export: { profile: projection.export_profile, export_id: projection.export_id, public_manifest: members, binding: { publication: { repository: projection.repository }, parent: { job_id: parent } } } };
  return { saved, model: { version: 1, repositories: [], native_result_candidates: [{ schema_version: 1,
    profile: 'axiom-native-result-view-v1', classification: 'recorded_native_candidate', repository_id: repo,
    report_job_id: saved.id, parent_job_id: parent, report_recorded_at: at, report_result_digest: sha512(canonical(saved.result)),
    projection_sha512: sha512(raw), recorded_projection: projection, verification_scope: 'retained_parent_and_report_bytes',
    replay_admission: 'not_performed', history_completeness: 'not_established', official_latest: false,
    governance_acceptance: false, blocking_authorized: false, freshness_renewed: false }] } };
}

test('reference metadata stays unclassified and exact repository/shape/authority bindings fail closed', () => {
  const value = page(); assert.deepEqual(validateProposalReferencePage(value, repo), value);
  for (const change of [{ repository_id: 'foreign' }, { official_latest: true }, { governance_acceptance: true },
    { blocking_authorized: true }, { freshness_renewed: true }, { history_completeness: 'complete' },
    { native_classification: 'native' }, { references: [reference(), reference()] }, { next_cursor: 'ü'.repeat(2049) },
    { references: Array.from({ length: 21 }, () => reference()) }]) assert.throws(() => validateProposalReferencePage({ ...value, ...change }, repo));
  for (const change of [{ repository_id: 'foreign' }, { native_classification: 'native' }, { report_body_verification: 'verified' },
    { job_metadata_binding: 'sql_only' }, { recorded_result_ciphertext_digest: 'bad' }, { recorded_created_at: 'invalid' }, { extra: 'private prose' }]) {
    assert.throws(() => validateProposalReferencePage(page([{ ...reference(), ...change } as ProposalReference]), repo));
  }
  assert.deepEqual(validateProposalReferenceJob({ job: job() }, reference()), job());
  for (const change of [{ id: 'foreign' }, { repository_id: 'foreign' }, { state: 'running' }, { kind: 'evaluate' }, { created_at: '2026-01-01T00:00:00Z' }]) {
    assert.throws(() => validateProposalReferenceJob({ job: { ...job(), ...change } }, reference()));
  }
  // Ciphertext commitment deliberately differs from semantic result digest.
  assert.notEqual(reference().recorded_result_ciphertext_digest, sha512(canonical(job().result)));
});

test('same-origin reference client bounds actual streams and encodes opaque cursor without leaking error prose', async () => {
  const old = globalThis.fetch;
  try {
    globalThis.fetch = async (input, init) => { assert.match(String(input), /proposal-references\?limit=20&cursor=a%2Bb%2F%3D/);
      assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); return Response.json(page()); };
    await runtimeApi.proposalReferences(repo, 'a+b/=');
    for (const response of [new Response('x', { headers: { 'Content-Type': 'text/html' } }),
      new Response('{}', { headers: { 'Content-Type': 'application/json', 'Content-Length': '131073' } }),
      new Response(' '.repeat(131073), { headers: { 'Content-Type': 'application/json' } }),
      new Response('{}', { headers: { 'Content-Type': 'application/json', 'Content-Length': '3' } }),
      new Response(new Uint8Array([255]), { headers: { 'Content-Type': 'application/json' } })]) {
      globalThis.fetch = async () => response; await assert.rejects(() => runtimeApi.proposalReferences(repo));
    }
    globalThis.fetch = async () => Response.json({ job: job() });
    assert.deepEqual(await runtimeApi.proposalReferenceJob(reference()), job());
    globalThis.fetch = async () => Response.json({ detail: { code: 'denied', private_prose: 'SECRET' } }, { status: 401 });
    await assert.rejects(() => runtimeApi.proposalReferences(repo), (error: unknown) => error instanceof RuntimeApiError && error.status === 401 && !error.message.includes('SECRET'));
  } finally { globalThis.fetch = old; }
});

test('installed RuntimeView discovers beyond generic jobs, opens actual result reader and ignores stale contexts', async () => {
  const { JSDOM } = await import('jsdom'), { createServer } = await import('vite'), { resolve } = await import('node:path');
  const oldFetch = globalThis.fetch, descriptors = new Map<string, PropertyDescriptor | undefined>();
  const define = (key: string, value: unknown) => { descriptors.set(key, Object.getOwnPropertyDescriptor(globalThis, key)); Object.defineProperty(globalThis, key, { value, configurable: true, writable: true }); };
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  let vite: Awaited<ReturnType<typeof createServer>> | undefined, root: { render: (node: unknown) => void; unmount: () => void } | undefined;
  let act: typeof import('react').act | undefined;
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'MutationObserver', 'SVGElement']) define(key, key === 'window' ? dom.window : key === 'document' ? dom.window.document : (dom.window as unknown as Record<string, unknown>)[key]);
    define('IS_REACT_ACT_ENVIRONMENT', true); define('getComputedStyle', dom.window.getComputedStyle.bind(dom.window));
    define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window)); define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} })) as unknown as typeof dom.window.matchMedia;
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} }); dom.window.HTMLElement.prototype.scrollIntoView = () => {};
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true, hmr: false }, appType: 'custom' });
    const React = await import('react'); act = React.act; const { createRoot } = await import('react-dom/client');
    const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
    const { ProposalReferencesView } = await vite.ssrLoadModule('/src/ProposalReferencesView.tsx');
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(v => v.textContent === text) as HTMLButtonElement | undefined;
    const wait = async (predicate: () => boolean) => { for (let i = 0; i < 120; i++) { if (predicate()) return; await act!(async () => { await new Promise(r => setTimeout(r, 10)); }); } assert.fail(dom.window.document.body.textContent); };
    const click = async (text: string) => { assert.ok(button(text), text); await act!(async () => { button(text)!.click(); }); };
    const { saved, model } = native(); const calls: string[] = [];
    const session = { subject: 'reader', service_identity: false, csrf: 'csrf', repository_roles: { [repo]: ['viewer'] } };
    globalThis.fetch = async (input) => { const url = String(input); calls.push(url);
      if (url.endsWith('/session')) return Response.json(session);
      if (url.endsWith('/repositories')) return Response.json({ repositories: [{ id: repo, path: 'team/project' }] });
      if (url.endsWith('/jobs')) return Response.json({ jobs: [] });
      if (url.endsWith('/evidence')) return Response.json({ evidence: [] });
      if (url.includes('/proposal-references')) return Response.json(page());
      if (url.endsWith('/jobs/' + saved.id)) return Response.json({ job: saved });
      if (url.endsWith('/native-result')) return Response.json(model);
      throw new Error('Unexpected request: ' + url);
    };
    root = createRoot(dom.window.document.getElementById('root'));
    await act(async () => root!.render(React.createElement(RuntimeView)));
    await wait(() => !!button('Gespeicherte Vorschläge suchen'));
    assert.equal(calls.some(v => v.includes('proposal-references')), false);
    await click('Gespeicherte Vorschläge suchen'); await wait(() => !!button('Vorschlag öffnen'));
    assert.match(dom.window.document.body.textContent || '', /Berichtsinhalt ungeprüft/);
    assert.equal(calls.some(v => v.endsWith('/native-result')), false);
    await click('Vorschlag öffnen'); await wait(() => !!button('Bewertung ansehen'));
    await click('Bewertung ansehen'); await wait(() => dom.window.document.querySelectorAll('section[aria-label="Gespeicherte Bewertung ansehen"] tbody tr').length === 16);
    assert.match(dom.window.document.body.textContent || '', /DSCB-L1-REQ-016/);
    await act(async () => root!.unmount()); root = createRoot(dom.window.document.getElementById('root'));

    // Late success and401 from an earlier principal/repository cannot disclose
    // rows or log out the replacement session, even if fetch ignores abort.
    let complete: (value: Response) => void = () => {}; let unauthorized = 0;
    const scope = { isCurrent: () => true, unauthorized: () => { unauthorized++; } };
    for (const status of [200, 401]) {
      globalThis.fetch = () => new Promise(resolve => { complete = resolve; });
      await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'stale-' + status, repository: repo, session, scope })));
      await click('Gespeicherte Vorschläge suchen');
      await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'stale-' + status, repository: repo + '-new', session: { ...session, subject: 'replacement-' + status }, scope })));
      await act(async () => { complete(Response.json(status === 200 ? page() : { detail: { code: 'login_required' } }, { status })); await new Promise(r => setTimeout(r, 20)); });
      assert.equal(dom.window.document.querySelector('tbody'), null); assert.equal(unauthorized, 0);
    }
    // Switching the selected reference ignores an older job response/401.
    let selectedResponse: (value: Response) => void = () => {};
    const other = reference('f');
    globalThis.fetch = async input => {
      const url = String(input);
      if (url.includes('proposal-references')) return Response.json(page([reference(), other]));
      if (url.endsWith(reference().job_id)) return new Promise(resolve => { selectedResponse = resolve; });
      return Response.json({ job: job(other) });
    };
    await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'selection', repository: repo, session, scope })));
    await click('Gespeicherte Vorschläge suchen'); await wait(() => !!button('Vorschlag öffnen'));
    const openers = () => [...dom.window.document.querySelectorAll('button')].filter(v => v.textContent === 'Vorschlag öffnen');
    await act(async () => { openers()[0].click(); });
    await act(async () => { openers()[1].click(); });
    await wait(() => !!button('Bewertung ansehen'));
    await act(async () => { selectedResponse(Response.json({ detail: { code: 'login_required' } }, { status: 401 })); await new Promise(r => setTimeout(r, 20)); });
    assert.match(dom.window.document.querySelector('section[aria-label="Ausgewählten Vorschlag ansehen"]')?.textContent || '', new RegExp(other.job_id));
    assert.equal(unauthorized, 0);

    // Downloads belonging to a closed selection cannot create a Blob URL or
    // expire the current session when their old success/401 arrives late.
    const originalCreateURL = URL.createObjectURL; let createdURLs = 0;
    URL.createObjectURL = () => { createdURLs++; return 'blob:synthetic'; };
    try {
      for (const status of [200, 401]) {
        let finishDownload: (value: Response) => void = () => {};
        globalThis.fetch = async input => {
          const url = String(input);
          if (url.includes('proposal-references')) return Response.json(page());
          if (url.includes('/artifacts/')) return new Promise(resolve => { finishDownload = resolve; });
          return Response.json({ job: job() });
        };
        await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'download-' + status, repository: repo, session, scope })));
        await click('Gespeicherte Vorschläge suchen'); await wait(() => !!button('Vorschlag öffnen'));
        await click('Vorschlag öffnen'); await wait(() => !!button('Gespeicherten Bericht herunterladen'));
        await click('Gespeicherten Bericht herunterladen'); await click('Auswahl schließen');
        await act(async () => { finishDownload(status === 200 ? new Response('recorded', { headers: { 'Content-Type': 'text/plain' } }) : Response.json({ detail: { code: 'login_required' } }, { status: 401 })); await new Promise(r => setTimeout(r, 20)); });
        assert.equal(createdURLs, 0); assert.equal(unauthorized, 0);
        assert.equal((dom.window.document.body.textContent || '').includes('Download nicht verfügbar'), false);
      }
    } finally { URL.createObjectURL = originalCreateURL; }

    // Missing native markers must still reach the genuine selected reader.
    globalThis.fetch = async input => String(input).includes('proposal-references') ? Response.json(page())
      : String(input).endsWith('/native-result') ? Response.json({ detail: { code: 'native_report_required' } }, { status: 409 }) : Response.json({ job: job() });
    await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'legacy', repository: repo, session, scope })));
    await click('Gespeicherte Vorschläge suchen'); await wait(() => !!button('Vorschlag öffnen'));
    await click('Vorschlag öffnen'); await wait(() => !!button('Bewertung ansehen'));
    await click('Bewertung ansehen'); await wait(() => (dom.window.document.body.textContent || '').includes('Bewertung nicht verfügbar'));
    assert.equal(dom.window.document.querySelector('section[aria-label="Gespeicherte Bewertung ansehen"] tbody'), null);
    // Returning to a previous repository must start a new browse, not revive
    // the earlier page/cursor/selection merely because identity strings match.
    await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'legacy', repository: repo + '-other', session, scope })));
    await act(async () => root!.render(React.createElement(ProposalReferencesView, { key: 'legacy', repository: repo, session, scope })));
    assert.equal(dom.window.document.querySelector('tbody') !== null, false, 'Returning repository revived a previous browse');
    assert.equal(button('Bewertung ansehen'), undefined);
    assert.ok(button('Gespeicherte Vorschläge suchen'));

  } finally {
    if (root && act) await act(async () => root!.unmount()); await vite?.close(); dom.window.close(); globalThis.fetch = oldFetch;
    for (const [key, descriptor] of descriptors) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key]; }
  }
});
