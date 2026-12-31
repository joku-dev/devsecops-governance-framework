import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { nativeManualProfile, validateNativeManualHistory } from '../src/native-manual-result-types.ts';
import { nativeManualDomainProfile, validateNativeManualDomainHistory } from '../src/native-manual-domain-result-types.ts';

// Mutable transport/DOM fixtures. Actual OPA/report/receipt/HTTP interoperability
// is qualified separately; these values claim no producer or governance authority.
const repo = 'repo_' + 'a'.repeat(128), other = 'repo_' + 'b'.repeat(128), hash = 'c'.repeat(128);
const ids = (prefix: string, count: number) => Array.from({ length: count }, (_, i) => prefix + String(i + 1).padStart(3, '0'));
const controlIds = [...ids('DSCB-GOV-REQ-', 5), ...ids('DSCB-L1-REQ-', 16), ...ids('DSCB-L2-REQ-', 14), ...ids('DSCB-L3-REQ-', 11)].sort();
const requirementIds = [...ids('ARCH-L1-REQ-', 4), ...ids('ARCH-L2-REQ-', 4), ...ids('ARCH-L3-REQ-', 3)].sort();
const gateIds = ['architecture_readiness', 'integration_readiness', 'operation_readiness', 'release_readiness'];
type Mutable = Record<string, any>;
function page(): Mutable {
  const entries = [['devsecops', 'repository-model'], ['architecture', 'released-l1'], ['architecture', 'repository-model']].map(([domain, profile], index) => {
    const controls = domain === 'devsecops' ? controlIds.map((id, i) => ({ control_id: id, status: i < 30 ? 'pass' : i < 41 ? 'not_tested' : 'not_applicable' })) : [];
    const requirements = domain === 'architecture' ? (profile === 'released-l1' ? requirementIds.filter(id => id.startsWith('ARCH-L1-')) : requirementIds).map(id => ({ requirement_id: id, status: 'not_individually_assessed' })) : [];
    const catalog: Mutable = { domain, source_profile: profile, model_source_digest: hash, ids: domain === 'devsecops' ? controlIds : requirements.map(row => row.requirement_id).sort() };
    // Independent flat ASCII-key canonicalization, not the client hash helper.
    catalog.catalog_digest = createHash('sha512').update(JSON.stringify(Object.fromEntries(Object.entries(catalog).sort(([a], [b]) => a.localeCompare(b, 'en'))))).digest('hex');
    return { entry_kind: 'recorded_manual', repository_id: repo, intake_job_id: 'job_' + String(index + 1).repeat(32),
      record_reference: { profile: 'axiom-evidence-v1', id: String(index + 1).repeat(32), content_digest: { algorithm: 'sha512', value: hash }, receipt_digest: hash },
      conflict_reference: null, recorded_report_at: '2026-12-11T00:00:00Z', source_report_job_id: 'job_' + String(index + 4).repeat(32), source_parent_job_id: 'job_' + String(index + 7).repeat(32),
      baseline_id: domain === 'architecture' && profile === 'released-l1' ? 'architecture-baseline-l1-v0.1.0' : null,
      domain, profile, controls, policies: domain === 'devsecops' ? [{ id: 'waiver_validity', status: 'fail', deny_count: 1 }] : [], release_gate: null,
      gates: domain === 'architecture' ? gateIds.map((id, i) => ({ id, status: i ? 'pass' : 'findings', finding_count: i ? 0 : 1, remediation_ids: [] })) : [],
      advice: domain === 'architecture' ? [{ severity: 'info', evidence_type: 'threat_model', coarse_type: 'security_evidence' }] : [], requirements,
      summary: domain === 'devsecops' ? { total_controls: 46, pass: 30, fail: 0, not_tested: 11, not_applicable: 5, applicable_controls: 41, tested_controls: 30 }
        : { gate_count: 4, passed: 3, with_findings: 1, finding_count: 1 },
      decision: 'findings', requested_enforcement: 'report-only', catalog,
      commitments: { semantic_digest: hash, report_result_digest: hash, parent_result_digest: hash, evaluation_digest: hash, projection_sha512: hash, result_content_digest: { algorithm: 'sha512', value: hash } },
      source_graph_verification: 'recorded_at_intake' };
  });
  return { schema_version: 1, profile: 'axiom-native-manual-domain-history-v1', repository_id: repo, entries, next_cursor: null,
    scope: 'retained_manual_candidates', history_completeness: 'not_established', official_latest: false,
    governance_acceptance: false, blocking_authorized: false, freshness_renewed: false };
}

test('domain history retains46 controls and both four-gate marker sets without admitting the legacy protocol', async () => {
  const value = page(), checked = await validateNativeManualDomainHistory(value, repo);
  assert.equal(checked, value); assert.equal(checked.entries[0].controls.length, 46);
  assert.equal(checked.entries[0].summary.fail, 0); assert.equal(checked.entries[0].decision, 'findings');
  assert.deepEqual(checked.entries.slice(1).map(row => [row.gates.length, row.requirements.length]), [[4, 4], [4, 11]]);
  assert.throws(() => validateNativeManualHistory(value, repo));
  await assert.rejects(() => validateNativeManualDomainHistory({ ...value, profile: 'axiom-native-manual-result-history-v1', entries: [] }, repo));
});

test('domain reader rejects range drift, catalog changes, downcasts, extra prose and authority promotion', async () => {
  const changes: ((v: Mutable) => void)[] = [
    v => { v.repository_id = other; }, v => { v.official_latest = true; }, v => { v.freshness_renewed = true; },
    v => { v.raw_private = 'PRIVATE_CANARY'; }, v => { v.entries[1].intake_job_id = v.entries[0].intake_job_id; },
    v => { v.entries[0].repository_id = other; }, v => { v.entries[0].catalog.catalog_digest = '0'.repeat(128); },
    v => { v.entries[0].catalog.ids = v.entries[0].catalog.ids.slice(1); },
    v => { v.entries[0].controls = v.entries[0].controls.slice(0, 16); },
    v => { v.entries[0].controls[1] = v.entries[0].controls[0]; },
    v => { v.entries[0].summary.applicable_controls--; }, v => { v.entries[0].decision = 'no_findings_in_declared_input'; },
    v => { v.entries[0].policies[0].deny_count = 1_000_001; },
    v => { v.entries[0].policies[0].deny_count = true; }, v => { v.entries[0].policies[0].deny_count = -1; },
    v => { v.entries[0].profile = 'released-l1'; }, v => { v.entries[0].baseline_id = 'l1-baseline-v1.1.3'; },
    v => { v.entries[0].controls[0].message = 'PRIVATE_CANARY'; },
    v => { v.entries[1].requirements[0].status = 'pass'; },
    v => { v.entries[1].gates[1].id = v.entries[1].gates[0].id; },
    v => { v.entries[1].gates[0].status = 'pass'; }, v => { v.entries[1].summary.finding_count = 0; },
    v => { v.entries[1].gates[0].remediation_ids = ['REM-TEST', 'REM-TEST']; },
    v => { v.entries[1].advice[0].coarse_type = 'arbitrary_private_prose'; },
    v => { v.next_cursor = 'ü'.repeat(2049); },
    v => { v.entries = Array.from({ length: 21 }, () => structuredClone(v.entries[0])); },
  ];
  for (const [index, change] of changes.entries()) {
    const value = page(); change(value); await assert.rejects(() => validateNativeManualDomainHistory(value, repo), 'tamper ' + index);
  }
});

test('domain transport selects only the explicit profile and preserves bounded same-origin error handling', async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async (input, init) => {
      const url = new URL(String(input), 'https://control.example');
      assert.equal(url.searchParams.get('profile'), nativeManualDomainProfile);
      assert.equal(url.searchParams.get('cursor'), 'a+b/=');
      assert.equal(init?.cache, 'no-store'); assert.equal(init?.credentials, 'same-origin');
      return Response.json(page());
    };
    assert.equal((await runtimeApi.nativeManualDomainResults(repo, 'a+b/=')).entries.length, 3);
    globalThis.fetch = async () => new Response('private', { headers: { 'Content-Type': 'text/html' } });
    await assert.rejects(() => runtimeApi.nativeManualDomainResults(repo));
    globalThis.fetch = async () => Response.json({ detail: { code: 'login_required', raw_private: 'PRIVATE_CANARY' } }, { status: 401 });
    await assert.rejects(() => runtimeApi.nativeManualDomainResults(repo), (error: unknown) =>
      error instanceof RuntimeApiError && error.status === 401 && !error.message.includes('PRIVATE_CANARY'));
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

test('shared mounted history renders46 controls and gate markers and ignores stale responses across profiles', async () => withDom(async ({ React, act, root, document, load, wait, click }) => {
  const { NativeManualResultView } = await load('/src/NativeManualResultView.tsx');
  const session = { subject: 'reader', service_identity: false, csrf: 'session', repository_roles: { [repo]: ['viewer'] } };
  let unauthorized = 0; const scope = { isCurrent: () => true, unauthorized: () => { unauthorized++; } };
  const render = (profile: string) => act(async () => root.render(React.createElement(NativeManualResultView, { repository: repo, session, scope, profile })));
  globalThis.fetch = async () => Response.json(page());
  await render(nativeManualDomainProfile); await click('Aufgenommene Bewertungen laden');
  await wait(() => document.querySelectorAll('table[aria-label="Kontrollergebnisse"] tbody tr').length === 46);
  assert.equal(document.querySelectorAll('table[aria-label="Architekturgates"] tbody tr').length, 8);
  assert.equal(document.querySelectorAll('table[aria-label="Anforderungsmarker"] tbody tr').length, 15);
  assert.match(document.body.textContent, /Ursprüngliches Gesamturteil: Befunde/);
  assert.match(document.body.textContent, /Nicht einzeln bewertet/);
  for (const status of [200, 401]) {
    let finish: (value: Response) => void = () => {};
    globalThis.fetch = () => new Promise(resolve => { finish = resolve; });
    await render(nativeManualProfile); await click('Aufgenommene Bewertungen laden');
    await render(nativeManualDomainProfile); globalThis.fetch = async () => Response.json(page());
    await click('Aufgenommene Bewertungen laden');
    await wait(() => document.querySelectorAll('table[aria-label="Kontrollergebnisse"] tbody tr').length === 46);
    const old = { ...page(), profile: 'axiom-native-manual-result-history-v1', entries: [] };
    await act(async () => { finish(Response.json(status === 200 ? old : { detail: { code: 'login_required' } }, { status })); await new Promise(resolve => setTimeout(resolve, 10)); });
    assert.equal(unauthorized, 0);
    assert.equal(document.querySelectorAll('table[aria-label="Kontrollergebnisse"] tbody tr').length, 46);
  }
}));

test('actual RuntimeView sends the selected domain profile with the original report reference', async () => withDom(async ({ React, act, root, document, dom, load, wait }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx'); let submitted: Mutable | null = null;
  const session = { subject: 'operator', service_identity: false, csrf: 'test-csrf', repository_roles: { [repo]: ['viewer', 'operator'] } };
  globalThis.fetch = async (input, init) => {
    const path = new URL(String(input), 'https://control.example').pathname;
    if (path.endsWith('/session')) return Response.json(session);
    if (path.endsWith('/repositories')) return Response.json({ repositories: [{ repository_id: repo, provider: 'github', path: 'example/repo' }] });
    if (path.endsWith('/evidence')) return Response.json({ evidence: [] });
    if (path.endsWith('/jobs') && init?.method === 'POST') {
      submitted = JSON.parse(String(init.body)); assert.equal((init.headers as Record<string, string>)['X-AXIOM-CSRF'], 'test-csrf');
      return Response.json({ job: { id: 'job_' + 'e'.repeat(32), repository_id: repo, kind: 'intake_native_result', state: 'queued', actor: 'operator', plan_digest: hash,
        created_at: '2026-12-11T00:00:00Z', updated_at: '2026-12-11T00:00:00Z', result: null, error: null, cancellation_requested: false } }, { status: 202 });
    }
    if (path.endsWith('/jobs')) return Response.json({ jobs: [] });
    throw new Error('Unexpected mocked route: ' + path);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await wait(() => !!document.querySelector('form.runtime-form'));
  const kind = document.querySelector('form.runtime-form select') as HTMLSelectElement;
  await act(async () => { kind.value = 'intake_native_result'; kind.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const selected = document.querySelector('[aria-label="Bewertungsumfang der Aufnahme"]') as HTMLSelectElement;
  await act(async () => { selected.value = nativeManualDomainProfile; selected.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const reference = document.querySelector('form.runtime-form input[required]') as HTMLInputElement;
  const report = 'job_' + 'f'.repeat(32);
  await act(async () => {
    Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(reference, report);
    reference.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
  });
  await act(async () => { document.querySelector('form.runtime-form')!.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })); });
  await wait(() => submitted !== null);
  assert.deepEqual(submitted, { kind: 'intake_native_result', repository_id: repo, payload: { profile: nativeManualDomainProfile, report_job_id: report } });
}));
