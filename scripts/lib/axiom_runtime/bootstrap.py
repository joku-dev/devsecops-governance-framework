"""Portable native bootstrap shared by macOS and Linux service entrypoints."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path


def load_config(path):
    path = Path(path).expanduser()
    from .permissions import read_private_configuration
    from .application import strict_json
    config = strict_json(read_private_configuration(path))
    required = {'state_root', 'database', 'evidence_key_base64', 'repositories', 'oidc'}
    if not isinstance(config, dict) or not required <= config.keys():
        raise ValueError('runtime_configuration_incomplete')
    if not isinstance(config['state_root'], str) or not isinstance(config['database'], dict) or not isinstance(config['oidc'], dict):
        raise ValueError('runtime_configuration_types_invalid')
    if not isinstance(config['repositories'], list):
        raise ValueError('repositories_list_required')
    from .contracts import repository_identity
    identities = [repository_identity(row)[0] for row in config['repositories']]
    if len(identities) != len(set(identities)):
        raise ValueError('duplicate_repository')
    if not Path(config['state_root']).is_absolute():
        raise ValueError('absolute_state_root_required')
    if len(base64.b64decode(config['evidence_key_base64'], validate=True)) != 32:
        raise ValueError('aes256_key_required')
    database = config['database']
    if database.get('driver') not in ('postgresql', 'sqlite'):
        raise ValueError('database_driver_invalid')
    if database['driver'] == 'postgresql' and not database.get('dsn'):
        raise ValueError('database_dsn_required')
    oidc = config['oidc']
    if not all(oidc.get(name) for name in ('issuer', 'audience', 'jwks_url')):
        raise ValueError('oidc_configuration_required')
    from urllib.parse import urlsplit
    for field in ('issuer', 'jwks_url'):
        url = urlsplit(oidc[field])
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.fragment:
            raise ValueError('oidc_https_endpoint_required')
    if oidc.get('ca_file') is not None:
        from axiom_control_center.runtime_auth import identity_tls_context
        identity_tls_context(oidc['ca_file'])
    if not isinstance(oidc.get('grants', {}), dict):
        raise ValueError('oidc_grants_invalid')
    if 'browser' in oidc:
        browser = oidc['browser']
        if not isinstance(browser, dict):
            raise ValueError('oidc_browser_invalid')
        for field in ('client_id', 'client_secret', 'redirect_uri', 'authorization_endpoint', 'token_endpoint'):
            if not isinstance(browser.get(field), str) or not browser[field]:
                raise ValueError('oidc_browser_incomplete')
        if len(base64.b64decode(browser.get('session_key_base64', ''), validate=True)) != 32:
            raise ValueError('session_aes256_key_required')
    config['_config_path'] = str(path.absolute())
    if 'github_review_sources' in config:
        from .review_snapshots import configured_sources
        configured_sources(config)
    return config


def configured_policy(config):
    """Use deployment grants, never provider roles or claims supplied in a job."""
    from .contracts import repository_identity
    from axiom_control_center.runtime_auth import AccessPolicy
    active = {repository_identity(row)[0] for row in config['repositories']}
    oidc = config['oidc']
    grants = {subject: {repo: roles for repo, roles in repositories.items() if repo in active}
              for subject, repositories in oidc.get('grants', {}).items()}
    return AccessPolicy(grants, service_subjects=oidc.get('service_subjects', []))


def create_runtime(config):
    from .application import RuntimeApplication
    from .evidence import EvidenceStore
    from .jobs import RuntimeJobs
    from .store import PostgresStore, SQLiteStore
    root = Path(config['state_root'])
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    from .snapshots import RuntimeLease
    lease = RuntimeLease(root, database=config['database'])
    store = evidence = originals = None
    try:
        database = config['database']
        from .recovery import bootstrap_admission
        bootstrap_admission(config, lease)
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        key = base64.b64decode(config['evidence_key_base64'], validate=True)
        database_key = HKDF(algorithm=hashes.SHA512(), length=32, salt=None,
                            info=b'axiom-runtime/database/v1').derive(key)
        store = (PostgresStore(database['dsn'], encryption_key=database_key, runtime_lease=lease)
                 if database['driver'] == 'postgresql'
                 else SQLiteStore(root / 'runtime.sqlite3', encryption_key=database_key, runtime_lease=lease))
        jobs = RuntimeJobs(store)
        for repository in config['repositories']:
            jobs.register_repository(repository)
        signer = None
        if config.get('evidence_trust_registry'):
            class CurrentEvidenceVerifier:
                def verify(self, content, metadata, signature):
                    from .crypto import CryptographySigner, CryptoError
                    from .packaging import load_trust_registry
                    current = load_config(config['_config_path']) if config.get('_config_path') else config
                    selected = current.get('evidence_trust_registry')
                    if not selected:
                        raise CryptoError('evidence_trust_registry_unavailable')
                    return CryptographySigner(load_trust_registry(selected)).verify(content, metadata, signature)
            signer = CurrentEvidenceVerifier()
        evidence = EvidenceStore(root / 'evidence', base64.b64decode(config['evidence_key_base64'], validate=True), signer=signer)
        if 'originals' in config:
            from .originals import OriginalStore
            from .streaming_snapshots import _original_options
            def original_admission():
                from .recovery import assert_not_retired
                lease.assert_current()
                with jobs.store.transaction(write=False) as session:
                    assert_not_retired(jobs, session)
            originals = OriginalStore(root / 'originals', key, signer=signer,
                admission_check=original_admission, **_original_options(config))
        def current_config():
            return load_config(config['_config_path']) if config.get('_config_path') else config

        def operator_config():
            from .recovery import _current
            return _current(config)

        def registry():
            from .providers import ProviderRegistry
            return ProviderRegistry(current_config().get('integrations', {}))

        def ci_registry():
            from .ci import CIRegistry
            return CIRegistry(current_config().get('ci_integrations', {}))

        def authorize(job):
            from .contracts import MutationNotStarted
            current = current_config()
            policy = configured_policy(current)
            issuer = current['oidc']['issuer']
            def permits(actor, role):
                return any(policy.principal({'sub': subject}, issuer).actor == actor
                           and policy.principal({'sub': subject}, issuer).permits(job['repository_id'], role)
                           for subject in policy.grants)
            required_role = 'reviewer' if job['kind'] == 'record_source_review' else 'operator'
            if not permits(job['actor'], required_role):
                raise MutationNotStarted(required_role + '_authority_revoked', 403)
            if job['kind'] == 'apply_proposal':
                approval = job.get('approval')
                if not approval or approval['revoked'] or not permits(approval['actor'], 'reviewer'):
                    raise MutationNotStarted('reviewer_authority_revoked', 403)

        return RuntimeApplication(jobs, evidence, opa=config.get('opa'), providers=registry, ci=ci_registry, authorize=authorize, runtime_lease=lease, originals=originals, ci_streaming=config.get('ci_streaming'), measured_small_byte_budget=config.get('measured_small_byte_budget', 64 * 1024**2), configuration=operator_config)
    except BaseException:
        try:
            if originals is not None:
                originals.close()
            if evidence is not None:
                evidence.close()
            if store is not None:
                store.close()
        finally:
            lease.close()
        raise


def create_api(config, application, *, oidc_transport_factory=None):
    from axiom_control_center.app import create_app
    from axiom_control_center.runtime_api import create_runtime_api
    from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
    oidc = config['oidc']
    identity_profile = {field: json.loads(json.dumps(oidc.get(field)))
                        for field in ('issuer', 'audience', 'jwks_url', 'ca_file', 'browser')}
    class CurrentPolicy:
        def principal(self, claims, issuer):
            from axiom_control_center.runtime_auth import AuthenticationError
            current = load_config(config['_config_path']) if config.get('_config_path') else config
            if (current['oidc']['issuer'] != issuer or
                    any(current['oidc'].get(field) != value for field, value in identity_profile.items())):
                raise AuthenticationError('identity_configuration_changed')
            return configured_policy(current).principal(claims, issuer)
    policy = CurrentPolicy()
    def check_identity_profile(session):
        from fastapi import HTTPException
        from axiom_control_center.runtime_auth import AuthenticationError
        try:
            policy.principal({'sub': session.subject}, session.issuer)
        except AuthenticationError:
            raise HTTPException(401, detail={'code': 'identity_configuration_changed'}) from None
        except (ValueError, OSError):
            raise HTTPException(503, detail={'code': 'identity_configuration_unavailable'}) from None
    verifier = JwtAccessVerifier(issuer=oidc['issuer'], audience=oidc['audience'],
                                 jwks_url=oidc['jwks_url'], policy=policy, ca_file=oidc.get('ca_file'))
    from axiom_control_center.auth import Identity
    from axiom_control_center.auth_config import AuthSettings, AuthorizationPolicy
    identity = Identity(AuthSettings.public())
    browser = None
    if 'browser' in oidc:
        from axiom_control_center.runtime_auth import EncryptedBrowserSessions, canonical_origin
        from axiom_control_center.shared_identity import DurableIdentityStore, SharedIdentityBrowser
        settings = oidc['browser']
        origin = canonical_origin(settings['redirect_uri'])
        if settings['redirect_uri'] != origin + '/api/v1/auth/callback':
            raise ValueError('shared_identity_callback_migration_required')
        policy_data = settings.get('snapshot_policy', {'version': 1, 'grants': []})
        auth = AuthSettings(mode='oidc', public_origin=origin, issuer=oidc['issuer'],
                            client_id=settings['client_id'], client_secret=settings['client_secret'],
                            policy=AuthorizationPolicy.model_validate(policy_data),
                            ca_file=settings.get('ca_file', oidc.get('ca_file')),
                            pinned_endpoints=(('authorization_endpoint', settings['authorization_endpoint']),
                                              ('token_endpoint', settings['token_endpoint']),
                                              ('jwks_uri', oidc['jwks_url'])),
                            allowed_endpoint_origins=tuple(settings.get('allowed_endpoint_origins', ())))
        sessions = EncryptedBrowserSessions(application.jobs.store, base64.b64decode(settings['session_key_base64'], validate=True))
        identity = Identity(auth, transport_factory=oidc_transport_factory,
                            store=DurableIdentityStore(sessions, profile=identity_profile), session_guard=check_identity_profile)
        browser = SharedIdentityBrowser(identity, policy)
    def review_sources():
        from .review_snapshots import configured_sources
        current = load_config(config['_config_path']) if config.get('_config_path') else config
        return configured_sources(current)

    router = create_runtime_api(application.jobs, verifier, application=application, browser=browser,
                                review_sources=review_sources,
                                capabilities={'platform': os.uname().sysname,
                                              'mutation_adapter': bool(config.get('integrations')),
                                              'ci_observation_adapter': bool(config.get('ci_integrations'))})
    app = create_app(identity=identity, runtime=router, runtime_browser_enabled=browser is not None,
                     runtime_session_cookie=browser.cookie_name if browser else None)
    if config.get('web_root'):
        from fastapi.staticfiles import StaticFiles
        selected = Path(config['web_root'])
        release_root = Path(__file__).resolve().parents[3]
        web_root = (selected if selected.is_absolute() else release_root / selected).resolve(strict=True)
        if not selected.is_absolute() and not web_root.is_relative_to(release_root):
            raise ValueError('package_web_root_escapes_release')
        if not (web_root / 'index.html').is_file():
            raise ValueError('built_control_center_required')
        app.mount('/', StaticFiles(directory=str(web_root), html=True), name='control-center')
    from contextlib import asynccontextmanager
    original_lifespan = app.router.lifespan_context
    @asynccontextmanager
    async def operating_lifespan(api):
        try:
            async with original_lifespan(api) as state:
                yield state
        finally:
            application.close()
    app.router.lifespan_context = operating_lifespan
    return app
