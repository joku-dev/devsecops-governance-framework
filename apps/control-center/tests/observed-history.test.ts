import test from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';
import { JSDOM } from 'jsdom';
import { resolve } from 'node:path';

// Synthetic protected DTOs only. No requests, tokens, real providers or running worker.
const timestamp = '2026-12-31T12:06:43.001230+00:00';
const job = {
  id: 'job_' + '1'.repeat(32), repository_id: 'repo_' + 'a'.repeat(128), kind: 'capture_ci_facts',
  state: 'failed', updated_at: timestamp, plan_digest: 'b'.repeat(128),
  payload: { run_id: '784', attempt: 3, revision: 'f'.repeat(40), private_extra: 'never-render-this' },
};
const event = (sequence: number, kind: string, data = {}) => ({ sequence, kind, timestamp, actor: 'Testperson', data });
const first = event(1, 'submitted', { plan_digest: job.plan_digest });

test('protected event history uses only the supplied record', async t => {
  const vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  t.after(() => vite.close());
  const { ObservedHistory } = await vite.ssrLoadModule('/src/ObservedHistory.tsx');
  function render(events: unknown, overrides = {}) {
    const html = renderToStaticMarkup(createElement(ObservedHistory, { job: { ...job, ...overrides }, events }));
    return new JSDOM(html).window.document;
  }

  await t.test('ordered disclosures keep repeats and timestamps, distinguish job state and preserve the original', () => {
    const events = [first, event(2, 'started'), event(3, 'lease_recovered', { state: 'queued' }),
      event(4, 'started'), event(5, 'failed', { error: 'SYNTHETIC_FAILURE' })];
    const doc = render(events);
    const entries = doc.querySelectorAll('ol li details');
    assert.equal(entries.length, 5);
    assert.equal(entries[1].querySelector('strong')!.textContent, entries[3].querySelector('strong')!.textContent);
    assert.equal(entries[4].querySelector('time')!.dateTime, timestamp);
    assert.match(entries[4].textContent!, /SYNTHETIC_FAILURE/);
    assert.match(doc.body.textContent!, /Ausführung fehlgeschlagen/);
    assert.match(doc.body.textContent!, /784/);
    assert.match(doc.body.textContent!, /Versuch.*3/);
    assert.match(doc.body.textContent!, /f{40}/);
    assert.doesNotMatch(doc.body.textContent!, /never-render-this/);
    assert.equal(doc.querySelectorAll('table tbody tr').length, 5);
    assert.deepEqual(JSON.parse(doc.querySelector('details.observed-original pre')?.textContent ?? 'null'), events);
    assert.equal(doc.querySelectorAll('form,button,a,progress').length, 0);
  });

  await t.test('the job snapshot stays separate from a missing observation or an unrelated receipt', () => {
    const pending = render([], { state: 'queued' });
    assert.match(pending.body.textContent!, /Wartend/);
    assert.match(pending.body.textContent!, /Keine Ereignisse beobachtet/);
    const intake = { kind: 'intake_evidence', state: 'succeeded', result: { id: 'TEST-RECEIPT', repository_id: job.repository_id } };
    assert.match(render([first], intake).body.textContent!, /TEST-RECEIPT/);
    assert.doesNotMatch(render([first], { ...intake, result: { ...intake.result, repository_id: 'other' } }).body.textContent!, /TEST-RECEIPT/);
  });

  await t.test('cancellation request, confirmed cancellation and unknown effects remain distinct', () => {
    const doc = render([first, event(2, 'cancellation_requested'), event(3, 'cancelled'), event(4, 'future_event')],
      { state: 'outcome_unknown' });
    assert.match(doc.body.textContent!, /Abbruch angefordert/);
    assert.match(doc.body.textContent!, /Abbruch bestätigt/);
    assert.match(doc.body.textContent!, /Ausgang ungewiss/);
    assert.match(doc.body.textContent!, /future_event/);
    assert.doesNotMatch(doc.body.textContent!, /PASS|Ausführung abgeschlossen/);
  });

  await t.test('empty, partial, duplicated, reordered or invalid records never generate process steps', () => {
    for (const events of [[], null, [null], [{ actor: 'Testperson' }], [first, first], [event(2, 'started'), first],
      [first, { ...event(2, 'succeeded'), timestamp: 'invalid' }], [first, event(3, 'succeeded')]]) {
      const doc = render(events);
      assert.equal(doc.querySelectorAll('ol li,table').length, 0);
      assert.match(doc.body.textContent!, /Keine Ereignisse beobachtet|unvollständig|nicht verfügbar/);
    }
    assert.match(render([{ actor: 'Testperson' }]).querySelector('pre')!.textContent!, /Testperson/);
  });

  await t.test('mismatched bindings cannot disclose details', () => {
    for (const value of [{ job_id: 'other' }, { repository_id: 'foreign' }, { data: { plan_digest: 'conflict' } }, { data: { repository_id: 'other' } }]) {
      const doc = render([{ ...first, actor: 'foreign-actor', ...value }]);
      assert.doesNotMatch(doc.body.textContent!, /foreign-actor|784/);
      assert.equal(doc.querySelectorAll('pre,ol,table').length, 0);
    }
  });
});
