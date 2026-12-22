/** Test-only HTTPS UI/API proxy and ephemeral OIDC provider. Never deployed. */
import { spawn, execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createServer as createHttpsServer, request as httpsRequest } from 'node:https';
import { request as httpRequest } from 'node:http';
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repositoryRoot = resolve(appRoot, '../..');
const releaseRoot = process.env.AXIOM_TEST_RELEASE_ROOT ? resolve(process.env.AXIOM_TEST_RELEASE_ROOT) : repositoryRoot;
const dist = process.env.AXIOM_TEST_RELEASE_ROOT ? resolve(releaseRoot, 'web') : resolve(appRoot, 'dist');
const python = process.env.AXIOM_TEST_PYTHON || 'python';
const temp = await mkdtemp(resolve(tmpdir(), 'axiom-identity-e2e-'));
const origin = 'https://localhost:9443';
const issuer = 'https://127.0.0.1:9444';
const apiPort = 8768;
const children = [];
let server;
let closing = false;
const delay = milliseconds => new Promise(resolveDelay => setTimeout(resolveDelay, milliseconds));

function start(name, args, environment) {
  const child = spawn(python, args, { cwd: repositoryRoot, env: { ...process.env, ...environment }, stdio: ['ignore', 'pipe', 'pipe'] });
  const entry = { child, name, log: '', error: null };
  children.push(entry);
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { entry.log = `${entry.log}${chunk}`.slice(-6000); });
  child.once('error', error => { entry.error = error; });
  child.once('exit', () => { if (!closing && server) { console.error(`${name} stopped unexpectedly: ${entry.log}`); void stop(1); } });
  return entry;
}

async function waitReady(entry, url, ca) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (entry.error) throw entry.error;
    if (entry.child.exitCode !== null) throw new Error(`${entry.name} could not start: ${entry.log}`);
    const status = await new Promise(resolveStatus => {
      const request = (url.startsWith('https:') ? httpsRequest : httpRequest)(url, { ca, timeout: 500 }, response => { response.resume(); resolveStatus(response.statusCode); });
      request.once('error', () => resolveStatus(null));
      request.once('timeout', () => { request.destroy(); resolveStatus(null); });
      request.end();
    });
    if (status === 200) return;
    await delay(100);
  }
  throw new Error(`${entry.name} was not ready: ${entry.log}`);
}

async function stop(code) {
  if (closing) return;
  closing = true;
  server?.closeAllConnections();
  server?.close();
  await Promise.all(children.map(async ({ child }) => {
    if (child.exitCode !== null) return;
    const done = new Promise(resolveExit => child.once('exit', resolveExit));
    child.kill('SIGTERM');
    await Promise.race([done, delay(1500)]);
    if (child.exitCode === null) child.kill('SIGKILL');
  }));
  await rm(temp, { recursive: true, force: true });
  process.exit(code);
}
process.once('SIGTERM', () => { void stop(0); });
process.once('SIGINT', () => { void stop(0); });

try {
  await readFile(resolve(dist, 'index.html')); // A browser test must exercise the built application.
  const keyFile = resolve(temp, 'localhost.key');
  const certFile = resolve(temp, 'localhost.crt');
  const secretFile = resolve(temp, 'client-secret');
  const grantFile = resolve(temp, 'repository-grants.json');
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', keyFile, '-out', certFile,
    '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1'], { stdio: 'ignore' });
  await writeFile(secretFile, randomBytes(32).toString('hex'), { mode: 0o600 });
  await writeFile(grantFile, JSON.stringify({ version: 1, grants: [{ issuer, group: 'axiom-readers', role: 'reader', repositories: ['joku-dev/ha-CPsWMS'] }] }), { mode: 0o600 });
  const cert = await readFile(certFile);
  const provider = start('Test identity provider', ['-m', 'uvicorn', 'oidc_test_provider:create_app', '--factory', '--app-dir', 'services/control-center-api/tests', '--host', '127.0.0.1', '--port', '9444', '--ssl-certfile', certFile, '--ssl-keyfile', keyFile, '--no-access-log'], {
    TEST_OIDC_ISSUER: issuer, TEST_OIDC_CLIENT_ID: 'axiom-e2e', TEST_OIDC_CLIENT_SECRET_FILE: secretFile, TEST_OIDC_REDIRECT_URI: `${origin}/api/v1/auth/callback`,
  });
  await waitReady(provider, `${issuer}/.well-known/openid-configuration`, cert);
  const api = start('Control Center API', ['-m', 'uvicorn', 'shared_runtime_test_server:create_app', '--factory', '--host', '127.0.0.1', '--port', String(apiPort), '--no-access-log'], {
    PYTHONPATH: [resolve(releaseRoot, 'scripts'), resolve(releaseRoot, 'services/control-center-api'), resolve(repositoryRoot, 'services/control-center-api/tests')].join(':'), AXIOM_AUTH_MODE: 'oidc',
    AXIOM_PUBLIC_ORIGIN: origin, AXIOM_OIDC_ISSUER: issuer, AXIOM_OIDC_CLIENT_ID: 'axiom-e2e',
    AXIOM_OIDC_CLIENT_SECRET_FILE: secretFile, AXIOM_AUTHORIZATION_FILE: grantFile, AXIOM_OIDC_CA_FILE: certFile,
    WEB_CONCURRENCY: '1', TEST_RUNTIME_STATE: resolve(temp, 'runtime-state'),
  });
  await waitReady(api, `http://127.0.0.1:${apiPort}/api/v1/health`);
  server = createHttpsServer({ key: await readFile(keyFile), cert }, async (request, response) => {
    try {
      const url = new URL(request.url, origin);
      if (url.pathname.startsWith('/api/')) {
        const upstream = httpRequest({ hostname: '127.0.0.1', port: apiPort, path: `${url.pathname}${url.search}`, method: request.method,
          headers: { ...request.headers, 'x-forwarded-proto': 'https' } }, received => {
          response.writeHead(received.statusCode, received.headers);
          received.pipe(response);
        });
        upstream.once('error', () => { response.writeHead(502); response.end(); });
        request.pipe(upstream);
        return;
      }
      if (request.method !== 'GET' && request.method !== 'HEAD') { response.writeHead(405); response.end(); return; }
      const path = resolve(dist, url.pathname === '/' ? 'index.html' : decodeURIComponent(url.pathname).slice(1));
      if (!path.startsWith(`${dist}${sep}`)) { response.writeHead(404); response.end(); return; }
      const content = await readFile(path);
      const mime = path.endsWith('.js') ? 'application/javascript' : path.endsWith('.css') ? 'text/css' : path.endsWith('.svg') ? 'image/svg+xml' : 'text/html';
      response.writeHead(200, { 'Content-Type': `${mime}; charset=utf-8`, 'Cache-Control': 'no-store' });
      response.end(request.method === 'HEAD' ? undefined : content);
    } catch { if (!response.headersSent) response.writeHead(404); response.end(); }
  });
  await new Promise((resolveReady, reject) => { server.once('error', reject); server.listen(9443, '127.0.0.1', resolveReady); });
  console.log('Control Center browser test services ready (ephemeral localhost TLS and test identity only).');
} catch (error) {
  console.error(error instanceof Error ? error.message : 'Browser test setup failed');
  await stop(1);
}
