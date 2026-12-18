"""Actual JWT/SQLite/ASGI boundary checks; the recording service is not kernel proof."""
import asyncio
from pathlib import Path
import secrets
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit
import httpx
from fastapi import FastAPI
from axiom_control_center.runtime_api import PREFIX, RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, EncryptedBrowserSessions, OidcBrowser
from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore
from test_runtime_api import SigningFixture, request

UPDATE='a'*32
OLD='job_'+'b'*32
NEW='job_'+'c'*32

class RecordingUpdateService:
    def __init__(self):self.calls=[];self.before_check=lambda:None
    def package_update_status(self,**fields):
        self.calls.append(('status',fields['actor']));self.before_check();fields['check']()
        return {'scope':'transport-fixture','update_id':UPDATE}
    def package_update_admit(self,update_id,**fields):
        self.calls.append(('admit',update_id));self.before_check();fields['check']()
        return {'scope':'transport-fixture','update_id':update_id}
    def package_update_reprepare(self,update_id,old,key,**fields):
        self.calls.append(('reprepare',update_id,old,key,fields['selection']));self.before_check();fields['check']()
        return {'update_id':update_id,'old_job_id':old,'new_job_id':NEW,'state':'queued'}

class PackageUpdateApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.signing=SigningFixture()
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.store=SQLiteStore(Path(directory.name)/'state.sqlite');self.addCleanup(self.store.close)
        self.jobs=RuntimeJobs(self.store)
        self.repos=[self.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':str(i),'path':'test/repo'+str(i)})['id'] for i in (1,2)]
        self.grants={'operator':{repo:['operator'] for repo in self.repos},'partial':{self.repos[0]:['operator']},'reader':{repo:['viewer'] for repo in self.repos}}
        self.policy=AccessPolicy(self.grants);self.verifier=self.signing.verifier(self.policy)
        self.service=RecordingUpdateService();self.http=FastAPI()
        self.http.include_router(create_runtime_api(self.jobs,self.verifier,application=self.service));self.http.add_middleware(RuntimeRequestBoundary)
    def call(self,path='/package-updates',subject='operator',**options):
        token=None if subject is None else self.signing.token(subject=subject)
        return request(self.http,path,token=token,**options)
    def test_whole_installation_authorization_precedes_any_status_or_mutation(self):
        for subject,status in ((None,401),('reader',403),('partial',403)):
            self.assertEqual(self.call(subject=subject).status_code,status)
            self.assertEqual(self.call('/package-updates/'+UPDATE+'/admit',subject,method='POST',body={}).status_code,status)
        self.assertEqual(self.service.calls,[])
    def test_status_uses_current_actor_and_disables_cache(self):
        response=self.call();self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers['cache-control'],'no-store');self.assertEqual(response.headers['x-content-type-options'],'nosniff')
        self.assertNotEqual(self.service.calls[0][1],'operator')
    def test_reprepare_passes_only_ids_and_new_request_key(self):
        selection=[{'source_kind':'job','source_id':OLD,'target_id':NEW}]
        response=self.call('/package-updates/'+UPDATE+'/reprepare',method='POST',body={'old_job_id':OLD,'selection':selection},headers={'Idempotency-Key':'new-operation'})
        self.assertEqual(response.status_code,202,response.text)
        self.assertEqual(self.service.calls,[('reprepare',UPDATE,OLD,'new-operation',selection)])
        self.assertEqual(response.json()['new_job_id'],NEW)
    def test_private_paths_actor_and_server_bindings_cannot_enter_api(self):
        for field in ('source_root','target_root','trust_registry','private_key_path','encryption_key_base64','actor','approval','binding'):
            result=self.call('/package-updates/'+UPDATE+'/admit',method='POST',body={field:'PRIVATE_CANARY'})
            self.assertEqual(result.status_code,422)
        bad={'old_job_id':OLD,'selection':[{'source_kind':'job','source_id':OLD,'target_id':NEW,'binding':'PRIVATE_CANARY'}]}
        self.assertEqual(self.call('/package-updates/'+UPDATE+'/reprepare',method='POST',body=bad,headers={'Idempotency-Key':'new'}).status_code,422)
        self.assertEqual(self.service.calls,[])
    def test_invalid_key_and_selection_bounds_never_reach_service(self):
        for key in ('','x'*129,'space key'):
            self.assertEqual(self.call('/package-updates/'+UPDATE+'/reprepare',method='POST',body={'old_job_id':OLD},headers={'Idempotency-Key':key}).status_code,400)
        selection=[{'source_kind':'job','source_id':OLD,'target_id':NEW}]*129
        self.assertEqual(self.call('/package-updates/'+UPDATE+'/reprepare',method='POST',body={'old_job_id':OLD,'selection':selection},headers={'Idempotency-Key':'new'}).status_code,422)
        self.assertEqual(self.service.calls,[])
    def test_revocation_during_service_check_is_not_converted_to_503_or_success(self):
        self.service.before_check=lambda:setattr(self.verifier,'policy',AccessPolicy({'operator':{self.repos[0]:['operator']}}))
        response=self.call('/package-updates/'+UPDATE+'/admit',method='POST',body={})
        self.assertEqual(response.status_code,403,response.text)
    def test_private_failure_text_never_enters_transport(self):
        def fail():raise ValueError('PRIVATE_CANARY /private/operator/key')
        self.service.before_check=fail
        response=self.call();self.assertEqual(response.status_code,503)
        self.assertNotIn('PRIVATE_CANARY',response.text);self.assertNotIn('/private/',response.text)
    def test_real_browser_cookie_requires_csrf_before_update_admission(self):
        async def run():
            observed={};sessions=EncryptedBrowserSessions(self.store,secrets.token_bytes(32))
            def exchange(values):
                return {'token_type':'Bearer','access_token':self.signing.token(subject='operator'),
                    'id_token':self.signing.token(subject='operator',audience='browser-client',typ='JWT',nonce=observed['nonce'])}
            browser=OidcBrowser(verifier=self.verifier,sessions=sessions,authorization_endpoint='https://identity.example/authorize',token_endpoint='https://identity.example/token',client_id='browser-client',client_secret='test-only',redirect_uri='https://control.example'+PREFIX+'/auth/callback',exchange=exchange)
            app=FastAPI();app.include_router(create_runtime_api(self.jobs,self.verifier,application=self.service,browser=browser))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://control.example') as client:
                start=await client.get(PREFIX+'/auth/login');query=parse_qs(urlsplit(start.headers['location']).query);observed['nonce']=query['nonce'][0]
                callback=await client.get(PREFIX+'/auth/callback',params={'code':'test-only','state':query['state'][0]});self.assertEqual(callback.status_code,303,callback.text)
                csrf=(await client.get(PREFIX+'/session')).json()['csrf']
                denied=await client.post(PREFIX+'/package-updates/'+UPDATE+'/admit',json={});self.assertEqual(denied.status_code,403);self.assertEqual(self.service.calls,[])
                good=await client.post(PREFIX+'/package-updates/'+UPDATE+'/admit',json={},headers={'Origin':'https://control.example','X-AXIOM-CSRF':csrf});self.assertEqual(good.status_code,200,good.text)
        asyncio.run(run())


class PackageUpdatePrivateRequestTests(unittest.TestCase):
    """Real CLI parsing/private reads; no signed-package or update-kernel claim."""
    def setUp(self):
        import base64, json, os
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup);self.folder=Path(directory.name)
        self.root=Path(__file__).resolve().parents[3]
        self.config=self.folder/'runtime.json'
        self.config.write_text(json.dumps({'state_root':str(self.folder/'state'),'database':{'driver':'sqlite'},
            'evidence_key_base64':base64.b64encode(os.urandom(32)).decode(),
            'repositories':[{'provider':'github','instance':'https://github.com','native_id':'901','path':'test/update'}],
            'oidc':{'issuer':'https://identity.example','audience':'axiom','jwks_url':'https://identity.example/jwks','grants':{}}}))
        self.config.chmod(0o600);self.request=self.folder/'request.json';self.request.write_text('{}');self.request.chmod(0o600)
    def cli(self,path=None):
        import os, subprocess, sys
        return subprocess.run([sys.executable,str(self.root/'scripts/axiom_runtime.py'),'package-update-status','--config',str(self.config),'--subject','reader','--request-file',str(path or self.request)],
            cwd=self.root,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),capture_output=True,text=True,timeout=15)
    def assert_private_failure(self,result):
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertNotIn('PRIVATE_CANARY',result.stdout+result.stderr);self.assertNotIn(str(self.folder),result.stdout+result.stderr)
        self.assertNotIn('Traceback',result.stderr)
    def test_world_readable_secret_request_is_refused(self):
        self.request.write_text('{"encryption_key_base64":"PRIVATE_CANARY"}');self.request.chmod(0o644)
        self.assert_private_failure(self.cli())
    def test_symlink_and_fifo_are_refused_without_following_or_blocking(self):
        import os
        link=self.folder/'link';link.symlink_to(self.request);self.assert_private_failure(self.cli(link))
        fifo=self.folder/'fifo';os.mkfifo(fifo,0o600);self.assert_private_failure(self.cli(fifo))
    def test_oversized_private_request_is_refused_before_json_decode(self):
        self.request.write_bytes(b' '*1024**2+b'PRIVATE_CANARY');self.assert_private_failure(self.cli())
    def test_duplicate_keys_and_actor_spoof_are_refused_without_private_traceback(self):
        for raw in ('{"update_id":"PRIVATE_CANARY","update_id":"duplicate"}','{"actor":"PRIVATE_CANARY"}'):
            self.request.write_text(raw);self.assert_private_failure(self.cli())


class PackageUpdateMarkerPortTests(unittest.TestCase):
    """Real lease and metadata negatives; no fake capability is ever accepted."""
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.folder=Path(directory.name);self.folder.chmod(0o700)
        self.store=SQLiteStore(self.folder/'runtime.sqlite3');self.addCleanup(self.store.close)
        self.jobs=RuntimeJobs(self.store)
        self.repo=self.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'901','path':'test/marker-port'})['id']
        self.job=self.jobs.submit('intake_evidence',self.repo,{'content_base64':'ZGF0YQ==','metadata':{}},actor='port-test-operator',idempotency_key='initial')
        self.before=self.jobs.get(self.job['id']);self.events_before=self.jobs.events(self.job['id'])
    def invoke(self,**changes):
        fields={'job_id':self.job['id'],'update_id':UPDATE,'intent_digest':'d'*128,'actor':'port-test-operator',**changes}
        with self.store.transaction() as session:self.jobs._append_package_update_marker(session,**fields)
    def unchanged(self):
        self.assertEqual(self.jobs.get(self.job['id']),self.before)
        self.assertEqual(self.jobs.events(self.job['id']),self.events_before)
    def test_missing_fake_and_shared_operator_capabilities_cannot_append(self):
        from lib.axiom_runtime.snapshots import RuntimeLease
        for capability in (None,object()):
            self.store._recovery_operator_lease=capability
            with self.assertRaisesRegex(RuntimeFault,'package_update_exclusive_operator_lease_required'):self.invoke()
            self.unchanged()
        with RuntimeLease(self.folder) as shared:
            self.store._recovery_operator_lease=shared
            with self.assertRaisesRegex(RuntimeFault,'package_update_exclusive_operator_lease_required'):self.invoke()
        self.unchanged()
    def test_actual_exclusive_capability_does_not_admit_malformed_marker_fields(self):
        from lib.axiom_runtime.snapshots import RuntimeLease
        with RuntimeLease(self.folder,exclusive=True) as lease:
            self.store._recovery_operator_lease=lease
            for fields in ({'job_id':'foreign/path'},{'update_id':'a'*33},{'intent_digest':'z'*128}):
                with self.assertRaisesRegex(RuntimeFault,'package_update_marker_invalid'):self.invoke(**fields)
        self.unchanged()
    def test_actual_exclusive_capability_cannot_create_a_marker_for_missing_job(self):
        from lib.axiom_runtime.snapshots import RuntimeLease
        with RuntimeLease(self.folder,exclusive=True) as lease:
            self.store._recovery_operator_lease=lease
            with self.assertRaisesRegex(RuntimeFault,'job_not_found'):self.invoke(job_id='job_'+'e'*32)
        self.unchanged()
    def test_target_identity_header_is_authenticated_before_any_marker_append(self):
        from lib.axiom_runtime.snapshots import RuntimeLease
        with RuntimeLease(self.folder,exclusive=True) as lease:
            self.store._recovery_operator_lease=lease
            with self.store.transaction() as session:
                session.execute('UPDATE axiom_runtime_jobs SET actor=? WHERE id=?',('tampered-fixture-actor',self.job['id']))
            try:
                with self.assertRaisesRegex(RuntimeFault,'job_metadata_integrity_failed'):self.invoke()
            finally:
                with self.store.transaction() as session:
                    session.execute('UPDATE axiom_runtime_jobs SET actor=? WHERE id=?',(self.job['actor'],self.job['id']))
        self.unchanged()
