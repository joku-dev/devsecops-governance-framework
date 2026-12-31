"""Real TLS/provider HTTP/download integration; ephemeral CA and test bearer only."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from test_runtime_jwks_tls import make_tls
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.providers import HTTPSJSONTransport
from lib.axiom_runtime.ci_artifacts import HTTPSArtifactTransport
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, repository_identity


class CIArtifactHTTPSTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ca, cert, key = make_tls(self.root)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive: archive.writestr('evidence.json', b'{"measured":true}')
        self.raw, self.visits = buffer.getvalue(), []
        self.cancelled = threading.Event()
        self.revision = 'a' * 40
        outer = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                outer.visits.append((self.path, self.headers.get('Authorization')))
                base = '/api/v3/repos/team/builds'
                if self.path in ('/slow-header', '/slow-body'):
                    try:
                        if self.path == '/slow-header':
                            self.connection.sendall(b'HTTP/1.1 200 OK\r\nX-Slow: ')
                        else:
                            self.send_response(200); self.send_header('Content-Length', '4096'); self.end_headers()
                            self.wfile.write(b'x'); self.wfile.flush()
                            timer = threading.Timer(.15, outer.cancelled.set); timer.daemon = True; timer.start()
                        for _ in range(4096):
                            self.connection.sendall(b'x'); time.sleep(.02)
                    except (OSError, ssl.SSLError):
                        pass
                    return
                if self.path == '/storage':
                    self.send_response(200); self.end_headers()
                    try: self.wfile.write(outer.raw)
                    except (OSError, ssl.SSLError): pass  # Expected bounded-client abort.
                    return
                if self.headers.get('Authorization') != 'Bearer EPHEMERAL-TEST':
                    self.send_response(403); self.end_headers(); return
                if self.path == base + '/actions/artifacts/9/zip':
                    self.send_response(302); self.send_header('Location', outer.origin + '/storage'); self.end_headers(); return
                if self.path == base: data = {'id': 42, 'full_name': 'team/builds'}
                elif self.path == base + '/actions/runs/123/attempts/2':
                    data = {'id': 123, 'run_attempt': 2, 'head_sha': outer.revision,
                        'repository': {'id': 42, 'full_name': 'team/builds'}, 'status': 'completed', 'conclusion': 'success'}
                elif self.path.startswith(base + '/actions/runs/123/attempts/2/jobs?'):
                    data = {'jobs': [{'id': 7, 'run_id': 123, 'head_sha': outer.revision, 'name': 'measure', 'status': 'completed'}]}
                elif self.path.startswith(base + '/actions/runs/123/artifacts?'):
                    data = {'artifacts': [{'id': 9, 'name': 'test-evidence', 'expired': False,
                        'digest': 'sha256:' + hashlib.sha256(outer.raw).hexdigest(),
                        'workflow_run': {'id': 123, 'repository_id': 42, 'head_sha': outer.revision}}]}
                else:
                    self.send_response(404); self.end_headers(); return
                raw = json.dumps(data).encode(); self.send_response(200); self.end_headers(); self.wfile.write(raw)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.addCleanup(self.close_server)
        self.origin = 'https://localhost:' + str(self.server.server_port)
        token = self.root / 'token'; token.write_text('EPHEMERAL-TEST'); token.chmod(0o600)
        self.repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '17', 'path': 'team/source'}
        identity = repository_identity(self.repository)[0]
        self.profile = {'provider': 'github-actions', 'instance': self.origin, 'native_id': '42',
            'path': 'team/builds', 'token_file': str(token), 'artifact_origins': [self.origin]}
        self.registry = CIRegistry({identity: self.profile})

    def close_server(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)

    def test_real_https_api_to_archive_and_attempt_two_remains_explicitly_unbound(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}):
            raw, members, metadata = self.registry.collect(self.repository,
                {'run_id': '123', 'attempt': 2, 'revision': self.revision}, job_id='7', artifact_id='9')
        self.assertEqual(raw, self.raw)
        self.assertEqual(members, [('evidence.json', b'{"measured":true}')])
        self.assertEqual(metadata['ci']['attempt'], 2)
        self.assertEqual(metadata['binding']['artifact_attempt'], 'unavailable')
        self.assertIn(('/storage', None), self.visits)
        self.assertTrue(all(auth == 'Bearer EPHEMERAL-TEST' for path, auth in self.visits if path != '/storage'))

    def test_actual_large_streaming_https_sink_keeps_redirect_credentials_separate(self):
        self.raw = b'large actual TLS body' * (24 * 1024**2 // 21 + 1)
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}), tempfile.TemporaryFile() as sink:
            count = HTTPSArtifactTransport().download_to(
                self.origin + '/api/v3/repos/team/builds/actions/artifacts/9/zip', sink,
                maximum_bytes=32 * 1024**2, headers={'Authorization': 'Bearer EPHEMERAL-TEST'},
                redirect_origins=[self.origin])
            self.assertEqual(count, len(self.raw)); self.assertEqual(sink.tell(), len(self.raw))
            sink.seek(0); actual = hashlib.sha256()
            while chunk := sink.read(65536): actual.update(chunk)
            self.assertEqual(actual.digest(), hashlib.sha256(self.raw).digest())
            self.assertIn(('/storage', None), self.visits)
            with self.assertRaisesRegex(RuntimeFault, 'ci_archive_byte_limit'):
                HTTPSArtifactTransport().download(self.origin + '/storage', headers={})

    def test_streaming_sink_uses_same_actual_tls_deadline_and_cancellation(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}), tempfile.TemporaryFile() as sink:
            with self.assertRaisesRegex(RuntimeFault, 'ci_download_deadline_exceeded'):
                HTTPSArtifactTransport(total_timeout=.3).download_to(self.origin + '/slow-header', sink,
                    maximum_bytes=1024**2, headers={})
            with self.assertRaises(JobCancelled):
                HTTPSArtifactTransport().download_to(self.origin + '/slow-body', sink,
                    maximum_bytes=1024**2, headers={}, cancelled=self.cancelled.is_set)

    def test_untrusted_ca_and_unapproved_redirect_fail_without_storage_request(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': '/nonexistent/axiom-test-ca'}):
            with self.assertRaisesRegex(RuntimeFault, 'ci_download_transport_failed'):
                HTTPSArtifactTransport().download(self.origin + '/storage', headers={})
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}):
            with self.assertRaisesRegex(RuntimeFault, 'ci_download_redirect_not_allowed'):
                HTTPSArtifactTransport().download(self.origin + '/api/v3/repos/team/builds/actions/artifacts/9/zip',
                    headers={'Authorization': 'Bearer EPHEMERAL-TEST'})
        self.assertFalse(any(path == '/storage' for path, _ in self.visits))

    def test_slow_body_is_cancelled_inside_a_partial_chunk(self):
        start = time.monotonic()
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}):
            with self.assertRaises(JobCancelled) as raised:
                HTTPSArtifactTransport().download(self.origin + '/slow-body', headers={}, cancelled=self.cancelled.is_set)
        self.assertTrue(raised.exception.cleanup_confirmed)
        self.assertLess(time.monotonic() - start, 1.5)
        self.assertIn(('/slow-body', None), self.visits)

    def test_dripping_response_headers_cannot_renew_the_total_deadline(self):
        start = time.monotonic()
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}):
            with self.assertRaisesRegex(RuntimeFault, 'ci_download_deadline_exceeded'):
                HTTPSArtifactTransport(total_timeout=.3).download(self.origin + '/slow-header', headers={})
        self.assertLess(time.monotonic() - start, 1.5)
        self.assertIn(('/slow-header', None), self.visits)

    def test_json_provider_transport_has_the_same_header_deadline_and_body_cancellation(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': str(self.ca)}):
            with self.assertRaisesRegex(RuntimeFault, 'provider_deadline_exceeded'):
                HTTPSJSONTransport(total_timeout=.3).request('GET', self.origin + '/slow-header', headers={})
            with self.assertRaises(JobCancelled):
                HTTPSJSONTransport().request('GET', self.origin + '/slow-body', headers={}, cancelled=self.cancelled.is_set)


if __name__ == '__main__': unittest.main()
