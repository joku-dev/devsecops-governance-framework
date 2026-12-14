"""Real HTTPS JWKS trust, hostname and redirect boundaries (no transport mock)."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

from axiom_control_center.runtime_auth import AccessPolicy, AuthenticationError, JwtAccessVerifier
from test_runtime_api import SigningFixture, AUDIENCE, request


def make_tls(root, hostname='localhost'):
    """One short-lived test CA and server identity, never an operator credential."""
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'AXIOM ephemeral TEST CA')])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(days=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
              key_encipherment=False, data_encipherment=False, key_agreement=False,
              key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
          .sign(ca_key, hashes.SHA256()))
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(ca_name)
            .public_key(server_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    ca_path, cert_path, key_path = (root/name for name in ('ca.pem', 'server.pem', 'server-key.pem'))
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(server_key.private_bytes(serialization.Encoding.PEM,
                        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    key_path.chmod(0o600)
    ca_path.chmod(0o644)
    cert_path.chmod(0o644)
    return ca_path, cert_path, key_path


@contextmanager
def jwks_server(root, signing, *, hostname='localhost'):
    ca, cert, key = make_tls(root, hostname)
    visits = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            visits.append(self.path)
            if self.path == '/redirect':
                self.send_response(302)
                self.send_header('Location', '/jwks')
                self.end_headers()
                return
            data = json.dumps(signing.jwks()).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'https://localhost:{server.server_port}', ca, visits
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class JwksTlsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.signing = SigningFixture()

    def verifier(self, origin, ca_file=None, endpoint='/jwks'):
        return JwtAccessVerifier(issuer=origin, audience=AUDIENCE,
            jwks_url=origin+endpoint, policy=AccessPolicy({'alice': {'repository': ['operator']}}),
            ca_file=ca_file)

    def test_operator_ca_verifies_real_https_jwks_and_api_bootstrap_uses_it(self):
        from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
        from lib.axiom_runtime.contracts import repository_identity
        import base64
        with jwks_server(self.root, self.signing) as (origin, ca, visits):
            token = self.signing.token(issuer=origin)
            principal = self.verifier(origin, str(ca)).verify(token)
            self.assertTrue(principal.permits('repository', 'operator'))
            repo = {'provider': 'github', 'instance': 'https://github.com',
                    'native_id': '42', 'path': 'team/project'}
            repo_id = repository_identity(repo)[0]
            config = {'state_root': str(self.root/'state'), 'database': {'driver': 'sqlite'},
                'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(),
                'repositories': [repo], 'oidc': {'issuer': origin, 'audience': AUDIENCE,
                    'jwks_url': origin+'/jwks', 'ca_file': str(ca),
                    'grants': {'alice': {repo_id: ['operator']}}}}
            path = self.root/'runtime.json'
            path.write_text(json.dumps(config)); path.chmod(0o600)
            loaded = load_config(path)
            app = create_api(loaded, create_runtime(loaded))
            self.assertEqual(request(app, '/repositories', token=token).status_code, 200)
            config['oidc']['ca_file'] = None
            path.write_text(json.dumps(config))
            self.assertEqual(request(app, '/repositories', token=token).status_code, 401)
            self.assertGreaterEqual(visits.count('/jwks'), 2)

    def test_untrusted_ca_and_trusted_wrong_hostname_fail_closed(self):
        for hostname, trust in [('localhost', False), ('wrong.example.test', True)]:
            with self.subTest(hostname=hostname):
                with jwks_server(self.root, self.signing, hostname=hostname) as (origin, ca, visits):
                    verifier = self.verifier(origin, str(ca) if trust else None)
                    with self.assertRaises(AuthenticationError) as error:
                        verifier.verify(self.signing.token(issuer=origin))
                    self.assertEqual(error.exception.code, 'identity_keys_unavailable')
                    self.assertEqual(visits, [])

    def test_trusted_https_redirect_is_not_followed(self):
        with jwks_server(self.root, self.signing) as (origin, ca, visits):
            with self.assertRaises(AuthenticationError):
                self.verifier(origin, str(ca), '/redirect').verify(self.signing.token(issuer=origin))
            self.assertEqual(visits, ['/redirect'])

    def test_invalid_ca_configuration_rejected_before_startup(self):
        for path in ('relative.pem', '', str(self.root/'missing.pem'), 17, False):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.verifier('https://identity.example', path)
        invalid = self.root/'not-a-cert.pem'
        invalid.write_text('invalid certificate')
        with self.assertRaises(ValueError):
            self.verifier('https://identity.example', str(invalid))


if __name__ == '__main__':
    unittest.main()
