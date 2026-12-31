"""Real signed OIDC exchange into both snapshot and durable runtime services."""
import base64
import json
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
import httpx2

from axiom_control_center.identity import SESSION_COOKIE
from axiom_control_center.runtime_api import PREFIX
from axiom_control_center.runtime_auth import JwtAccessVerifier
from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
from lib.axiom_runtime.contracts import repository_identity
from oidc_test_provider import TestProvider
from test_runtime_api import SigningFixture

ORIGIN='https://control.example.test'
SNAPSHOT='/api/v1/repositories/joku-dev/ha-CPsWMS'


class SharedIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root=Path(self.directory.name)
        # Public fixture value shared only with this in-process provider.
        fixture_id = 'synthetic-oidc-' + root.name
        self.provider=TestProvider(client_secret=fixture_id)
        repository={'provider':'github','instance':'https://github.com','native_id':'42','path':'group/project'}
        self.repository_id=repository_identity(repository)[0]
        self.config={
            'state_root':str(root/'state'), 'database':{'driver':'sqlite'},
            'evidence_key_base64':base64.b64encode(bytes(range(32))).decode(),
            'repositories':[repository],
            'oidc':{'issuer':self.provider.issuer,'audience':'axiom-runtime',
                    'jwks_url':self.provider.issuer+'/jwks',
                    'grants':{'test-reader':{self.repository_id:['operator']},
                              'test-noaccess':{self.repository_id:['viewer']}},
                    'browser':{'client_id':self.provider.client_id,'client_secret':fixture_id,
                        'authorization_endpoint':self.provider.issuer+'/authorize',
                        'token_endpoint':self.provider.issuer+'/token',
                        'redirect_uri':ORIGIN+'/api/v1/auth/callback',
                        'session_key_base64':base64.b64encode(bytes(reversed(range(32)))).decode(),
                        'snapshot_policy':{'version':1,'grants':[{
                            'issuer':self.provider.issuer,'group':'axiom-readers','role':'reader',
                            'repositories':['joku-dev/ha-CPsWMS']}, {
                            'issuer':self.provider.issuer,'subject':'test-second-reader','role':'reader',
                            'repositories':['joku-dev/ha-CPsWMS']}]}}}}
        self.path=root/'runtime.json'
        self.save_config()
        self.application=create_runtime(load_config(self.path))
        self.app=self.make_app()
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url=ORIGIN)
        self.idp=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=self.provider.app),base_url=self.provider.issuer)

    def save_config(self):
        # Exercise real file reloads. No readable intermediate file or partial JSON.
        with tempfile.NamedTemporaryFile(mode='w', dir=self.path.parent, delete=False) as pending:
            self.assertEqual(Path(pending.name).stat().st_mode & 0o777, 0o600)
            json.dump(self.config, pending)
        Path(pending.name).replace(self.path)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def make_app(self):
        return create_api(load_config(self.path), self.application,
                          oidc_transport_factory=lambda:httpx2.ASGITransport(app=self.provider.app))

    async def asyncTearDown(self):
        await self.client.aclose();await self.idp.aclose()

    async def pending(self, account='reader'):
        start=await self.client.get('/api/v1/auth/login')
        self.assertEqual(start.status_code,303)
        page=await self.idp.get(start.headers['location'])
        ticket=re.search(r'name="request_id" value="([A-Za-z0-9_-]+)"',page.text).group(1)
        authorization=await self.idp.get('/test-login',params={'request_id':ticket,'account':account})
        return authorization.headers['location']

    async def login(self, account='reader'):
        callback=await self.pending(account)
        response=await self.client.get(callback)
        self.assertEqual(response.headers['location'],ORIGIN+'/',response.text)
        return (await self.client.get('/api/v1/auth/session')).json()

    async def submit(self, csrf, **headers):
        return await self.client.post(PREFIX+'/jobs',headers={
            'Origin':ORIGIN,'X-AXIOM-CSRF':csrf,'Idempotency-Key':'shared-intake',**headers},json={
                'kind':'intake_evidence','repository_id':self.repository_id,
                'payload':{'content_base64':base64.b64encode(b'actual imported evidence').decode(),
                           'metadata':{'revision':'a'*40,'run_id':'1'}}})

    async def test_one_login_drives_snapshot_and_runtime_worker_without_tokens_in_browser(self):
        for path in (SNAPSHOT,PREFIX+'/repositories'):
            self.assertEqual((await self.client.get(path)).status_code,401)
        session=await self.login()
        self.assertTrue(session['runtime_enabled'])
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,200)
        runtime=(await self.client.get(PREFIX+'/session')).json()
        self.assertEqual(runtime['subject'],'test-reader')
        self.assertEqual(runtime['csrf'],session['csrf_token'])
        self.assertEqual(runtime['repository_roles'][self.repository_id],['operator'])
        self.assertEqual([c.name for c in self.client.cookies.jar],[SESSION_COOKIE])
        self.assertNotIn('access_token',json.dumps(runtime))
        response=await self.submit(runtime['csrf'])
        self.assertEqual(response.status_code,202,response.text)
        identifier=response.json()['job']['id']
        self.application.jobs.run_one(self.application.handlers)
        job=(await self.client.get(PREFIX+'/jobs/'+identifier)).json()['job']
        self.assertEqual(job['state'],'succeeded')
        self.assertEqual(job['result']['verification']['provenance'],'unverified')
        # Inspect actual configured state files, not a session API projection.
        raw=b''.join(p.read_bytes() for p in (self.path.parent/'state').rglob('*') if p.is_file())
        self.assertNotIn(self.client.cookies[SESSION_COOKIE].encode(),raw)
        self.assertNotIn(b'test-reader',raw)

    async def test_snapshot_reader_does_not_inherit_runtime_roles(self):
        await self.login('second-reader')
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,200)
        self.assertEqual((await self.client.get(PREFIX+'/repositories')).json()['repositories'],[])
        csrf=(await self.client.get(PREFIX+'/session')).json()['csrf']
        self.assertEqual((await self.submit(csrf)).status_code,404)

    async def test_runtime_viewer_needs_no_snapshot_reader_grant_and_cannot_operate(self):
        await self.login('noaccess')
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,404)
        session=(await self.client.get(PREFIX+'/session')).json()
        self.assertEqual(session['repository_roles'][self.repository_id],['viewer'])
        self.assertEqual((await self.submit(session['csrf'])).status_code,403)

    async def test_current_runtime_grant_revocation_applies_to_existing_shared_session(self):
        session=await self.login()
        self.config['oidc']['grants']={};self.save_config()
        self.assertEqual((await self.submit(session['csrf_token'])).status_code,404)
        self.assertEqual((await self.client.get(PREFIX+'/repositories')).json()['repositories'],[])
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,200)

    async def test_expiry_and_logout_close_both_workspaces_and_old_cookie_replay(self):
        for endpoint,header in [('/api/v1/auth/logout','X-CSRF-Token'),(PREFIX+'/auth/logout','X-AXIOM-CSRF')]:
            with self.subTest(endpoint=endpoint):
                session=await self.login()
                cookie=self.client.cookies[SESSION_COOKIE]
                response=await self.client.post(endpoint,headers={'Origin':ORIGIN,header:session['csrf_token']})
                self.assertEqual(response.status_code,204,response.text)
                self.assertNotIn(SESSION_COOKIE,self.client.cookies)
                for path in (SNAPSHOT,PREFIX+'/repositories'):
                    self.assertEqual((await self.client.get(path,headers={'Cookie':SESSION_COOKIE+'='+cookie})).status_code,401)
        await self.login()
        self.app.state.identity.store.clock=lambda:time.time()+7200
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,401)
        self.assertEqual((await self.client.get(PREFIX+'/repositories')).status_code,401)

    async def test_cross_origin_missing_and_duplicate_csrf_headers_reject_runtime_writes(self):
        session=await self.login();csrf=session['csrf_token']
        self.assertEqual((await self.submit(csrf,Origin='https://untrusted.example')).status_code,403)
        self.assertEqual((await self.submit('')).status_code,403)
        for duplicate in [('Origin',ORIGIN),('X-AXIOM-CSRF',csrf)]:
            response=await self.client.post(PREFIX+'/auth/logout',headers=[('Origin',ORIGIN),('X-AXIOM-CSRF',csrf),duplicate])
            self.assertEqual(response.status_code,403)

    async def test_shared_flow_and_session_survive_recomposition_but_callback_is_single_use(self):
        callback=await self.pending()
        self.app=self.make_app()
        await self.client.aclose()
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url=ORIGIN,cookies=self.client.cookies)
        response=await self.client.get(callback)
        self.assertEqual(response.headers['location'],ORIGIN+'/')
        self.app=self.make_app()
        cookies=self.client.cookies
        await self.client.aclose()
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url=ORIGIN,cookies=cookies)
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,200)
        self.assertEqual((await self.client.get(PREFIX+'/session')).status_code,200)
        rejected=await self.client.get(callback)
        self.assertIn('auth_error=login_failed',rejected.headers['location'])

    async def test_api_access_jwt_keeps_its_audience_and_never_authenticates_snapshot(self):
        signing=SigningFixture()
        with patch.object(JwtAccessVerifier,'_load',lambda _:signing.jwks()):
            app=self.make_app()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN) as client:
            token=signing.token(subject='test-reader',issuer=self.provider.issuer,audience='axiom-runtime')
            headers={'Authorization':'Bearer '+token}
            self.assertEqual((await client.get(PREFIX+'/repositories',headers=headers)).status_code,200)
            self.assertEqual((await client.get(SNAPSHOT,headers=headers)).status_code,401)
            wrong=signing.token(subject='test-reader',issuer=self.provider.issuer,audience=self.provider.client_id)
            self.assertEqual((await client.get(PREFIX+'/repositories',headers={'Authorization':'Bearer '+wrong})).status_code,401)

    async def test_old_callback_profile_requires_explicit_migration_and_bad_identity_never_falls_back(self):
        self.config['oidc']['browser']['redirect_uri']=ORIGIN+PREFIX+'/auth/callback'
        self.save_config()
        with self.assertRaisesRegex(ValueError,'shared_identity_callback_migration_required'):
            self.make_app()
        self.provider.metadata_overrides['issuer']='https://wrong-issuer.example'
        denied=await self.client.get('/api/v1/auth/login')
        self.assertIn('auth_error=login_unavailable',denied.headers['location'])
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,401)
        self.assertEqual((await self.client.get(PREFIX+'/repositories')).status_code,401)

    async def test_native_configured_endpoints_must_match_verified_discovery(self):
        for field in ('authorization_endpoint', 'token_endpoint'):
            with self.subTest(field=field):
                original=self.config['oidc']['browser'][field]
                self.config['oidc']['browser'][field]=self.provider.issuer+'/different-endpoint'
                self.save_config()
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.make_app()),base_url=ORIGIN) as client:
                    result=await client.get('/api/v1/auth/login')
                    self.assertIn('auth_error=login_unavailable',result.headers['location'])
                    self.assertEqual((await client.get(SNAPSHOT)).status_code,401)
                self.config['oidc']['browser'][field]=original

    async def test_corrupted_encrypted_identity_state_is_unavailable_without_public_fallback(self):
        await self.login()
        with self.application.jobs.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_sessions SET document='{}'")
        for path in ('/api/v1/auth/session',SNAPSHOT,PREFIX+'/repositories'):
            with self.subTest(path=path):
                response=await self.client.get(path)
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.json(),{'detail':{'code':'identity_store_unavailable'}})
                self.assertEqual(response.headers['cache-control'],'no-store')

    async def test_changed_identity_profile_closes_both_workspaces_until_restart(self):
        await self.login()
        self.config['oidc']['browser']['snapshot_policy']['grants']=[]
        self.save_config()
        for path in ('/api/v1/auth/session',SNAPSHOT,PREFIX+'/repositories'):
            self.assertEqual((await self.client.get(path)).status_code,401)
        self.app=self.make_app()
        cookies=self.client.cookies
        await self.client.aclose()
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url=ORIGIN,cookies=cookies)
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,401)
        # Snapshot grants belong to the authenticated session; require a fresh
        # login after policy change instead of reviving old cached grants.
        await self.login()
        self.assertEqual((await self.client.get(SNAPSHOT)).status_code,404)
        self.assertEqual((await self.client.get(PREFIX+'/repositories')).status_code,200)

    async def test_invalid_private_configuration_is_unavailable_without_leaking_paths(self):
        await self.login()
        self.path.write_text('{invalid private JSON')
        for path in ('/api/v1/auth/session',SNAPSHOT,PREFIX+'/repositories'):
            response=await self.client.get(path)
            self.assertEqual(response.status_code,503)
            self.assertNotIn(str(self.path),response.text)
