import assert from 'node:assert/strict';
import test from 'node:test';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { packageUpdateProfile, validateUpdatePage, validateReplacement } from '../src/package-update-types.ts';
const update = 'a'.repeat(32), old = 'job_' + 'b'.repeat(32), fresh = 'job_' + 'c'.repeat(32), hash = 'd'.repeat(128);
type Mutable = Record<string, any>;
function page(): Mutable { return { profile: packageUpdateProfile, update_id: update, phase: 'admitted',
  pair: { source: { release_id: '1'.repeat(128) }, target: { release_id: '2'.repeat(128) } }, s0_digest: hash, s1_digest: hash,
  checkpoint: { content_digest: hash, context_digest: hash, size_bytes: 4096 }, restore: { checkpoint_digest: hash, s1_digest: hash, closure_digest: hash }, rollback_allowed: false, admitted: true,
  work: [{ job_id: old, kind: 'intake_evidence', state: 'queued', disposition: 'reprepare', reason_code: 'public_request_ready', dependencies: [] }], total_work_count: 1, next_cursor: null }; }

test('update status retains explicit package pair, restore binding and every work disposition', () => {
  const value = page(); assert.equal(validateUpdatePage(value), value);
  for (const disposition of ['retained_history', 'held_unknown', 'reprepare', 'fresh_capture', 'input_revision', 'restage_required', 'refused']) {
    const v = page(); v.work[0].disposition = disposition; assert.equal(validateUpdatePage(v).work[0].disposition, disposition);
  }
  assert.equal(validateReplacement({ update_id: update, old_job_id: old, new_job_id: fresh, state: 'awaiting_approval' }, update, old).new_job_id, fresh);
});
test('update reader refuses private payloads, trust promotion, mismatched restore and unbounded rows', () => {
  const changes: ((v: Mutable) => void)[] = [
    v => { v.private_key_path = 'PRIVATE_CANARY'; }, v => { v.rollback_allowed = true; }, v => { v.admitted = false; },
    v => { v.pair.target.release_id = v.pair.source.release_id; }, v => { v.restore.checkpoint_digest = 'e'.repeat(128); },
    v => { v.restore.s1_digest = 'f'.repeat(128); }, v => { v.checkpoint.size_bytes = 68719476705; },
    v => { v.work[0].payload = { secret: 'PRIVATE_CANARY' }; }, v => { v.work.push(v.work[0]); },
    v => { v.work[0].kind = 'custom_script'; }, v => { v.work[0].dependencies = [{ kind: 'job', id: old, profile: 'axiom-evidence-v1' }]; },
    v => { v.work[0].dependencies = [{ kind: 'original', id: 'a'.repeat(32) }]; }, v => { v.next_cursor = 'x'.repeat(2049); },
    v => { v.phase = 'blocked'; v.admitted = false; }, v => { v.phase = 'captured'; v.admitted = false; },
    v => { v.total_work_count = 10001; }, v => { v.work[0].new_job_id = old; },
  ];
  for (const [i, change] of changes.entries()) { const v = page(); change(v); assert.throws(() => validateUpdatePage(v), String(i)); }
  assert.throws(() => validateReplacement({ update_id: 'e'.repeat(32), old_job_id: old, new_job_id: fresh, state: 'queued' }, update, old));
});
test('update transport uses bounded no-store status and explicit CSRF and new request key for reprepare', async () => {
  const original = globalThis.fetch; const seen: any[] = [];
  try {
    globalThis.fetch = async (input, init) => { seen.push([String(input), init]); return Response.json(page()); };
    await runtimeApi.packageUpdateStatus('a+b/=', update);
    assert.equal(new URL(seen[0][0], 'https://control.example').searchParams.get('cursor'), 'a+b/=');
    assert.equal(seen[0][1].cache, 'no-store'); assert.equal(seen[0][1].credentials, 'same-origin');
    globalThis.fetch = async (input, init) => { seen.push([String(input), init]); return Response.json({ update_id: update, old_job_id: old, new_job_id: fresh, state: 'queued' }); };
    await runtimeApi.packageUpdateReprepare(update, old, 'new-key', 'csrf');
    assert.equal(seen[1][1].headers['Idempotency-Key'], 'new-key'); assert.equal(seen[1][1].headers['X-AXIOM-CSRF'], 'csrf');
    assert.deepEqual(JSON.parse(seen[1][1].body), { old_job_id: old });
    globalThis.fetch = async () => Response.json(page(), { headers: { 'Content-Length': String(256 * 1024 + 1) } });
    await assert.rejects(() => runtimeApi.packageUpdateStatus());
    globalThis.fetch = async () => Response.json({ detail: { code: 'login_required', private: 'PRIVATE_CANARY' } }, { status: 401 });
    await assert.rejects(() => runtimeApi.packageUpdateStatus(), (e: unknown) => e instanceof RuntimeApiError && e.status === 401 && !e.message.includes('PRIVATE_CANARY'));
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

test('mounted update panel prepares one new job and ignores old-session200 and401 after remount', async () => withDom(async ({ dom, React, act, root, document, load, wait, click }) => {
  const { PackageUpdateView } = await load('/src/PackageUpdateView.tsx');
  let unauthorized = 0;
  const scope = { isCurrent: () => true, unauthorized: () => { unauthorized++; } };
  const session = { subject: 'operator', service_identity: false, csrf: 'session-one', repository_roles: {} };
  const render = (csrf: string) => act(async () => root.render(React.createElement(PackageUpdateView, { session: { ...session, csrf }, scope })));
  const seen: any[] = [];
  const shown = page(); shown.work[0].kind = 'assess_measured'; shown.work[0].dependencies = [{ kind: 'job', id: old }, { kind: 'job', id: old }];
  globalThis.fetch = async (input, init) => { seen.push([String(input), init]); return String(input).includes('/reprepare') ? Response.json({ update_id: update, old_job_id: old, new_job_id: fresh, state: 'queued' }) : Response.json(shown); };
  await render('session-one'); await click('Paketwechsel prüfen'); await wait(() => document.body.textContent!.includes(old));
  const references = document.querySelectorAll('input'); assert.equal(references.length, 1);
  await act(async () => { Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value')!.set!.call(references[0], fresh); references[0].dispatchEvent(new dom.window.Event('input', { bubbles: true })); });
  await click('Als neuen Auftrag vorbereiten'); await wait(() => document.body.textContent!.includes(fresh));
  assert.equal(seen.filter(row => row[0].includes('/reprepare')).length, 1);
  const prepared = seen.find(row => row[0].includes('/reprepare'))[1];
  assert.equal(prepared.headers['X-AXIOM-CSRF'], 'session-one');
  assert.deepEqual(JSON.parse(prepared.body).selection, [{ source_kind: 'job', source_id: old, target_id: fresh }]);
  for (const status of [200, 401]) {
    let release!: (v: Response) => void;
    globalThis.fetch = async () => new Promise<Response>(resolve => { release = resolve; });
    await click('Paketwechsel prüfen'); await render('session-' + status);
    await act(async () => release(status === 200 ? Response.json(page()) : Response.json({ detail: { code: 'login_required' } }, { status: 401 })));
    assert.equal(document.body.textContent!.includes(old), false); assert.equal(unauthorized, 0);
  }
}));

test('proof work remains readable without exposing private verification inputs', () => {
  const value = page(); value.work[0].kind = 'verify_assurance_proof';
  value.work[0].dependencies = [
    { kind: 'job', id: old },
    { kind: 'original', id: 'a'.repeat(32), profile: 'axiom-original-stream-v1' },
  ];
  assert.equal(validateUpdatePage(value).work[0].kind, 'verify_assurance_proof');
  value.work[0].registry = 'PRIVATE_CANARY';
  assert.throws(() => validateUpdatePage(value));
});
