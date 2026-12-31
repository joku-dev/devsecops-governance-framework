"""TEST ONLY: real runtime, durable worker and ephemeral HTTPS IdP composition.

No test endpoint or identity is included in runtime images or signed packages.
"""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import sys
from threading import Event
from urllib.parse import urlsplit

from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
from lib.axiom_runtime.contracts import repository_identity


def _seed_histories(application, identifier):
    """Two genuine fixture ledgers and one incomplete copy, isolated from the default reader."""
    from tempfile import TemporaryDirectory
    from lib.governance_lifecycle.store import load_transactions
    from run_governance_lifecycle_closure_demo import run_closure_demo
    from run_governance_lifecycle_exception_demo import run_exception_demo

    for demo in (run_closure_demo, run_exception_demo):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            demo(root/'ledger', root/'index.json', root/'report.md')
            index = json.loads((root/'index.json').read_bytes())
            transactions = load_transactions(root/'ledger')
            metadata = dict(profile='axiom-synthetic-lifecycle-v1', repository_id=identifier,
                            finding_id=index['findings'][0]['finding_id'],
                            head_digest=index['ledger_head_ref']['digest'])
            for rows in ([transactions, transactions[:-1]] if demo is run_closure_demo else [transactions]):
                content = json.dumps(dict(transactions=rows, as_of=index['as_of'])).encode()
                application.evidence.put(identifier, content, metadata)


def create_app():
    if os.environ.get('AXIOM_TEST_RELEASE_ROOT'):
        release=Path(os.environ['AXIOM_TEST_RELEASE_ROOT']).resolve()
        import lib.axiom_runtime.bootstrap as core_bootstrap
        import axiom_control_center.app as api_app
        assert Path(core_bootstrap.__file__).resolve().is_relative_to(release)
        assert Path(api_app.__file__).resolve().is_relative_to(release)
        # None of the application/runtime modules may resolve from the checkout.
        for name,module in tuple(sys.modules.items()):
            if name.startswith(('lib.axiom_runtime','axiom_control_center')) and getattr(module,'__file__',None):
                assert Path(module.__file__).resolve().is_relative_to(release),name
    issuer=os.environ['AXIOM_OIDC_ISSUER']
    origin=os.environ['AXIOM_PUBLIC_ORIGIN']
    if any(urlsplit(url).hostname not in {'localhost','127.0.0.1','::1'} for url in (issuer,origin)):
        raise ValueError('Test runtime requires loopback origins')
    state=Path(os.environ['TEST_RUNTIME_STATE'])
    state.mkdir(mode=0o700)
    repository={'provider':'github','instance':'https://github.com','native_id':'42',
                'path':'test/runtime-fixture','display_name':'V2.1 Runtime Test'}
    identifier=repository_identity(repository)[0]
    history = dict(repository, native_id='43', path='synthetic/governance-lifecycle', display_name='Lifecycle Test')
    history_id = repository_identity(history)[0]
    config={
        'state_root':str(state), 'database':{'driver':'sqlite'},
        'evidence_key_base64':base64.b64encode(secrets.token_bytes(32)).decode(),
        'repositories':[repository, history],
        'oidc':{'issuer':issuer,'audience':'axiom-runtime-test','jwks_url':issuer+'/jwks',
            'grants':{'test-reader':{identifier:['operator']},
                      'test-history':{identifier:['viewer'], history_id:['viewer']}},
            'browser':{'client_id':os.environ['AXIOM_OIDC_CLIENT_ID'],
                'client_secret':Path(os.environ['AXIOM_OIDC_CLIENT_SECRET_FILE']).read_text().rstrip('\r\n'),
                'redirect_uri':origin+'/api/v1/auth/callback',
                'authorization_endpoint':issuer+'/authorize','token_endpoint':issuer+'/token',
                'ca_file':os.environ['AXIOM_OIDC_CA_FILE'],
                'session_key_base64':base64.b64encode(secrets.token_bytes(32)).decode(),
                'snapshot_policy':json.loads(Path(os.environ['AXIOM_AUTHORIZATION_FILE']).read_text())}}}
    # Keep operator configuration separate from the durable state footprint.
    # Fresh initialization must not mistake it for retained application work.
    path=state.with_name(state.name+'-runtime.json')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as stream:json.dump(config,stream)
    admitted=load_config(path)
    application=create_runtime(admitted)
    _seed_histories(application, history_id)
    app=create_api(admitted,application)
    @asynccontextmanager
    async def lifespan(_):
        stopped=Event()
        async def worker():
            while not stopped.is_set():
                await asyncio.to_thread(application.jobs.run_one,application.handlers,
                                        worker_id='test-only-browser-worker',stop_event=stopped)
                await asyncio.sleep(.1)
        task=asyncio.create_task(worker())
        try:
            yield
        finally:
            stopped.set()
            await task
    app.router.lifespan_context=lifespan
    return app
