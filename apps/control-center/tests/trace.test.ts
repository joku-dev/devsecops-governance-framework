import assert from 'node:assert/strict';
import test from 'node:test';
import { resolve } from 'node:path';
import { JSDOM } from 'jsdom';
import { createServer } from 'vite';
import { lineageFixture } from './lineage-fixture.ts';
import { controlResponseFixture } from './contract-fixtures.ts';

// SYNTHETIC. Render the original protected receipt path and the separate public control.
// No credentials, real provider calls, operational decisions or browser acceptance.
test('bound trace navigation and independent control evidence', async t => {
  const dom = new JSDOM('<div id="root"></div>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  const { window } = dom;
  const { document } = window;
  const saved = new Map<string, PropertyDescriptor | undefined>();
  const expose = (key: string, value: unknown) => {
    saved.set(key, Object.getOwnPropertyDescriptor(globalThis, key));
    Object.defineProperty(globalThis, key, { value, writable: true, configurable: true });
  };
  const fetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = fetch;
    window.close();
    for (const [key, descriptor] of saved) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else Reflect.deleteProperty(globalThis, key);
    }
  });
  for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Node', 'Element', 'getComputedStyle'] as const) {
    expose(key, window[key]);
  }
  expose('IS_REACT_ACT_ENVIRONMENT', true);
  expose('requestAnimationFrame', window.requestAnimationFrame.bind(window));
  expose('cancelAnimationFrame', window.cancelAnimationFrame.bind(window));
  expose('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  window.HTMLElement.prototype.scrollIntoView = () => {};
  window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} } as MediaQueryList);

  const vite = await createServer({ root: resolve(import.meta.dirname, '..'), optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  t.after(() => vite.close());
  const { act, createElement } = await import('react');
  const { createRoot } = await import('react-dom/client');
  const root = createRoot(document.querySelector('#root')!);
  const scope = { isCurrent: () => true };
  const wait = async (selector: string) => {
    for (let i = 0; i < 100 && !document.querySelector(selector); i++) {
      await act(async () => { await new Promise(resolve => setTimeout(resolve, 10)); });
    }
    assert.ok(document.querySelector(selector), selector);
  };

  try {
    await t.test('navigate one selected receipt without changing route or fetching again, then expose a gap', async () => {
      const { job, repository, response } = lineageFixture();
      const session = { repository_roles: { [repository]: ['viewer'] } };
      const { AssessmentLineage } = await vite.ssrLoadModule('/src/AssessmentLineage.tsx');
      let reads = 0;
      globalThis.fetch = async () => { reads++; return Response.json(response); };
      await act(async () => root.render(createElement(AssessmentLineage, { job, repository, session, scope })));
      assert.equal(reads, 0);
      await act(async () => document.querySelector('button')!.click());
      await wait('.runtime-lineage');
      const nav = document.querySelector('nav[aria-label="Nachweiskette"]');
      assert.ok(nav);
      const links = [...nav.querySelectorAll('a')];
      assert.equal(links.length, 5);
      const expected = ['SYNTHETIC-SOURCE', 'GRQ-000001@rev3', 'branch_protection', 'Nicht erfüllt', job.payload.evidence_id];
      for (const [i, link] of links.entries()) {
        await act(async () => link.click());
        assert.equal(document.activeElement?.id, link.hash.slice(1));
        assert.ok(document.activeElement?.textContent?.includes(expected[i]));
        if (i === 0) assert.ok(document.querySelector('details')?.open);
        await act(async () => document.activeElement?.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
        assert.equal(document.activeElement, link);
        assert.equal(window.location.hash, '#runtime');
      }
      const select = document.querySelector('select')!;
      await act(async () => { select.value = '1'; select.dispatchEvent(new window.Event('change', { bubbles: true })); });
      assert.equal(document.querySelectorAll('nav a').length, 2);
      assert.match(document.body.textContent!, /keine Zuordnung im Manifest/);
      assert.doesNotMatch(document.body.textContent!, /GRQ-000001|SYNTHETIC-SOURCE|branch_protection/);
      assert.equal(reads, 1);
    });

    await t.test('missing source metadata is explicit and a different baseline cannot show the old control', async () => {
      const { ControlView } = await vite.ssrLoadModule('/src/ControlView.tsx');
      const fixture = structuredClone(controlResponseFixture);
      const props = { repositoryId: fixture.repository_id, controlId: fixture.control.control_id, expected: fixture.assessment, scope };
      globalThis.fetch = async () => Response.json({ ...fixture, evidence_sources: [] });
      await act(async () => root.render(createElement(ControlView, { ...props, refresh: 0 })));
      await wait('.bound-evidence');
      assert.match(document.body.textContent!, /test\/junit.xml/);
      assert.match(document.body.textContent!, /Keine passend zugeordnete Assurance/);
      assert.equal(document.querySelector('.evidence-button'), null);
      globalThis.fetch = async () => Response.json({ ...fixture, assurance: {
        control_id: fixture.control.control_id, effective_level: 'integrity_verified', provenance: 'unverified', replay: 'fail',
      } });
      await act(async () => root.render(createElement(ControlView, { ...props, refresh: 1 })));
      await wait('.evidence-button');
      const dimensions = document.querySelector('.control-assurance')!;
      assert.match(dimensions.textContent!, /Integrität verifiziert/);
      assert.match(dimensions.textContent!, /ReplayFAIL/);
      assert.match(dimensions.textContent!, /Provenienzunverified/);
      assert.match(dimensions.textContent!, /AttestierungNicht erfasst/);
      await act(async () => document.querySelector<HTMLButtonElement>('.evidence-button')!.click());
      assert.ok(document.querySelector('.evidence-metadata')?.textContent?.includes(fixture.evidence_sources[0].sha256));
      for (const mismatch of [{ reference_baseline: 'other' }, { run: { ...fixture.assessment.run, attempt: 9 } },
        { run: { ...fixture.assessment.run, commit: '1'.repeat(40) } }]) {
        await act(async () => root.render(createElement(ControlView, { ...props, refresh: 1,
          expected: { ...fixture.assessment, ...mismatch } })));
        assert.match(document.body.textContent!, /Messstand hat sich/);
        assert.equal(document.querySelector('.control-detail'), null);
      }
    });
  } finally { await act(async () => root.unmount()); }
});
