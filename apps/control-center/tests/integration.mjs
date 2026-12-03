/**
 * React DOM + real public-snapshot API integration check.
 * Uses repository data, not the synthetic unit-test fixtures.
 * jsdom does not provide browser layout, rendering or accessibility certification.
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer as createNetServer } from 'node:net';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { createServer as createViteServer } from 'vite';

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repositoryRoot = resolve(appRoot, '../..');
const nativeFetch = globalThis.fetch;
let apiProcess;
let vite;
let reactRoot;
let dom;
let act;
let apiLog = '';

async function unusedPort() {
  const server = createNetServer();
  await new Promise((resolveReady, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolveReady); });
  const { port } = server.address();
  await new Promise(resolveClosed => server.close(resolveClosed));
  return port;
}

const delay = milliseconds => new Promise(resolveDelay => setTimeout(resolveDelay, milliseconds));

try {
  const port = await unusedPort();
  const origin = `http://127.0.0.1:${port}`;
  apiProcess = spawn(process.env.AXIOM_TEST_PYTHON || 'python', ['-m', 'uvicorn', 'axiom_control_center.app:create_app', '--factory', '--host', '127.0.0.1', '--port', String(port)], {
    cwd: repositoryRoot,
    env: { ...process.env, AXIOM_AUTH_MODE: 'public', PYTHONPATH: resolve(repositoryRoot, 'services/control-center-api') },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  apiProcess.stdout.on('data', chunk => { apiLog += chunk; });
  apiProcess.stderr.on('data', chunk => { apiLog += chunk; });
  let processError;
  apiProcess.once('error', error => { processError = error; });
  let ready = false;
  for (let attempt = 0; attempt < 80; attempt++) {
    if (processError) throw processError;
    if (apiProcess.exitCode !== null) throw new Error(`API exited: ${apiLog}`);
    try { ready = (await nativeFetch(`${origin}/api/v1/health`)).ok; } catch { /* startup */ }
    if (ready) break;
    await delay(100);
  }
  assert.ok(ready, `API did not start: ${apiLog}`);
  const listing = await (await nativeFetch(`${origin}/api/v1/repositories`)).json();
  const measuredRepo = listing.repositories.find(repository => repository.measured_l1);
  assert.ok(measuredRepo, 'Expected a real consumer with measured evidence');
  const path = `/api/v1/repositories/${measuredRepo.repository_id.split('/').map(encodeURIComponent).join('/')}`;
  const detail = await (await nativeFetch(origin + path)).json();
  const firstControl = detail.repository.measured_l1.controls.find(item => item.evidence_refs.length > 0);
  assert.ok(firstControl, 'Expected at least one real control with a stored evidence reference');
  const control = await (await nativeFetch(`${origin}${path}/controls/${encodeURIComponent(firstControl.control_id)}`)).json();

  dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: origin, pretendToBeVisual: true });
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
  const apiRequests = [];
  globalThis.fetch = async (input, init) => {
    const url = typeof input === 'string' ? new URL(input, origin) : input;
    assert.equal(new URL(String(url)).origin, origin, 'UI must not call an external service');
    assert.equal(init?.method || 'GET', 'GET', 'Slice must remain read-only');
    apiRequests.push(new URL(String(url)).pathname);
    return nativeFetch(url, init);
  };

  vite = await createViteServer({ root: appRoot, server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' });
  const { default: App } = await vite.ssrLoadModule('/src/App.tsx');
  const React = await import('react');
  act = React.act;
  const { createRoot } = await import('react-dom/client');
  reactRoot = createRoot(dom.window.document.getElementById('root'));
  await act(async () => { reactRoot.render(React.createElement(App)); });

  async function waitFor(predicate, message) {
    for (let attempt = 0; attempt < 100; attempt++) {
      if (predicate()) return;
      await act(async () => { await delay(40); });
    }
    throw new Error(`${message}\nDOM: ${document.body.textContent.slice(0, 3500)}`);
  }
  const click = async element => {
    assert.ok(element, 'Click target must exist');
    await act(async () => { element.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })); });
  };

  await waitFor(() => document.querySelector('#repository-title')?.textContent === measuredRepo.repository_id.split('/')[1], 'Repository did not render');
  assert.equal(document.querySelectorAll('.evaluation-card').length, 2);
  assert.ok(document.body.textContent.includes('Gespeicherte öffentliche Ergebnisse'));
  assert.ok(document.body.textContent.includes(detail.repository.official_results.devsecops.commit_id));

  await click([...document.querySelectorAll('[role="tab"]')].find(tab => tab.textContent === 'Gemessene L1-Controls'));
  await waitFor(() => document.querySelectorAll('.control-select').length === detail.repository.measured_l1.controls.length, 'Measured controls did not render');
  await click([...document.querySelectorAll('.control-select')].find(button => button.querySelector('.mono')?.textContent === firstControl.control_id));
  await waitFor(() => document.querySelector('#control-detail-title')?.textContent === firstControl.title, 'Bound control details did not render');
  assert.equal(document.activeElement?.id, 'control-detail-title');
  assert.ok(document.body.textContent.includes(control.assessment.run.id));
  assert.equal(document.querySelectorAll('.evidence-button').length, control.evidence_sources.length);
  await click(document.querySelector('.evidence-button'));
  await waitFor(() => document.querySelector('.evidence-metadata')?.textContent.includes(control.evidence_sources[0].sha256), 'Evidence hash did not render');
  assert.ok(apiRequests.includes(`${path}/controls/${firstControl.control_id}`));
  assert.ok(window.location.hash.includes(encodeURIComponent(firstControl.control_id)));

  await click([...document.querySelectorAll('button')].find(button => button.textContent === 'Detail schließen'));
  await waitFor(() => !document.querySelector('#control-detail-title'), 'Control detail did not close');
  await waitFor(() => document.activeElement?.classList.contains('control-select'), 'Focus did not return to the selected control');

  const withoutMeasurement = listing.repositories.find(repository => !repository.measured_l1);
  if (withoutMeasurement) {
    await click([...document.querySelectorAll('.repository-button')].find(button => button.querySelector('strong')?.textContent === withoutMeasurement.repository_id.split('/')[1]));
    await waitFor(() => document.querySelector('#repository-title')?.textContent === withoutMeasurement.repository_id.split('/')[1], 'Second repository did not load');
    await click([...document.querySelectorAll('[role="tab"]')].find(tab => tab.textContent === 'Gemessene L1-Controls'));
    await waitFor(() => document.body.textContent.includes('Keine gemessene L1-Bewertung erfasst'), 'Missing measurement was not identified');
  }

  console.log(JSON.stringify({ check: 'React DOM + real API (not a browser layout test)', repository: measuredRepo.repository_id, repositories: listing.repositories.length, controls: detail.repository.measured_l1.controls.length, measured_run: control.assessment.run.id, attempt: control.assessment.run.attempt, selected_control: firstControl.control_id, evidence_references: control.evidence_sources.length, read_only_requests: apiRequests.length, result: 'passed' }, null, 2));
} finally {
  if (reactRoot && act) await act(async () => reactRoot.unmount());
  if (vite) await vite.close();
  dom?.window.close();
  if (apiProcess && apiProcess.exitCode === null) {
    apiProcess.kill('SIGTERM');
    await Promise.race([new Promise(resolveExit => apiProcess.once('exit', resolveExit)), delay(3000)]);
    if (apiProcess.exitCode === null) apiProcess.kill('SIGKILL');
  }
}
