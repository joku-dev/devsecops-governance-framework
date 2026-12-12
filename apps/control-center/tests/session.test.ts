import assert from 'node:assert/strict';
import test from 'node:test';
import { api, ApiError, parseSession } from '../src/api.ts';
import { canonicalLoginHash, loginErrorMessage, rememberLoginRoute, takeLoginRoute } from '../src/session.ts';

const anonymous = { mode: 'oidc', authenticated: false, user: null, csrf_token: null, expires_at: null };
const authenticated = {
  mode: 'oidc', authenticated: true,
  user: { issuer: 'https://issuer.example.test', subject: 'test-reader', display_name: 'Test Reader', roles: ['reader'] },
  csrf_token: 'synthetic-csrf-token', expires_at: '2099-01-01T00:00:00Z',
};

test('public access must be an explicit, internally consistent session contract', () => {
  assert.equal(parseSession({ ...anonymous, mode: 'public' }).mode, 'public');
  assert.equal(parseSession(anonymous).authenticated, false);
  assert.equal(parseSession(authenticated).authenticated, true);
  for (const invalid of [null, {}, { ...anonymous, mode: 'unknown' }, { ...authenticated, mode: 'public' }, { ...anonymous, user: authenticated.user }, { ...anonymous, csrf_token: 'unexpected' }]) {
    assert.throws(() => parseSession(invalid), ApiError);
  }
});

test('authenticated sessions require a readable expiry, subject and CSRF token', () => {
  for (const invalid of [
    { ...authenticated, expires_at: null }, { ...authenticated, expires_at: 'not-a-date' },
    { ...authenticated, csrf_token: '' }, { ...authenticated, user: { ...authenticated.user, subject: '' } },
    { ...authenticated, user: { ...authenticated.user, roles: ['reader', 42] } },
  ]) assert.throws(() => parseSession(invalid), ApiError);
});

test('session fetch is same-origin and bypasses browser response caches', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, options?: RequestInit) => {
    assert.equal(input, '/api/v1/auth/session');
    assert.equal(options?.credentials, 'same-origin');
    assert.equal(options?.cache, 'no-store');
    return Response.json(anonymous);
  });
  assert.equal((await api.session()).mode, 'oidc');
});

test('logout uses POST with the session CSRF token and requires a 204 confirmation', async t => {
  let status = 204;
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, options?: RequestInit) => {
    assert.equal(input, '/api/v1/auth/logout');
    assert.equal(options?.method, 'POST');
    assert.equal(options?.credentials, 'same-origin');
    assert.equal(new Headers(options?.headers).get('X-CSRF-Token'), 'synthetic-csrf-token');
    assert.equal(new Headers(options?.headers).has('Authorization'), false);
    return new Response(null, { status });
  });
  await api.logout('synthetic-csrf-token');
  status = 200;
  await assert.rejects(api.logout('synthetic-csrf-token'), ApiError);
  status = 403;
  await assert.rejects(api.logout('synthetic-csrf-token'), error => error instanceof ApiError && error.status === 403);
});

test('login only retains a canonical application hash and consumes it once', () => {
  const data = new Map<string, string>();
  const storage = { getItem: (key: string) => data.get(key) ?? null, setItem: (key: string, value: string) => data.set(key, value), removeItem: (key: string) => data.delete(key) };
  const destination = '#repository/owner%2Frepository/controls/TEST-001';
  rememberLoginRoute(storage, destination);
  assert.deepEqual([...data.values()], [destination]);
  rememberLoginRoute(storage, '');
  assert.equal(takeLoginRoute(storage), destination);
  assert.equal(takeLoginRoute(storage), null);
  for (const unsafe of ['https://example.test/', '//example.test/', '#repository/..%2Frepository/results', '#repository/%broken/controls', '#repository/owner%2Frepository/controls/%3Cscript%3E']) {
    assert.equal(canonicalLoginHash(unsafe), '#repositories');
  }
  data.set('axiom.control-center.login-route', 'https://example.test/');
  assert.equal(takeLoginRoute(storage), null);
  assert.equal(data.size, 0);
});

test('authentication errors expose only fixed display text', () => {
  assert.equal(loginErrorMessage(''), null);
  assert.match(loginErrorMessage('?auth_error=login_unavailable')!, /nicht erreichbar/);
  assert.match(loginErrorMessage('?auth_error=login_failed')!, /nicht bestätigt/);
  assert.equal(loginErrorMessage('?auth_error=secret-provider-description'), loginErrorMessage('?auth_error=login_failed'));
});

test('runtime return location is explicit and runtime capability metadata is typed', () => {
  assert.equal(canonicalLoginHash('#runtime'), '#runtime');
  assert.equal(canonicalLoginHash('#runtime?redirect=https://untrusted.example'), '#repositories');
  assert.equal(parseSession({ ...authenticated, runtime_enabled: true }).runtime_enabled, true);
  assert.throws(() => parseSession({ ...authenticated, runtime_enabled: 'true' }), ApiError);
});
