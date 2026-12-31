/** Deterministic React DOM security checks; synthetic responses are test-only. */
import assert from 'node:assert/strict';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { createServer as createViteServer } from 'vite';
import { controlResponseFixture, metaFixture, repositoryFixture } from './contract-fixtures.ts';

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const origin = 'https://control-center.example.test';
const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: origin, pretendToBeVisual: true });
for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'KeyboardEvent', 'MutationObserver', 'SVGElement']) {
  Object.defineProperty(globalThis, key, { value: key === 'window' ? dom.window : key === 'document' ? dom.window.document : dom.window[key], configurable: true, writable: true });
}
globalThis.getComputedStyle = dom.window.getComputedStyle.bind(dom.window);
globalThis.requestAnimationFrame = dom.window.requestAnimationFrame.bind(dom.window);
globalThis.cancelAnimationFrame = dom.window.cancelAnimationFrame.bind(dom.window);
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
dom.window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
dom.window.ResizeObserver = globalThis.ResizeObserver;
dom.window.HTMLElement.prototype.scrollIntoView = function () {};

const anonymous = { mode: 'oidc', authenticated: false, user: null, csrf_token: null, expires_at: null };
const reader = (name = 'Test Reader', lifetime = 60_000) => ({
  mode: 'oidc', authenticated: true,
  user: { issuer: 'https://issuer.example.test', subject: `test-${name}`, display_name: name, roles: ['reader'] },
  csrf_token: 'test-only-csrf', expires_at: new Date(Date.now() + lifetime).toISOString(),
});
const list = { meta: metaFixture, repositories: [repositoryFixture] };
const emptyList = { meta: metaFixture, repositories: [] };
const repositoryPath = '/api/v1/repositories/test-owner/test-repository';
const controlPath = `${repositoryPath}/controls/TEST-001`;
const deepLink = '#repository/test-owner%2Ftest-repository/controls/TEST-001';
const json = (value, status = 200) => Response.json(value, { status });
const deferred = () => { let resolvePromise; const promise = new Promise(resolveValue => { resolvePromise = resolveValue; }); return { promise, resolve: resolvePromise }; };
const delay = milliseconds => new Promise(resolveDelay => setTimeout(resolveDelay, milliseconds));
let root;
let handler;
let calls = [];
const nativeFetch = globalThis.fetch;
globalThis.fetch = async (input, init) => {
  const url = new URL(String(input), origin);
  assert.equal(url.origin, origin);
  assert.equal(init?.credentials, 'same-origin');
  assert.equal(init?.cache, 'no-store');
  calls.push({ path: url.pathname, init });
  return handler(url.pathname, init);
};

const defaults = (path) => {
  if (path === '/api/v1/auth/session') return json(reader());
  if (path === '/api/v1/repositories') return json(list);
  if (path === repositoryPath) return json({ meta: metaFixture, repository: repositoryFixture });
  if (path === controlPath) return json(controlResponseFixture);
  throw new Error(`Unexpected test request: ${path}`);
};

let vite;
let act;
let createRoot;
let React;
let App;
const checks = [];

async function mount(nextHandler, hash = '', setup = () => {}) {
  if (root) await act(async () => root.unmount());
  root = null;
  calls = [];
  handler = nextHandler;
  window.sessionStorage.clear();
  window.history.replaceState(null, '', `/${hash}`);
  setup();
  root = createRoot(document.getElementById('root'));
  await act(async () => root.render(React.createElement(App)));
}

async function waitFor(predicate, message) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (predicate()) return;
    await act(async () => delay(15));
  }
  throw new Error(`${message}\nDOM: ${document.body.textContent.slice(0, 1800)}`);
}

const button = label => [...document.querySelectorAll('button')].find(item => item.textContent === label);
const click = async element => {
  assert.ok(element, 'Expected an actionable button');
  await act(async () => element.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })));
};
const noRepositoryData = () => {
  assert.equal(document.querySelector('.repository-navigator'), null);
  assert.equal(document.querySelector('#repository-title'), null);
  assert.equal(document.querySelector('#control-detail-title'), null);
  assert.equal(document.querySelector('.header-account'), null);
  assert.equal(document.body.textContent.includes('Synthetic test observation'), false);
};

try {
  vite = await createViteServer({ root: appRoot, server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' });
  ({ default: App } = await vite.ssrLoadModule('/src/App.tsx'));
  React = await import('react');
  act = React.act;
  ({ createRoot } = await import('react-dom/client'));

  const pendingSession = deferred();
  await mount(() => pendingSession.promise);
  assert.deepEqual(calls.map(call => call.path), ['/api/v1/auth/session']);
  noRepositoryData();
  await act(async () => pendingSession.resolve(json({}, 503)));
  await waitFor(() => document.querySelector('.error-state'), 'Session failure should remain closed');
  assert.equal(calls.length, 1);
  assert.equal(document.body.textContent.includes('Öffentliche Ansicht'), false);
  checks.push('session gate and fail-closed error');

  await mount(() => json(anonymous));
  await waitFor(() => button('Mit Organisationskonto anmelden'), 'Anonymous session should require login');
  assert.equal(calls.length, 1);
  noRepositoryData();
  checks.push('anonymous state does not fetch repositories');

  await mount(path => path === '/api/v1/auth/session' ? json({ ...anonymous, mode: 'public' }) : json({}, 401));
  await waitFor(() => document.querySelector('.error-state'), 'Unexpected public-mode 401 should close the view');
  assert.deepEqual(calls.map(call => call.path), ['/api/v1/auth/session', '/api/v1/repositories']);
  assert.equal(button('Mit Organisationskonto anmelden'), undefined);
  noRepositoryData();
  checks.push('public-mode access rejection does not loop or invent protected login');

  await mount(path => path === '/api/v1/repositories' ? json(emptyList) : defaults(path));
  await waitFor(() => document.body.textContent.includes('Keine Repositories freigegeben'), 'Scoped empty state did not render');
  assert.equal(document.querySelector('.account-name')?.textContent, 'Test Reader');
  assert.equal(document.body.textContent.includes('Keine Repositories erfasst'), false);
  checks.push('authenticated session without grants');

  let unauthorized = false;
  await mount(path => path === '/api/v1/repositories' && unauthorized ? json({}, 401) : defaults(path), '', () => {
    window.sessionStorage.setItem('axiom.control-center.login-route', deepLink);
  });
  await waitFor(() => document.querySelector('#control-detail-title'), 'Login destination did not restore bound control');
  assert.equal(window.location.hash, deepLink);
  assert.equal(window.sessionStorage.length, 0);
  unauthorized = true;
  await click(button('Ansicht aktualisieren'));
  await waitFor(() => document.body.textContent.includes('Sitzung abgelaufen'), '401 did not invalidate the whole session');
  noRepositoryData();
  checks.push('single-use deep link and 401 clears nested data');

  const pendingLogout = deferred();
  let failedOnce = false;
  await mount((path, init) => {
    if (path === '/api/v1/auth/logout') {
      assert.equal(init.method, 'POST');
      assert.equal(new Headers(init.headers).get('X-CSRF-Token'), 'test-only-csrf');
      if (!failedOnce) { failedOnce = true; return pendingLogout.promise; }
      return new Response(null, { status: 204 });
    }
    return defaults(path);
  }, deepLink);
  await waitFor(() => document.querySelector('#control-detail-title'), 'Control should be present before logout');
  await click(button('Abmelden'));
  noRepositoryData();
  await act(async () => pendingLogout.resolve(json({}, 503)));
  await waitFor(() => document.body.textContent.includes('Abmeldung nicht bestätigt'), 'Failed logout should be explicit');
  noRepositoryData();
  const repositoryRequests = calls.filter(call => call.path.startsWith('/api/v1/repositories')).length;
  await click(button('Abmeldung erneut versuchen'));
  await waitFor(() => document.querySelector('#session-title')?.textContent === 'Abgemeldet', 'Logout retry should complete');
  assert.equal(calls.filter(call => call.path.startsWith('/api/v1/repositories')).length, repositoryRequests);
  assert.equal(calls.filter(call => call.path === '/api/v1/auth/session').length, 2);
  noRepositoryData();
  checks.push('logout clears immediately; failure and retry never restore data');

  const oldList = deferred();
  let switched = false;
  await mount(path => {
    if (path === '/api/v1/auth/session') return json(reader(switched ? 'New Account' : 'Previous Account'));
    if (path === '/api/v1/repositories') return switched ? json(emptyList) : oldList.promise;
    return defaults(path);
  });
  await waitFor(() => calls.some(call => call.path === '/api/v1/repositories'), 'First account request should be pending');
  const oldSignal = calls.find(call => call.path === '/api/v1/repositories').init.signal;
  switched = true;
  await act(async () => window.dispatchEvent(new dom.window.Event('focus')));
  await waitFor(() => document.body.textContent.includes('Keine Repositories freigegeben'), 'Focus should recheck session');
  assert.equal(oldSignal.aborted, true);
  await act(async () => oldList.resolve(json(list))); // Deliberately ignores the aborted fetch.
  assert.equal(document.querySelector('.account-name')?.textContent, 'New Account');
  assert.equal(document.querySelector('.repository-navigator'), null);
  checks.push('late success from previous session cannot resurrect data');

  const oldControl = deferred();
  switched = false;
  await mount(path => {
    if (path === '/api/v1/auth/session') return json(reader(switched ? 'New Account' : 'Previous Account'));
    if (path === '/api/v1/repositories' && switched) return json(emptyList);
    if (path === controlPath) return oldControl.promise;
    return defaults(path);
  }, deepLink);
  await waitFor(() => calls.some(call => call.path === controlPath), 'First account control request should be pending');
  switched = true;
  await act(async () => window.dispatchEvent(new dom.window.Event('focus')));
  await waitFor(() => document.body.textContent.includes('Keine Repositories freigegeben'), 'New account should have an empty scope');
  await act(async () => oldControl.resolve(json({}, 401)));
  assert.equal(document.querySelector('.account-name')?.textContent, 'New Account');
  assert.equal(document.body.textContent.includes('Sitzung abgelaufen'), false);
  checks.push('late 401 from previous session cannot invalidate a new account');

  await mount(path => path === '/api/v1/auth/session' ? json(reader('Expiring Account', 350)) : defaults(path));
  await waitFor(() => document.querySelector('#repository-title'), 'Expiring session should first load data');
  await waitFor(() => document.body.textContent.includes('Sitzung abgelaufen'), 'Expiry should close the workspace without another request');
  noRepositoryData();
  checks.push('expiry removes data without an API request');

  // The concrete persisted comparison must be opened before a recommendation.
  const { SourceComparisonReview } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
  await act(async () => root.unmount());
  root = createRoot(document.getElementById('root'));
  const reviewCalls = [];
  const comparisonJob = { id: 'synthetic-comparison-job', repository_id: 'synthetic-repository',
    kind: 'compare_sources', state: 'succeeded', result: { comparison: {
      comparison_digest: 'a'.repeat(128), before: { source: { source_id: 'POLICY', version: '1' } },
      after: { source: { source_id: 'POLICY', version: '2' } },
      deltas: [{ status: 'changed', target_requirement: { source_requirement_id: 'DSCB-L1-REQ-001', statement: 'Retain30days.' },
        candidate_requirement: { source_requirement_id: 'DSCB-L1-REQ-001', statement: 'Retain90days.' } }],
    } } };
  const reviewProps = { job: comparisonJob, canReview: true, busy: false,
    onSubmit: async (payload, key) => { reviewCalls.push({ payload, key }); } };
  await act(async () => root.render(React.createElement(SourceComparisonReview, reviewProps)));
  assert.equal(button('Geprüfte Empfehlung dokumentieren'), undefined);
  await click(button('Quellenvergleich prüfen'));
  assert.ok(document.body.textContent.includes('POLICY · Version 1'));
  assert.ok(document.body.textContent.includes('Retain30days.'));
  assert.ok(document.body.textContent.includes('Retain90days.'));
  assert.equal(button('Geprüfte Empfehlung dokumentieren').disabled, true);
  const textarea = document.querySelector('textarea');
  await act(async () => {
    Object.getOwnPropertyDescriptor(dom.window.HTMLTextAreaElement.prototype, 'value').set.call(textarea, 'Owner must resolve retention.');
    textarea.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
  });
  assert.equal(button('Geprüfte Empfehlung dokumentieren').disabled, false);
  await act(async () => document.querySelector('form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await act(async () => document.querySelector('form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  assert.equal(reviewCalls.length, 2);
  assert.equal(reviewCalls[0].key, reviewCalls[1].key);
  assert.deepEqual(reviewCalls[0].payload, { comparison_job_id: comparisonJob.id, comparison_digest: 'a'.repeat(128),
    decision: 'request_changes', rationale: 'Owner must resolve retention.' });
  await act(async () => root.render(React.createElement(SourceComparisonReview, { ...reviewProps, canReview: false })));
  assert.equal(document.querySelector('form'), null);
  checks.push('source review opens concrete versions/deltas and submits an exact bound recommendation with idempotency');

  const emptyComparison = { ...comparisonJob.result.comparison, deltas: [],
    before: { source_sha256: '1'.repeat(64) }, after: { source_sha256: '2'.repeat(64) },
    review_brief: { complete_extraction: true, extraction_warnings: [] } };
  const display = async comparison => {
    const job = { ...comparisonJob, result: { comparison } };
    await act(async () => root.render(React.createElement(SourceComparisonReview, { ...reviewProps, job })));
  };
  await display(comparisonJob.result.comparison);
  const select = document.querySelector('select');
  await act(async () => {
    select.value = 'recommend_approval';
    select.dispatchEvent(new dom.window.Event('change', { bubbles: true }));
  });
  await display(emptyComparison);
  assert.equal(button('Geprüfte Empfehlung dokumentieren').disabled, true);
  await act(async () => document.querySelector('form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  assert.equal(reviewCalls.length, 2);
  const approval = () => document.querySelector('option[value="recommend_approval"]');
  assert.match(document.body.textContent, /Originale unterscheiden sich/);
  assert.equal(approval().disabled, true);
  assert.equal(document.querySelector('option[value="request_changes"]').disabled, false);
  assert.equal(document.querySelector('option[value="reject_candidate"]').disabled, false);
  await display({ ...emptyComparison, after: emptyComparison.before });
  assert.match(document.body.textContent, /Keine explizit gekennzeichneten Anforderungen/);
  assert.equal(approval().disabled, false);
  await display({ ...comparisonJob.result.comparison, review_brief: { complete_extraction: false } });
  assert.equal(approval().disabled, true);
  assert.match(document.body.textContent, /unvollständig/);
  await display(comparisonJob.result.comparison);
  assert.equal(approval().disabled, false);
  checks.push('empty comparisons distinguish changed originals and incomplete extraction limits approval advice');

  const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
  await act(async () => root.unmount());
  root = createRoot(document.getElementById('root'));
  const typedRequests = [];
  handler = (path, init) => {
    if (path === '/api/runtime/v1/session') return json({ subject: 'typed-operator', service_identity: false,
      csrf: 'typed-test-csrf', repository_roles: { 'typed-test-repository': ['operator'] } });
    if (path === '/api/runtime/v1/repositories') return json({ repositories: [{ id: 'typed-test-repository', provider: 'github', path: 'test/repository' }] });
    if (path.endsWith('/jobs') && init?.method === 'POST') {
      typedRequests.push({ body: JSON.parse(init.body), csrf: new Headers(init.headers).get('X-AXIOM-CSRF'), key: new Headers(init.headers).get('Idempotency-Key') });
      return json({ job: { id: 'typed-test-job', repository_id: 'typed-test-repository', kind: 'verify_evidence', state: 'queued', error: null, result: null } }, 202);
    }
    if (path.endsWith('/jobs')) return json({ jobs: [] });
    if (path.endsWith('/evidence')) return json({ evidence: [] });
    throw new Error(`Unexpected typed runtime request: ${path}`);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await waitFor(() => button('Auftrag anlegen'), 'Runtime operator form should load');
  const operation = [...document.querySelectorAll('label')].find(item => item.textContent.startsWith('Vorgang')).querySelector('select');
  await act(async () => { operation.value = 'verify_evidence'; operation.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  async function fillRuntime(label, value) {
    const input = [...document.querySelectorAll('label')].find(item => item.textContent.startsWith(label)).querySelector('input');
    await act(async () => {
      Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value').set.call(input, value);
      input.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    });
  }
  await fillRuntime('Scanner-Evidenzkennung', 'a'.repeat(32));
  await fillRuntime('Evidenzkennung des geprüften Artefakts', 'b'.repeat(32));
  await fillRuntime('Deklarierte getestete Commit-Revision', 'c'.repeat(40));
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 1, 'Typed verification request should be submitted');
  assert.deepEqual(typedRequests[0].body, { kind: 'verify_evidence', repository_id: 'typed-test-repository',
    payload: { profile: 'vulnerability-scan-v1', scan_evidence_id: 'a'.repeat(32), subject_evidence_id: 'b'.repeat(32), revision: 'c'.repeat(40) } });
  assert.equal(typedRequests[0].csrf, 'typed-test-csrf');
  assert.ok(typedRequests[0].key.length > 10);
  checks.push('scanner verification form binds both original receipt IDs, declared revision, profile, CSRF and idempotency');

  const stages = [];
  let rejectOriginalJob = true;
  const stageFacts = { staged_id: 'd'.repeat(32), reference: { profile: 'axiom-original-stream-v1', id: 'd'.repeat(32) },
    size_bytes: 17, content_digest: { algorithm: 'sha512', value: 'e'.repeat(128) }, sha256: 'f'.repeat(64),
    actor: 'typed-operator', idempotency_key: 'returned-by-server', stage_digest: 'a'.repeat(128) };
  const previousHandler = handler;
  handler = (path, init) => {
    if (path.endsWith('/originals/stages/recover')) {
      assert.equal(new Headers(init.headers).get('X-AXIOM-CSRF'), 'typed-test-csrf');
      assert.deepEqual(JSON.parse(init.body), { idempotency_key: 'recover-known' });
      return json({ staged_inputs: [{ ...stageFacts, idempotency_key: 'recover-known' }] });
    }
    if (path.endsWith('/originals/stages')) {
      stages.push(init);
      assert.equal(new Headers(init.headers).get('Content-Type'), 'application/octet-stream');
      assert.equal(new Headers(init.headers).get('X-AXIOM-CSRF'), 'typed-test-csrf');
      return json({ staged_facts: { ...stageFacts, idempotency_key: new Headers(init.headers).get('Idempotency-Key') } }, 201);
    }
    if (path.endsWith('/jobs') && init?.method === 'POST') {
      const body = JSON.parse(init.body);
      typedRequests.push({ body, csrf: new Headers(init.headers).get('X-AXIOM-CSRF'), key: new Headers(init.headers).get('Idempotency-Key') });
      if (body.kind === 'import_original' && rejectOriginalJob) {
        rejectOriginalJob = false; return json({ detail: { code: 'temporary_submission_failure' } }, 503);
      }
      return json({ job: { id: 'new-typed-job', repository_id: body.repository_id, kind: body.kind, state: 'queued', error: null, result: null } }, 202);
    }
    return previousHandler(path, init);
  };
  await act(async () => { operation.value = 'import_original'; operation.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const uploaded = new File(['original contents'], 'original.tar');
  const fileInput = document.querySelector('.runtime-form input[type="file"]');
  Object.defineProperty(fileInput, 'files', { value: [uploaded], configurable: true });
  await act(async () => fileInput.dispatchEvent(new dom.window.Event('change', { bubbles: true })));
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 2, 'Original upload should prepare its exact stage');
  assert.equal(stages.length, 1); assert.equal(stages[0].body, uploaded);
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 3, 'Original submission retry should reuse its stage');
  assert.equal(stages.length, 1);
  assert.deepEqual(typedRequests[1], typedRequests[2]);
  assert.equal(typedRequests[2].body.kind, 'import_original');
  assert.equal(typedRequests[2].key, typedRequests[2].body.payload.staged_facts.idempotency_key);
  checks.push('original upload sends File bytes and retries the same prepared stage/key without reupload');

  await act(async () => document.querySelector('.runtime-form input[type="checkbox"]').click());
  await fillRuntime('Uploadkennung', 'recover-known');
  await click(button('Upload suchen'));
  const originalSelect = [...document.querySelectorAll('label')].find(item => item.textContent.startsWith('Gespeichertes Original')).querySelector('select');
  await act(async () => { originalSelect.value = stageFacts.staged_id; originalSelect.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 4, 'Recovered stage should be submitted');
  assert.equal(stages.length, 1);
  assert.equal(typedRequests[3].key, 'recover-known');
  assert.equal(typedRequests[3].body.payload.staged_facts.staged_id, stageFacts.staged_id);
  checks.push('lost-response recovery requires explicit scoped lookup/selection and uses the original upload key');

  await act(async () => { operation.value = 'capture_scm_source'; operation.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  await fillRuntime('Exakte Commit-Revision', 'b'.repeat(40));
  await fillRuntime('Pfad im Repository', 'quality/traceability.json');
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 5, 'Exact SCM source should be submitted');
  assert.deepEqual(typedRequests[4].body.payload, { commit: 'b'.repeat(40), path: 'quality/traceability.json' });
  checks.push('SCM source form selects exact revision/path without a local file or caller authority');

  await act(async () => { operation.value = 'assess_consolidated'; operation.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
  const stagingRoles = ['SHA256SUMS', 'deployment-receipt.json', 'deployment-approval.json', 'checks.txt',
    'capabilities.json', 'query-api.log', 'neo4j.log', 'health.json', 'health-after-api-restart.json',
    'health-after-recovery.json', 'health-during-db-outage.json', 'simulation-readiness.json', 'what-if-zigbee.json'];
  const consolidation = { profile: 'ha-cpswms-l1-staging-consolidated-v1', measured_job_id: `job_${'1'.repeat(32)}`,
    staging_originals: Object.fromEntries(stagingRoles.map((name, index) => [name, { profile: 'axiom-original-stream-v1', id: index.toString(16).padStart(32, '0') }])),
    compose_original: { profile: 'axiom-original-stream-v1', id: 'f'.repeat(32) } };
  const consolidationFile = new File([JSON.stringify(consolidation)], 'synthetic-consolidation.json');
  const consolidationInput = document.querySelector('.runtime-form input[type="file"]');
  Object.defineProperty(consolidationInput, 'files', { value: [consolidationFile], configurable: true });
  await act(async () => consolidationInput.dispatchEvent(new dom.window.Event('change', { bubbles: true })));
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => typedRequests.length === 6, 'Consolidated request should retain the selected native parent and original references');
  assert.equal(typedRequests[5].body.kind, 'assess_consolidated');
  assert.deepEqual(typedRequests[5].body.payload, consolidation);
  assert.equal(typedRequests[5].csrf, 'typed-test-csrf');
  assert.equal(stages.length, 1, 'Assessment request must not upload another original or encode it as base64');
  assert.match(document.body.textContent, /ursprüngliche Bewertung bleibt erhalten/);
  const oversizeConsolidation = new File(['x'.repeat(1024 * 1024 + 1)], 'too-large.json');
  Object.defineProperty(consolidationInput, 'files', { value: [oversizeConsolidation], configurable: true });
  await act(async () => consolidationInput.dispatchEvent(new dom.window.Event('change', { bubbles: true })));
  await act(async () => document.querySelector('.runtime-form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await waitFor(() => document.body.textContent.includes('Bewertungsauftrag bis 1 MiB'), 'Oversize assessment request must remain local');
  assert.equal(typedRequests.length, 6);
  checks.push('consolidated request preserves native parent/13originals/compose, carries CSRF, and rejects oversize request files without submission');

  await act(async () => root.unmount());
  root = createRoot(document.getElementById('root'));
  let recoveredJob = { id: 'recovered-apply', repository_id: 'typed-test-repository', kind: 'apply_proposal',
    state: 'awaiting_approval', actor: 'prior-requester', plan_digest: 'a'.repeat(128), error: null,
    result: null, cancellation_requested: false,
    recovery: { state: 'blocked', reason: 'recovery_resume_required', checkpoint_id: 'synthetic-checkpoint' } };
  let recoveryApprovals = 0;
  handler = (path, init) => {
    if (path === '/api/runtime/v1/session') return json({ subject: 'recovery-reviewer', service_identity: false,
      csrf: 'recovery-test-csrf', repository_roles: { 'typed-test-repository': ['reviewer', 'operator'] } });
    if (path === '/api/runtime/v1/repositories') return json({ repositories: [{ id: 'typed-test-repository', provider: 'github', path: 'test/repository' }] });
    if (path.endsWith('/jobs')) return json({ jobs: [recoveredJob] });
    if (path.endsWith('/evidence')) return json({ evidence: [] });
    if (path.endsWith('/approve')) { recoveryApprovals++; return json({}, 409); }
    throw new Error(`Unexpected recovery view request: ${path}`);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await waitFor(() => document.body.textContent.includes('Ausführung bis zur kontrollierten Wiederaufnahme gesperrt'), 'Restored job must expose its actual recovery hold');
  assert.equal(button('Geprüften Plan freigeben'), undefined, 'Closed recovery must not offer approval as a shortcut');
  recoveredJob = { ...recoveredJob, recovery: { ...recoveredJob.recovery, state: 'held', reason: 'recovery_fresh_review_required' } };
  await act(async () => delay(4100)); // Observe the existing4-second job poll, without inventing a refresh action.
  await waitFor(() => document.body.textContent.includes('Erneute unabhängige Freigabe erforderlich'), 'Admitted work must still require the existing fresh review');
  assert.equal(button('Geprüften Plan freigeben').disabled, true, 'Fresh review still needs the actual stored plan to be opened');
  assert.equal(recoveryApprovals, 0, 'State refresh must never submit consent automatically');
  checks.push('recovery metadata stays visible, closed-gate approval is unavailable, and admission requires a new concrete review without automatic consent');

  console.log(JSON.stringify({ check: 'React DOM session boundaries (synthetic test responses)', checks, result: 'passed' }, null, 2));
} finally {
  if (root && act) await act(async () => root.unmount());
  if (vite) await vite.close();
  dom.window.close();
  globalThis.fetch = nativeFetch;
}
