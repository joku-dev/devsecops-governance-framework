"""Actual native HTTPS CLI/API/worker with explicit test CA and identity."""
import base64
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'services/control-center-api'),str(ROOT/'services/control-center-api/tests')]
import httpx
from lib.axiom_runtime.contracts import repository_identity
from test_runtime_api import SigningFixture,AUDIENCE
from test_runtime_jwks_tls import jwks_server


class NativeHttpsIntegrationTests(unittest.TestCase):
    def test_https_authenticated_job_restart_and_no_plaintext_fallback(self):
        with tempfile.TemporaryDirectory(prefix='axiom-native-https-SYNTHETIC-') as name:
            root=Path(name);owned=[];logs=[]
            with socket.socket() as selected:selected.bind(('127.0.0.1',0));port=selected.getsockname()[1]
            repo={'provider':'github','instance':'https://github.com','native_id':'42','path':'SYNTHETIC/project'}
            repo_id=repository_identity(repo)[0];signing=SigningFixture()
            def start(action,*args):
                log=(root/(action+'-'+str(len(owned))+'.log')).open('wb');logs.append(log)
                p=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/axiom_runtime.py'),action,
                    '--config',str(root/'runtime.json'),*args],cwd=root,
                    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},stdout=log,stderr=subprocess.STDOUT)
                owned.append(p);return p
            def ready(client,process):
                until=time.monotonic()+20
                while time.monotonic()<until:
                    if process.poll() is not None:self.fail('owned HTTPS API exited before health')
                    try:
                        if client.get('/api/runtime/v1/health').status_code==200:return
                    except httpx.HTTPError:pass
                    time.sleep(.05)
                self.fail('owned HTTPS API health deadline')
            try:
                with jwks_server(root,signing) as (issuer,ca,visits):
                    config={'state_root':str(root/'state'),'database':{'driver':'sqlite'},
                        'evidence_key_base64':base64.b64encode(bytes(range(32))).decode(),'repositories':[repo],
                        'oidc':{'issuer':issuer,'audience':AUDIENCE,'jwks_url':issuer+'/jwks','ca_file':str(ca),
                            'grants':{'alice':{repo_id:['operator']},'reader':{repo_id:['viewer']}}}}
                    (root/'runtime.json').write_text(json.dumps(config));(root/'runtime.json').chmod(0o600)
                    args=['--port',str(port),'--tls-cert-file',str(root/'server.pem'),
                          '--tls-key-file',str(root/'server-key.pem')]
                    api=start('serve',*args)
                    context=ssl.create_default_context(cafile=ca)
                    context.minimum_version=ssl.TLSVersion.TLSv1_3
                    with httpx.Client(base_url='https://localhost:'+str(port),
                            verify=context,trust_env=False,timeout=5) as client:
                        ready(client,api)
                        with self.assertRaises(httpx.HTTPError):
                            httpx.get('http://127.0.0.1:'+str(port)+'/api/runtime/v1/health',trust_env=False,timeout=3)
                        with self.assertRaises(httpx.ConnectError):
                            httpx.get('https://localhost:'+str(port)+'/api/runtime/v1/health',trust_env=False,timeout=3)
                        old=ssl.create_default_context(cafile=ca)
                        old.minimum_version=ssl.TLSVersion.TLSv1_2
                        old.maximum_version=ssl.TLSVersion.TLSv1_2
                        with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
                            with self.assertRaises(ssl.SSLError):old.wrap_socket(raw,server_hostname='localhost')
                        self.assertEqual(client.get('/api/runtime/v1/repositories').status_code,401)
                        headers={'Authorization':'Bearer '+signing.token(issuer=issuer),
                                 'Idempotency-Key':'SYNTHETIC-native-https'}
                        body={'kind':'intake_evidence','repository_id':repo_id,'payload':{
                            'content_base64':base64.b64encode(b'SYNTHETIC native HTTPS evidence').decode(),
                            'metadata':{'revision':'a'*40,'run_id':'SYNTHETIC-native-https'}}}
                        reader={**headers,'Authorization':'Bearer '+signing.token(subject='reader',issuer=issuer)}
                        self.assertEqual(client.post('/api/runtime/v1/jobs',headers=reader,json=body).status_code,403)
                        submitted=client.post('/api/runtime/v1/jobs',headers=headers,json=body)
                        self.assertEqual(submitted.status_code,202,submitted.text);job=submitted.json()['job']['id']
                        worker=start('worker','--once');self.assertEqual(worker.wait(timeout=20),0)
                        result=client.get('/api/runtime/v1/jobs/'+job,headers=headers).json()['job']
                        self.assertEqual(result['state'],'succeeded');self.assertTrue(visits)
                        self.assertEqual(result['result']['verification']['provenance'],'unverified')
                        api.terminate();api.wait(timeout=30)
                        api=start('serve',*args);ready(client,api)
                        self.assertEqual(client.get('/api/runtime/v1/jobs/'+job,headers=headers).json()['job']['state'],'succeeded')
                        repeated=client.post('/api/runtime/v1/jobs',headers=headers,json=body)
                        self.assertEqual(repeated.status_code,202,repeated.text)
                        self.assertEqual(repeated.json()['job']['id'],job)
            finally:
                for p in owned:
                    if p.poll() is None:p.terminate()
                for p in owned:
                    try:p.wait(timeout=10)
                    except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
                for log in logs:log.close()
                self.assertTrue(all(p.poll() is not None for p in owned))
