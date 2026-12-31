import assert from 'node:assert/strict';
import test from 'node:test';

// Synthetic UI fixtures. These tests do not assert producer authority or actual backend execution.
const firstSource = { source_id: 'synthetic-history', revision: 'a'.repeat(40), source_profile: 'pinned-git-tree-v1' };
const secondSource = { source_id: 'synthetic-package', revision: 'b'.repeat(64), source_profile: 'admitted-package-manifest-v1' };

async function withDom(run: (context: any) => Promise<void>) {
  const { JSDOM } = await import('jsdom'), { createServer } = await import('vite'), { resolve } = await import('node:path');
  const { mkdtemp, rm } = await import('node:fs/promises');
  const { tmpdir } = await import('node:os');
  const cacheDir = await mkdtemp(resolve(tmpdir(), 'axiom-assurance-ui-'));
  const originalFetch = globalThis.fetch, saved = new Map<string, PropertyDescriptor | undefined>();
  const dom = new JSDOM('<div id="root"></div>', { url: 'https://control.example', pretendToBeVisual: true });
  const define = (name: string, value: unknown) => { saved.set(name, Object.getOwnPropertyDescriptor(globalThis, name)); Object.defineProperty(globalThis, name, { value, configurable: true, writable: true }); };
  let vite: any, root: any, act: any;
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'HTMLSelectElement', 'Element', 'Node', 'Event', 'MouseEvent', 'MutationObserver', 'getComputedStyle']) define(key, (dom.window as any)[key]);
    define('IS_REACT_ACT_ENVIRONMENT', true); define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window)); define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; } })) as any;
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), cacheDir, optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
    const React = await import('react'); act = React.act;
    const { createRoot } = await import('react-dom/client'); root = createRoot(dom.window.document.getElementById('root')!);
    const document = dom.window.document;
    const select = async (label: string, value: string) => {
      const field = [...document.querySelectorAll('label')].find(item => item.textContent?.startsWith(label))?.querySelector('select');
      assert.ok(field, label); await act(async () => { field.value = value; field.dispatchEvent(new dom.window.Event('change', { bubbles: true })); });
    };
    const submit = async () => { const form = document.querySelector('form'); assert.ok(form); await act(async () => form.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }))); };
    const wait = async (predicate: () => boolean) => { for (let i = 0; i < 200; i++) { if (predicate()) return; await act(async () => new Promise(resolve => setTimeout(resolve, 10))); } assert.fail('assurance UI did not reach expected state'); };
    const click = async (label: string, text: string) => {
      const container = document.querySelector(`[aria-label="${label}"]`); assert.ok(container, label);
      const button = [...container.querySelectorAll('button')].find(item => item.textContent === text); assert.ok(button, text);
      await act(async () => button.click());
    };
    await run({ dom, document, React, act, root, select, submit, wait, click, load: (path: string) => vite.ssrLoadModule(path) });
  } finally {
    if (root && act) await act(async () => root.unmount()); await vite?.close(); await rm(cacheDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); dom.window.close(); globalThis.fetch = originalFetch;
    for (const [key, descriptor] of saved) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else Reflect.deleteProperty(globalThis, key); }
  }
}

const sourceValue = (source: typeof firstSource) => JSON.stringify([source.source_id, source.revision]);

test('history form submits only configured source and pinned revision and keeps same-key retry', async () => withDom(async ({ React, act, root, document, select, submit, load }) => {
  const { AssuranceHistoryCaptureForm } = await load('/src/RuntimeView.tsx');
  const requests: { payload: any; key: string }[] = [];
  const onSubmit = async (payload: any, key: string) => { requests.push({ payload, key }); if (requests.length === 1) throw new Error('synthetic unavailable'); };
  await act(async () => root.render(React.createElement(AssuranceHistoryCaptureForm, { sources: [firstSource, secondSource], canOperate: true, busy: false, onSubmit })));
  await select('Konfigurierte History-Quelle', sourceValue(firstSource)); await submit();
  assert.match(document.body.textContent, /Aufnahme nicht bestätigt/);
  await submit();
  assert.deepEqual(requests[0].payload, { source_id: firstSource.source_id, revision: firstSource.revision });
  assert.deepEqual(requests[1].payload, requests[0].payload); assert.equal(requests[1].key, requests[0].key);
  await select('Konfigurierte History-Quelle', sourceValue(secondSource)); await submit();
  assert.notEqual(requests[2].key, requests[0].key); assert.equal(requests[2].payload.revision, secondSource.revision);
  assert.equal(document.querySelectorAll('input,textarea').length, 0);
}));

test('history form refuses foreign catalog inputs, removed selections and missing operator permission', async () => withDom(async ({ React, act, root, document, select, submit, load }) => {
  const { AssuranceHistoryCaptureForm } = await load('/src/RuntimeView.tsx');
  let calls = 0; const onSubmit = async () => { calls++; };
  const render = (sources: any[], canOperate = true) => act(async () => root.render(React.createElement(AssuranceHistoryCaptureForm, { sources, canOperate, busy: false, onSubmit })));
  await render([firstSource, { ...firstSource, source_id: '/private/path' }, { ...firstSource, revision: 'HEAD' }, { ...firstSource, source_profile: 'arbitrary-root' }]);
  assert.equal(document.querySelectorAll('option').length, 2);
  await select('Konfigurierte History-Quelle', sourceValue(firstSource));
  await render([secondSource]); await submit(); assert.equal(calls, 0);
  await select('Konfigurierte History-Quelle', sourceValue(secondSource)); await render([secondSource], false); await submit(); assert.equal(calls, 0);
  await render([]); await submit(); assert.equal(calls, 0); assert.match(document.body.textContent, /keine History-Quelle/);
}));

test('history form prevents simultaneous duplicate submissions and resets idempotency for new mounted session', async () => withDom(async ({ React, act, root, document, dom, select, submit, load, wait }) => {
  const { AssuranceHistoryCaptureForm } = await load('/src/RuntimeView.tsx');
  const keys: string[] = []; let finish = () => {};
  const onSubmit = (_payload: any, key: string) => { keys.push(key); return new Promise<void>(resolve => { finish = resolve; }); };
  const render = (key: string) => act(async () => root.render(React.createElement(AssuranceHistoryCaptureForm, { key, sources: [firstSource], canOperate: true, busy: false, onSubmit })));
  await render('session-one'); await select('Konfigurierte History-Quelle', sourceValue(firstSource));
  await act(async () => { for (let i = 0; i < 2; i++) document.querySelector('form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })); });
  assert.equal(keys.length, 1); await act(async () => finish());
  await render('session-two'); await select('Konfigurierte History-Quelle', sourceValue(firstSource)); await submit(); assert.equal(keys.length, 2); assert.notEqual(keys[0], keys[1]);
  await act(async () => finish()); await wait(() => !document.querySelector('button').disabled);
}));

const repo = 'repo_' + 'c'.repeat(128);
const reference = (index = 1, overrides: Record<string, unknown> = {}) => ({
  job_id: `job_${index.toString(16).padStart(32, '0')}`, repository_id: repo,
  kind: 'capture_ci_facts', state: 'succeeded', created_at: '2026-12-13T10:00:00Z', profile: 'ci-provider-facts-capture-v1',
  selector: { run_id: 'synthetic-run', attempt: 1, revision: firstSource.revision, original_reference: { profile: 'axiom-original-stream-v1', id: '1'.repeat(32) } }, ...overrides,
});
const referencePage = (entries: any[], next_cursor: string | null = null) => ({ profile: 'axiom-native-assurance-reference-page-v1', repository_id: repo, entries, next_cursor });

test('reference selector reaches older jobs through bounded pages and verifies exact-ID lookup', async () => withDom(async ({ React, act, root, dom, document, select, click, load }) => {
  const { AssuranceReferencePicker } = await load('/src/RuntimeView.tsx');
  const cursors: (string | null)[] = [], selected: any[] = [], lookups: string[] = [];
  const loadPage = async (cursor: string | null) => {
    cursors.push(cursor); const page = cursor === null ? 0 : Number(cursor);
    return referencePage(Array.from({ length: 20 }, (_, i) => reference(page * 20 + i + 1)), page < 5 ? String(page + 1) : null);
  };
  const loadOne = async (id: string) => { lookups.push(id); return reference(250); };
  await act(async () => root.render(React.createElement(AssuranceReferencePicker, { label: 'Lauffakten', repository: repo, kind: 'capture_ci_facts', value: null, onChange: (entry: any) => selected.push(entry), loadPage, loadOne })));
  await click('Lauffakten', 'Referenzen laden');
  for (let index = 0; index < 5; index++) await click('Lauffakten', 'Weitere Referenzen');
  assert.deepEqual(cursors, [null, '1', '2', '3', '4', '5']);
  assert.equal(document.querySelectorAll('select option').length, 21);
  await select('Lauffakten auswählen', reference(101).job_id); assert.equal(selected[0].job_id, reference(101).job_id);
  const input = document.querySelector('input');
  await act(async () => {
    Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(input, reference(250).job_id);
    input.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
  });
  await click('Lauffakten', 'Kennung prüfen und auswählen'); assert.deepEqual(lookups, [reference(250).job_id]); assert.equal(selected[1].job_id, reference(250).job_id);
}));

test('reference selector refuses foreign and ineligible pages and discards late results after repository change', async () => withDom(async ({ React, act, root, document, click, load, wait }) => {
  const { AssuranceReferencePicker } = await load('/src/RuntimeView.tsx');
  let response: any = referencePage([reference(1, { repository_id: 'foreign-private-label' })]);
  let pending: (value: any) => void = () => {}; let delay = false; let calls = 0;
  const loadPage = async () => delay ? new Promise(resolve => { pending = resolve; }) : response;
  const render = (repository = repo) => act(async () => root.render(React.createElement(AssuranceReferencePicker, { label: 'Lauffakten', repository, kind: 'capture_ci_facts', value: null, onChange: () => { calls++; }, loadPage, loadOne: async () => reference() })));
  await render(); await click('Lauffakten', 'Referenzen laden'); assert.match(document.body.textContent, /Referenz nicht verfügbar/); assert.doesNotMatch(document.body.textContent, /foreign-private-label/);
  response = referencePage([reference(1, { state: 'queued' })]); await click('Lauffakten', 'Referenzen laden'); assert.equal(document.querySelectorAll('option').length, 0);
  delay = true; await click('Lauffakten', 'Referenzen laden'); await render('new-repository');
  await act(async () => pending(referencePage([reference(999)]))); await wait(() => !document.body.textContent.includes('Referenzen werden geprüft'));
  assert.doesNotMatch(document.body.textContent, new RegExp(reference(999).job_id)); assert.equal(calls, 0);
}));

// Finite original roles from unchanged6d domain contracts; SYNTHETIC unit inputs.
const roleInventory = {
  "selected_measured": [
    "image-ha-sync/archive.execution.json",
    "image-ha-sync/build.execution.json",
    "image-ha-sync/image-metadata.json",
    "image-ha-sync/manifest.json",
    "image-ha-sync/sbom.cyclonedx.json",
    "image-ha-sync/sbom.execution.json",
    "image-ha-sync/subject.json",
    "image-ha-sync/trivy-version.log",
    "image-ha-sync/vulnerabilities.execution.json",
    "image-ha-sync/vulnerabilities.json",
    "image-neo4j/archive.execution.json",
    "image-neo4j/build.execution.json",
    "image-neo4j/image-metadata.json",
    "image-neo4j/manifest.json",
    "image-neo4j/sbom.cyclonedx.json",
    "image-neo4j/sbom.execution.json",
    "image-neo4j/subject.json",
    "image-neo4j/trivy-version.log",
    "image-neo4j/vulnerabilities.execution.json",
    "image-neo4j/vulnerabilities.json",
    "image-query-api/archive.execution.json",
    "image-query-api/build.execution.json",
    "image-query-api/image-metadata.json",
    "image-query-api/manifest.json",
    "image-query-api/sbom.cyclonedx.json",
    "image-query-api/sbom.execution.json",
    "image-query-api/subject.json",
    "image-query-api/trivy-version.log",
    "image-query-api/vulnerabilities.execution.json",
    "image-query-api/vulnerabilities.json",
    "image-semantic-enrichment/archive.execution.json",
    "image-semantic-enrichment/build.execution.json",
    "image-semantic-enrichment/image-metadata.json",
    "image-semantic-enrichment/manifest.json",
    "image-semantic-enrichment/sbom.cyclonedx.json",
    "image-semantic-enrichment/sbom.execution.json",
    "image-semantic-enrichment/subject.json",
    "image-semantic-enrichment/trivy-version.log",
    "image-semantic-enrichment/vulnerabilities.execution.json",
    "image-semantic-enrichment/vulnerabilities.json",
    "image-world-model-chat/archive.execution.json",
    "image-world-model-chat/build.execution.json",
    "image-world-model-chat/image-metadata.json",
    "image-world-model-chat/manifest.json",
    "image-world-model-chat/sbom.cyclonedx.json",
    "image-world-model-chat/sbom.execution.json",
    "image-world-model-chat/subject.json",
    "image-world-model-chat/trivy-version.log",
    "image-world-model-chat/vulnerabilities.execution.json",
    "image-world-model-chat/vulnerabilities.json",
    "platform/commit.json",
    "platform/environments.json",
    "platform/manifest.json",
    "platform/protection.json",
    "platform/pulls.json",
    "platform/rules.json",
    "platform/ruleset-details.json",
    "platform/rulesets.json",
    "platform/run.json",
    "report/l1-coverage.json",
    "repository/quality/traceability.json",
    "runtime/deployment.json",
    "runtime/junit.xml",
    "runtime/manifest.json",
    "runtime/neo4j.log",
    "runtime/query-api.log",
    "runtime/runtime-tests.execution.json",
    "source/bandit.execution.json",
    "source/bandit.json",
    "source/dependency-audit.execution.json",
    "source/dependency-audit.json",
    "source/dependency-files/application.in",
    "source/dependency-files/application.lock",
    "source/dependency-files/ci.in",
    "source/dependency-files/ci.lock",
    "source/dependency-files/ha-sync.in",
    "source/dependency-files/ha-sync.lock",
    "source/dependency-files/query-api.in",
    "source/dependency-files/query-api.lock",
    "source/dependency-files/semantic-enrichment.in",
    "source/dependency-files/semantic-enrichment.lock",
    "source/dependency-files/world-model-chat.in",
    "source/dependency-files/world-model-chat.lock",
    "source/dependency-locks.json",
    "source/dependency-sbom-application.cyclonedx.json",
    "source/dependency-sbom-application.execution.json",
    "source/dependency-sbom-ci.cyclonedx.json",
    "source/dependency-sbom-ci.execution.json",
    "source/installed-tools.log",
    "source/junit.xml",
    "source/manifest.json",
    "source/ruff.execution.json",
    "source/ruff.json",
    "source/tests.execution.json"
  ],
  "container_verified": [
    "image-ha-sync/archive.execution.json",
    "image-ha-sync/build.execution.json",
    "image-ha-sync/image-metadata.json",
    "image-ha-sync/image.tar",
    "image-ha-sync/manifest.json",
    "image-ha-sync/sbom.cyclonedx.json",
    "image-ha-sync/sbom.execution.json",
    "image-ha-sync/subject.json",
    "image-ha-sync/trivy-version.execution.json",
    "image-ha-sync/trivy-version.log",
    "image-ha-sync/vulnerabilities.execution.json",
    "image-ha-sync/vulnerabilities.json",
    "image-neo4j/archive.execution.json",
    "image-neo4j/build.execution.json",
    "image-neo4j/image-metadata.json",
    "image-neo4j/image.tar",
    "image-neo4j/manifest.json",
    "image-neo4j/sbom.cyclonedx.json",
    "image-neo4j/sbom.execution.json",
    "image-neo4j/subject.json",
    "image-neo4j/trivy-version.execution.json",
    "image-neo4j/trivy-version.log",
    "image-neo4j/vulnerabilities.execution.json",
    "image-neo4j/vulnerabilities.json",
    "image-query-api/archive.execution.json",
    "image-query-api/build.execution.json",
    "image-query-api/image-metadata.json",
    "image-query-api/image.tar",
    "image-query-api/manifest.json",
    "image-query-api/sbom.cyclonedx.json",
    "image-query-api/sbom.execution.json",
    "image-query-api/subject.json",
    "image-query-api/trivy-version.execution.json",
    "image-query-api/trivy-version.log",
    "image-query-api/vulnerabilities.execution.json",
    "image-query-api/vulnerabilities.json",
    "image-semantic-enrichment/archive.execution.json",
    "image-semantic-enrichment/build.execution.json",
    "image-semantic-enrichment/image-metadata.json",
    "image-semantic-enrichment/image.tar",
    "image-semantic-enrichment/manifest.json",
    "image-semantic-enrichment/sbom.cyclonedx.json",
    "image-semantic-enrichment/sbom.execution.json",
    "image-semantic-enrichment/subject.json",
    "image-semantic-enrichment/trivy-version.execution.json",
    "image-semantic-enrichment/trivy-version.log",
    "image-semantic-enrichment/vulnerabilities.execution.json",
    "image-semantic-enrichment/vulnerabilities.json",
    "image-world-model-chat/archive.execution.json",
    "image-world-model-chat/build.execution.json",
    "image-world-model-chat/image-metadata.json",
    "image-world-model-chat/image.tar",
    "image-world-model-chat/manifest.json",
    "image-world-model-chat/sbom.cyclonedx.json",
    "image-world-model-chat/sbom.execution.json",
    "image-world-model-chat/subject.json",
    "image-world-model-chat/trivy-version.execution.json",
    "image-world-model-chat/trivy-version.log",
    "image-world-model-chat/vulnerabilities.execution.json",
    "image-world-model-chat/vulnerabilities.json",
    "platform/commit.json",
    "platform/environments.json",
    "platform/manifest.json",
    "platform/protection.json",
    "platform/pulls.json",
    "platform/rules.json",
    "platform/ruleset-details.json",
    "platform/rulesets.json",
    "platform/run.json",
    "report/l1-coverage.json",
    "report/typed-evidence-manifest.json",
    "repository/quality/traceability.json",
    "runtime/deployment.json",
    "runtime/junit.xml",
    "runtime/manifest.json",
    "runtime/neo4j.log",
    "runtime/query-api.log",
    "runtime/runtime-tests.execution.json",
    "source/bandit.execution.json",
    "source/bandit.json",
    "source/dependency-audit.execution.json",
    "source/dependency-audit.json",
    "source/dependency-files/application.in",
    "source/dependency-files/application.lock",
    "source/dependency-files/ci.in",
    "source/dependency-files/ci.lock",
    "source/dependency-files/ha-sync.in",
    "source/dependency-files/ha-sync.lock",
    "source/dependency-files/query-api.in",
    "source/dependency-files/query-api.lock",
    "source/dependency-files/semantic-enrichment.in",
    "source/dependency-files/semantic-enrichment.lock",
    "source/dependency-files/world-model-chat.in",
    "source/dependency-files/world-model-chat.lock",
    "source/dependency-locks.json",
    "source/dependency-sbom-application.cyclonedx.json",
    "source/dependency-sbom-application.execution.json",
    "source/dependency-sbom-ci.cyclonedx.json",
    "source/dependency-sbom-ci.execution.json",
    "source/installed-tools.log",
    "source/junit.xml",
    "source/manifest.json",
    "source/ruff.execution.json",
    "source/ruff.json",
    "source/tests.execution.json"
  ],
  "staging": [
    "SHA256SUMS",
    "capabilities.json",
    "checks.txt",
    "deployment-approval.json",
    "deployment-receipt.json",
    "health-after-api-restart.json",
    "health-after-recovery.json",
    "health-during-db-outage.json",
    "health.json",
    "neo4j.log",
    "query-api.log",
    "simulation-readiness.json",
    "what-if-zigbee.json"
  ]
};

const joinedProfiles = { standalone: 'native-typed-assurance-joined-v2', measured: 'ha-cpswms-l1-measured-joined-v3', consolidated: 'ha-cpswms-l1-staging-consolidated-joined-v2' };
function syntheticCatalog() {
  const family = (kind: string, profile: string, roles: string[], scope: string | null = null) => ({
    kind, profile, scope, original_roles: roles, proof_roles: roles, producer_context_roles: [],
    staging_roles: kind === 'assess_consolidated' ? roleInventory.staging : [], compose_role: kind === 'assess_consolidated' ? 'compose' : null,
    report_export_profile: 'axiom-native-joined-assurance-report-v1', manual_intake_profile: 'native-manual-joined-assurance-intake-v1',
  });
  return { profile: 'axiom-native-assurance-contracts-v1', repository_id: repo, history_sources: [firstSource],
    proof_profiles: ['native-legacy-subject-proof-v1', 'native-container-subject-proof-v1', 'native-producer-context-proof-v1'],
    subject_kinds: ['vulnerability_scan_report', 'sbom_document', 'evaluated_artifact'],
    services: ['ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j'],
    limits: { role_selectors: 128, selector_bytes: 32768, reference_page: 20 },
    families: [family('verify_evidence', joinedProfiles.standalone, ['scan', 'subject']),
      family('assess_measured', joinedProfiles.measured, roleInventory.selected_measured, 'selected_measured'),
      family('assess_measured', joinedProfiles.measured, roleInventory.container_verified, 'container_verified'),
      family('assess_consolidated', joinedProfiles.consolidated, [...roleInventory.staging, 'compose'])],
  };
}

test('audit kinds require the complete extended catalog and a producer proof without service', async () => withDom(async ({ React, act, root, document, select, load }) => {
  const { validateAssuranceContracts } = await load('/src/runtime-types.ts');
  const { AssuranceOperationForm } = await load('/src/RuntimeView.tsx');
  const catalog = syntheticCatalog();
  validateAssuranceContracts(catalog, repo);
  catalog.subject_kinds.push('dependency_audit_report');
  assert.throws(() => validateAssuranceContracts(catalog, repo));
  catalog.subject_kinds.push('dependency_audit_execution');
  const contracts = validateAssuranceContracts(catalog, repo);
  await act(async () => root.render(React.createElement(AssuranceOperationForm, { repository: repo, contracts, family: null,
    canOperate: true, guard: async (promise: Promise<any>) => promise, onSubmit: async () => assert.fail() })));
  const auditOption = () => document.querySelector('option[value="dependency_audit_report"]');
  assert.equal(auditOption(), null);
  await select('Prüfprofil', 'native-producer-context-proof-v1');
  assert.ok(auditOption());
  await select('Subject-Art', 'dependency_audit_report');
  assert.equal(document.querySelector('option[value="query-api"]'), null);
  await select('Prüfprofil', 'native-container-subject-proof-v1');
  assert.equal(auditOption(), null);
  assert.ok(document.querySelector('option[value="query-api"]'));
}));

// Component-only API doubles: no server assessment or authority is simulated as evidence.
async function syntheticFormBackend(load: any, roles: string[], operation: (fixtures: any) => Promise<void>) {
  const { runtimeApi } = await load('/src/runtime-api.ts');
  const prior = { assuranceReferences: runtimeApi.assuranceReferences, assuranceReference: runtimeApi.assuranceReference, assuranceMembers: runtimeApi.assuranceMembers };
  const original = (role: string) => ({ profile: role.endsWith('/image.tar') ? 'axiom-original-stream-v1' : 'axiom-evidence-v1', id: (roles.indexOf(role) + 100).toString(16).padStart(32, '0') });
  const sourceOriginal = { profile: 'axiom-original-stream-v1', id: 'd'.repeat(32) };
  const byKind: Record<string, any> = {
    capture_ci_facts: reference(10),
    capture_scm_source: reference(11, { kind: 'capture_scm_source', profile: 'scm-source-capture-v1', selector: { commit: firstSource.revision, path: roles.includes('compose') ? 'deployment/staging/compose.yml' : 'quality/traceability.json', original_reference: sourceOriginal } }),
    collect_ci: reference(12, { kind: 'collect_ci', profile: null, selector: { run_id: 'synthetic-run', attempt: 1, revision: firstSource.revision, job_id: 'synthetic-job', artifact_id: 'synthetic-artifact', archive_reference: { profile: 'axiom-evidence-v1', id: 'e'.repeat(32) }, member_count: roles.length } }),
    collect_ci_originals: reference(13, { kind: 'collect_ci_originals', profile: 'ci-original-archive-stream-v1', selector: { run_id: 'synthetic-run', attempt: 1, revision: firstSource.revision, job_id: 'synthetic-job', artifact_id: 'synthetic-artifact', archive_reference: { profile: 'axiom-original-stream-v1', id: 'e'.repeat(32) }, member_count: roles.length } }),
    capture_assurance_history: reference(14, { kind: 'capture_assurance_history', profile: 'axiom-native-history-capture-v1', selector: { profile: 'axiom-native-history-capture-v1', source_id: firstSource.source_id, revision: firstSource.revision, frontier_digest: 'f'.repeat(128), inventory_complete: true, replay_context_complete: false } }),
    assess_measured: reference(15, { kind: 'assess_measured', profile: joinedProfiles.measured, selector: { profile: joinedProfiles.measured, scope: 'selected_measured', assessment_reference: { profile: 'axiom-evidence-v1', id: 'a'.repeat(32) }, linked_assurance_available: true } }),
  };
  try {
    runtimeApi.assuranceReferences = async (_repo: string, kind: string) => referencePage([byKind[kind]]);
    runtimeApi.assuranceReference = async (_repo: string, _id: string, kind: string) => byKind[kind];
    runtimeApi.assuranceMembers = async (_repo: string, jobId: string, cursor: string | null) => {
      const offset = cursor === null ? 0 : Number(cursor); const entries = roles.slice(offset, offset + 20).map(role => ({ member: role, reference: original(role), content_digest: { algorithm: 'sha512', value: '1'.repeat(128) }, sha256: '2'.repeat(64), size_bytes: 100 }));
      return { profile: 'axiom-native-original-member-page-v1', repository_id: repo, capture_job_id: jobId, entries, next_cursor: offset + 20 < roles.length ? String(offset + 20) : null };
    };
    await operation({ byKind, original, sourceOriginal });
  } finally { Object.assign(runtimeApi, prior); }
}

for (const familyIndex of [0, 1, 2, 3]) test(`joined form builds exact complete request for finite family${familyIndex}, preserving sparse unknown proof maps`, async () => withDom(async ({ React, act, root, document, select, click, submit, load }) => {
  const { AssuranceOperationForm } = await load('/src/RuntimeView.tsx');
  const catalog = syntheticCatalog(), family = catalog.families[familyIndex], calls: any[] = [];
  await syntheticFormBackend(load, family.original_roles, async ({ byKind, original, sourceOriginal }: any) => {
    await act(async () => root.render(React.createElement(AssuranceOperationForm, { repository: repo, contracts: catalog, family, canOperate: true, guard: async (promise: Promise<any>) => promise, onSubmit: async (kind: string, payload: any, key: string) => { calls.push({ kind, payload, key }); } })));
    const choose = async (label: string, kind: string) => { await click(label, 'Referenzen laden'); await select(`${label} auswählen`, byKind[kind].job_id); };
    await submit(); assert.equal(calls.length, 0);
    if (family.kind === 'assess_consolidated') await choose('Übernommene Messbewertung', 'assess_measured');
    else { await choose('CI-Lauffakten', 'capture_ci_facts'); await choose('Repository-Quelle', 'capture_scm_source'); }
    if (family.kind === 'verify_evidence') {
      for (const role of family.original_roles) {
        await choose(`Original: ${role}: Aufnahme`, 'collect_ci'); await click(`Original: ${role}`, 'Dateien der Aufnahme laden');
        await select(`Original: ${role}: Originaldatei`, `${original(role).profile}:${original(role).id}`);
      }
    } else {
      await choose('Aufnahme für Sammelzuordnung', 'collect_ci_originals');
      const batch = [...document.querySelectorAll('details')].find((item: any) => item.querySelector('summary')?.textContent === 'Mehrere Originale anhand exakter Rollenpfade zuordnen'); assert.ok(batch);
      const batchClick = async (text: string) => { const button = [...batch.querySelectorAll('button')].find((item: any) => item.textContent === text); assert.ok(button, text); await act(async () => (button as HTMLButtonElement).click()); };
      await batchClick('Dateiseite für Zuordnung laden');
      for (let offset = 0; offset < family.original_roles.length; offset += 20) {
        const assign = [...batch.querySelectorAll('button')].find((item: any) => item.textContent === 'Passende Originale dieser Seite übernehmen') as HTMLButtonElement;
        if (!assign.disabled) await batchClick('Passende Originale dieser Seite übernehmen');
        if (offset + 20 < family.original_roles.length) await batchClick('Nächste Dateiseite für Zuordnung');
      }
      if (family.kind === 'assess_consolidated') await choose('Original: compose: Aufnahme', 'capture_scm_source');
    }
    await choose('History-Grenze', 'capture_assurance_history'); await submit(); assert.equal(calls.length, 1);
    const expected: any = { profile: family.profile, history_capture_job_id: byKind.capture_assurance_history.job_id, proof_jobs: {}, producer_context_jobs: {} };
    if (family.kind === 'verify_evidence') Object.assign(expected, { scan_evidence_id: original('scan').id, subject_evidence_id: original('subject').id, revision: firstSource.revision, run_facts_job_id: byKind.capture_ci_facts.job_id, source_job_id: byKind.capture_scm_source.job_id });
    else if (family.kind === 'assess_measured') Object.assign(expected, { scope: family.scope, run_facts_job_id: byKind.capture_ci_facts.job_id, source_job_id: byKind.capture_scm_source.job_id,
      originals: Object.fromEntries(family.original_roles.map(role => [role, role === 'repository/quality/traceability.json' ? sourceOriginal : original(role)])) });
    else Object.assign(expected, { measured_job_id: byKind.assess_measured.job_id, staging_originals: Object.fromEntries(family.staging_roles.map(role => [role, original(role)])), compose_original: sourceOriginal });
    assert.equal(calls[0].kind, family.kind); assert.deepEqual(calls[0].payload, expected);
    await submit(); assert.equal(calls[1].key, calls[0].key);
    assert.match(document.body.textContent, /nicht bewertet/);
  });
}));

test('proof creation exposes all three finite profiles and applies exact service requiredness without authority inputs', async () => withDom(async ({ React, act, root, document, select, click, submit, load }) => {
  const { AssuranceOperationForm } = await load('/src/RuntimeView.tsx');
  const catalog = syntheticCatalog(), calls: any[] = [];
  await syntheticFormBackend(load, ['attestation', 'subject'], async ({ byKind, original }: any) => {
    await act(async () => root.render(React.createElement(AssuranceOperationForm, { repository: repo, contracts: catalog, family: null, canOperate: true, guard: async (promise: Promise<any>) => promise, onSubmit: async (kind: string, payload: any) => { calls.push({ kind, payload }); } })));
    const choose = async (label: string, kind: string) => { await click(label, 'Referenzen laden'); await select(`${label} auswählen`, byKind[kind].job_id); };
    await choose('CI-Lauffakten', 'capture_ci_facts'); await choose('Repository-Quelle', 'capture_scm_source');
    for (const role of ['attestation', 'subject']) {
      await choose(`Original: ${role}: Aufnahme`, 'collect_ci'); await click(`Original: ${role}`, 'Dateien der Aufnahme laden'); await select(`Original: ${role}: Originaldatei`, `${original(role).profile}:${original(role).id}`);
    }
    await submit(); assert.equal(calls.length, 1);
    await select('Prüfprofil', 'native-container-subject-proof-v1'); await submit(); assert.equal(calls.length, 1);
    await select('Service (erforderlich)', 'query-api'); await submit(); assert.equal(calls.length, 2);
    await select('Prüfprofil', 'native-producer-context-proof-v1'); await select('Service (falls zutreffend)', 'neo4j'); await submit(); assert.equal(calls.length, 3);
    for (const [index, call] of calls.entries()) {
      assert.equal(call.kind, 'verify_assurance_proof');
      assert.deepEqual(call.payload, { profile: catalog.proof_profiles[index], subject_kind: 'vulnerability_scan_report', run_facts_job_id: byKind.capture_ci_facts.job_id,
        source_job_id: byKind.capture_scm_source.job_id, attestation: original('attestation'), subject: original('subject'), ...(index ? { service: index === 1 ? 'query-api' : 'neo4j' } : {}) });
    }
    assert.equal(document.querySelectorAll('textarea,input[type="file"]').length, 0);
  });
}));

test('joined proof and producer selectors keep separate finite optional role maps', async () => withDom(async ({ React, act, root, select, click, submit, load }) => {
  const { AssuranceOperationForm } = await load('/src/RuntimeView.tsx');
  const { runtimeApi } = await load('/src/runtime-api.ts');
  const catalog = syntheticCatalog(), family = { ...catalog.families[0], producer_context_roles: ['scan'] }, calls: any[] = [];
  await syntheticFormBackend(load, family.original_roles, async ({ byKind, original }: any) => {
    const originalList = runtimeApi.assuranceReferences;
    const legacy = reference(90, { kind: 'verify_assurance_proof', profile: 'native-legacy-subject-proof-v1' });
    const producer = reference(91, { kind: 'verify_assurance_proof', profile: 'native-producer-context-proof-v1' });
    runtimeApi.assuranceReferences = async (repository: string, kind: string, ...args: any[]) => kind === 'verify_assurance_proof' ? referencePage([legacy, producer]) : originalList(repository, kind, ...args);
    await act(async () => root.render(React.createElement(AssuranceOperationForm, { repository: repo, contracts: catalog, family, canOperate: true, guard: async (promise: Promise<any>) => promise, onSubmit: async (_kind: string, payload: any) => { calls.push(payload); } })));
    const choose = async (label: string, kind: string) => { await click(label, 'Referenzen laden'); await select(`${label} auswählen`, byKind[kind].job_id); };
    await choose('CI-Lauffakten', 'capture_ci_facts'); await choose('Repository-Quelle', 'capture_scm_source'); await choose('History-Grenze', 'capture_assurance_history');
    for (const role of family.original_roles) { await choose(`Original: ${role}: Aufnahme`, 'collect_ci'); await click(`Original: ${role}`, 'Dateien der Aufnahme laden'); await select(`Original: ${role}: Originaldatei`, `${original(role).profile}:${original(role).id}`); }
    await click('Signaturbeleg: subject', 'Referenzen laden'); await select('Signaturbeleg: subject auswählen', legacy.job_id);
    await click('Producer-Kontext: scan', 'Referenzen laden'); await select('Producer-Kontext: scan auswählen', producer.job_id);
    await submit(); assert.equal(calls.length, 1); assert.deepEqual(calls[0].proof_jobs, { subject: legacy.job_id }); assert.deepEqual(calls[0].producer_context_jobs, { scan: producer.job_id });
  });
}));

function linkedFixture() {
  return { profile: 'axiom-native-linked-assurance-v1',
    technical_summary: [{ id: 'synthetic-control', rating: 'pass' }], evidence_trust: 'integrity_verified',
    history: { profile: 'axiom-native-assurance-history-v1', id: 'hist_' + '7'.repeat(64), digest: '8'.repeat(128), sequence: 2, recorded_at: '2026-12-13T10:00:00Z', whole_database_rollback_protected: false },
    roles: [{ role: 'scan', effective_level: 'unverified', proof_job_ids: [], proof_ids: [],
      recorded_checks: [], current_policy_checks: [],
      replay: { raw_v1_check: { id: 'replay_key_unique', result: 'not_evaluated', reason: 'Replay identity is incomplete and cannot be evaluated.' }, logical_execution_check: { id: 'replay_key_unique', result: 'not_evaluated', reason: 'Replay identity is incomplete and cannot be evaluated.' }, reservation_policy: 'axiom-native-eligible-first-v1', reservation_eligible: false, check: { id: 'replay_key_unique', result: 'not_evaluated', reason_code: 'declared_frontier_incomplete' }, outcome: 'not_evaluated', related_history: null, coverage_gap_count: 25, whole_database_rollback_protected: false } }],
    authority: { governance_acceptance: false, blocking_authorized: false, production_approval: false, freshness_renewed: false },
  };
}
function joinedHistoryFixture() {
  return { schema_version: 1, profile: 'axiom-native-manual-joined-assurance-history-v1', repository_id: repo,
    entries: [{ entry_kind: 'recorded_manual', conflict_reference: null, record_reference: { profile: 'axiom-evidence-v1', id: '9'.repeat(32), content_digest: { algorithm: 'sha512', value: 'a'.repeat(128) } },
      recorded_report_at: '2026-12-13T09:00:00Z', recorded_intake_at: '2026-12-13T10:00:00Z', source_kind: 'verify_evidence', source_parent_job_id: reference(1).job_id, source_report_job_id: reference(2).job_id,
      recorded_projection: { profile: 'axiom-native-joined-assurance-projection-v1', source_profile: joinedProfiles.standalone, technical_summary: [{ id: 'synthetic-control', rating: 'pass' }], evidence_trust: 'integrity_verified', linked_assurance: linkedFixture() },
      authority: { official_latest: false, official_acceptance: false, governance_acceptance: false, blocking_authorized: false, producer_authority: false, freshness_renewed: false } }], next_cursor: null };
}

test('linked result presentation keeps technical pass separate from unknown role authority and incomplete25-record history', async () => withDom(async ({ React, act, root, document, load }) => {
  const { LinkedAssuranceView } = await load('/src/RuntimeView.tsx');
  await act(async () => root.render(React.createElement(LinkedAssuranceView, { value: linkedFixture() })));
  assert.match(document.querySelector('table[aria-label="Technische Werte der verknüpften Bewertung"]').textContent, /Bestanden/);
  assert.match(document.body.textContent, /integrity_verified/); assert.match(document.body.textContent, /unverified/);
  assert.match(document.body.textContent, /Nicht bewertet/); assert.match(document.body.textContent, /25 Kontextlücken/);
  assert.match(document.body.textContent, /Keine fachliche Abnahme/); assert.match(document.body.textContent, /nicht ausgeschlossen/);
}));

test('joined history discards delayed old-session responses and keeps original timestamps without raw extras', async () => withDom(async ({ React, act, root, document, click, load, wait }) => {
  const { JoinedHistoryView } = await load('/src/RuntimeView.tsx'), { runtimeApi } = await load('/src/runtime-api.ts');
  const original = runtimeApi.nativeManualJoinedResults; let finish: (value: any) => void = () => {};
  const session = { subject: 'synthetic-reader', service_identity: false, csrf: 'old', repository_roles: { [repo]: ['viewer'] } };
  try {
    runtimeApi.nativeManualJoinedResults = () => new Promise(resolve => { finish = resolve; });
    const render = (csrf: string) => act(async () => root.render(React.createElement(JoinedHistoryView, { repository: repo, session: { ...session, csrf } })));
    await render('old'); await click('Verlauf verknüpfter Bewertungen', 'Aufgenommene verknüpfte Bewertungen laden');
    await render('new'); runtimeApi.nativeManualJoinedResults = async () => joinedHistoryFixture();
    await click('Verlauf verknüpfter Bewertungen', 'Aufgenommene verknüpfte Bewertungen laden'); await wait(() => document.querySelectorAll('table[aria-label="Aufgezeichnete technische Werte"]').length === 1);
    await act(async () => finish({ ...joinedHistoryFixture(), entries: [] }));
    assert.equal(document.querySelectorAll('table[aria-label="Aufgezeichnete technische Werte"]').length, 1);
    assert.match(document.body.textContent, /2026-12-13T09:00:00Z/); assert.match(document.body.textContent, /2026-12-13T10:00:00Z/);
    assert.match(document.body.textContent, /kein offizielles aktuelles Ergebnis/i); assert.equal(document.querySelectorAll('pre').length, 0);
  } finally { runtimeApi.nativeManualJoinedResults = original; }
}));

test('malformed new history result fails closed without rendering private raw data or a foreign job', async () => withDom(async ({ React, act, root, document, load }) => {
  const { AssuranceJobResult } = await load('/src/RuntimeView.tsx');
  const job = { id: reference(1).job_id, repository_id: repo, kind: 'capture_assurance_history', state: 'succeeded', actor: 'synthetic-actor', plan_digest: '1'.repeat(128), created_at: '2026-12-13T10:00:00Z', updated_at: '2026-12-13T10:00:00Z', error: null, cancellation_requested: false,
    result: { profile: 'axiom-native-history-capture-v1', private_registry: 'FOREIGN-SECRET-NOT-FOR-UI', global_rows: [{ actor: 'FOREIGN-PRIVATE-ACTOR' }] } };
  const onSubmit = async () => { assert.fail('invalid result must not enable an action'); };
  await act(async () => root.render(React.createElement(AssuranceJobResult, { job, repository: repo, canOperate: true, onSubmit })));
  assert.match(document.body.textContent, /Nachweisergebnis nicht verfügbar/); assert.doesNotMatch(document.body.textContent, /FOREIGN-/); assert.equal(document.querySelectorAll('pre').length, 0);
  await act(async () => root.render(React.createElement(AssuranceJobResult, { job: { ...job, repository_id: 'foreign' }, repository: repo, canOperate: true, onSubmit })));
  assert.equal(document.body.textContent, '');
}));

test('actual RuntimeView opens catalog history path and submits via CSRF job API while hiding malformed new raw results', async () => withDom(async ({ React, act, root, dom, document, select, click, load, wait }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx');
  const session = { subject: 'synthetic-operator', service_identity: false, csrf: 'synthetic-csrf', repository_roles: { [repo]: ['viewer', 'operator'] } };
  const completed = { id: reference(600).job_id, repository_id: repo, kind: 'capture_assurance_history', state: 'succeeded', actor: session.subject, plan_digest: '1'.repeat(128), created_at: '2026-12-13T10:00:00Z', updated_at: '2026-12-13T10:00:00Z', error: null, cancellation_requested: false,
    result: { profile: 'axiom-native-history-capture-v1', private_registry: 'FOREIGN-SECRET-NOT-FOR-UI' } };
  let submitted: any = null;
  globalThis.fetch = async (input, init) => {
    const path = new URL(String(input), 'https://control.example').pathname;
    if (path.endsWith('/session')) return Response.json(session);
    if (path.endsWith('/repositories')) return Response.json({ repositories: [{ repository_id: repo, provider: 'github', path: 'synthetic/project' }] });
    if (path.endsWith('/evidence')) return Response.json({ evidence: [] });
    if (path.endsWith('/assurance-contracts')) return Response.json(syntheticCatalog());
    if (path.endsWith('/jobs') && init?.method === 'POST') {
      submitted = JSON.parse(String(init.body)); assert.equal((init.headers as Record<string, string>)['X-AXIOM-CSRF'], session.csrf);
      assert.ok((init.headers as Record<string, string>)['Idempotency-Key']);
      return Response.json({ job: { ...completed, id: reference(601).job_id, state: 'queued', result: null } }, { status: 202 });
    }
    if (path.endsWith('/jobs')) return Response.json({ jobs: [completed] });
    throw new Error('Unexpected SYNTHETIC route: ' + path);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await wait(() => document.body.textContent.includes('Nachweiswerkzeuge öffnen'));
  assert.doesNotMatch(document.body.textContent, /FOREIGN-SECRET/);
  await click('Verknüpfte Nachweise und History', 'Nachweiswerkzeuge öffnen');
  await wait(() => !!document.querySelector('form[aria-label="Historischen Nachweisbestand aufnehmen"]'));
  await select('Konfigurierte History-Quelle', sourceValue(firstSource));
  await act(async () => document.querySelector('form[aria-label="Historischen Nachweisbestand aufnehmen"]').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true })));
  await wait(() => submitted !== null);
  assert.deepEqual(submitted, { kind: 'capture_assurance_history', repository_id: repo, payload: { source_id: firstSource.source_id, revision: firstSource.revision } });
  assert.doesNotMatch(document.body.textContent, /FOREIGN-SECRET/);
}));

test('v7 DOM distinguishes diagnostic idempotence, first eligible lookup, recorded reservation and declared cutoff', async () => withDom(async ({ React, act, root, document, load }) => {
  const { LinkedAssuranceView } = await load('/src/RuntimeView.tsx');
  const { validateLinkedAssurance } = await load('/src/runtime-types.ts');
  const value = linkedFixture(), r = value.roles[0].replay;
  r.raw_v1_check = { id: 'replay_key_unique', result: 'pass', reason: 'An identical replay key already exists; intake is idempotent.' };
  r.logical_execution_check = { ...r.raw_v1_check };
  r.check = { id: 'replay_key_unique', result: 'pass', reason_code: 'declared_frontier_no_conflict' };
  r.coverage_gap_count = 0; r.outcome = 'new';
  await act(async () => root.render(React.createElement(LinkedAssuranceView, { value: validateLinkedAssurance(value) })));
  const table = document.querySelector('table[aria-label="Replay-Prüfungen für scan"]');
  assert.equal(table.querySelectorAll('tbody tr').length, 3);
  assert.match(table.textContent, /V1-Replay der aufgezeichneten Historie/);
  assert.match(table.textContent, /An identical replay key already exists; intake is idempotent/);
  assert.match(document.body.textContent, /Keine frühere zulässige Reservierung/);
  assert.match(document.body.textContent, /Reservierung bei dieser Bewertung: Nicht zulässig/);
  assert.match(document.body.textContent, /Wirksamer Trust dieser Rolle: unverified/);
  assert.match(document.body.textContent, /Deklarierter History-Stichtag/);
  assert.match(document.body.textContent, /allein bestätigt keinen höheren Trust/);
  value.roles[0].effective_level = 'attested'; r.reservation_eligible = true;
  await act(async () => root.render(React.createElement(LinkedAssuranceView, { value: validateLinkedAssurance(value) })));
  assert.match(document.body.textContent, /Reservierung bei dieser Bewertung: Zulässig/);
  assert.match(document.body.textContent, /intake is idempotent/);
  assert.equal(document.querySelectorAll('pre').length, 0);
}));

test('v7 DOM preserves known conflict alongside gaps and rejects raw private replay diagnostics', async () => withDom(async ({ React, act, root, document, load }) => {
  const { LinkedAssuranceView, AssuranceJobResult } = await load('/src/RuntimeView.tsx');
  const { validateLinkedAssurance } = await load('/src/runtime-types.ts');
  const value = linkedFixture(), r = value.roles[0].replay;
  r.raw_v1_check = { id: 'replay_key_unique', result: 'fail', reason: 'The same run context was previously recorded with different subject digests.' };
  r.check = { id: 'replay_key_unique', result: 'fail', reason_code: 'declared_frontier_conflict' }; r.outcome = 'conflict';
  await act(async () => root.render(React.createElement(LinkedAssuranceView, { value: validateLinkedAssurance(value) })));
  assert.match(document.body.textContent, /Bekannter Replay-Konflikt/); assert.match(document.body.textContent, /25 Kontextlücken/);
  r.raw_v1_check.reason = 'FOREIGN-PRIVATE-ACTOR-CONTEXT';
  const job = { id: reference(1).job_id, repository_id: repo, kind: 'verify_evidence', state: 'succeeded', actor: 'synthetic', result: { verification: { typed_result: { profile: joinedProfiles.standalone, linked_assurance: value } } } };
  await act(async () => root.render(React.createElement(AssuranceJobResult, { job, repository: repo, canOperate: false, onSubmit: async () => {} })));
  assert.match(document.body.textContent, /Nachweisergebnis nicht verfügbar/);
  assert.doesNotMatch(document.body.textContent, /FOREIGN-/); assert.equal(document.querySelectorAll('pre').length, 0);
}));

test('v9 full119-role22-check synthetic capacity renders complete rows and distinct conflicts across bounded pages', async () => withDom(async ({ React, act, root, document, load, click, wait }) => {
  const { JoinedHistoryView } = await load('/src/RuntimeView.tsx');
  const { validateNativeManualJoinedHistory } = await load('/src/runtime-types.ts');
  const { runtimeApi } = await load('/src/runtime-api.ts'); const original = runtimeApi.nativeManualJoinedResults;
  const page = joinedHistoryFixture(), linked = page.entries[0].recorded_projection.linked_assurance;
  const legacy = ['trust_root_known','attestation_signature_valid','attestation_subject_matches','attestation_context_matches','unsigned_time_plausible','root_eligible_at_observed_and_current_time'];
  const producer = ['signature_valid','context_matches','subject_matches','job_association','tested_checkout_consistent','authority_known','authority_scope','authority_valid_at_capture_and_verification','independent_capture_time','issued_time_plausible'];
  const current = ['authority_known','authority_scope','authority_valid_at_capture_and_verification','record_admissible','same_verified_public_key','current_action_not_before_record'];
  const roles = [...roleInventory.container_verified.map(role => 'measured:' + role), ...roleInventory.staging, 'compose'];
  assert.equal(roles.length,119);
  linked.roles = roles.map((role, i) => ({ ...structuredClone(linked.roles[0]), role,
    proof_job_ids: [reference(2*i+1).job_id,reference(2*i+2).job_id], proof_ids: ['proof_'+(2*i+1).toString(16).padStart(64,'0'),'proof_'+(2*i+2).toString(16).padStart(64,'0')],
    recorded_checks: [...legacy.map(id => 'legacy.'+id), ...producer.map(id => 'producer.'+id)].map(id => ({ id, result:'not_evaluated',reason_code:'required_proof_unavailable' })),
    current_policy_checks: current.map(id => ({id:'current.'+id,result:'not_evaluated',reason_code:'current_policy_unavailable'})) }));
  assert.ok(new TextEncoder().encode(JSON.stringify(linked)).length>256*1024);
  const base = page.entries[0]; const next = structuredClone(page);
  page.entries.push({ ...structuredClone(base), entry_kind:'conflict',conflict_reference:{...structuredClone(base.record_reference),id:'b'.repeat(32)} });
  next.entries=[{...structuredClone(base),entry_kind:'conflict',conflict_reference:{...structuredClone(base.record_reference),id:'c'.repeat(32)}}];
  page.next_cursor='synthetic-next-page';
  const session={subject:'synthetic-reader',service_identity:false,csrf:'synthetic',repository_roles:{[repo]:['viewer']}};
  try {
    runtimeApi.nativeManualJoinedResults=async (repository, cursor) => validateNativeManualJoinedHistory(cursor ? next : page,repository);
    await act(async()=>root.render(React.createElement(JoinedHistoryView,{repository:repo,session})));
    await click('Verlauf verknüpfter Bewertungen','Aufgenommene verknüpfte Bewertungen laden');
    await wait(()=>document.querySelectorAll('table[aria-label^="Replay-Prüfungen"]').length===238);
    assert.equal(document.querySelectorAll('table[aria-label^="Replay-Prüfungen"] tbody tr').length,238*3);
    assert.ok(document.body.textContent.includes('b'.repeat(32))); assert.match(document.body.textContent,/Aufgezeichneter Eintrag: Konflikt/);
    assert.match(document.body.textContent,/unverified/);assert.match(document.body.textContent,/Manuelle Aufnahme/);
    assert.ok(document.body.textContent.includes('measured:'+roleInventory.container_verified.at(-1)));
    await click('Verlauf verknüpfter Bewertungen','Weitere verknüpfte Bewertungen');
    await wait(()=>document.querySelectorAll('table[aria-label^="Replay-Prüfungen"]').length===119);
    assert.ok(document.body.textContent.includes('c'.repeat(32)));assert.ok(!document.body.textContent.includes('b'.repeat(32)));
    assert.equal(document.querySelectorAll('pre').length,0);
  } finally {runtimeApi.nativeManualJoinedResults=original;}
}));

// Explicit SYNTHETIC UI11 port shape; no producer/worker execution evidence.
function linked2Fixture(): any { return {"authority":{"blocking_authorized":false,"freshness_renewed":false,"governance_acceptance":false,"production_approval":false},"coverage":{"ci_execution_complete":false,"native_input_inventory_complete":true,"typed_v1_groups_complete":true},"evidence_trust":"attested","history":{"digest":"c8c5ee59c5bbd1c74917a605174a99cfc455f04f2052b7a08236b045138063bdc14d9dd87e6d5a48da35d7fa14d428efe9d246376448de985c2cc6db64f5b3a8","id":"hist_2989a57c002428675e4da6ea2da735b7268c3b89ab0b537f00297d654ce14e84","profile":"axiom-native-assurance-history-v1","recorded_at":"2026-12-13T18:48:28.692097+00:00","sequence":1,"whole_database_rollback_protected":false},"profile":"axiom-native-linked-assurance-v2","replay_groups":[{"category":"ci_v1_aggregate","decision":{"check":{"id":"replay_key_unique","reason_code":"declared_frontier_no_conflict","result":"pass"},"coverage_gap_count":0,"logical_execution_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"outcome":"new","raw_v1_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"related_history":null,"reservation_eligible":true,"reservation_policy":"axiom-native-eligible-group-first-v3","whole_database_rollback_protected":false},"reference":"grp_1111111111111111111111111111111111111111111111111111111111111111","scope_profile":"axiom-native-ci-v1-aggregate-replay-group-v1"},{"category":"ci_v1_aggregate","decision":{"check":{"id":"replay_key_unique","reason_code":"declared_frontier_no_conflict","result":"pass"},"coverage_gap_count":0,"logical_execution_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"outcome":"new","raw_v1_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"related_history":null,"reservation_eligible":true,"reservation_policy":"axiom-native-eligible-group-first-v3","whole_database_rollback_protected":false},"reference":"grp_2222222222222222222222222222222222222222222222222222222222222222","scope_profile":"axiom-native-ci-v1-aggregate-replay-group-v1"},{"category":"native_composite_inputs","decision":{"check":{"id":"replay_key_unique","reason_code":"declared_frontier_no_conflict","result":"pass"},"coverage_gap_count":0,"kernel_v1_input_set_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"logical_execution_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"outcome":"new","related_history":null,"reservation_eligible":false,"reservation_policy":"axiom-native-eligible-group-first-v3","whole_database_rollback_protected":false},"reference":"grp_3333333333333333333333333333333333333333333333333333333333333333","scope_profile":"axiom-native-composite-input-replay-v1"},{"category":"native_composite_inputs","decision":{"check":{"id":"replay_key_unique","reason_code":"declared_frontier_no_conflict","result":"pass"},"coverage_gap_count":0,"kernel_v1_input_set_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"logical_execution_check":{"id":"replay_key_unique","reason":"No prior replay key or incompatible digest reuse was found.","result":"pass"},"outcome":"new","related_history":null,"reservation_eligible":false,"reservation_policy":"axiom-native-eligible-group-first-v3","whole_database_rollback_protected":false},"reference":"grp_4444444444444444444444444444444444444444444444444444444444444444","scope_profile":"axiom-native-composite-input-replay-v1"}],"roles":[{"effective_level":"attested","input_group_references":["grp_3333333333333333333333333333333333333333333333333333333333333333","grp_4444444444444444444444444444444444444444444444444444444444444444"],"model_checks":[{"id":"subject_identity_complete","reason_code":"joined_model_check","result":"pass"},{"id":"content_digest_verified","reason_code":"joined_model_check","result":"pass"},{"id":"producer_run_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"commit_matches_run","reason_code":"joined_model_check","result":"pass"},{"id":"artifact_belongs_to_run","reason_code":"joined_model_check","result":"pass"},{"id":"baseline_ref_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"freshness_evaluated","reason_code":"joined_model_check","result":"pass"},{"id":"replay_key_unique","reason_code":"joined_model_check","result":"pass"},{"id":"custody_recorded","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_signature_valid","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_issuer_trusted","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_subject_matches","reason_code":"joined_model_check","result":"pass"}],"proof_diagnostics":[{"current_policy_checks":[],"job_id":"job_e904e2d902ce191bce32db73e2a2b1b6","proof_id":"proof_e904e2d902ce191bce32db73e2a2b1b646fcbd8a74cab637a63ca304925748a8","recorded_checks":[{"id":"legacy.trust_root_known","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_signature_valid","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_subject_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_context_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.unsigned_time_plausible","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.root_eligible_at_observed_and_current_time","reason_code":"recorded_legacy_check","result":"pass"}],"scope":"legacy_statement_only"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_a7eb78c76745e4a765e9f96788632466","proof_id":"proof_a7eb78c76745e4a765e9f96788632466ee7296e202956d1cce3c33ca89aa145b","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_5508b1f087f17e13f1545030eae3746b","proof_id":"proof_5508b1f087f17e13f1545030eae3746bbce4790be76f121f567071f296710f5a","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_d25ecc612e7d98e6cad139123d8ea2c7","proof_id":"proof_d25ecc612e7d98e6cad139123d8ea2c7fae2f76ef080cb74d4d135183857eee6","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"}],"proof_ids":["proof_e904e2d902ce191bce32db73e2a2b1b646fcbd8a74cab637a63ca304925748a8","proof_a7eb78c76745e4a765e9f96788632466ee7296e202956d1cce3c33ca89aa145b","proof_5508b1f087f17e13f1545030eae3746bbce4790be76f121f567071f296710f5a","proof_d25ecc612e7d98e6cad139123d8ea2c7fae2f76ef080cb74d4d135183857eee6"],"proof_job_ids":["job_e904e2d902ce191bce32db73e2a2b1b6","job_a7eb78c76745e4a765e9f96788632466","job_5508b1f087f17e13f1545030eae3746b","job_d25ecc612e7d98e6cad139123d8ea2c7"],"replay":{"base_check_result":"not_evaluated","check":{"id":"replay_key_unique","reason_code":"ci_groups_no_conflict","result":"pass"},"ci_group_references":["grp_1111111111111111111111111111111111111111111111111111111111111111","grp_2222222222222222222222222222222222222222222222222222222222222222"]},"role":"synthetic-role"}],"technical_summary":[{"id":"DSCB-L1-REQ-001","rating":"measured"},{"id":"DSCB-L1-REQ-002","rating":"measured"},{"id":"DSCB-L1-REQ-003","rating":"measured"},{"id":"DSCB-L1-REQ-004","rating":"measured"},{"id":"DSCB-L1-REQ-005","rating":"measured"},{"id":"DSCB-L1-REQ-006","rating":"measured"},{"id":"DSCB-L1-REQ-007","rating":"measured"},{"id":"DSCB-L1-REQ-008","rating":"measured"},{"id":"DSCB-L1-REQ-009","rating":"measured"},{"id":"DSCB-L1-REQ-010","rating":"measured"},{"id":"DSCB-L1-REQ-011","rating":"measured"},{"id":"DSCB-L1-REQ-012","rating":"measured"},{"id":"DSCB-L1-REQ-013","rating":"measured"},{"id":"DSCB-L1-REQ-014","rating":"measured"},{"id":"DSCB-L1-REQ-015","rating":"measured"},{"id":"DSCB-L1-REQ-016","rating":"measured"}]}; }

test('v11 strict discriminated protocol preserves Linked1 and shared four-group Linked2 shape', async () => {
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');
  assert.deepEqual(validateLinkedAssurance(linkedFixture()), linkedFixture());
  const x = linked2Fixture(); assert.deepEqual(validateLinkedAssurance(x), x);
  for (const change of [(x:any)=>x.profile='axiom-native-linked-assurance-v3', (x:any)=>delete x.coverage, (x:any)=>x.private_source='/secret', (x:any)=>x.roles[0].recorded_checks=[], (x:any)=>x.replay_groups[0].decision.reservation_policy='axiom-native-eligible-first-v1']) {
    const bad=structuredClone(x);change(bad);assert.throws(()=>validateLinkedAssurance(bad));
  }
  const legacy:any=linkedFixture();legacy.replay_groups=[];assert.throws(()=>validateLinkedAssurance(legacy));
});

test('v11 references reject category swapping, missing, duplicate, dangling and excess groups without hiding roles', async () => {
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');
  for (const change of [
    (x:any)=>x.roles[0].replay.ci_group_references=[x.replay_groups[2].reference],
    (x:any)=>x.roles[0].input_group_references=[x.replay_groups[0].reference],
    (x:any)=>x.roles[0].input_group_references=['grp_'+'f'.repeat(64)],
    (x:any)=>x.roles[0].replay.ci_group_references.push(x.replay_groups[0].reference),
    (x:any)=>x.replay_groups[1].reference=x.replay_groups[0].reference,
    (x:any)=>x.replay_groups.push({...x.replay_groups[0],reference:'grp_'+'f'.repeat(64)}),
    (x:any)=>x.replay_groups[2].scope_profile=x.replay_groups[0].scope_profile,
    (x:any)=>x.replay_groups[2].decision.reservation_eligible=true,
    (x:any)=>x.roles=Array.from({length:120},(_,i)=>({...x.roles[0],role:'role-'+i})),
  ]) {const x=linked2Fixture();change(x);assert.throws(()=>validateLinkedAssurance(x));}
});

test('v11 preserves original baseFAIL and groupFAIL over passes/gaps; no-ref composite-only remains unknown', async () => {
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');
  const x=linked2Fixture();x.replay_groups.forEach((g:any)=>g.decision.reservation_eligible=false);
  x.roles[0].replay.base_check_result='fail';assert.throws(()=>validateLinkedAssurance(x));
  const setRole=(result:string,reason:string)=>{x.roles[0].replay.check.result=result;x.roles[0].replay.check.reason_code=reason;x.roles[0].model_checks.find((c:any)=>c.id==='replay_key_unique').result=result;};
  setRole('fail','ci_groups_conflict');assert.deepEqual(validateLinkedAssurance(x),x);
  x.roles[0].replay.base_check_result='not_evaluated';x.roles[0].replay.ci_group_references=[];
  setRole('not_evaluated','ci_groups_incomplete');assert.deepEqual(validateLinkedAssurance(x),x);
  x.roles[0].replay.ci_group_references=[x.replay_groups[0].reference];
  const d=x.replay_groups[0].decision;d.raw_v1_check={id:'replay_key_unique',result:'fail',reason:'The same run context was previously recorded with different subject digests.'};d.coverage_gap_count=25;d.check.result='fail';d.check.reason_code='declared_frontier_conflict';d.outcome='conflict';setRole('fail','ci_groups_conflict');assert.deepEqual(validateLinkedAssurance(x),x);
  d.check.result='not_evaluated';d.check.reason_code='declared_frontier_incomplete';d.outcome='not_evaluated';assert.throws(()=>validateLinkedAssurance(x));
});

test('v11 proof identities, complete finite per-proof/model checks and eligible group prerequisites refuse laundering', async () => {
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');
  for (const change of [
    (x:any)=>x.roles[0].proof_ids.reverse(),(x:any)=>x.roles[0].proof_job_ids[1]=x.roles[0].proof_job_ids[0],
    (x:any)=>x.roles[0].proof_diagnostics[1].recorded_checks.pop(),
    (x:any)=>x.roles[0].proof_diagnostics[1].recorded_checks[0].reason_code='recorded_legacy_check',
    (x:any)=>x.roles[0].proof_diagnostics[0].current_policy_checks=x.roles[0].proof_diagnostics[1].current_policy_checks,
    (x:any)=>x.roles[0].proof_diagnostics[1].scope='arbitrary-transfer',
    (x:any)=>x.roles[0].model_checks.pop(),(x:any)=>x.roles[0].model_checks[0].id=x.roles[0].model_checks[1].id,
    (x:any)=>x.roles[0].model_checks[0].reason_code='invented',
    (x:any)=>x.roles[0].effective_level='unverified',
    (x:any)=>x.roles[0].proof_diagnostics[1].current_policy_checks=[],
    (x:any)=>x.roles[0].proof_diagnostics[0].recorded_checks[0].result='fail',
    (x:any)=>x.roles=[],
  ]) {const x=linked2Fixture();change(x);assert.throws(()=>validateLinkedAssurance(x));}
  const diagnostic=linked2Fixture();diagnostic.replay_groups.forEach((g:any)=>g.decision.reservation_eligible=false);
  diagnostic.roles[0].proof_diagnostics[1].current_policy_checks=[];assert.deepEqual(validateLinkedAssurance(diagnostic),diagnostic);
});

test('v11 finite119-role up-to-four-proof capacity and exact bounded linked byte limits preserve all checks', async () => {
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');const x=linked2CapacityFixture();
  const size=(x:any)=>Buffer.byteLength(JSON.stringify(x));assert.ok(size(x)>256*1024);assert.ok(size(x)<512*1024);assert.deepEqual(validateLinkedAssurance(x),x);
  while(512*1024-size(x)>20000 && x.technical_summary.length<256) x.technical_summary.push({id:'synthetic-padding-'+x.technical_summary.length,rating:'unknown'});
  let remaining=512*1024-size(x);
  for(const role of x.roles){const n=Math.min(remaining,256-role.role.length);role.role+='x'.repeat(n);remaining-=n;}
  for(const row of x.technical_summary){const n=Math.min(remaining,128-row.id.length);row.id+='x'.repeat(n);remaining-=n;}
  assert.equal(remaining,0);assert.equal(size(x),512*1024);assert.deepEqual(validateLinkedAssurance(x),x);
  const free=x.technical_summary.find((r:any)=>r.id.length<128);assert.ok(free);free.id+='y';assert.equal(size(x),512*1024+1);assert.throws(()=>validateLinkedAssurance(x));
});

test('v11 DOM keeps all119 roles, four shared groups, per-proof diagnostics and coverage dimensions distinct', async () => withDom(async ({React,act,root,document,load})=>{
  const {validateLinkedAssurance}=await load('/src/runtime-types.ts');const {LinkedAssuranceView}=await load('/src/RuntimeView.tsx');const x=linked2CapacityFixture();
  await act(async()=>root.render(React.createElement(LinkedAssuranceView,{value:validateLinkedAssurance(x)})));
  assert.equal(document.querySelectorAll('article[aria-label^="Nachweisrolle "]').length,119);
  assert.equal(document.querySelectorAll('article[aria-label^="Replay-Gruppe "]').length,4);
  assert.equal(document.querySelectorAll('section[aria-label^="Proof "]').length,(30*4+15*2+74));
  assert.equal(document.querySelectorAll('table[aria-label^="Zwölf Modellprüfungen"] tbody tr').length,119*12);
  assert.match(document.body.textContent,/keine Übertragung auf primäre Subjects/);assert.match(document.body.textContent,/keine CI-Replay-Abnahme/);
  assert.match(document.body.textContent,/Gesamte CI-Ausführung abgedecktNein/);assert.match(document.body.textContent,/Originale Basis-Replay-Prüfung/);assert.equal(document.querySelectorAll('pre').length,0);
}));

function linked2CapacityFixture(): any { const value=linked2Fixture(); const prototypes: any={"4":{"effective_level":"attested","input_group_references":[],"model_checks":[{"id":"subject_identity_complete","reason_code":"joined_model_check","result":"pass"},{"id":"content_digest_verified","reason_code":"joined_model_check","result":"pass"},{"id":"producer_run_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"commit_matches_run","reason_code":"joined_model_check","result":"pass"},{"id":"artifact_belongs_to_run","reason_code":"joined_model_check","result":"pass"},{"id":"baseline_ref_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"freshness_evaluated","reason_code":"joined_model_check","result":"pass"},{"id":"replay_key_unique","reason_code":"joined_model_check","result":"pass"},{"id":"custody_recorded","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_signature_valid","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_issuer_trusted","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_subject_matches","reason_code":"joined_model_check","result":"pass"}],"proof_diagnostics":[{"current_policy_checks":[],"job_id":"job_de17d6698da7e6635c429e35318e2a2b","proof_id":"proof_de17d6698da7e6635c429e35318e2a2be5bdbda739acc891e94b83dc4d9a5359","recorded_checks":[{"id":"legacy.trust_root_known","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_signature_valid","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_subject_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_context_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.unsigned_time_plausible","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.root_eligible_at_observed_and_current_time","reason_code":"recorded_legacy_check","result":"pass"}],"scope":"legacy_statement_only"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_382869c78daca1c769263cd42892dfe5","proof_id":"proof_382869c78daca1c769263cd42892dfe5261ffb70fb421e81a50ccd59d64a86b0","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_04ac9dc2f3ded6cbee9fe55d01fbc7ff","proof_id":"proof_04ac9dc2f3ded6cbee9fe55d01fbc7ff0e63996bc77506258b0dd6b921a91ed0","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_c310c1bb8f5260f906c9f5275a536085","proof_id":"proof_c310c1bb8f5260f906c9f5275a536085ef3e7a2d2d77821c151ff1bab1a6c6c6","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"hash_transitive_archive_member"}],"proof_ids":["proof_de17d6698da7e6635c429e35318e2a2be5bdbda739acc891e94b83dc4d9a5359","proof_382869c78daca1c769263cd42892dfe5261ffb70fb421e81a50ccd59d64a86b0","proof_04ac9dc2f3ded6cbee9fe55d01fbc7ff0e63996bc77506258b0dd6b921a91ed0","proof_c310c1bb8f5260f906c9f5275a536085ef3e7a2d2d77821c151ff1bab1a6c6c6"],"proof_job_ids":["job_de17d6698da7e6635c429e35318e2a2b","job_382869c78daca1c769263cd42892dfe5","job_04ac9dc2f3ded6cbee9fe55d01fbc7ff","job_c310c1bb8f5260f906c9f5275a536085"],"replay":{"base_check_result":"not_evaluated","check":{"id":"replay_key_unique","reason_code":"ci_groups_no_conflict","result":"pass"},"ci_group_references":["grp_1111111111111111111111111111111111111111111111111111111111111111","grp_2222222222222222222222222222222222222222222222222222222222222222"]},"role":"measured:image-world-model-chat/vulnerabilities.execution.json"},"1":{"effective_level":"integrity_verified","input_group_references":["grp_3333333333333333333333333333333333333333333333333333333333333333","grp_4444444444444444444444444444444444444444444444444444444444444444"],"model_checks":[{"id":"subject_identity_complete","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"content_digest_verified","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"producer_run_resolved","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"commit_matches_run","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"artifact_belongs_to_run","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"baseline_ref_resolved","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"freshness_evaluated","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"replay_key_unique","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"custody_recorded","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"attestation_signature_valid","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"attestation_issuer_trusted","reason_code":"joined_model_check","result":"not_evaluated"},{"id":"attestation_subject_matches","reason_code":"joined_model_check","result":"not_evaluated"}],"proof_diagnostics":[{"current_policy_checks":[],"job_id":"job_c71146db9ee889b9fac7809ce5708cda","proof_id":"proof_c71146db9ee889b9fac7809ce5708cdadb1272926bd05d69fb935b0ad8c66515","recorded_checks":[{"id":"legacy.trust_root_known","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_signature_valid","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_subject_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_context_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.unsigned_time_plausible","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.root_eligible_at_observed_and_current_time","reason_code":"recorded_legacy_check","result":"pass"}],"scope":"legacy_statement_only"}],"proof_ids":["proof_c71146db9ee889b9fac7809ce5708cdadb1272926bd05d69fb935b0ad8c66515"],"proof_job_ids":["job_c71146db9ee889b9fac7809ce5708cda"],"replay":{"base_check_result":"not_evaluated","check":{"id":"replay_key_unique","reason_code":"ci_groups_incomplete","result":"not_evaluated"},"ci_group_references":[]},"role":"what-if-zigbee.json"},"2":{"effective_level":"attested","input_group_references":[],"model_checks":[{"id":"subject_identity_complete","reason_code":"joined_model_check","result":"pass"},{"id":"content_digest_verified","reason_code":"joined_model_check","result":"pass"},{"id":"producer_run_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"commit_matches_run","reason_code":"joined_model_check","result":"pass"},{"id":"artifact_belongs_to_run","reason_code":"joined_model_check","result":"pass"},{"id":"baseline_ref_resolved","reason_code":"joined_model_check","result":"pass"},{"id":"freshness_evaluated","reason_code":"joined_model_check","result":"pass"},{"id":"replay_key_unique","reason_code":"joined_model_check","result":"pass"},{"id":"custody_recorded","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_signature_valid","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_issuer_trusted","reason_code":"joined_model_check","result":"pass"},{"id":"attestation_subject_matches","reason_code":"joined_model_check","result":"pass"}],"proof_diagnostics":[{"current_policy_checks":[],"job_id":"job_ce61dd4e62a5464749c1b27a842784e9","proof_id":"proof_ce61dd4e62a5464749c1b27a842784e97c675b079982de8f60a1e64a64af8fec","recorded_checks":[{"id":"legacy.trust_root_known","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_signature_valid","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_subject_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.attestation_context_matches","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.unsigned_time_plausible","reason_code":"recorded_legacy_check","result":"pass"},{"id":"legacy.root_eligible_at_observed_and_current_time","reason_code":"recorded_legacy_check","result":"pass"}],"scope":"legacy_statement_only"},{"current_policy_checks":[{"id":"current.authority_known","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_scope","reason_code":"current_producer_policy","result":"pass"},{"id":"current.authority_valid_at_capture_and_verification","reason_code":"current_producer_policy","result":"pass"},{"id":"current.record_admissible","reason_code":"current_producer_policy","result":"pass"},{"id":"current.same_verified_public_key","reason_code":"current_producer_policy","result":"pass"},{"id":"current.current_action_not_before_record","reason_code":"current_producer_policy","result":"pass"}],"job_id":"job_2683a3a32cd51cc3f30075cf6fcb8c5b","proof_id":"proof_2683a3a32cd51cc3f30075cf6fcb8c5b5752c611ce0d73e2d8db6e407642368c","recorded_checks":[{"id":"producer.signature_valid","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.context_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.subject_matches","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.job_association","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.tested_checkout_consistent","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_known","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_scope","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.authority_valid_at_capture_and_verification","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.independent_capture_time","reason_code":"recorded_producer_check","result":"pass"},{"id":"producer.issued_time_plausible","reason_code":"recorded_producer_check","result":"pass"}],"scope":"direct_subject"}],"proof_ids":["proof_ce61dd4e62a5464749c1b27a842784e97c675b079982de8f60a1e64a64af8fec","proof_2683a3a32cd51cc3f30075cf6fcb8c5b5752c611ce0d73e2d8db6e407642368c"],"proof_job_ids":["job_ce61dd4e62a5464749c1b27a842784e9","job_2683a3a32cd51cc3f30075cf6fcb8c5b"],"replay":{"base_check_result":"not_evaluated","check":{"id":"replay_key_unique","reason_code":"ci_groups_no_conflict","result":"pass"},"ci_group_references":["grp_1111111111111111111111111111111111111111111111111111111111111111","grp_2222222222222222222222222222222222222222222222222222222222222222"]},"role":"measured:image-world-model-chat/vulnerabilities.json"}}; const roles: [string,number][]=[["measured:image-ha-sync/archive.execution.json",4],["measured:image-ha-sync/build.execution.json",1],["measured:image-ha-sync/image-metadata.json",1],["measured:image-ha-sync/image.tar",2],["measured:image-ha-sync/manifest.json",1],["measured:image-ha-sync/sbom.cyclonedx.json",2],["measured:image-ha-sync/sbom.execution.json",4],["measured:image-ha-sync/subject.json",4],["measured:image-ha-sync/trivy-version.execution.json",4],["measured:image-ha-sync/trivy-version.log",4],["measured:image-ha-sync/vulnerabilities.execution.json",4],["measured:image-ha-sync/vulnerabilities.json",2],["measured:image-neo4j/archive.execution.json",4],["measured:image-neo4j/build.execution.json",1],["measured:image-neo4j/image-metadata.json",1],["measured:image-neo4j/image.tar",2],["measured:image-neo4j/manifest.json",1],["measured:image-neo4j/sbom.cyclonedx.json",2],["measured:image-neo4j/sbom.execution.json",4],["measured:image-neo4j/subject.json",4],["measured:image-neo4j/trivy-version.execution.json",4],["measured:image-neo4j/trivy-version.log",4],["measured:image-neo4j/vulnerabilities.execution.json",4],["measured:image-neo4j/vulnerabilities.json",2],["measured:image-query-api/archive.execution.json",4],["measured:image-query-api/build.execution.json",1],["measured:image-query-api/image-metadata.json",1],["measured:image-query-api/image.tar",2],["measured:image-query-api/manifest.json",1],["measured:image-query-api/sbom.cyclonedx.json",2],["measured:image-query-api/sbom.execution.json",4],["measured:image-query-api/subject.json",4],["measured:image-query-api/trivy-version.execution.json",4],["measured:image-query-api/trivy-version.log",4],["measured:image-query-api/vulnerabilities.execution.json",4],["measured:image-query-api/vulnerabilities.json",2],["measured:image-semantic-enrichment/archive.execution.json",4],["measured:image-semantic-enrichment/build.execution.json",1],["measured:image-semantic-enrichment/image-metadata.json",1],["measured:image-semantic-enrichment/image.tar",2],["measured:image-semantic-enrichment/manifest.json",1],["measured:image-semantic-enrichment/sbom.cyclonedx.json",2],["measured:image-semantic-enrichment/sbom.execution.json",4],["measured:image-semantic-enrichment/subject.json",4],["measured:image-semantic-enrichment/trivy-version.execution.json",4],["measured:image-semantic-enrichment/trivy-version.log",4],["measured:image-semantic-enrichment/vulnerabilities.execution.json",4],["measured:image-semantic-enrichment/vulnerabilities.json",2],["measured:image-world-model-chat/archive.execution.json",4],["measured:image-world-model-chat/build.execution.json",1],["measured:image-world-model-chat/image-metadata.json",1],["measured:image-world-model-chat/image.tar",2],["measured:image-world-model-chat/manifest.json",1],["measured:image-world-model-chat/sbom.cyclonedx.json",2],["measured:image-world-model-chat/sbom.execution.json",4],["measured:image-world-model-chat/subject.json",4],["measured:image-world-model-chat/trivy-version.execution.json",4],["measured:image-world-model-chat/trivy-version.log",4],["measured:image-world-model-chat/vulnerabilities.execution.json",4],["measured:image-world-model-chat/vulnerabilities.json",2],["measured:platform/commit.json",1],["measured:platform/environments.json",1],["measured:platform/manifest.json",1],["measured:platform/protection.json",1],["measured:platform/pulls.json",1],["measured:platform/rules.json",1],["measured:platform/ruleset-details.json",1],["measured:platform/rulesets.json",1],["measured:platform/run.json",1],["measured:report/l1-coverage.json",1],["measured:report/typed-evidence-manifest.json",1],["measured:repository/quality/traceability.json",1],["measured:runtime/deployment.json",1],["measured:runtime/junit.xml",1],["measured:runtime/manifest.json",1],["measured:runtime/neo4j.log",1],["measured:runtime/query-api.log",1],["measured:runtime/runtime-tests.execution.json",1],["measured:source/bandit.execution.json",1],["measured:source/bandit.json",1],["measured:source/dependency-audit.execution.json",1],["measured:source/dependency-audit.json",1],["measured:source/dependency-files/application.in",1],["measured:source/dependency-files/application.lock",1],["measured:source/dependency-files/ci.in",1],["measured:source/dependency-files/ci.lock",1],["measured:source/dependency-files/ha-sync.in",1],["measured:source/dependency-files/ha-sync.lock",1],["measured:source/dependency-files/query-api.in",1],["measured:source/dependency-files/query-api.lock",1],["measured:source/dependency-files/semantic-enrichment.in",1],["measured:source/dependency-files/semantic-enrichment.lock",1],["measured:source/dependency-files/world-model-chat.in",1],["measured:source/dependency-files/world-model-chat.lock",1],["measured:source/dependency-locks.json",1],["measured:source/dependency-sbom-application.cyclonedx.json",1],["measured:source/dependency-sbom-application.execution.json",1],["measured:source/dependency-sbom-ci.cyclonedx.json",1],["measured:source/dependency-sbom-ci.execution.json",1],["measured:source/installed-tools.log",1],["measured:source/junit.xml",1],["measured:source/manifest.json",1],["measured:source/ruff.execution.json",1],["measured:source/ruff.json",1],["measured:source/tests.execution.json",1],["SHA256SUMS",1],["capabilities.json",1],["checks.txt",1],["compose",1],["deployment-approval.json",1],["deployment-receipt.json",1],["health-after-api-restart.json",1],["health-after-recovery.json",1],["health-during-db-outage.json",1],["health.json",1],["neo4j.log",1],["query-api.log",1],["simulation-readiness.json",1],["what-if-zigbee.json",1]]; value.roles=roles.map(([role,count])=>({...structuredClone(prototypes[count]),role}));return value; }

test('v11 bounded complete history rows preserve conflict pairs, repository context and separate projection dimensions', async () => {
  const {validateNativeManualJoinedHistory}=await import('../src/runtime-types.ts');
  const page:any=joinedHistoryFixture(), linked=linked2CapacityFixture(), entry=page.entries[0];
  entry.recorded_projection.linked_assurance=linked;entry.recorded_projection.technical_summary=linked.technical_summary;entry.recorded_projection.evidence_trust=linked.evidence_trust;
  page.entries=Array.from({length:10},(_,i)=>({...structuredClone(entry),record_reference:{...entry.record_reference,id:(i+1).toString(16).padStart(32,'0')}}));
  assert.ok(Buffer.byteLength(JSON.stringify(page))<5*1024*1024);assert.deepEqual(validateNativeManualJoinedHistory(page,repo),page);
  const tooLarge=structuredClone(page);tooLarge.entries.push({...structuredClone(entry),record_reference:{...entry.record_reference,id:'e'.repeat(32)}});
  assert.ok(Buffer.byteLength(JSON.stringify(tooLarge))>5*1024*1024);assert.throws(()=>validateNativeManualJoinedHistory(tooLarge,repo));
  page.entries=[entry,{...structuredClone(entry),entry_kind:'conflict',conflict_reference:{...entry.record_reference,id:'d'.repeat(32)}}];assert.deepEqual(validateNativeManualJoinedHistory(page,repo),page);
  for(const change of [(p:any)=>p.entries.push(structuredClone(p.entries[1])),(p:any)=>p.entries[1].conflict_reference.id=p.entries[1].record_reference.id,(p:any)=>p.entries[0].recorded_projection.evidence_trust='unverified',(p:any)=>p.entries[0].recorded_projection.linked_assurance.roles[0].proof_diagnostics[0].foreign_actor='private',(p:any)=>p.repository_id='repo_'+'d'.repeat(128)]) {const bad=structuredClone(page);change(bad);assert.throws(()=>validateNativeManualJoinedHistory(bad,repo));}
});


test('UI12 historical policy-check labels do not imply live authority revalidation', async () => withDom(async ({React,act,root,document,load})=>{
  const {validateLinkedAssurance}=await load('/src/runtime-types.ts');
  const {LinkedAssuranceView}=await load('/src/RuntimeView.tsx');
  const value=linked2Fixture();
  await act(async()=>root.render(React.createElement(LinkedAssuranceView,{value:validateLinkedAssurance(value)})));
  const proofs=value.roles.flatMap((role:any)=>role.proof_diagnostics);
  assert.equal(document.querySelectorAll('table[aria-label^="Policy-Prüfungen bei dieser Bewertung "]').length,proofs.length);
  assert.equal(document.querySelectorAll('table[aria-label^="Aktuelle Prüfungen "]').length,0);
  assert.equal(document.querySelectorAll('table[aria-label^="Policy-Prüfungen bei dieser Bewertung "] tbody tr').length,proofs.reduce((n:number,p:any)=>n+p.current_policy_checks.length,0));
  assert.match(document.body.textContent,/Diese Ansicht prüft die heutige Producer-Autorität nicht erneut/);
  assert.match(document.body.textContent,/Keine Producer-Policy-Prüfung bei dieser Bewertung aufgezeichnet/);
  assert.doesNotMatch(document.body.textContent,/Keine aktuelle Producer-Policy-Prüfung/);
}));

// SYNTHETIC transport fixture. Signing and durable receipt validation belong
// to the worker. The UI checks that each returned selector is the chosen one.
async function runFixture() {
  const { nativeCanonicalJson, nativeSha512 } = await import('../src/native-report-bytes.ts');
  const digest = (v: unknown) => nativeSha512(new TextEncoder().encode(nativeCanonicalJson(v)));
  const revision = 'b'.repeat(40), scan = '1'.repeat(32), subject = '2'.repeat(32);
  const ci = reference(1);
  const source = reference(2, { kind: 'capture_scm_source', profile: 'scm-source-capture-v1',
    selector: { commit: revision, path: 'input.json', original_reference: { profile: 'axiom-original-stream-v1', id: '2'.repeat(32) } } });
  const proofId = 'proof_' + 'c'.repeat(64);
  const proof = reference(3, { kind: 'verify_assurance_proof', profile: 'native-producer-context-proof-v1',
    selector: { proof_id: proofId, profile: 'native-producer-context-proof-v1', subject_kind: 'vulnerability_scan_report', service: null,
      run_facts_job_id: ci.job_id, source_job_id: source.job_id, subject: { profile: 'axiom-evidence-v1', id: scan },
      attestation: { profile: 'axiom-evidence-v1', id: '3'.repeat(32) } } });
  const identity = { id: repo, native_id: '9', instance: 'https://github.com', path: 'example/project', provider: 'github' };
  const acquired = { ci: { ...identity, run_id: 'synthetic-run', attempt: 1, revision: firstSource.revision, revision_role: 'source' },
    binding: { run_revision: 'provider_observed' } };
  const context = { repository: identity, revision, receipts: { scan: { evidence_id: scan }, subject: { evidence_id: subject } },
    acquisitions: { scan: acquired, subject: structuredClone(acquired) } };
  const binding = { repository_id: repo, revision, profile: 'vulnerability-scan-v1', context_digest: await digest(context) };
  const payload = { profile: joinedProfiles.standalone, revision, domain_binding: binding, run_facts_job_id: ci.job_id,
    source_job_id: source.job_id, scan_evidence_id: scan, subject_evidence_id: subject, producer_context_jobs: { scan: proof.job_id }, proof_jobs: {} };
  const plan = { kind: 'verify_evidence', repository_id: repo, payload };
  const linked = { roles: [{ role: 'scan', proof_ids: [proofId], proof_job_ids: [proof.job_id],
    proof_diagnostics: [{ job_id: proof.job_id, proof_id: proofId, scope: 'direct_subject' }] },
    { role: 'subject', proof_ids: [], proof_job_ids: [], proof_diagnostics: [] }] };
  const typed = { profile: payload.profile, revision_provenance: 'declared_tested_revision', binding, revision,
    repository: identity, receipt_context: context, linked_assurance: linked };
  const job = { ...plan, id: reference(4).job_id, state: 'succeeded', plan_digest: await digest(plan), result: { verification: { typed_result: typed } } };
  return { job, linked, ci, source, proof, context, async reseal() { binding.context_digest = await digest(context); job.plan_digest = await digest(plan); } };
}

test('standalone run joins only matching selectors, receipts and proof parents', async () => {
  const { runtimeApi } = await import('../src/runtime-api.ts');
  const { readAssuranceRun } = await import('../src/assurance-run.ts');
  const saved = runtimeApi.assuranceReference;
  const read = async (x: any) => {
    runtimeApi.assuranceReference = async (_repo, _id, kind) => ({ capture_ci_facts: x.ci,
      capture_scm_source: x.source, verify_assurance_proof: x.proof } as any)[kind];
    return readAssuranceRun(x.job, repo, x.linked, new AbortController().signal);
  };
  try {
    assert.deepEqual(await read(await runFixture()), { run: 'synthetic-run', attempt: 1, source: firstSource.revision, checkout: 'b'.repeat(40) });
    for (const change of [
      (f: any) => f.ci.job_id = reference(9).job_id, (f: any) => f.ci.repository_id = 'foreign',
      (f: any) => f.ci.selector.attempt++, (f: any) => f.ci.selector.revision = 'f'.repeat(40),
      (f: any) => f.source.selector.commit = firstSource.revision, (f: any) => f.proof.selector.source_job_id = reference(7).job_id,
      (f: any) => f.proof.selector.proof_id = 'proof_' + 'b'.repeat(64), (f: any) => f.proof.selector.subject.id = '4'.repeat(32),
      (f: any) => f.context.acquisitions.subject.ci.run_id = 'other', (f: any) => f.context.acquisitions.scan.ci.revision_role = 'unknown',
      (f: any) => f.context.receipts.scan.evidence_id = '5'.repeat(32), (f: any) => delete f.job.payload.source_job_id,
    ]) {
      const fixture = await runFixture(); change(fixture); await fixture.reseal();
      await assert.rejects(read(fixture));
    }
    const altered = await runFixture(); altered.job.plan_digest = 'f'.repeat(128);
    await assert.rejects(read(altered));
  } finally { runtimeApi.assuranceReference = saved; }
});

test('run details are opt-in, discard late selections and close on access loss', async () => withDom(async ({ React, act, root, document, load, click, wait }) => {
  const { AssuranceRun } = await load('/src/AssuranceRun.tsx');
  const { runtimeApi, RuntimeApiError } = await load('/src/runtime-api.ts');
  const fixture = await runFixture(), original = runtimeApi.assuranceReference;
  let denied = 0, calls = 0, status = 200, release!: () => void;
  const delayed = new Promise<void>(resolve => { release = resolve; });
  const scope = { isCurrent: () => true, unauthorized: () => denied++ };
  const render = (id: string, owner = scope) => act(async () => root.render(React.createElement(AssuranceRun,
    { repository: repo, job: { ...fixture.job, id }, linked: fixture.linked, scope: owner })));
  const open = () => click('Gespeicherter CI-Lauf', 'CI-Lauf und Checkout anzeigen');
  const close = () => click('Gespeicherter CI-Lauf', 'Laufdetails schließen');
  try {
    runtimeApi.assuranceReference = async (_repo: string, id: string) => {
      calls++;
      if (calls === 1) await delayed;
      if (status !== 200) throw new RuntimeApiError(status, 'PRIVATE-FAILURE');
      return [fixture.ci, fixture.source, fixture.proof].find(row => row.job_id === id);
    };
    await render(fixture.job.id); assert.equal(calls, 0);
    await open(); await wait(() => calls >= 2);
    await render(reference(5).job_id); await act(async () => release());
    assert.doesNotMatch(document.body.textContent, /synthetic-run/);
    await open(); await wait(() => document.body.textContent.includes('synthetic-run'));
    assert.equal(document.querySelectorAll('dd').length, 2);
    await render(reference(5).job_id, { ...scope });
    assert.doesNotMatch(document.body.textContent, /synthetic-run/);
    for (status of [403, 401]) {
      await open(); await wait(() => document.body.textContent.includes('Laufdetails nicht verfügbar'));
      assert.doesNotMatch(document.body.textContent, /synthetic-run|PRIVATE-FAILURE/);
      await close();
    }
    assert.equal(denied, 1);
  } finally { runtimeApi.assuranceReference = original; }
}));

test('RuntimeView keeps open history and isolates receipts on every repository change commit', async () => withDom(async ({ React, act, root, document, load, select, wait }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx');
  const first = 'repo_' + '1'.repeat(128), second = 'repo_' + '2'.repeat(128);
  const job = { id: 'job_' + 'a'.repeat(32), kind: 'intake_evidence', state: 'succeeded', repository_id: first };
  const receipt = { id: 'c'.repeat(32), repository_id: first, metadata: { name: 'SYNTHETIC-FIRST-RECEIPT' } };
  const session = { subject: 'synthetic-reader', service_identity: false, csrf: 'synthetic',
    repository_roles: { [first]: ['viewer'], [second]: ['viewer'] } };
  const commits: string[] = [];
  let respond!: (response: Response) => void;
  const delayed = new Promise<Response>(resolve => { respond = resolve; });
  globalThis.fetch = async input => {
    const path = new URL(String(input), 'https://control.example').pathname;
    if (path.endsWith('/session')) return Response.json(session);
    if (path.endsWith('/repositories')) return Response.json({ repositories: [first, second].map((id, i) =>
      ({ id, provider: 'github', path: 'example/' + i })) });
    if (path.endsWith('/jobs')) return Response.json({ jobs: [job] });
    if (path.endsWith('/evidence')) return path.includes(second) ? delayed : Response.json({ evidence: [receipt] });
    if (path.endsWith('/jobs/' + job.id + '/events')) return Response.json({ events: [{ actor: 'SYNTHETIC-FIRST-HISTORY' }] });
    throw new Error('Unexpected synthetic route ' + path);
  };
  const onRender = () => {
    const field = [...document.querySelectorAll('label')].find(label => label.textContent.startsWith('Repository'))?.querySelector('select');
    if (field?.value === second) commits.push(document.body.textContent);
  };
  await act(async () => root.render(React.createElement(React.Profiler, { id: 'repositories', onRender }, React.createElement(RuntimeView))));
  await wait(() => document.body.textContent.includes(receipt.id));
  const evidence = [...document.querySelectorAll('summary')].find(item => item.textContent === receipt.id);
  const history = [...document.querySelectorAll('button')].find(button => button.textContent === 'Verlauf öffnen');
  assert.ok(evidence && history);
  await act(async () => { evidence.click(); history.click(); });
  const retained = document.body.textContent.includes('SYNTHETIC-FIRST-HISTORY');
  await select('Repository', second);
  assert.ok(commits.length);
  const before = commits.filter(body => /SYNTHETIC-FIRST/.test(body)).length;
  await act(async () => respond(Response.json({ evidence: [receipt, { id: 'd'.repeat(32), repository_id: second }] })));
  await wait(() => document.body.textContent.includes('d'.repeat(32)));
  assert.deepEqual({ retained, before, after: commits.some(body => /SYNTHETIC-FIRST/.test(body)) },
    { retained: true, before: 0, after: false });
}));

test('RuntimeView clears receipts and history when the next repository fails or has no read role', async () => withDom(async ({ React, act, root, document, load, select, wait }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx');
  const [first, second, forbidden, empty] = ['a', 'b', 'c', 'd'].map(value => 'repo_' + value.repeat(128));
  const job = { id: 'job_' + 'e'.repeat(32), kind: 'intake_evidence', state: 'succeeded', repository_id: first };
  const id = 'f'.repeat(32);
  let forbiddenReads = 0, emptyReads = 0;
  globalThis.fetch = async input => {
    const path = new URL(String(input), 'https://control.example').pathname;
    if (path.endsWith('/session')) return Response.json({ subject: 'synthetic', service_identity: false, csrf: 'test',
      repository_roles: { [first]: ['viewer'], [second]: ['reviewer'], [empty]: ['operator'] } });
    if (path.endsWith('/repositories')) return Response.json({ repositories: [first, second, forbidden, empty].map((key, i) =>
      ({ id: key, provider: 'github', path: 'example/' + i })) });
    if (path.endsWith('/jobs/' + job.id + '/events')) return Response.json({ events: [{ actor: 'SYNTHETIC-EVENT' }] });
    if (path.endsWith('/evidence') || path.endsWith('/jobs')) {
      if (path.includes(forbidden)) forbiddenReads++;
      if (path.includes(second)) return Response.json({}, { status: 403 });
      if (path.includes(empty)) emptyReads++;
      return Response.json(path.endsWith('/jobs') ? { jobs: path.includes(first) ? [job] : [] }
        : { evidence: path.includes(first) ? [{ id, repository_id: first }] : [] });
    }
    throw new Error('Unexpected synthetic route ' + path);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await wait(() => document.body.textContent.includes(id));
  const button = [...document.querySelectorAll('button')].find(item => item.textContent === 'Verlauf öffnen');
  assert.ok(button);
  await act(async () => button.click());
  assert.match(document.body.textContent, /SYNTHETIC-EVENT/);
  await select('Repository', second);
  await wait(() => document.body.textContent.includes('fehlt die Berechtigung'));
  for (const target of [second, forbidden, empty]) {
    if (target !== second) await select('Repository', target);
    assert.ok(!document.body.textContent.includes(id) && !document.body.textContent.includes(job.id));
    assert.doesNotMatch(document.body.textContent, /SYNTHETIC-EVENT/);
  }
  assert.equal(forbiddenReads, 0);
  assert.ok(emptyReads >= 2);
  assert.match(document.body.textContent, /Keine Evidenz erfasst/);
}));

for (const change of ['repository', 'session']) test('RuntimeView drops staged upload choices and the upload key on ' + change + ' change', async () => withDom(async ({ React, act, root, dom, document, load, select, wait }) => {
  const { RuntimeView } = await load('/src/RuntimeView.tsx');
  const [first, second, reader] = ['a', 'b', 'c'].map(value => 'repo_' + value.repeat(128));
  const actions: string[] = [];
  let csrf = 'first-session';
  globalThis.fetch = async (input, init) => {
    const path = new URL(String(input), 'https://control.example').pathname;
    if (init?.method === 'POST') actions.push(path);
    if (path.endsWith('/session')) return Response.json({ subject: 'synthetic', service_identity: false, csrf,
      repository_roles: { [first]: ['operator'], [second]: ['operator'], [reader]: ['viewer'] } });
    if (path.endsWith('/repositories')) return Response.json({ repositories: [first, second, reader].map((id, i) =>
      ({ id, provider: 'github', path: 'example/' + i })) });
    if (path.endsWith('/jobs')) return Response.json({ jobs: [] });
    if (path.endsWith('/evidence')) return Response.json({ evidence: [] });
    if (path.endsWith('/' + first + '/originals/stages/recover')) {
      if (change === 'session') csrf = 'second-session';
      return Response.json({ staged_inputs: [{ staged_id: 'synthetic-upload-A', size_bytes: 12 }] });
    }
    throw new Error('Unexpected synthetic route ' + path);
  };
  await act(async () => root.render(React.createElement(RuntimeView)));
  await wait(() => document.body.textContent.includes('Auftrag vorbereiten'));
  await select('Vorgang', 'import_original');
  const input = (label: string) => [...document.querySelectorAll('label')].find(item => item.textContent.startsWith(label))?.querySelector('input');
  const key = input('Uploadkennung');
  await act(async () => {
    Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(key, 'synthetic-key-A');
    key.dispatchEvent(new dom.window.Event('input', { bubbles: true }));
    input('Gespeicherten Upload fortsetzen').click();
  });
  const button = [...document.querySelectorAll('button')].find(item => item.textContent === 'Upload suchen');
  await act(async () => button.click());
  if (change === 'repository') {
    await wait(() => document.body.textContent.includes('synthetic-upload-A'));
    await select('Repository', second);
  } else {
    await wait(() => !input('Uploadkennung'));
    assert.equal(csrf, 'second-session');
  }
  await select('Vorgang', 'import_original');
  assert.equal(input('Uploadkennung').value, '');
  assert.equal(input('Gespeicherten Upload fortsetzen').checked, false);
  await act(async () => input('Gespeicherten Upload fortsetzen').click());
  assert.doesNotMatch(document.body.textContent, /synthetic-upload-A/);
  assert.deepEqual(actions, ['/api/runtime/v1/repositories/' + first + '/originals/stages/recover']);
}));

test('linked measurements bind the measured run, SCM receipt and original provider observation, never the baseline', async () => {
  const { syntheticMeasuredRun } = await import('./measured-run-fixture.ts');
  const { readAssuranceRun } = await import('../src/assurance-run.ts');
  const { validateLinkedAssurance } = await import('../src/runtime-types.ts');
  const { runtimeApi } = await import('../src/runtime-api.ts');
  const saved = runtimeApi.assuranceReference;
  const calls: string[] = [];
  const read = async (x: any) => {
    runtimeApi.assuranceReference = async (_repo, id) => {
      calls.push(id);
      return id === x.ci.job_id ? x.ci : x.source;
    };
    return readAssuranceRun(x.job, x.job.repository_id, validateLinkedAssurance(x.linked) as any, new AbortController().signal);
  };
  try {
    const x = await syntheticMeasuredRun();
    assert.deepEqual(await read(x), { producer: x.base.repository.path, run: '42', attempt: 2, source: x.run.commit, checkout: x.run.commit });
    assert.deepEqual(calls, [x.ci.job_id, x.source.job_id]);
    for (const change of [
      (f: any) => f.ci.selector.run_id = '43', (f: any) => f.ci.selector.attempt++,
      (f: any) => f.ci.repository_id = 'foreign', (f: any) => f.ci.selector.revision = 'b'.repeat(40),
      (f: any) => f.source.selector.commit = 'b'.repeat(40), (f: any) => f.source.selector.path = 'wrong',
      (f: any) => f.source.selector.original_reference.id = '0'.repeat(32),
      (f: any) => f.job.payload.baseline_run_facts_job_id = f.ci.job_id,
      (f: any) => f.originals['platform/run.json'].custody.ci.attempt++,
      (f: any) => f.originals['platform/run.json'].custody.ci.native_id = '4',
      (f: any) => f.originals['repository/quality/traceability.json'].custody.job_id = f.ci.job_id,
      (f: any) => f.base.repository.path = 'other/repository', (f: any) => f.run.branch = 'other',
      (f: any) => f.job.payload.originals['platform/run.json'].id = '0'.repeat(32),
    ]) {
      const fixture = await syntheticMeasuredRun(); change(fixture); await fixture.reseal();
      await assert.rejects(read(fixture));
    }
    const tampered = await syntheticMeasuredRun();
    tampered.job.result.assessment_content_digest.value = 'f'.repeat(128);
    await assert.rejects(read(tampered));
    delete (x.job.payload as any).run_facts_job_id;
    await assert.rejects(read(x));
  } finally { runtimeApi.assuranceReference = saved; }
});
