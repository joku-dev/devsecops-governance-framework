import { validateAssuranceContracts, validateAssuranceReference, validateAssuranceReferencePage, validateAssuranceMemberPage, validateLinkedAssurance, validateHistoryCaptureResult, validateNativeManualJoinedHistory } from '../src/runtime-types.ts';
import assert from 'node:assert/strict';
import test from 'node:test';
import { canReviewRecoveredJob, recoveryStateLabel, jobStateLabel, repositoryIdentity, runtimeJobLabels, validateProposalReview } from '../src/runtime-types.ts';
import type { RuntimeJob } from '../src/runtime-types.ts';
import { RuntimeApiError, runtimeApi } from '../src/runtime-api.ts';

test('opaque repository identities do not collapse to owner or path', () => {
  assert.equal(repositoryIdentity({ id: 'opaque-a', path: 'group/repo' }), 'opaque-a');
  assert.equal(repositoryIdentity({ repository_id: 'opaque-b', path: 'group/repo' }), 'opaque-b');
  assert.equal(repositoryIdentity({ path: 'group/repo' }), '');
});

test('uncertain outcomes and cancellation requests never imply success', () => {
  assert.match(jobStateLabel('outcome_unknown'), /ungewiss/);
  assert.match(jobStateLabel('cancellation_requested'), /angefordert/);
  assert.match(jobStateLabel('cancelled'), /bestätigt/);
  assert.equal(Object.keys(runtimeJobLabels).length, 21);
  assert.equal(Object.hasOwn(runtimeJobLabels, 'verify_assurance_proof'), true);
  assert.equal(Object.hasOwn(runtimeJobLabels, 'capture_assurance_history'), true);
  assert.equal(runtimeJobLabels.inspect_ci, 'CI-Lauf prüfen');
  assert.equal(runtimeJobLabels.intake_native_result, 'L1-Bewertungsbericht dauerhaft aufnehmen');
});

test('same-origin submission carries CSRF and idempotency but no bearer token', async () => {
  const oldFetch = globalThis.fetch;
  const calls: { url: string; init: RequestInit }[] = [];
  globalThis.fetch = async (input, init) => {
    calls.push({ url: String(input), init: init || {} });
    return new Response(JSON.stringify({ job: { id: 'job-1' } }), { status: 202 });
  };
  try {
    await runtimeApi.submit('evaluate', 'opaque-1', { evidence_id: 'evidence-1' }, 'csrf-1', 'request-1');
    assert.equal(calls[0].url, '/api/runtime/v1/jobs');
    assert.equal(calls[0].init.credentials, 'same-origin');
    const headers = calls[0].init.headers as Record<string, string>;
    assert.equal(headers['X-AXIOM-CSRF'], 'csrf-1');
    assert.equal(headers['Idempotency-Key'], 'request-1');
    assert.equal(headers.Authorization, undefined);
    assert.deepEqual(JSON.parse(String(calls[0].init.body)), {
      kind: 'evaluate', repository_id: 'opaque-1', payload: { evidence_id: 'evidence-1' },
    });
  } finally { globalThis.fetch = oldFetch; }
});

test('API errors expose stable codes without rendering untrusted server details', async () => {
  const oldFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: { code: 'job_not_found', secret: 'private' } }), { status: 404 });
  try {
    await assert.rejects(() => runtimeApi.jobs('foreign'), error => error instanceof RuntimeApiError
      && error.status === 404 && error.message === 'job_not_found' && !error.message.includes('private'));
  } finally { globalThis.fetch = oldFetch; }
});

const reviewJob: RuntimeJob = {
  id: 'job_' + 'a'.repeat(32), repository_id: 'repo-one', kind: 'apply_proposal', state: 'awaiting_approval',
  actor: 'different-operator', plan_digest: 'b'.repeat(128), created_at: '2026-12-04T00:00:00Z',
  updated_at: '2026-12-04T00:00:00Z', result: null, error: null, cancellation_requested: false,
};

function reviewFixture() {
  return {
    version: 1, job_id: reviewJob.id, repository_id: reviewJob.repository_id, proposal_job_id: 'job_' + 'd'.repeat(32),
    approval_plan_digest: reviewJob.plan_digest, provider_plan_digest: 'c'.repeat(128),
    title: 'Review candidate', description: 'Exact stored candidate', base_revision: 'a'.repeat(40),
    source_branch: 'axiom/v2/' + 'c'.repeat(64), source_revision: null, target_branch: 'main', target_revision: 'a'.repeat(40),
    revision_observation: 'prepared_snapshot', provider_refreshed: false, approval_allowed: true,
    files: [{ path: 'axiom-candidates/report.json', sha512: 'e'.repeat(128), size_bytes: 19,
      content_utf8: '{"candidate":true}\n', diff: '--- /dev/null\n+++ b/axiom-candidates/report.json\n@@ -0,0 +1 @@\n+{"candidate":true}\n' }],
  };
}

// SYNTHETIC shape/transport fixtures; origin authentication belongs to the server.
function joinedReviewFixture() {
  const legacy = reviewFixture();
  return { ...legacy, version: 2, profile: 'axiom-native-joined-report-plan-v1', native_origin_digest: 'f'.repeat(128),
    files: [...legacy.files, { path: 'axiom-candidates/report.md', sha512: 'f'.repeat(128), size_bytes: 8, content_utf8: '# Report', diff: '+# Report' }] };
}

test('joined proposal review v2 preserves common bindings and refuses unknown authority fields', () => {
  const good = joinedReviewFixture();
  assert.deepEqual(validateProposalReview(good, reviewJob), good);
  assert.equal(validateProposalReview({ ...good, approval_allowed: false }, reviewJob).approval_allowed, false);
  const changes = [ { version: 3 }, { version: '2' }, { profile: 'axiom-native-joined-report-plan-v2' },
    { native_origin_digest: 'f'.repeat(127) }, { native_origin_digest: 'G'.repeat(128) },
    { job_id: 'job_' + 'e'.repeat(32) }, { repository_id: 'foreign' }, { approval_plan_digest: '0'.repeat(128) },
    { proposal_job_id: 'foreign' }, { proposal_job_id: null }, { parent_job_id: good.proposal_job_id },
    { actor: 'foreign-actor' }, { native_origin: { trusted: true } }, { capsule: 'forged' },
    { provider_refreshed: true }, { source_revision: 'f'.repeat(40) }, { target_revision: 'f'.repeat(40) },
    { files: good.files.slice(0, 1) }, { files: [...good.files, good.files[0]] },
    { files: [good.files[0], good.files[0]] }, { files: [ { ...good.files[0], actor: 'foreign' }, good.files[1]] },
    { files: [ { ...good.files[0], size_bytes: 0 }, good.files[1]] }, { approval_allowed: 'yes' } ];
  for (const change of changes) assert.throws(() => validateProposalReview({ ...good, ...change }, reviewJob), /nicht vollständig/, JSON.stringify(change).slice(0, 150));
  assert.throws(() => validateProposalReview(good, { ...reviewJob, kind: 'prepare_proposal' }), /nicht vollständig/);
  // The client has no sealed private payload and makes no independent parent-origin/actor-authority claim.
  assert.equal(validateProposalReview(good, { ...reviewJob, actor: 'another recorded actor' }).version, 2);
});

test('joined proposal exact512KiB UTF8 files pass, plus one byte and invalid total refuse without widening v1', () => {
  const good = joinedReviewFixture(), content = 'é'.repeat(256 * 1024);
  good.files = good.files.map(row => ({ ...row, size_bytes: 512 * 1024, content_utf8: content, diff: '+' + content }));
  assert.equal(validateProposalReview(good, reviewJob).files.reduce((sum, row) => sum + row.size_bytes, 0), 1024 * 1024);
  for (const bytes of [512 * 1024 + 1, 1024 * 1024, 1024 * 1024 + 1]) {
    const oversized = { ...good, files: good.files.map(row => ({ ...row, size_bytes: bytes, content_utf8: 'a'.repeat(bytes) })) };
    assert.throws(() => validateProposalReview(oversized, reviewJob), /nicht vollständig/);
  }
  assert.throws(() => validateProposalReview({ ...good, files: [ { ...good.files[0], size_bytes: content.length }, good.files[1]] }, reviewJob), /nicht vollständig/);
  const legacy = reviewFixture();
  for (const bytes of [128 * 1024, 128 * 1024 + 1]) {
    const candidate = { ...legacy, files: legacy.files.map(row => ({ ...row, size_bytes: bytes, content_utf8: 'a'.repeat(bytes) })) };
    if (bytes === 128 * 1024) assert.equal(validateProposalReview(candidate, reviewJob).version, 1);
    else assert.throws(() => validateProposalReview(candidate, reviewJob), /nicht vollständig/);
  }
  // Historical v1 tolerance is intentionally unchanged, not imported into v2.
  assert.equal(validateProposalReview({ ...legacy, historical_extra: true }, reviewJob).version, 1);
});

test('proposal review bounded response accepts exactly5MiB and rejects declared or streamed overflow', async () => {
  const oldFetch = globalThis.fetch, maximum = 5 * 1024 * 1024, good = joinedReviewFixture();
  const initial = JSON.stringify(good); good.description += 'x'.repeat(maximum - new TextEncoder().encode(initial).byteLength);
  const exact = JSON.stringify(good); assert.equal(new TextEncoder().encode(exact).byteLength, maximum);
  try {
    for (const declared of [false, true]) {
      globalThis.fetch = async () => new Response(exact, { headers: declared ? { 'Content-Length': String(maximum) } : {} });
      assert.equal((await runtimeApi.proposalReview(reviewJob)).version, 2);
    }
    let cancelled = false;
    globalThis.fetch = async () => new Response(new ReadableStream({ cancel() { cancelled = true; } }), { headers: { 'Content-Length': String(maximum + 1) } });
    await assert.rejects(() => runtimeApi.proposalReview(reviewJob), error => error instanceof RuntimeApiError && error.status === 413 && error.code === 'proposal_review_response_too_large');
    assert.equal(cancelled, true);
    cancelled = false;
    globalThis.fetch = async () => new Response(new ReadableStream({ start(controller) { controller.enqueue(new TextEncoder().encode(exact)); controller.enqueue(new Uint8Array([32])); }, cancel() { cancelled = true; } }));
    await assert.rejects(() => runtimeApi.proposalReview(reviewJob), error => error instanceof RuntimeApiError && error.code === 'proposal_review_response_too_large');
    assert.equal(cancelled, true);
  } finally { globalThis.fetch = oldFetch; }
});

test('proposal review transport retains faults, cancellation and refuses malformed lengths/UTF8/JSON', async () => {
  const oldFetch = globalThis.fetch, controller = new AbortController();
  try {
    for (const status of [401, 403, 404, 409]) {
      globalThis.fetch = async () => new Response(JSON.stringify({ detail: { code: 'exact_existing_fault', private_actor: 'SECRET' } }), { status });
      await assert.rejects(() => runtimeApi.proposalReview(reviewJob), error => error instanceof RuntimeApiError && error.status === status && error.code === 'exact_existing_fault' && !error.message.includes('SECRET'));
    }
    for (const response of [new Response('{}', { headers: { 'Content-Length': 'wrong' } }), new Response('{}', { headers: { 'Content-Length': '3' } }), new Response(''), new Response('not json'), new Response(new Uint8Array([0xc3, 0x28]))]) {
      globalThis.fetch = async () => response;
      await assert.rejects(() => runtimeApi.proposalReview(reviewJob), error => error instanceof RuntimeApiError && error.status === 502 && error.code === 'proposal_review_response_invalid');
    }
    controller.abort(); const reason = new DOMException('aborted', 'AbortError');
    globalThis.fetch = async (_url, init) => { assert.equal(init?.signal, controller.signal); assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); throw reason; };
    await assert.rejects(() => runtimeApi.proposalReview(reviewJob, controller.signal), error => error === reason);
  } finally { globalThis.fetch = oldFetch; }
});

test('v1 proposal review checks actual UTF-8 bytes for every file before approval', () => {
  const valid = reviewFixture();
  const file = valid.files[0];
  const content = 'é'.repeat(64 * 1024);
  const second = { ...file, path: 'axiom-candidates/multibyte.txt', content_utf8: content, size_bytes: 128 * 1024 };
  const review = { ...valid, files: [file, second] };
  assert.deepEqual(validateProposalReview(review, reviewJob), review);
  for (const change of [
    { size_bytes: content.length },
    { size_bytes: second.size_bytes - 1 },
    { content_utf8: content.slice(1) },
    { content_utf8: content + 'a' },
  ]) {
    const changed = { ...review, files: [file, { ...second, ...change }] };
    assert.throws(() => validateProposalReview(changed, reviewJob), /nicht vollständig/);
  }
  const empty = { ...file, content_utf8: '', size_bytes: 0, diff: '' };
  assert.equal(validateProposalReview({ ...valid, files: [empty] }, reviewJob).files[0].size_bytes, 0);
});

test('proposal review must bind this job, repository, digest and complete readable files', () => {
  const good = reviewFixture();
  assert.equal(validateProposalReview(good, reviewJob).files[0].path, 'axiom-candidates/report.json');
  for (const change of [ { job_id: 'another' }, { repository_id: 'foreign' }, { approval_plan_digest: '0'.repeat(128) },
    { files: [] }, { files: [{ ...good.files[0], content_utf8: undefined }] }, { provider_refreshed: true },
    { target_revision: 'f'.repeat(40) }, { approval_allowed: 'yes' } ]) {
    assert.throws(() => validateProposalReview({ ...good, ...change }, reviewJob), /nicht vollständig/);
  }
});

test('proposal review fetch addresses its stored parent independently of job-list entries', async () => {
  const oldFetch = globalThis.fetch;
  const urls: string[] = [];
  globalThis.fetch = async (input, init) => {
    urls.push(String(input));
    assert.equal(init?.credentials, 'same-origin');
    assert.equal(init?.method || 'GET', 'GET');
    return new Response(JSON.stringify(reviewFixture()));
  };
  try {
    const result = await runtimeApi.proposalReview(reviewJob);
    assert.equal(result.proposal_job_id, 'job_' + 'd'.repeat(32));
    assert.deepEqual(urls, [`/api/runtime/v1/jobs/${reviewJob.id}/proposal-review`]);
  } finally { globalThis.fetch = oldFetch; }
});

for (const [reviewVersion, allowed, actor] of [[1, true, 'different-operator'], [2, true, 'different-operator'], [2, false, 'reviewer'], [2, false, 'different-operator']] as const) test(`React runtime bound plan approval v${reviewVersion} allowed=${allowed} actor=${actor} (SYNTHETIC fixture contract)`, { timeout: 60000 }, async () => {
  const { JSDOM } = await import('jsdom');
  const { createServer } = await import('vite');
  const { resolve } = await import('node:path');
  const oldFetch = globalThis.fetch;
  const descriptors = new Map<string, PropertyDescriptor | undefined>();
  const define = (key: string, value: unknown) => {
    descriptors.set(key, Object.getOwnPropertyDescriptor(globalThis, key));
    Object.defineProperty(globalThis, key, { value, configurable: true, writable: true });
  };
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { url: 'https://control.example/#runtime', pretendToBeVisual: true });
  let vite: Awaited<ReturnType<typeof createServer>> | undefined;
  let root: ReturnType<typeof import('react-dom/client')['createRoot']> | undefined;
  let act: typeof import('react')['act'] | undefined;
  let releaseReview: (() => void) | undefined;
  const pendingReview = new Promise<Response>(resolveReview => { releaseReview = () => resolveReview(new Response(JSON.stringify({ ...(reviewVersion === 1 ? reviewFixture() : joinedReviewFixture()), approval_allowed: allowed }))); });
  const writes: { url: string; init: RequestInit }[] = [];
  let job = { ...reviewJob, actor };
  try {
    for (const key of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'MouseEvent', 'KeyboardEvent', 'MutationObserver', 'SVGElement']) {
      define(key, key === 'window' ? dom.window : key === 'document' ? dom.window.document : (dom.window as unknown as Record<string, unknown>)[key]);
    }
    define('getComputedStyle', dom.window.getComputedStyle.bind(dom.window));
    define('requestAnimationFrame', dom.window.requestAnimationFrame.bind(dom.window));
    define('cancelAnimationFrame', dom.window.cancelAnimationFrame.bind(dom.window));
    define('IS_REACT_ACT_ENVIRONMENT', true);
    define('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
    dom.window.matchMedia = (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} })) as typeof dom.window.matchMedia;
    dom.window.HTMLElement.prototype.scrollIntoView = function () {};
    globalThis.fetch = async (input, init) => {
      const url = String(input);
      if (url.endsWith('/session')) return new Response(JSON.stringify({ subject: 'reviewer', service_identity: false, csrf: 'csrf-fixture', repository_roles: { 'repo-one': ['reviewer'] } }));
      if (url.endsWith('/repositories')) return new Response(JSON.stringify({ repositories: [{ id: 'repo-one', provider: 'gitlab', path: 'group/repo' }] }));
      if (url.endsWith('/jobs')) return new Response(JSON.stringify({ jobs: [job] }));
      if (url.endsWith('/evidence')) return new Response(JSON.stringify({ evidence: [] }));
      if (url.endsWith('/proposal-review')) return pendingReview;
      if (url.endsWith('/approve')) {
        writes.push({ url, init: init || {} }); job = { ...job, state: 'queued' };
        return new Response(JSON.stringify({ job }));
      }
      throw new Error('Unexpected fixture request: ' + url);
    };
    vite = await createServer({ root: resolve(import.meta.dirname, '..'), server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' });
    const { RuntimeView } = await vite.ssrLoadModule('/src/RuntimeView.tsx');
    const React = await import('react'); act = React.act;
    root = (await import('react-dom/client')).createRoot(dom.window.document.getElementById('root')!);
    await act(async () => { root!.render(React.createElement(RuntimeView)); });
    const waitFor = async (predicate: () => boolean) => {
      for (let attempt = 0; attempt < 150; attempt++) {
        if (predicate()) return;
        await act!(async () => { await new Promise(resolveWait => setTimeout(resolveWait, 20)); });
      }
      throw new Error('Runtime fixture did not render expected state: ' + dom.window.document.body.textContent?.slice(0, 2000));
    };
    const button = (text: string) => [...dom.window.document.querySelectorAll('button')].find(item => item.textContent === text) as HTMLButtonElement | undefined;
    await waitFor(() => Boolean(button('Geprüften Plan freigeben')));
    assert.equal(button('Geprüften Plan freigeben')!.disabled, true);
    await act(async () => { button('Änderungsplan prüfen')!.click(); });
    await waitFor(() => Boolean(dom.window.document.body.textContent?.includes('Gespeicherter Änderungsplan wird geprüft')));
    assert.equal(button('Geprüften Plan freigeben')!.disabled, true);
    releaseReview!();
    await waitFor(() => Boolean(dom.window.document.querySelector('pre[aria-label="Änderung für axiom-candidates/report.json"]')));
    assert.ok(dom.window.document.body.textContent?.includes('+{"candidate":true}'));
    assert.ok(dom.window.document.body.textContent?.includes('e'.repeat(128)));
    if (!allowed) {
      assert.equal(button('Geprüften Plan freigeben')!.disabled, true);
      assert.ok(dom.window.document.body.textContent?.includes('Für diese Identität ist die Freigabe dieses Auftrags nicht erlaubt'));
      assert.equal(writes.length, 0);
      return;
    }
    assert.equal(button('Geprüften Plan freigeben')!.disabled, false);
    await act(async () => { button('Geprüften Plan freigeben')!.click(); });
    await waitFor(() => writes.length === 1);
    assert.deepEqual(JSON.parse(String(writes[0].init.body)), { plan_digest: reviewJob.plan_digest });
    assert.equal((writes[0].init.headers as Record<string, string>)['X-AXIOM-CSRF'], 'csrf-fixture');
  } finally {
    if (root && act) await act(async () => root!.unmount());
    await vite?.close();
    dom.window.close();
    globalThis.fetch = oldFetch;
    for (const [key, descriptor] of descriptors) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete (globalThis as Record<string, unknown>)[key];
    }
  }
});


test('original upload sends the browser File directly with scoped recovery and CSRF', async () => {
  const oldFetch = globalThis.fetch;
  const calls: { url: string; init: RequestInit }[] = [];
  const file = new File(['actual original'], 'original.tar');
  Object.defineProperty(file, 'arrayBuffer', { value: () => { throw new Error('must not buffer large original'); } });
  globalThis.fetch = async (input, init) => {
    calls.push({ url: String(input), init: init || {} });
    return Response.json({ staged_facts: { staged_id: 'a'.repeat(32) }, staged_inputs: [] });
  };
  try {
    await runtimeApi.stageOriginal('repo/opaque', file, 'csrf-original', 'original-key');
    assert.equal(calls[0].url, '/api/runtime/v1/repositories/repo%2Fopaque/originals/stages');
    assert.equal(calls[0].init.body, file);
    assert.equal(new Headers(calls[0].init.headers).get('Content-Type'), 'application/octet-stream');
    assert.equal(new Headers(calls[0].init.headers).get('X-AXIOM-CSRF'), 'csrf-original');
    assert.equal(new Headers(calls[0].init.headers).get('Idempotency-Key'), 'original-key');
    assert.equal(calls[0].init.credentials, 'same-origin');
    assert.equal(new Headers(calls[0].init.headers).get('Authorization'), null);
    await runtimeApi.recoverOriginals('repo/opaque', 'csrf-original', 'original-key');
    assert.deepEqual(JSON.parse(String(calls[1].init.body)), { idempotency_key: 'original-key' });
    assert.equal(new Headers(calls[1].init.headers).get('X-AXIOM-CSRF'), 'csrf-original');
  } finally { globalThis.fetch = oldFetch; }
});


test('recovery holds preserve fresh-review availability without exposing unknown metadata', () => {
  const job = { kind: 'apply_proposal', state: 'awaiting_approval' } as RuntimeJob;
  assert.equal(canReviewRecoveredJob(job), true);
  for (const reason of ['recovery_resume_required', 'recovery_source_retired', 'recovery_human_decision_required', 'recovery_uncertain_outcome', 'private-untrusted-detail']) {
    const held = { ...job, recovery: { state: 'blocked' as const, reason, checkpoint_id: 'test-checkpoint' } };
    assert.equal(canReviewRecoveredJob(held), false);
    assert.ok(recoveryStateLabel(held.recovery));
    assert.equal(recoveryStateLabel(held.recovery)?.includes('private-untrusted-detail'), false);
  }
  const fresh = { ...job, recovery: { state: 'held' as const, reason: 'recovery_fresh_review_required', checkpoint_id: 'test-checkpoint' } };
  assert.equal(canReviewRecoveredJob(fresh), true);
  assert.equal(recoveryStateLabel(fresh.recovery), 'Erneute unabhängige Freigabe erforderlich');
  assert.equal(recoveryStateLabel(undefined), null);
});

// SYNTHETIC bounded API DTOs; finite IDs are frozen in UI-PORT-v5.
const recordedAssuranceChecks = ["legacy.trust_root_known", "legacy.attestation_signature_valid", "legacy.attestation_subject_matches", "legacy.attestation_context_matches", "legacy.unsigned_time_plausible", "legacy.root_eligible_at_observed_and_current_time", "producer.signature_valid", "producer.context_matches", "producer.subject_matches", "producer.job_association", "producer.tested_checkout_consistent", "producer.authority_known", "producer.authority_scope", "producer.authority_valid_at_capture_and_verification", "producer.independent_capture_time", "producer.issued_time_plausible"];
const currentAssuranceChecks = ["current.authority_known", "current.authority_scope", "current.authority_valid_at_capture_and_verification", "current.record_admissible", "current.same_verified_public_key", "current.current_action_not_before_record"];
const assuranceRepo = 'repo_' + 'c'.repeat(128), assuranceJob = 'job_' + 'a'.repeat(32);
const assuranceOriginal = { profile: 'axiom-original-stream-v1', id: 'b'.repeat(32) };
const assuranceHistory = { profile: 'axiom-native-assurance-history-v1', id: 'hist_' + 'd'.repeat(64), digest: 'e'.repeat(128), sequence: 2, recorded_at: '2026-12-13T10:00:00Z', whole_database_rollback_protected: false };
function assuranceCatalogFixture(): any {
  return { profile: 'axiom-native-assurance-contracts-v1', repository_id: assuranceRepo,
    history_sources: [{ source_id: 'synthetic-cutoff', revision: 'f'.repeat(40), source_profile: 'pinned-git-tree-v1' }],
    families: [{ kind: 'verify_evidence', profile: 'native-typed-assurance-joined-v2', scope: null, original_roles: ['scan', 'subject'], proof_roles: ['scan', 'subject'], producer_context_roles: ['scan'], staging_roles: [], compose_role: null,
      report_export_profile: 'axiom-native-joined-assurance-report-v1', manual_intake_profile: 'native-manual-joined-assurance-intake-v1' }],
    proof_profiles: ['native-legacy-subject-proof-v1', 'native-container-subject-proof-v1', 'native-producer-context-proof-v1'], subject_kinds: ['vulnerability_scan_report', 'sbom_document', 'evaluated_artifact'],
    services: ['ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j'], limits: { role_selectors: 128, selector_bytes: 32768, reference_page: 20 } };
}
function assuranceReferenceFixture(): any {
  return { job_id: assuranceJob, repository_id: assuranceRepo, kind: 'capture_scm_source', state: 'succeeded', created_at: '2026-12-13T10:00:00Z', profile: 'scm-source-capture-v1',
    selector: { commit: 'f'.repeat(40), path: 'quality/traceability.json', original_reference: structuredClone(assuranceOriginal) } };
}
function linkedAssuranceFixture(): any {
  return { profile: 'axiom-native-linked-assurance-v1', history: structuredClone(assuranceHistory), technical_summary: [{ id: 'synthetic-control', rating: 'pass' }], evidence_trust: 'integrity_verified',
    roles: [{ role: 'scan', proof_job_ids: [assuranceJob, 'job_' + '6'.repeat(32)], proof_ids: ['proof_' + 'a'.repeat(64), 'proof_' + 'b'.repeat(64)], effective_level: 'unverified',
      recorded_checks: recordedAssuranceChecks.map(id => ({ id, result: 'not_evaluated', reason_code: 'required_proof_unavailable' })),
      current_policy_checks: currentAssuranceChecks.map(id => ({ id, result: 'not_evaluated', reason_code: 'current_policy_unavailable' })),
      replay: { raw_v1_check: { id: 'replay_key_unique', result: 'not_evaluated', reason: 'Replay identity is incomplete and cannot be evaluated.' }, logical_execution_check: { id: 'replay_key_unique', result: 'not_evaluated', reason: 'Replay identity is incomplete and cannot be evaluated.' }, reservation_policy: 'axiom-native-eligible-first-v1', reservation_eligible: false, check: { id: 'replay_key_unique', result: 'not_evaluated', reason_code: 'declared_frontier_incomplete' }, outcome: 'not_evaluated', related_history: null, coverage_gap_count: 25, whole_database_rollback_protected: false } }],
    authority: { governance_acceptance: false, blocking_authorized: false, production_approval: false, freshness_renewed: false } };
}
function joinedHistoryDtoFixture(): any {
  const linked = linkedAssuranceFixture();
  return { schema_version: 1, profile: 'axiom-native-manual-joined-assurance-history-v1', repository_id: assuranceRepo,
    entries: [{ entry_kind: 'recorded_manual', conflict_reference: null, record_reference: { profile: 'axiom-evidence-v1', id: '1'.repeat(32), content_digest: { algorithm: 'sha512', value: '2'.repeat(128) } },
      recorded_report_at: '2026-12-13T09:00:00Z', recorded_intake_at: '2026-12-13T10:00:00Z', source_kind: 'verify_evidence', source_parent_job_id: assuranceJob, source_report_job_id: 'job_' + '3'.repeat(32),
      recorded_projection: { profile: 'axiom-native-joined-assurance-projection-v1', source_profile: 'native-typed-assurance-joined-v2', technical_summary: structuredClone(linked.technical_summary), evidence_trust: linked.evidence_trust, linked_assurance: linked },
      authority: { official_latest: false, official_acceptance: false, governance_acceptance: false, blocking_authorized: false, producer_authority: false, freshness_renewed: false } }], next_cursor: null };
}

test('assurance catalog validates finite profile relationships and refuses hidden fields, unsafe roles and duplicate identities', () => {
  const valid = assuranceCatalogFixture(); assert.deepEqual(validateAssuranceContracts(valid, assuranceRepo), valid);
  for (const change of [
    (v: any) => { v.private_root = '/private/secret'; },
    (v: any) => { v.history_sources[0].revision = 'HEAD'; },
    (v: any) => { v.history_sources.push(v.history_sources[0]); },
    (v: any) => { v.families[0].original_roles = ['scan', '../subject']; v.families[0].proof_roles = v.families[0].original_roles; },
    (v: any) => { v.families[0].compose_role = 'compose'; },
    (v: any) => { v.families[0].producer_context_roles = ['foreign-role']; },
    (v: any) => { v.families[0].profile = 'ha-cpswms-l1-measured-joined-v3'; },
    (v: any) => { v.families.push(v.families[0]); },
    (v: any) => { v.limits.reference_page = 21; },
  ]) { const value = structuredClone(valid); change(value); assert.throws(() => validateAssuranceContracts(value, assuranceRepo)); }
});

test('assurance references require current repository kind state and safe relative source paths', () => {
  const valid = assuranceReferenceFixture(); assert.deepEqual(validateAssuranceReference(valid, assuranceRepo, 'capture_scm_source'), valid);
  for (const path of ['/private/config', '../secret', 'a/../secret', 'a\\b', 'C:/secret', 'a//b', '.git/config', 'a%2fb', 'a?b', 'a#b', 'a b', Array(18).fill('a').join('/')]) {
    assert.throws(() => validateAssuranceReference({ ...valid, selector: { ...valid.selector, path } }, assuranceRepo, 'capture_scm_source'));
  }
  for (const patch of [{ repository_id: 'repo_' + '0'.repeat(128) }, { state: 'queued' }, { kind: 'capture_ci_facts' }, { profile: 'invented-profile' }, { private_registry: 'secret' }]) {
    assert.throws(() => validateAssuranceReference({ ...valid, ...patch }, assuranceRepo, 'capture_scm_source'));
  }
  const page = { profile: 'axiom-native-assurance-reference-page-v1', repository_id: assuranceRepo, entries: [valid], next_cursor: null };
  assert.equal(validateAssuranceReferencePage(page, assuranceRepo, 'capture_scm_source').entries.length, 1);
  assert.throws(() => validateAssuranceReferencePage({ ...page, entries: [valid, valid] }, assuranceRepo, 'capture_scm_source'));
});

test('original member pages refuse path ambiguity, foreign capture, duplicate names and reference drift', () => {
  const member = { member: 'report/scan.json', reference: structuredClone(assuranceOriginal), content_digest: { algorithm: 'sha512', value: '4'.repeat(128) }, sha256: '5'.repeat(64), size_bytes: 100 };
  const page = { profile: 'axiom-native-original-member-page-v1', repository_id: assuranceRepo, capture_job_id: assuranceJob, entries: [member], next_cursor: null };
  assert.equal(validateAssuranceMemberPage(page, assuranceRepo, assuranceJob).entries[0].member, member.member);
  for (const bad of ['report\\scan.json', '..', 'a/../b', '/absolute', 'C:/absolute']) assert.throws(() => validateAssuranceMemberPage({ ...page, entries: [{ ...member, member: bad }] }, assuranceRepo, assuranceJob));
  assert.throws(() => validateAssuranceMemberPage({ ...page, capture_job_id: 'job_' + '6'.repeat(32) }, assuranceRepo, assuranceJob));
  assert.throws(() => validateAssuranceMemberPage({ ...page, entries: [member, member] }, assuranceRepo, assuranceJob));
  assert.throws(() => validateAssuranceMemberPage({ ...page, entries: [{ ...member, reference: { ...member.reference, private_path: '/secret' } }] }, assuranceRepo, assuranceJob));
});

test('linked assurance preserves technical Trust and unknown history dimensions while refusing fabricated authority and extra private data', () => {
  const valid = linkedAssuranceFixture(), parsed = validateLinkedAssurance(valid);
  assert.equal(parsed.technical_summary[0].rating, 'pass'); assert.equal(parsed.roles[0].effective_level, 'unverified'); assert.equal(parsed.roles[0].replay.coverage_gap_count, 25);
  for (const change of [
    (v: any) => { v.authority.governance_acceptance = true; }, (v: any) => { v.authority.freshness_renewed = true; },
    (v: any) => { v.roles[0].global_first_actor = 'private'; }, (v: any) => { v.roles[0].replay.whole_database_rollback_protected = true; },
    (v: any) => { v.technical_summary[0].rating = 'approved'; }, (v: any) => { v.roles[0].recorded_checks.push(v.roles[0].recorded_checks[0]); },
    (v: any) => { v.roles[0].recorded_checks[0].id = 'invented.check'; }, (v: any) => { v.roles[0].current_policy_checks[0].reason_code = 'invented_authority'; },
  ]) { const value = structuredClone(valid); change(value); assert.throws(() => validateLinkedAssurance(value)); }
});

test('history capture and durable joined history keep provenance timestamps and reject authority promotion and wrong source family', () => {
  const capture = { profile: 'axiom-native-history-capture-v1', history: structuredClone(assuranceHistory), source_id: 'synthetic-cutoff', revision: 'f'.repeat(40), frontier_digest: '7'.repeat(128), inventory_complete: true, replay_context_complete: false, inventory_count: 90, coverage_gap_count: 25, scope: 'immutable_legacy_cutoff_plus_serialized_native_head', governance_acceptance: false, blocking_authorized: false, whole_database_rollback_protected: false };
  assert.deepEqual(validateHistoryCaptureResult(capture, assuranceRepo), capture);
  assert.throws(() => validateHistoryCaptureResult({ ...capture, governance_acceptance: true }, assuranceRepo));
  const valid = joinedHistoryDtoFixture(); assert.deepEqual(validateNativeManualJoinedHistory(valid, assuranceRepo), valid);
  for (const change of [(v: any) => { v.entries[0].authority.official_latest = true; }, (v: any) => { v.entries[0].source_kind = 'assess_measured'; }, (v: any) => { v.entries[0].recorded_projection.private_raw_history = {}; }, (v: any) => { v.entries[0].recorded_projection.evidence_trust = 'attested'; }, (v: any) => { v.entries[0].recorded_projection.technical_summary[0].rating = 'fail'; }, (v: any) => { v.entries.push(v.entries[0]); }]) {
    const value = structuredClone(valid); change(value); assert.throws(() => validateNativeManualJoinedHistory(value, assuranceRepo));
  }
});

test('linked recorded proof groups are absent or complete and current policy follows actual producer presence', () => {
  for (const [legacy, producer] of [[false, false], [true, false], [false, true], [true, true]]) {
    const value = linkedAssuranceFixture(), row = value.roles[0], count = Number(legacy) + Number(producer);
    row.recorded_checks = row.recorded_checks.filter((check: any) => legacy && check.id.startsWith('legacy.') || producer && check.id.startsWith('producer.'));
    if (!producer) row.current_policy_checks = [];
    row.proof_ids = row.proof_ids.slice(0, count); row.proof_job_ids = row.proof_job_ids.slice(0, count);
    assert.deepEqual(validateLinkedAssurance(value), value);
    const partial = structuredClone(value); partial.roles[0].recorded_checks = [{ id: 'producer.signature_valid', result: 'pass', reason_code: 'recorded_producer_check' }];
    assert.throws(() => validateLinkedAssurance(partial));
    const mismatch = structuredClone(value); mismatch.roles[0].proof_job_ids = [];
    if (count) assert.throws(() => validateLinkedAssurance(mismatch));
  }
  const value = linkedAssuranceFixture(); value.roles[0].current_policy_checks.pop(); assert.throws(() => validateLinkedAssurance(value));
});

test('metadata allows actual large-original sizes and history sequences but rejects unsafe integers and nonfinite numbers', () => {
  const page = { profile: 'axiom-native-original-member-page-v1', repository_id: assuranceRepo, capture_job_id: assuranceJob,
    entries: [{ member: 'image-query-api/image.tar', reference: structuredClone(assuranceOriginal), content_digest: { algorithm: 'sha512', value: '4'.repeat(128) }, sha256: '5'.repeat(64), size_bytes: 1024 ** 3 }], next_cursor: null };
  assert.equal(validateAssuranceMemberPage(page, assuranceRepo, assuranceJob).entries[0].size_bytes, 1024 ** 3);
  for (const size of [Infinity, NaN, -1, 0.5, Number.MAX_SAFE_INTEGER + 1]) assert.throws(() => validateAssuranceMemberPage({ ...page, entries: [{ ...page.entries[0], size_bytes: size }] }, assuranceRepo, assuranceJob));
  const linked = linkedAssuranceFixture(); linked.history.sequence = 10001; assert.equal(validateLinkedAssurance(linked).history.sequence, 10001);
  linked.history.sequence = Number.MAX_SAFE_INTEGER + 1; assert.throws(() => validateLinkedAssurance(linked));
});

test('all assurance API routes bind encoded repository cursor kind and current read signal through bounded typed responses', async () => {
  const originalFetch = globalThis.fetch, calls: { url: URL; init: RequestInit }[] = [], controller = new AbortController();
  const ref = assuranceReferenceFixture();
  const members = { profile: 'axiom-native-original-member-page-v1', repository_id: assuranceRepo, capture_job_id: assuranceJob,
    entries: [{ member: 'report/scan.json', reference: structuredClone(assuranceOriginal), content_digest: { algorithm: 'sha512', value: '4'.repeat(128) }, sha256: null, size_bytes: null }], next_cursor: null };
  globalThis.fetch = async (input, init) => {
    const url = new URL(String(input), 'https://control.example'); calls.push({ url, init: init || {} });
    if (url.pathname.endsWith('/assurance-contracts')) return Response.json(assuranceCatalogFixture());
    if (url.pathname.endsWith('/members')) return Response.json(members);
    if (url.pathname.endsWith('/native-manual-results')) return Response.json(joinedHistoryDtoFixture());
    if (url.pathname.endsWith('/' + assuranceJob)) return Response.json(ref);
    return Response.json({ profile: 'axiom-native-assurance-reference-page-v1', repository_id: assuranceRepo, entries: [ref], next_cursor: null });
  };
  try {
    const cursor = 'opaque/a?b&c=%';
    assert.equal((await runtimeApi.assuranceContracts(assuranceRepo, controller.signal)).families.length, 1);
    assert.equal((await runtimeApi.assuranceReferences(assuranceRepo, 'capture_scm_source', cursor, controller.signal)).entries[0].job_id, assuranceJob);
    assert.equal((await runtimeApi.assuranceReference(assuranceRepo, assuranceJob, 'capture_scm_source', controller.signal)).job_id, assuranceJob);
    assert.equal((await runtimeApi.assuranceMembers(assuranceRepo, assuranceJob, cursor, controller.signal)).entries.length, 1);
    assert.equal((await runtimeApi.nativeManualJoinedResults(assuranceRepo, cursor, controller.signal)).entries.length, 1);
    assert.equal(calls.length, 5);
    for (const { url, init } of calls) {
      assert.ok(url.pathname.startsWith('/api/runtime/v1/repositories/' + assuranceRepo + '/'));
      assert.equal(init.credentials, 'same-origin'); assert.equal(init.cache, 'no-store'); assert.equal(init.signal, controller.signal);
      assert.equal((init.headers as Record<string, string> | undefined)?.Authorization, undefined);
    }
    assert.equal(calls[1].url.searchParams.get('cursor'), cursor); assert.equal(calls[1].url.searchParams.get('kind'), 'capture_scm_source'); assert.equal(calls[1].url.searchParams.get('limit'), '20');
    assert.equal(calls[2].url.searchParams.get('kind'), 'capture_scm_source');
    assert.equal(calls[3].url.searchParams.get('cursor'), cursor); assert.equal(calls[4].url.searchParams.get('profile'), 'native-manual-joined-assurance-intake-v1');
    globalThis.fetch = async () => Response.json({ ...assuranceCatalogFixture(), repository_id: 'repo_' + '0'.repeat(128) });
    await assert.rejects(() => runtimeApi.assuranceContracts(assuranceRepo));
    globalThis.fetch = async () => new Response(new Uint8Array(128 * 1024 + 1), { headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(() => runtimeApi.assuranceContracts(assuranceRepo), (error: unknown) => error instanceof RuntimeApiError && error.status === 413);
    globalThis.fetch = async () => Response.json({ detail: { code: 'reference_not_found', private_root: '/private/secret' } }, { status: 404 });
    await assert.rejects(() => runtimeApi.assuranceReference(assuranceRepo, assuranceJob, 'capture_scm_source'), (error: unknown) => error instanceof RuntimeApiError && error.status === 404 && !error.message.includes('secret'));
  } finally { globalThis.fetch = originalFetch; }
});

test('v7 replay preserves each finite protected reason and its exact result', () => {
  const cases = [
    ['not_evaluated', 'Replay identity is incomplete and cannot be evaluated.'],
    ['fail', 'The same run context was previously recorded with different subject digests.'],
    ['fail', 'A subject digest was reused across an incompatible repository, commit, or artifact context.'],
    ['pass', 'An identical replay key already exists; intake is idempotent.'],
    ['pass', 'Digest reuse is confined to the same repository, commit, and artifact context.'],
    ['pass', 'No prior replay key or incompatible digest reuse was found.'],
  ];
  for (const field of ['raw_v1_check', 'logical_execution_check']) for (const [result, reason] of cases) {
    const value = linkedAssuranceFixture(), r = value.roles[0].replay;
    r[field] = { id: 'replay_key_unique', result, reason };
    if (result === 'fail') { r.check.result = 'fail'; r.check.reason_code = 'declared_frontier_conflict'; r.outcome = 'conflict'; }
    assert.deepEqual(validateLinkedAssurance(value), value);
    for (const other of ['pass', 'fail', 'not_evaluated'].filter(x => x !== result)) {
      const bad = structuredClone(value); bad.roles[0].replay[field].result = other;
      assert.throws(() => validateLinkedAssurance(bad));
    }
  }
});

test('v7 raw duplicate can be first eligible while recorded admission remains separate from Trust', () => {
  const value = linkedAssuranceFixture(), role = value.roles[0], r = role.replay;
  r.raw_v1_check = { id: 'replay_key_unique', result: 'pass', reason: 'An identical replay key already exists; intake is idempotent.' };
  r.logical_execution_check = structuredClone(r.raw_v1_check);
  r.check = { id: 'replay_key_unique', result: 'pass', reason_code: 'declared_frontier_no_conflict' };
  r.coverage_gap_count = 0; r.outcome = 'new';
  assert.equal(validateLinkedAssurance(value).roles[0].effective_level, 'unverified');
  role.effective_level = 'attested'; r.reservation_eligible = true;
  assert.deepEqual(validateLinkedAssurance(value), value);
  for (const change of [
    (v: any) => { v.roles[0].effective_level = 'provenance_verified'; },
    (v: any) => { v.roles[0].replay.coverage_gap_count = 1; },
    (v: any) => { v.roles[0].replay.check = { id: 'replay_key_unique', result: 'not_evaluated', reason_code: 'declared_frontier_incomplete' }; },
  ]) { const bad = structuredClone(value); change(bad); assert.throws(() => validateLinkedAssurance(bad)); }
  // Historical eligibility is not recomputed from today's roots or mutated proof diagnostics in the browser.
  assert.equal(validateLinkedAssurance(value).roles[0].replay.reservation_eligible, true);
});

test('v7 known replay failure survives coverage gaps and opaque prior references', () => {
  for (const field of ['raw_v1_check', 'logical_execution_check']) {
    const value = linkedAssuranceFixture(), r = value.roles[0].replay;
    r[field] = { id: 'replay_key_unique', result: 'fail', reason: 'The same run context was previously recorded with different subject digests.' };
    r.check = { id: 'replay_key_unique', result: 'fail', reason_code: 'declared_frontier_conflict' };
    r.outcome = 'conflict'; r.related_history = 'hist_' + 'e'.repeat(64);
    assert.deepEqual(validateLinkedAssurance(value), value);
    r.check = { id: 'replay_key_unique', result: 'not_evaluated', reason_code: 'declared_frontier_incomplete' };
    assert.throws(() => validateLinkedAssurance(value));
  }
  const unknown = linkedAssuranceFixture(); unknown.roles[0].replay.related_history = 'hist_' + 'e'.repeat(64);
  assert.deepEqual(validateLinkedAssurance(unknown), unknown);
});

test('v7 refuses missing fields, unknown reasons, private replay keys and malformed recorded eligibility', () => {
  const value = linkedAssuranceFixture();
  const changes = [
    ...['raw_v1_check', 'logical_execution_check', 'reservation_policy', 'reservation_eligible'].map(key => (v: any) => { delete v.roles[0].replay[key]; }),
    (v: any) => { v.roles[0].replay.raw_v1_check.reason = 'FOREIGN-PRIVATE-CONTEXT'; },
    (v: any) => { v.roles[0].replay.logical_execution_check.reason += ' '; },
    (v: any) => { v.roles[0].replay.raw_v1_check.related_replay_keys = ['secret']; },
    (v: any) => { v.roles[0].replay.private_actor = 'secret'; },
    (v: any) => { v.roles[0].replay.reservation_policy = 'invented-admission'; },
    (v: any) => { v.roles[0].replay.reservation_eligible = 'false'; },
    (v: any) => { v.roles[0].replay.check.reason_code = 'declared_frontier_no_conflict'; },
  ];
  for (const change of changes) { const bad = structuredClone(value); change(bad); assert.throws(() => validateLinkedAssurance(bad)); }
  const history = joinedHistoryDtoFixture(); delete history.entries[0].recorded_projection.linked_assurance.roles[0].replay.raw_v1_check;
  assert.throws(() => validateNativeManualJoinedHistory(history, assuranceRepo));
});

function fullCapacityLinked(count = 119): any {
  const value = linkedAssuranceFixture();
  value.roles = Array.from({ length: count }, (_, index) => ({ ...structuredClone(value.roles[0]), role: `SYNTHETIC-capacity-${index}` }));
  return value;
}
const jsonBytes = (value: unknown) => new TextEncoder().encode(JSON.stringify(value)).length;
function historyWithLinked(linked: any): any {
  const page = joinedHistoryDtoFixture(), entry = page.entries[0];
  entry.recorded_projection.linked_assurance = linked;
  entry.recorded_projection.technical_summary = structuredClone(linked.technical_summary);
  entry.recorded_projection.evidence_trust = linked.evidence_trust;
  return page;
}
// Synthetic byte boundaries, not measured provider/model results. All field/count limits stay valid.
function exactLinkedBytes(target: number): any {
  const value = fullCapacityLinked(128);
  value.technical_summary = Array.from({ length: 256 }, (_, i) => ({ id: `SYNTHETIC-${i}`, rating: 'unknown' }));
  for (const row of value.roles) {
    const needed = target - jsonBytes(value); if (needed <= 0) break;
    row.role += 'x'.repeat(Math.min(256 - row.role.length, needed));
  }
  for (const row of value.technical_summary) {
    const needed = target - jsonBytes(value); if (needed <= 0) break;
    row.id += 'x'.repeat(Math.min(128 - row.id.length, needed));
  }
  for (const replacement of ['é', '界']) for (const row of value.roles) {
    if (jsonBytes(value) >= target) break;
    const needed = Math.min(row.role.length - 24, target - jsonBytes(value));
    row.role = row.role.slice(0, 24) + replacement.repeat(needed) + row.role.slice(24 + needed);
  }
  for (const replacement of ['é', '界']) for (const row of value.technical_summary) {
    if (jsonBytes(value) >= target) break;
    const needed = Math.min(row.id.length - 24, target - jsonBytes(value));
    row.id = row.id.slice(0, 24) + replacement.repeat(needed) + row.id.slice(24 + needed);
  }
  assert.equal(jsonBytes(value), target, 'fixture must reach exact UTF8 byte boundary');
  assert.equal(new Set(value.roles.map((r: any) => r.role)).size, value.roles.length, 'boundary roles remain unique');
  return value;
}

test('v9 supports full119x22 synthetic capacity and exact512KiB linked boundary, refusing one byte over', () => {
  const full = fullCapacityLinked(); assert.ok(jsonBytes(full) > 256 * 1024);
  assert.equal(validateLinkedAssurance(full).roles.length, 119);
  assert.ok(full.roles.every((r: any) => r.recorded_checks.length === 16 && r.current_policy_checks.length === 6));
  const exact = exactLinkedBytes(512 * 1024); assert.deepEqual(validateLinkedAssurance(exact), exact);
  const over = exactLinkedBytes(512 * 1024 + 1); assert.throws(() => validateLinkedAssurance(over));
  const history = historyWithLinked(full); assert.deepEqual(validateNativeManualJoinedHistory(history, assuranceRepo), history);
});

test('v9 conflict pairs share original record without dropping distinct conflicts and refuse invalid reference bindings', () => {
  const page = joinedHistoryDtoFixture(), original = page.entries[0];
  const conflict = (id: string) => ({ ...structuredClone(original), entry_kind: 'conflict', conflict_reference: { ...structuredClone(original.record_reference), id } });
  page.entries.push(conflict('3'.repeat(32)), conflict('4'.repeat(32)));
  assert.deepEqual(validateNativeManualJoinedHistory(page, assuranceRepo), page);
  for (const mutate of [
    (v: any) => { v.entries.push(structuredClone(v.entries[1])); },
    (v: any) => { v.entries[1].entry_kind = 'recorded_manual'; },
    (v: any) => { v.entries[1].conflict_reference = null; },
    (v: any) => { v.entries[1].entry_kind = 'approved'; },
    (v: any) => { v.entries[1].conflict_reference.profile = 'axiom-original-stream-v1'; },
    (v: any) => { v.entries[1].conflict_reference.id = v.entries[1].record_reference.id; },
    (v: any) => { v.entries[1].conflict_reference.content_digest.algorithm = 'sha256'; },
    (v: any) => { v.entries[2].record_reference.content_digest.value = 'b'.repeat(128); },
    (v: any) => { v.entries[1].conflict_reference.foreign_actor = 'PRIVATE'; },
    (v: any) => { delete v.entries[0].entry_kind; },
  ]) { const bad = structuredClone(page); mutate(bad); assert.throws(() => validateNativeManualJoinedHistory(bad, assuranceRepo)); }
  assert.throws(() => validateNativeManualJoinedHistory(page, 'repo_' + 'f'.repeat(128)));
});

test('v9 complete full-role history pages obey5MiB and20rows without truncation', () => {
  const page = historyWithLinked(fullCapacityLinked()), row = page.entries[0];
  const rows = Array.from({ length: 20 }, (_, i) => ({ ...structuredClone(row), record_reference: { ...row.record_reference, id: (100 + i).toString(16).padStart(32, '0') } }));
  page.entries = []; let count = 0;
  while (count < rows.length && jsonBytes({ ...page, entries: [...page.entries, rows[count]] }) <= 5 * 1024 * 1024) page.entries.push(rows[count++]);
  assert.ok(count > 1 && count < 20); assert.deepEqual(validateNativeManualJoinedHistory(page, assuranceRepo), page);
  assert.ok(page.entries.every((e: any) => e.recorded_projection.linked_assurance.roles.length === 119));
  assert.throws(() => validateNativeManualJoinedHistory({ ...page, entries: [...page.entries, rows[count]] }, assuranceRepo));
  const small = joinedHistoryDtoFixture(); small.entries = Array.from({ length: 20 }, (_, i) => ({ ...structuredClone(small.entries[0]), record_reference: { ...small.entries[0].record_reference, id: (100 + i).toString(16).padStart(32, '0') } }));
  assert.equal(validateNativeManualJoinedHistory(small, assuranceRepo).entries.length,20);
  assert.throws(() => validateNativeManualJoinedHistory({ ...small, entries: [...small.entries, { ...small.entries[0], record_reference: { ...small.entries[0].record_reference, id:'f'.repeat(32) } }] }, assuranceRepo));
});

function exactHistoryRowBytes(target: number): any {
  const linked = fullCapacityLinked(128);
  linked.technical_summary = Array.from({ length: 256 }, (_, i) => ({ id: (`SYNTHETIC-${i}-`).padEnd(128, 'x'), rating: 'unknown' }));
  const page = historyWithLinked(linked), row = page.entries[0];
  for (const role of linked.roles) {
    const needed = target - jsonBytes(row); if (needed <= 0) break;
    role.role += 'x'.repeat(Math.min(256 - role.role.length, needed));
  }
  for (const replacement of ['é','界']) for (const role of linked.roles) {
    const needed = target - jsonBytes(row); if (needed <= 0) break;
    const count = Math.min(role.role.length - 24, needed);
    role.role = role.role.slice(0,24) + replacement.repeat(count) + role.role.slice(24 + count);
  }
  assert.equal(jsonBytes(row), target); assert.ok(jsonBytes(linked) < 512 * 1024);
  return page;
}

test('v9 history row accepts exactly512KiB and refuses one byte over independently of the linked bound', () => {
  const exact = exactHistoryRowBytes(512 * 1024);
  assert.deepEqual(validateNativeManualJoinedHistory(exact, assuranceRepo), exact);
  const over = exactHistoryRowBytes(512 * 1024 + 1);
  assert.deepEqual(validateLinkedAssurance(over.entries[0].recorded_projection.linked_assurance), over.entries[0].recorded_projection.linked_assurance);
  assert.throws(() => validateNativeManualJoinedHistory(over, assuranceRepo));
});

test('v9 history HTTP reader accepts exact5MiB streamed response and refuses one byte over without truncation', async () => {
  const previous = globalThis.fetch, page = joinedHistoryDtoFixture();
  const body = JSON.stringify(page), exact = body + ' '.repeat(5 * 1024 * 1024 - new TextEncoder().encode(body).length);
  try {
    globalThis.fetch = async () => new Response(exact, { headers:{'content-type':'application/json'} });
    assert.deepEqual(await runtimeApi.nativeManualJoinedResults(assuranceRepo), page);
    globalThis.fetch = async () => new Response(exact + ' ', { headers:{'content-type':'application/json'} });
    await assert.rejects(() => runtimeApi.nativeManualJoinedResults(assuranceRepo));
    globalThis.fetch = async () => Response.json({ ...page, repository_id:'repo_'+'f'.repeat(128) });
    await assert.rejects(() => runtimeApi.nativeManualJoinedResults(assuranceRepo));
  } finally {globalThis.fetch = previous;}
});
