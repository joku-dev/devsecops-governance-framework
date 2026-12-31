"""Real TLS with SYNTHETIC ephemeral credentials; no operator trust enrollment."""
import base64
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from lib.axiom_runtime import native_tls


def certificates(root):
    # Relocated pinned OpenSSL binaries need no host openssl.cnf for this fixture.
    (root/'openssl.cnf').write_text('[req]\ndistinguished_name=dn\nx509_extensions=ca\n'
        '[dn]\nCN=SYNTHETIC native TLS TEST CA\n[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n'
        'keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n'
        'authorityKeyIdentifier=keyid:always\n')
    def run(*args):
        subprocess.run(['openssl', *args], cwd=root, check=True, capture_output=True, timeout=20,
                       env={**os.environ,'OPENSSL_CONF':str(root/'openssl.cnf')})
    run('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
        '-subj', '/CN=SYNTHETIC native TLS TEST CA', '-keyout', 'ca.key', '-out', 'ca.pem')
    run('req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=localhost',
        '-keyout', 'server.key', '-out', 'server.csr')
    (root/'extensions').write_text('basicConstraints=critical,CA:FALSE\n'
        'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n'
        'subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n')
    run('x509', '-req', '-in', 'server.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key',
        '-CAcreateserial', '-days', '1', '-extfile', 'extensions', '-out', 'server.pem')
    (root/'server.key').chmod(0o600)
    for path in (root/'ca.pem',root/'server.pem'):
        path.chmod(0o644)
    return root/'ca.pem', root/'server.pem', root/'server.key'


class NativeTLSTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='axiom-native-tls-SYNTHETIC-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.ca, self.cert, self.key = certificates(self.root)

    def exchange(self, client, hostname='localhost'):
        selected = native_tls.load_server_tls(self.cert, self.key)
        listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(); listener.settimeout(4)
        port = listener.getsockname()[1]; observations = []
        def serve():
            try:
                with listener.accept()[0] as raw:
                    with selected.context.wrap_socket(raw, server_side=True) as channel:
                        channel.settimeout(4)
                        observations.append(channel.version())
                        channel.recv(4096)
                        channel.sendall(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 9\r\n\r\nSYNTHETIC')
            except (ssl.SSLError, OSError):
                observations.append('handshake_refused')
            finally:listener.close()
        thread = threading.Thread(target=serve); thread.start()
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=4) as raw:
                with client.wrap_socket(raw, server_hostname=hostname) as channel:
                    self.assertEqual(channel.version(), 'TLSv1.3')
                    channel.sendall(b'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n')
                    return channel.recv(4096)
        finally:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive(), 'owned TLS test thread did not stop')

    def test_real_verified_tls13_connection(self):
        client = ssl.create_default_context(cafile=self.ca)
        client.minimum_version = ssl.TLSVersion.TLSv1_3
        response = self.exchange(client)
        self.assertIn(b'200 OK', response)
        self.assertIn(b'SYNTHETIC', response)

    def test_tls12_cannot_negotiate(self):
        client = ssl.create_default_context(cafile=self.ca)
        client.minimum_version = ssl.TLSVersion.TLSv1_2
        client.maximum_version = ssl.TLSVersion.TLSv1_2
        with self.assertRaises(ssl.SSLError) as caught:self.exchange(client)
        self.assertIn('PROTOCOL_VERSION', caught.exception.reason)

    def test_wrong_trust_and_hostname_are_refused(self):
        untrusted = ssl.create_default_context()
        untrusted.minimum_version = ssl.TLSVersion.TLSv1_3
        with self.assertRaises(ssl.SSLCertVerificationError) as caught:
            self.exchange(untrusted)
        self.assertIn(caught.exception.verify_code, (18, 19, 20, 21))
        trusted = ssl.create_default_context(cafile=self.ca)
        trusted.minimum_version = ssl.TLSVersion.TLSv1_3
        with self.assertRaises(ssl.SSLCertVerificationError) as caught:
            self.exchange(trusted, 'wrong.example')
        self.assertIn('Hostname mismatch', caught.exception.verify_message)

    def test_public_key_file_and_symlinks_are_refused(self):
        self.key.chmod(0o644)
        with self.assertRaisesRegex(ValueError, 'native_tls_material_invalid'):
            native_tls.load_server_tls(self.cert, self.key)
        self.key.chmod(0o600)
        for target in (self.cert, self.key):
            link = self.root/('link-'+target.name);link.symlink_to(target)
            with self.assertRaises(ValueError):
                native_tls.load_server_tls(link if target==self.cert else self.cert,
                                           link if target==self.key else self.key)

    def test_mismatched_and_encrypted_keys_refuse_without_prompting(self):
        other = self.root/'other';other.mkdir();_,_,key = certificates(other)
        with self.assertRaises(ValueError):native_tls.load_server_tls(self.cert, key)
        encrypted = self.root/'encrypted.key'
        subprocess.run(['openssl','pkey','-in',str(self.key),'-aes-256-cbc',
                        '-passout','pass:SYNTHETIC-only','-out',str(encrypted)],
                       capture_output=True,check=True,timeout=10,
                       env={**os.environ,'OPENSSL_CONF':str(self.root/'openssl.cnf')})
        encrypted.chmod(0o600)
        with self.assertRaises(ValueError):native_tls.load_server_tls(self.cert, encrypted)

    def test_checked_bytes_are_not_reopened_by_ssl(self):
        actual = native_tls.read_private_configuration
        def replace_after_read(path, **kwargs):
            raw = actual(path, **kwargs)
            self.cert.write_bytes(b'SYNTHETIC changed after descriptor read')
            return raw
        with patch.object(native_tls,'read_private_configuration',side_effect=replace_after_read):
            result = native_tls.load_server_tls(self.cert, self.key)
        self.assertEqual(result.context.minimum_version, ssl.TLSVersion.TLSv1_3)

    def test_deployment_identity_binds_health_ca_and_material(self):
        a = native_tls.deployment_metadata(self.cert,self.key,self.ca)
        b = native_tls.deployment_metadata(self.cert,self.key)
        self.assertNotEqual(a['bundle_id'],b['bundle_id'])
        self.assertEqual(a,native_tls.deployment_metadata(self.cert,self.key,self.ca))

    def test_deployment_snapshot_copies_the_checked_descriptor_bytes(self):
        original=self.cert.read_bytes();actual=native_tls.read_private_configuration
        def change_after_read(path,**kwargs):
            raw=actual(path,**kwargs);self.cert.write_bytes(b'SYNTHETIC changed after read');return raw
        with patch.object(native_tls,'read_private_configuration',side_effect=change_after_read):
            data=native_tls.deployment_material(self.cert,self.key,self.ca)
        entry=next(r for r in data['files'] if r['name']=='server-certificate.pem')
        self.assertEqual(base64.b64decode(entry['content_base64']),original)

    def test_cli_preflight_validates_tls_before_state_and_redacts_errors(self):
        config = self.root/'config.json'
        config.write_text(json.dumps({'state_root':str(self.root/'state'),'database':{'driver':'sqlite'},
            'evidence_key_base64':base64.b64encode(bytes(32)).decode(),'repositories':[],
            'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks'}}))
        config.chmod(0o600)
        argv=[sys.executable,'-B',str(ROOT/'scripts/axiom_runtime.py'),'check-config','--config',str(config),
              '--tls-cert-file',str(self.cert),'--tls-key-file',str(self.key)]
        result=subprocess.run(argv,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((self.root/'state').exists())
        self.key.chmod(0o644)
        argv[3]='serve'
        result=subprocess.run(argv,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,2,result.stderr)
        self.assertFalse((self.root/'state').exists())
        self.assertIn(b'[reason=native_tls_material_invalid]',result.stderr)
        self.assertNotIn(str(self.root).encode(),result.stdout+result.stderr)


try:
    import jinja2
except ImportError:
    jinja2 = None


@unittest.skipIf(jinja2 is None, 'Template rendering runs in the pinned deployment environment')
class NativeTLSUnitTemplateTests(unittest.TestCase):
    def test_tls_parent_guard_refuses_unsafe_existing_paths_before_installation(self):
        from jinja2 import Environment, StrictUndefined
        import yaml
        play=yaml.safe_load((ROOT/'infra/ansible/runtime.yml').read_text())[0]
        tasks=play['pre_tasks'];names=[task['name'] for task in tasks]
        observe=next(t for t in tasks if t['name']=='Inspect an existing TLS credential parent without following links')
        guard=next(t for t in tasks if t['name']=='Require a private root-owned TLS credential parent')
        self.assertFalse(observe['ansible.builtin.stat']['follow'])
        self.assertLess(names.index(guard['name']),names.index('End read-only package preflight in check mode'))
        expression=Environment(undefined=StrictUndefined).compile_expression(guard['ansible.builtin.assert']['that'][0])
        safe={'exists':True,'isdir':True,'islnk':False,'uid':0,'mode':'0700'}
        self.assertTrue(expression(axiom_v2_tls_parent={'stat':{'exists':False}}))
        self.assertTrue(expression(axiom_v2_tls_parent={'stat':safe}))
        for edit in ({'islnk':True},{'isdir':False},{'uid':1000},{'mode':'0755'}):
            with self.subTest(edit=edit):
                self.assertFalse(expression(axiom_v2_tls_parent={'stat':{**safe,**edit}}))

    def test_api_receives_tls_credentials_and_worker_does_not(self):
        from jinja2 import Environment, StrictUndefined
        template=Environment(undefined=StrictUndefined,trim_blocks=True).from_string(
            (ROOT/'infra/ansible/templates/runtime.service.j2').read_text())
        values={'axiom_v2_owner_marker':'# SYNTHETIC ownership','axiom_v2_base':'/opt/SYNTHETIC',
            'axiom_v2_state':'/var/lib/SYNTHETIC','axiom_v2_user':'SYNTHETIC-user',
            'axiom_v2_config_dir':'/etc/SYNTHETIC','axiom_v2_port':18768,
            'axiom_v2_tls_enabled':True,'axiom_v2_tls_bundle_id':'a'*128}
        api=template.render(item='api',**values);worker=template.render(item='worker',**values)
        self.assertIn('LoadCredential=server-private-key.pem:',api)
        self.assertIn('--tls-key-file %d/server-private-key.pem\nRestart=',api)
        self.assertNotIn('server-private-key',worker)
        self.assertNotIn('--tls-',worker)

    def test_existing_http_profile_needs_no_tls_variables(self):
        from jinja2 import Environment, StrictUndefined
        template=Environment(undefined=StrictUndefined,trim_blocks=True).from_string(
            (ROOT/'infra/ansible/templates/runtime.service.j2').read_text())
        text=template.render(item='api',axiom_v2_owner_marker='# SYNTHETIC',axiom_v2_base='/opt/SYNTHETIC',
            axiom_v2_state='/var/lib/SYNTHETIC',axiom_v2_user='SYNTHETIC',
            axiom_v2_config_dir='/etc/SYNTHETIC',axiom_v2_port=18768)
        self.assertNotIn('--tls-',text)
        self.assertIn('--port 18768\nRestart=',text)
