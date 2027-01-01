import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { JSDOM } from 'jsdom';
import { createServer } from 'vite';
import { metaFixture, repositoryFixture } from './contract-fixtures.ts';
import { dateTime } from '../src/presentation.ts';
import type { RepositoryDetail } from '../src/types.ts';

test('repository overview keeps official, replay, measurement and API time separate', async t => {
  const vite = await createServer({
    root: fileURLToPath(new URL('../', import.meta.url)), server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom',
  });
  t.after(() => vite.close());
  const { Overview } = await vite.ssrLoadModule('/src/Overview.tsx');
  const render = (repository: RepositoryDetail) => JSDOM.fragment(renderToStaticMarkup(createElement(Overview, {
    repository, meta: metaFixture, onControls: () => assert.fail('Navigation requires user input'),
  })));

  const view = render(repositoryFixture);
  assert.equal(view.querySelector('#repository-title')?.textContent, 'test-repository');
  assert.match(view.textContent!, /test-owner/);
  assert.match(view.textContent!, /Öffentlicher Snapshot/);
  assert.match(view.textContent!, /Lesender Zugriff/);
  assert.ok(view.textContent!.includes('In die API geladen am ' + dateTime(metaFixture.loaded_at)));
  const official = view.querySelector('[aria-label="Offizielle Ergebnisse"]')!.textContent!;
  assert.match(official, /DevSecOps.*PASS.*Replay.*FAIL/);
  assert.match(official, /Architektur.*Nicht erfasst/);
  assert.ok(official.includes(dateTime(repositoryFixture.official_results.devsecops.generated_at)));
  const measured = view.querySelector('[aria-label="L1-Messung"]')!;
  assert.match(measured.textContent!, /report-only/);
  assert.ok(measured.textContent!.includes(dateTime(repositoryFixture.measured_l1.run.updated_at)));
  assert.match(measured.textContent!, /test-measured-run.*Versuch 2/);
  assert.doesNotMatch(measured.textContent!, /PASS/);
  assert.equal(measured.querySelector('button')!.getAttribute('type'), 'button');
  assert.equal(measured.querySelector('dd')?.textContent, '0');

  const empty = render({ ...repositoryFixture, official_results: { devsecops: null, architecture: null }, measured_l1: null });
  assert.equal(empty.querySelector('button'), null);
  assert.match(empty.textContent!, /Keine L1-Messung erfasst/);
  assert.doesNotMatch(empty.textContent!, /PASS|test-measured-run/);

  const partial = render({ ...repositoryFixture,
    measured_l1: { ...repositoryFixture.measured_l1, summary: { findings: -1, partial: 1 } },
  });
  assert.deepEqual([...partial.querySelectorAll('dd')].map(count => count.textContent),
    ['Nicht erfasst', 'Nicht erfasst', '1', 'Nicht erfasst']);
});
