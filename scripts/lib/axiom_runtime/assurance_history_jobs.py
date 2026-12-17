"""Configured-source history capture and retained immutable original closure.

Public jobs select a configured source and pinned revision. Origin verification,
filesystem paths, signer resources and factories are private server operations.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile

from . import assurance_history as history
from .contracts import RuntimeFault, canonical_json, digest, repository_identity
from .crypto import canonical_bytes

KIND = 'capture_assurance_history'
PROFILE = 'axiom-native-history-capture-v1'
PUBLIC_FIELDS = frozenset(('source_id', 'revision'))
PREPARED_FIELDS = frozenset(('source_binding', 'domain_binding'))
MAX_ORIGIN = 2 * 1024**2
MAX_NATIVE = 10000


def _fail(code, status=409):
    raise RuntimeFault('assurance_history_job_' + code, status)


def _check(application, cancelled):
    application.assert_operating_lease(); history.checkpoint(cancelled)


def validate_configuration(config):
    value = config.get('assurance_history')
    if value is None: return
    if type(value) is not dict or set(value) != {'sources'} or type(value['sources']) is not list or len(value['sources']) > 32:
        _fail('configuration_invalid', 400)
    seen = set()
    for source in value['sources']:
        if type(source) is not dict: _fail('configuration_invalid', 400)
        common = {'source_id', 'kind', 'root', 'revision'}
        expected = common | ({'allowed_signers_file'} if source.get('kind') == 'git' else {'trust_registry', 'release_id'})
        if (set(source) != expected or source.get('kind') not in ('git', 'installed-package')
                or type(source.get('source_id')) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', source['source_id'])
                or source['source_id'] in seen or type(source.get('revision')) is not str
                or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', source['revision'])):
            _fail('configuration_invalid', 400)
        seen.add(source['source_id'])
        for field in ('root', 'allowed_signers_file', 'trust_registry'):
            if field in source and (type(source[field]) is not str or not Path(source[field]).is_absolute()):
                _fail('configuration_invalid', 400)
        if source['kind'] == 'installed-package' and not history._hex(source.get('release_id')):
            _fail('configuration_invalid', 400)


def _request(payload, prepared=False):
    if (type(payload) is not dict or set(payload) != PUBLIC_FIELDS | (PREPARED_FIELDS if prepared else set())
            or type(payload.get('source_id')) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', payload['source_id'])
            or type(payload.get('revision')) is not str or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', payload['revision'])
            or prepared and (not history._hex(payload['source_binding']) or not history._hex(payload['domain_binding']))):
        _fail('request_invalid', 400)


def _configured(application, payload):
    config = application.operator_configuration(); validate_configuration(config)
    matches = [s for s in config.get('assurance_history', {}).get('sources', []) if s['source_id'] == payload['source_id']]
    if len(matches) != 1: _fail('source_unavailable', 503)
    source = matches[0]
    if source['revision'] != payload['revision']: _fail('declared_frontier_changed')
    return source


def _git(root, args, check):
    history.checkpoint(check)
    try:
        import os
        env = {**os.environ, 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0'}
        result = subprocess.run(['git', '--no-replace-objects', '-C', str(root), *args], capture_output=True, timeout=20, env=env)
    except (OSError, subprocess.TimeoutExpired): _fail('source_authentication_failed', 503)
    history.checkpoint(check)
    if result.returncode or len(result.stdout) + len(result.stderr) > MAX_ORIGIN: _fail('source_authentication_failed')
    return result.stdout


def _git_trees(root, tree, check):
    listing = _git(root, ['ls-tree', '-r', '-t', '-z', tree], check)
    identifiers = {tree}
    for row in listing.split(b'\0'):
        if not row: continue
        try: header, _ = row.split(b'\t', 1); mode, kind, oid = header.split()
        except ValueError: _fail('git_tree_invalid')
        if kind == b'tree': identifiers.add(oid.decode('ascii'))
    if len(identifiers) > 10000: _fail('origin_tree_limit', 413)
    trees = []; total = 0
    for identifier in sorted(identifiers):
        body = _git(root, ['cat-file', 'tree', identifier], check); total += len(body)
        if total > MAX_ORIGIN: _fail('origin_tree_byte_limit', 413)
        trees.append({'id': identifier, 'raw_base64': base64.b64encode(body).decode()})
    return trees


def _private_bytes(path):
    from .permissions import read_private_configuration
    try: raw = read_private_configuration(Path(path))
    except (OSError, ValueError): _fail('private_origin_resource_invalid', 503)
    if len(raw) > MAX_ORIGIN: _fail('origin_limit', 413)
    return raw


def resolve_source(application, payload, check):
    """Authenticate configured origin before constructing a factory snapshot."""
    from . import assurance_history_sources as sources
    selected = _configured(application, payload)
    root, revision = Path(selected['root']), selected['revision']
    if root.is_symlink() or not root.is_dir(): _fail('source_root_invalid')
    if selected['kind'] == 'git':
        allowed = _private_bytes(selected['allowed_signers_file'])
        commit = _git(root, ['rev-parse', '--verify', revision + '^{commit}'], check).decode().strip()
        if commit != revision: _fail('revision_not_exact')
        tree = _git(root, ['rev-parse', revision + '^{tree}'], check).decode().strip()
        _git(root, ['-c', 'gpg.ssh.allowedSignersFile=' + selected['allowed_signers_file'], 'verify-commit', revision], check)
        raw_commit = _git(root, ['cat-file', 'commit', revision], check)
        origin = {'profile': 'axiom-history-git-origin-v1', 'revision': revision, 'tree': tree,
                  'commit_base64': base64.b64encode(raw_commit).decode(), 'allowed_signers_base64': base64.b64encode(allowed).decode(),
                  'trees': _git_trees(root, tree, check)}
        identity = {'kind': 'git', 'source_id': selected['source_id'], 'revision': revision, 'tree': tree,
                    'origin_reference': 'sha512:' + digest(origin)}
        snapshot = sources.git_snapshot(root, revision, source_id=selected['source_id'], authenticated_identity=canonical_bytes(identity), check=check)
        if _private_bytes(selected['allowed_signers_file']) != allowed: _fail('origin_resource_changed')
    else:
        from .packaging import verify_installed, load_trust_registry, MANIFEST_NAME, SIGNATURE_NAME
        from .application import strict_json
        registry = load_trust_registry(selected['trust_registry'])
        verified = verify_installed(root, registry, expected_release_id=selected['release_id'])
        manifest_raw = (root / MANIFEST_NAME).read_bytes(); signature_raw = (root / SIGNATURE_NAME).read_bytes()
        manifest = strict_json(manifest_raw)
        if manifest['source']['revision'] != revision: _fail('package_revision_mismatch')
        # Export only public verification material, never key paths/config.
        keys = []
        for key_id, (key, raw) in registry._keys.items():
            keys.append({'key_id': key_id, 'not_before': key.not_before, 'not_after': key.not_after,
                         'revoked': key.revoked, 'public_key_base64': base64.b64encode(raw).decode(),
                         'public_key_sha512': hashlib.sha512(raw).hexdigest()})
        origin = {'profile': 'axiom-history-package-origin-v1', 'revision': revision,
                  'release_id': selected['release_id'], 'manifest_base64': base64.b64encode(manifest_raw).decode(),
                  'signature_base64': base64.b64encode(signature_raw).decode(), 'keys': keys}
        identity = {'kind': 'installed-package', 'source_id': selected['source_id'], 'revision': revision,
                    'release_id': verified['release_id'], 'manifest_sha512': hashlib.sha512(manifest_raw).hexdigest(),
                    'origin_reference': 'sha512:' + digest(origin)}
        snapshot = sources.package_snapshot(root, source_id=selected['source_id'], revision=revision,
            authenticated_identity=canonical_bytes(identity), manifest=manifest['files'], check=check)
        verify_installed(root, registry, expected_release_id=selected['release_id'])
    capture = sources.capture_legacy_source(snapshot, check=check)
    if len(canonical_bytes(origin)) > MAX_ORIGIN: _fail('origin_byte_limit', 413)
    source_binding = digest({'configuration': selected, 'identity': identity, 'frontier': capture.frontier_digest})
    return capture, canonical_bytes(origin), source_binding


def _normalize_legacy(member):
    if member.classification == 'auxiliary': return None
    if member.trust_payload is None: return None
    from .application import strict_json
    trust = strict_json(member.trust_payload); capture = trust['capture']; source = capture['source']
    subjects = [{'id': row['id'], 'algorithm': row['algorithm'], 'digest': row['digest']} for row in capture['subjects']]
    normalized = {'model_id': 'evidence-trust-model-v1', 'capture': {'evidence_type': capture.get('evidence_type'),
        'source': {key: source.get(key) for key in history.REPLAY_CONTEXT_FIELDS}, 'subjects': subjects}}
    artifact_digest = source.get('artifact_digest')
    if artifact_digest: normalized['capture']['source']['artifact_digest'] = artifact_digest
    gaps = list(member.gaps)
    if history.replay_key(normalized) is None: gaps.append('missing_replay_identity')
    return history._claim({'domain': 'generic', 'trust': normalized, 'origin_reference': member.path,
        'context_status': 'incomplete' if gaps else 'recorded', 'reserve_eligible': False, 'gaps': sorted(set(gaps))})


def prepare(application, repository_id, payload, *, actor=None):
    _request(payload)
    if application.originals is None: _fail('streaming_originals_required', 503)
    application.jobs.repository(repository_id)
    _, _, binding = resolve_source(application, payload, lambda: _check(application, lambda: False))
    from .assurance_proofs import _source_guard, _source_snapshot
    with _source_guard(): _, domain = _source_snapshot(lambda: False)
    return {**payload, 'source_binding': binding, 'domain_binding': domain}


def _retain(application, job, raw, slot, metadata, cancelled):
    from .original_custody import retain_stream
    from .provider_fact_jobs import receipt_projection
    with io.BytesIO(raw) as stream:
        receipt = retain_stream(application, job, stream, size_bytes=len(raw),
            content_digest={'algorithm': 'sha512', 'value': hashlib.sha512(raw).hexdigest()},
            sha256=hashlib.sha256(raw).hexdigest(), metadata=metadata, slot=slot, cancelled=cancelled)
    return receipt_projection(receipt)


def execute(application, job, cancelled):
    _request(job['payload'], prepared=True); _check(application, cancelled)
    old = history.read_view(application, check=cancelled, validate_children=lambda e, m, c: validate_entry_children(application, e, m, c))
    retained = history.find_publication(old, job['id'])
    if retained is not None: return projection(retained)
    from .assurance_proofs import _source_guard, _source_snapshot, MAX_SOURCE as MAX_IMPLEMENTATION
    with _source_guard(): source_snapshot, domain = _source_snapshot(cancelled)
    if domain != job['payload']['domain_binding']: _fail('helper_source_changed', 503)
    capture, origin, binding = resolve_source(application, job['payload'], lambda: _check(application, cancelled))
    if binding != job['payload']['source_binding']: _fail('source_changed')
    _validate_refresh(old, capture)
    frontier = hashlib.sha512(capture.descriptor).hexdigest()
    refs = []
    for member in capture.files:
        _check(application, cancelled)
        metadata = {'origin': PROFILE, 'capture_job_id': job['id'], 'member': member.path,
                    'source_frontier': frontier, 'classification': member.classification}
        ref = _retain(application, job, member.raw, 'history:' + member.path, metadata, cancelled)
        refs.append({'path': member.path, 'classification': member.classification, 'reference': ref})
    descriptor = _retain(application, job, capture.descriptor, 'history:descriptor',
        {'origin': PROFILE, 'capture_job_id': job['id'], 'member': 'descriptor', 'source_frontier': frontier}, cancelled)
    origin_ref = _retain(application, job, origin, 'history:origin',
        {'origin': PROFILE, 'capture_job_id': job['id'], 'member': 'origin', 'source_frontier': frontier}, cancelled)
    implementation = _retain(application, job, canonical_bytes(source_snapshot), 'history:implementation',
        {'origin': PROFILE, 'capture_job_id': job['id'], 'member': 'implementation', 'source_digest': domain}, cancelled)
    claims = []; gaps = []
    for member in capture.files:
        normalized = _normalize_legacy(member)
        if normalized is not None: claims.append(normalized)
        if member.gaps: gaps.append({'origin_reference': member.path, 'reasons': list(member.gaps)})
    # Native pre-ledger inventory is mandatory; it is supplied by the common
    # authenticated adapter, never inferred empty from a missing SQL result.
    native = native_inventory(application, job, cancelled, old)
    claims.extend(native['claims']); gaps.extend(native['gaps'])
    payload = {'source_id': job['payload']['source_id'], 'revision': job['payload']['revision'],
        'component_frontier': {'algorithm': 'sha256', 'value': capture.frontier_digest},
        'implementation': implementation, 'domain_binding': domain,
        'frontier_digest': frontier, 'descriptor_reference': descriptor,
        'originals': [*refs, {'path': 'origin', 'classification': 'origin_proof', 'reference': origin_ref}],
        'claims': claims, 'gaps': gaps, 'inventory_complete': capture.inventory_complete,
        'replay_context_complete': capture.replay_context_complete and not native['gaps'],
        'native_inventory': native['inventory']}
    # Both immutable source and native/head frontiers are rechecked before a
    # capture can become the declared current cutoff.
    _, _, after = resolve_source(application, job['payload'], lambda: _check(application, cancelled))
    if after != binding: _fail('source_changed')
    with _source_guard(): _, after_domain = _source_snapshot(cancelled)
    if after_domain != domain: _fail('helper_source_changed', 503)
    entry = history.publish(application, job, cancelled, old, entry_kind='capture', payload=payload)
    return projection(entry)


def projection(entry):
    payload = entry['payload']
    return {'profile': PROFILE, 'history': history.public_reference(entry), 'source_id': payload['source_id'],
        'revision': payload['revision'], 'frontier_digest': payload['frontier_digest'],
        'inventory_complete': payload['inventory_complete'], 'replay_context_complete': payload['replay_context_complete'],
        'inventory_count': len(payload['originals']), 'coverage_gap_count': len(payload['gaps']),
        'scope': 'immutable_legacy_cutoff_plus_serialized_native_head', 'governance_acceptance': False,
        'blocking_authorized': False, 'whole_database_rollback_protected': False}


def _validate_refresh(view, capture):
    """An authenticated new cutoff may add immutable history, never erase it."""
    from .application import strict_json
    current = strict_json(capture.descriptor)
    incoming = {row['path']: {k: row[k] for k in ('path', 'domain', 'size', 'mode', 'sha256', 'sha512')} for row in current['files']}
    closures = {row.entry_id: row for row in view.capture_closures}
    for entry in view.documents():
        if entry['entry_kind'] != 'capture' or entry['payload']['source_id'] != current['source_id']: continue
        if entry['id'] not in closures: _fail('previous_capture_closure_required', 503)
        previous = strict_json(closures[entry['id']].descriptor)
        for row in previous['files']:
            expected = {k: row[k] for k in ('path', 'domain', 'size', 'mode', 'sha256', 'sha512')}
            if incoming.get(row['path']) != expected: _fail('immutable_legacy_frontier_changed')


class _HistoricalChildren:
    """Private receiver adapter over captured SQL and actual immutable children.

    This is not a request option. It composes existing historical validators;
    it cannot prepare work, refresh roots/models, or consult mutable live jobs.
    A separate immutable query-only projection is built once per source corpus.
    """
    def __init__(self, application, *, memo=None):
        self.application = application
        self.memo = {} if memo is None else memo
        self.contexts = {}
        self.active_references = set()

    def close(self):
        for context in self.contexts.values():
            context['records'].close(); context['database'].close()
            if context['originals'] is not None: context['originals'].close()
        self.contexts.clear()

    def _context(self, inventory, check):
        from . import assurance_native_history as scanner
        source_digest = scanner.inventory_source_digest(inventory)
        if source_digest in self.contexts: return self.contexts[source_digest]
        if len(self.contexts) >= 16: _fail('historical_inventory_depth_limit', 413)
        import os
        import sqlite3
        from contextlib import contextmanager
        from types import SimpleNamespace
        from .store import BaseStore, Session
        from .snapshots import schema_for
        from .jobs import RuntimeJobs
        from .evidence import EvidenceStore, EvidenceError
        if len(inventory.source_versions) != 1: _fail('native_source_version_invalid', 503)
        version = inventory.source_versions[0]; schema, tables, _ = schema_for(version)
        db = sqlite3.connect(':memory:', isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        rows = {name: [] for name in tables}; rows['axiom_runtime_schema'] = [{'singleton': 1, 'version': version}]
        receipt_capsules = {}; blob_capsules = {}; tracked = set()
        def append(table, row):
            if set(row) != set(tables[table]): _fail('native_sql_columns_invalid', 503)
            rows[table].append(row)
        for record in inventory.records:
            history.checkpoint(check); raw = scanner._json(record.raw)
            if raw['kind'] == 'repository': append('axiom_runtime_repositories', raw['row'])
            elif raw['kind'] == 'sql_job':
                append('axiom_runtime_jobs', raw['row'])
                for event in raw['events']: append('axiom_runtime_events', event)
                if raw['approval'] is not None: append('axiom_runtime_approvals', raw['approval'])
            elif raw['kind'] == 'sql_aux':
                append('axiom_runtime_' + raw['table'], raw['row'])
                if raw['table'] == 'assurance_history_entries':
                    value = self.application.jobs.store.decode_document(raw['row']['document'], table='assurance_history_entries', column='document', record_id=raw['row']['id'])
                    tracked.add(value['publication']['job_id'])
            elif raw['kind'] == 'evidence_receipt':
                receipt_capsules[(raw['repository_id'], raw['file']['name'][:-8])] = raw
            elif raw['kind'] == 'evidence_blob': blob_capsules[raw['file']['name']] = raw
        if tuple(sorted(tracked)) != inventory.tracked_job_ids: _fail('native_tracked_set_invalid', 503)
        try:
            for statement in schema: db.execute(statement)
            # Schema order keeps all foreign keys meaningful during projection.
            for table, columns in tables.items():
                for row in rows[table]:
                    db.execute('INSERT INTO ' + table + '(' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')', tuple(row[c] for c in columns))
            if db.execute('PRAGMA foreign_key_check').fetchone(): _fail('native_sql_closure_invalid', 503)
            db.execute('PRAGMA query_only=ON')
        except BaseException:
            db.close(); raise
        owner = self
        class CapturedStore(BaseStore):
            dialect = 'sqlite'
            schema_version = version
            def __init__(self): self._cipher = owner.application.jobs.store._cipher
            @contextmanager
            def transaction(self, *, write=True):
                if write: _fail('native_projection_readonly', 503)
                history.checkpoint(check)
                yield Session(db, 'sqlite')
            def close(self): pass
        class CapturedEvidence(EvidenceStore):
            def _record(self, repo, identifier):
                capsule = receipt_capsules.get((repo, identifier))
                if capsule is None: raise EvidenceError('evidence_not_found')
                expected = base64.b64decode(capsule['file']['raw_base64'], validate=True)
                retained = self._decrypt(expected, ('AXIOM-RECEIPT-v1:' + repo + ':' + identifier).encode())
                from .application import strict_json
                result = strict_json(retained)
                binding = result.get('metadata', {}).get('_deterministic_receipt')
                directory = self._receipts(repo, create=False)
                try:
                    if type(binding) is dict:
                        actual, _ = self._deterministic_read(directory, identifier + '.receipt', 2 * 1024**2)
                    else: actual = self._read(directory, identifier + '.receipt', 2 * 1024**2)
                finally: os.close(directory)
                if actual != expected or result.get('repository_id') != repo or result.get('id') != identifier:
                    _fail('native_receipt_changed', 503)
                owner.active_references.add('evidence:' + repo + ':' + identifier)
                return result
            def get(self, repo, identifier):
                retained = self._record(repo, identifier)
                binding = retained.get('metadata', {}).get('_deterministic_receipt')
                if type(binding) is dict:
                    directory = self._storage('blobs')
                    try: content, _ = self._deterministic_blob(directory, retained['content_digest'], retained['size_bytes'])
                    finally: os.close(directory)
                else:
                    content, _ = super().get(repo, identifier)
                return content, retained
        live = self.application.evidence
        records = object.__new__(CapturedEvidence)
        records._root_fd = os.dup(live._root_fd); records.root = live.root
        records.max_bytes = live.max_bytes; records._cipher = live._cipher; records.signer = None; records.writable = False
        class CapturedOriginals:
            def __getattr__(self, name):
                original = self_originals
                if name in ('get_receipt', 'verify_closure', 'read_verified', 'open_verified'):
                    method = getattr(original, name)
                    def tracked(repo, identifier, *args, **kwargs):
                        owner.active_references.add('original:' + repo + ':' + identifier)
                        return method(repo, identifier, *args, **kwargs)
                    return tracked
                if name in ('retain_stream', 'put', 'stage', 'publish', 'restore_pending'): _fail('native_projection_readonly', 503)
                return getattr(original, name)
        live_originals = self.application.originals
        if live_originals is None: self_originals = None
        else:
            from .originals import OriginalStore
            self_originals = OriginalStore(live_originals.root, live_originals.key, quota_bytes=live_originals.quota_bytes,
                deployment_id=live_originals.deployment_id, key_id=live_originals.key_id,
                max_original_bytes=live_originals.max_original_bytes, signer=None, create=False, writable=False)
        app = SimpleNamespace(jobs=RuntimeJobs(CapturedStore()), evidence=records,
            originals=CapturedOriginals() if self_originals is not None else None,
            assert_operating_lease=lambda: history.checkpoint(check))
        context = {'application': app, 'records': records, 'database': db, 'receipts': receipt_capsules,
            'blobs': blob_capsules, 'source_digest': source_digest, 'validated': {}, 'aux_checked': False, 'originals': self_originals}
        self.contexts[source_digest] = context
        return context

    def __call__(self, application, record, *, inventory, check=None):
        from . import assurance_native_history as scanner
        if application is not self.application: _fail('native_receiver_application_invalid', 503)
        context = self._context(inventory, check)
        known = context['validated'].get(record.identity)
        if known is not None: return known
        raw = scanner._json(record.raw); app = context['application']; self.active_references = set()
        if raw['kind'] == 'repository': app.jobs.repository(raw['row']['id'])
        elif raw['kind'] == 'sql_job':
            job = app.jobs.get(raw['row']['id']); app.jobs.events(job['id'])
            from .snapshot_closure import validate_closure
            if job['kind'] == KIND:
                self._auxiliary(context, inventory, check)
                entry = history.find_publication(context['history_view'], job['id'])
                if job['state'] == 'succeeded' and (entry is None or job['result'] != projection(entry)):
                    _fail('historical_result_mismatch', 503)
            else: validate_closure(app, job)
            repo, payload, result = job['repository_id'], job['payload'], job['result']
            if job['kind'] in ('evaluate', 'assess_evidence'): app.evidence.get(repo, payload['evidence_id'])
            elif job['kind'] == 'intake_evidence' and job['state'] == 'succeeded': app.evidence.get(repo, result['id'])
            elif job['kind'] == 'collect_ci' and job['state'] == 'succeeded':
                app.evidence.get(repo, result['archive_evidence_id'])
                for member in result['members']: app.evidence.get(repo, member['evidence_id'])
        elif raw['kind'] == 'evidence_receipt':
            repo = raw['repository_id']; identifier = raw['file']['name'][:-8]
            body, receipt = app.evidence.get(repo, identifier)
            if receipt['content_digest'] != {'algorithm': 'sha512', 'value': hashlib.sha512(body).hexdigest()}:
                _fail('native_evidence_body_invalid', 503)
        elif raw['kind'] == 'evidence_blob':
            item = raw['file']; records = context['records']; directory = records._storage('blobs')
            try: ciphertext, _ = records._deterministic_read(directory, item['name'], records.max_bytes + 32)
            finally:
                import os
                os.close(directory)
            if ciphertext is None or len(ciphertext) != item['size'] or hashlib.sha512(ciphertext).hexdigest() != item['sha512']:
                _fail('native_blob_changed', 503)
            plaintext = records._decrypt(ciphertext, ('AXIOM-BLOB-v1:sha512:' + item['name'][:-5]).encode())
            if hashlib.sha512(plaintext).hexdigest() != item['name'][:-5]: _fail('native_blob_digest_invalid', 503)
        elif raw['kind'] == 'sql_aux':
            self._auxiliary(context, inventory, check)
        else: _fail('native_record_kind_invalid', 503)
        closure = scanner.ChildClosure(record.identity, hashlib.sha512(record.raw).hexdigest(),
            context['source_digest'], tuple(sorted(self.active_references)))
        context['validated'][record.identity] = closure
        return closure

    def _auxiliary(self, context, inventory, check):
        if context['aux_checked']:
            self.active_references.update(context['aux_references'])
            return
        app = context['application']
        previous = set(self.active_references)
        if inventory.source_versions[0] in (3, 4):
            from .assurance_proofs import validate_store_snapshot
            validate_store_snapshot(app, check=lambda: history.checkpoint(check))
        context['history_view'] = (history.validate_store_snapshot(app, check=check,
            validate_children=lambda e, m, c: validate_entry_children(app, e, m, c), closure_memo=self.memo)
            if inventory.source_versions == (4,) else history.HistoryView(None, ()))
        # A cache hit must preserve the same logical references as a physical
        # read. I/O performed during validation is not the reference graph.
        for closure in context['history_view'].capture_closures:
            self.active_references.update(closure.child_references)
        context['aux_references'] = tuple(sorted(self.active_references - previous))
        # Mark only after full reverse witness, chain and child closure.
        context['aux_checked'] = True


def _read_retained(application, repo, projection, maximum, check):
    from .provider_fact_jobs import receipt_projection
    if type(projection) is not dict or set(projection) != {'original_reference', 'content_digest', 'sha256', 'size_bytes', 'receipt_digest'}:
        _fail('retained_reference_invalid', 503)
    reference = projection['original_reference']
    if type(reference) is not dict or set(reference) != {'profile', 'id'} or reference['profile'] != 'axiom-original-stream-v1':
        _fail('retained_reference_invalid', 503)
    receipt = application.originals.get_receipt(repo, reference['id'])
    if receipt_projection(receipt) != projection: _fail('retained_receipt_changed', 503)
    if maximum <= 32 * 1024**2:
        raw, after = application.originals.read_verified(repo, reference['id'], maximum_bytes=maximum,
            check=lambda: history.checkpoint(check))
    else:
        if type(receipt['size_bytes']) is not int or receipt['size_bytes'] > maximum: _fail('retained_body_byte_limit', 413)
        pending = io.BytesIO()
        class BoundedSink:
            def write(self, chunk):
                if pending.tell() + len(chunk) > maximum: _fail('retained_body_byte_limit', 413)
                return pending.write(chunk)
        try:
            after = application.originals._decrypt(receipt, BoundedSink(), lambda: history.checkpoint(check))
            raw = pending.getvalue()
        finally: pending.close()
    if receipt_projection(after) != projection: _fail('retained_receipt_changed', 503)
    return raw, receipt


def _git_object(kind, raw, size):
    message = kind.encode() + b' ' + str(len(raw)).encode() + b'\0' + raw
    return (hashlib.sha1(message) if size == 40 else hashlib.sha256(message)).hexdigest()


def _git_origin_members(origin, members, check):
    """Verify the retained commit and complete tree inclusion without Git IO."""
    expected = {'profile', 'revision', 'tree', 'commit_base64', 'allowed_signers_base64', 'trees'}
    if set(origin) != expected: _fail('git_origin_invalid', 503)
    revision = origin['revision']; tree = origin['tree']
    commit = base64.b64decode(origin['commit_base64'], validate=True)
    if _git_object('commit', commit, len(revision)) != revision or not commit.startswith(('tree ' + tree + '\n').encode()):
        _fail('git_commit_binding_invalid', 503)
    objects = {}
    if type(origin['trees']) is not list or len(origin['trees']) > 10000: _fail('origin_tree_limit', 413)
    for item in origin['trees']:
        if type(item) is not dict or set(item) != {'id', 'raw_base64'} or item['id'] in objects: _fail('git_tree_invalid', 503)
        raw = base64.b64decode(item['raw_base64'], validate=True)
        if _git_object('tree', raw, len(revision)) != item['id']: _fail('git_tree_binding_invalid', 503)
        objects[item['id']] = raw
    from .assurance_history_sources import ROOTS
    leaves = {}; used = set()
    def walk(identifier, prefix='', depth=0):
        history.checkpoint(check)
        if depth > 32 or identifier not in objects: _fail('git_tree_closure_invalid', 503)
        used.add(identifier); raw = objects[identifier]; position = 0
        width = 20 if len(revision) == 40 else 32
        names = set()
        while position < len(raw):
            end = raw.find(b'\0', position)
            if end < 0: _fail('git_tree_invalid', 503)
            try: mode, name = raw[position:end].split(b' ', 1); name = name.decode('utf-8')
            except (ValueError, UnicodeError): _fail('git_tree_invalid', 503)
            oid = raw[end + 1:end + 1 + width]
            if len(oid) != width or name in names or not name or '/' in name or name in ('.', '..'): _fail('git_tree_invalid', 503)
            names.add(name); path = prefix + name; position = end + 1 + width
            if mode == b'40000': walk(oid.hex(), path + '/', depth + 1)
            else:
                if any(root == path or root.startswith(path + '/') for root in ROOTS): _fail('git_root_not_directory', 503)
                if any(path.startswith(root + '/') for root in ROOTS):
                    if mode not in (b'100644', b'100755') or path in leaves: _fail('git_member_invalid', 503)
                    leaves[path] = (oid.hex(), int(mode, 8) & 0o777)
    walk(tree)
    if set(objects) != used or set(leaves) != set(members): _fail('git_inventory_binding_invalid', 503)
    for name, (raw, facts) in members.items():
        oid, mode = leaves[name]
        if _git_object('blob', raw, len(revision)) != oid or facts['mode'] != mode: _fail('git_member_binding_invalid', 503)
    # The retained allowed-signers resource was admitted by the private resolver.
    # Verification here proves original signature bytes, not current authority.
    with tempfile.TemporaryDirectory(prefix='axiom-history-git-origin-') as name:
        folder = Path(name); signer_file = folder / 'allowed-signers'; signer_file.write_bytes(base64.b64decode(origin['allowed_signers_base64'], validate=True)); signer_file.chmod(0o600)
        args = ['git', 'init', '--bare', '-q']
        if len(revision) == 64: args += ['--object-format=sha256']
        try:
            subprocess.run([*args, str(folder / 'git')], capture_output=True, timeout=20, check=True)
            result = subprocess.run(['git', '-C', str(folder / 'git'), 'hash-object', '-w', '-t', 'commit', '--stdin'], input=commit, capture_output=True, timeout=20, check=True)
            if result.stdout.decode().strip() != revision: _fail('git_commit_binding_invalid', 503)
            _git(folder / 'git', ['-c', 'gpg.ssh.allowedSignersFile=' + str(signer_file), 'verify-commit', revision], check)
        except (OSError, subprocess.SubprocessError): _fail('git_signature_invalid', 503)


def _package_origin_members(origin, members, at, check):
    from .crypto import TrustKey, KeyRegistry, CryptographySigner
    from .packaging import SIGNING_CONTEXT, _validate_manifest
    from .application import strict_json
    required = {'profile', 'revision', 'release_id', 'manifest_base64', 'signature_base64', 'keys'}
    if set(origin) != required: _fail('package_origin_invalid', 503)
    manifest_raw = base64.b64decode(origin['manifest_base64'], validate=True)
    signature = strict_json(base64.b64decode(origin['signature_base64'], validate=True))
    manifest = strict_json(manifest_raw)
    if canonical_bytes(manifest) != manifest_raw or hashlib.sha512(manifest_raw).hexdigest() != origin['release_id']:
        _fail('package_origin_binding_invalid', 503)
    if manifest.get('source', {}).get('revision') != origin['revision']: _fail('package_origin_binding_invalid', 503)
    files = _validate_manifest(manifest)
    from .assurance_history_sources import ROOTS
    selected = {name: row for name, row in files.items() if any(name.startswith(root + '/') for root in ROOTS)}
    if any(any(root == name or root.startswith(name + '/') for root in ROOTS) for name in files): _fail('package_root_not_directory', 503)
    if set(selected) != set(members): _fail('package_inventory_binding_invalid', 503)
    for name, (raw, row) in members.items():
        expected = selected[name]
        if (row['mode'] != expected['mode'] or len(raw) != expected['size'] or hashlib.sha512(raw).hexdigest() != expected['sha512']):
            _fail('package_member_binding_invalid', 503)
    with tempfile.TemporaryDirectory(prefix='axiom-history-package-origin-') as name:
        folder = Path(name); keys = {}
        for number, item in enumerate(origin['keys']):
            history.checkpoint(check)
            if set(item) != {'key_id', 'not_before', 'not_after', 'revoked', 'public_key_base64', 'public_key_sha512'} or item['key_id'] in keys:
                _fail('package_origin_key_invalid', 503)
            raw = base64.b64decode(item['public_key_base64'], validate=True)
            if hashlib.sha512(raw).hexdigest() != item['public_key_sha512']: _fail('package_origin_key_invalid', 503)
            target = folder / ('public-' + str(number)); target.write_bytes(raw)
            keys[item['key_id']] = TrustKey(item['key_id'], target, item['not_before'], item['not_after'], item['revoked'])
        CryptographySigner(KeyRegistry(keys)).verify(manifest_raw, SIGNING_CONTEXT, signature, at=at)


def native_inventory(application, job, cancelled, view):
    from . import assurance_native_history as scanner
    tracked = frozenset(entry['publication']['job_id'] for entry in view.documents())
    receiver = _HistoricalChildren(application)
    acquiring = scanner.acquisition_lease(application, job, cancelled)
    try:
        inventory = scanner.scan_native_history(application, tracked_job_ids=tracked,
            historical_children=receiver, check=cancelled, acquiring=acquiring)
    finally: receiver.close()
    records = []
    for record in inventory.records:
        _check(application, cancelled)
        opaque = hashlib.sha512(record.identity.encode()).hexdigest()
        original = _retain(application, job, record.raw, 'native-record:' + opaque,
            {'origin': PROFILE, 'capture_job_id': job['id'], 'member': 'native-record', 'record_digest': hashlib.sha512(record.raw).hexdigest()}, cancelled)
        records.append({'identity': record.identity, 'repository_id': record.repository_id, 'kind': record.kind,
            'source_job_id': record.source_job_id, 'reference': record.reference, 'original': original,
            'classification': record.classification, 'claims': [json.loads(row) for row in record.claims],
            'gaps': [json.loads(row) for row in record.gaps], 'child_references': list(record.child_references)})
    manifest = {'profile': scanner.PROFILE, 'source_versions': list(inventory.source_versions),
        'tracked_job_ids': list(inventory.tracked_job_ids), 'inventory_digest': inventory.inventory_digest,
        'acquisition_renewal': None if inventory.acquisition_renewal is None else json.loads(inventory.acquisition_renewal),
        'inventory_complete': inventory.inventory_complete, 'replay_context_complete': inventory.replay_context_complete,
        'records': records}
    raw = scanner._encoded(manifest)
    if len(raw) > scanner.MAX_TOTAL_BYTES: _fail('native_manifest_byte_limit', 413)
    original = _retain(application, job, raw, 'native-inventory',
        {'origin': PROFILE, 'capture_job_id': job['id'], 'member': 'native-inventory', 'inventory_digest': inventory.inventory_digest}, cancelled)
    return {'claims': [], 'gaps': [] if inventory.replay_context_complete else ['native_inventory_context_incomplete'],
        'inventory': {'profile': scanner.PROFILE, 'reference': original, 'inventory_digest': inventory.inventory_digest,
            'source_digest': scanner.inventory_source_digest(inventory), 'record_count': len(inventory.records),
            'inventory_complete': inventory.inventory_complete, 'replay_context_complete': inventory.replay_context_complete}}


def _native_retained(application, entry, memo, check):
    from . import assurance_native_history as scanner
    value = entry['payload']['native_inventory']; repo = entry['repository_id']; job_id = entry['publication']['job_id']
    keys = {'profile', 'reference', 'inventory_digest', 'source_digest', 'record_count', 'inventory_complete', 'replay_context_complete'}
    if type(value) is not dict or set(value) != keys or value['profile'] != scanner.PROFILE: _fail('native_manifest_invalid', 503)
    raw, receipt = _read_retained(application, repo, value['reference'], scanner.MAX_TOTAL_BYTES, check)
    expected_metadata = {'origin': PROFILE, 'capture_job_id': job_id, 'member': 'native-inventory', 'inventory_digest': value['inventory_digest']}
    if receipt['metadata'] != expected_metadata: _fail('native_manifest_receipt_invalid', 503)
    from .application import strict_json
    manifest = strict_json(raw)
    fields = {'profile', 'source_versions', 'tracked_job_ids', 'inventory_digest', 'inventory_complete', 'replay_context_complete', 'records', 'acquisition_renewal'}
    if type(manifest) is not dict or set(manifest) != fields or manifest['profile'] != scanner.PROFILE or scanner._encoded(manifest) != raw:
        _fail('native_manifest_invalid', 503)
    if type(manifest['records']) is not list or len(manifest['records']) != value['record_count']: _fail('native_manifest_count_invalid', 503)
    records = []; total = len(raw)
    record_fields = {'identity', 'repository_id', 'kind', 'source_job_id', 'reference', 'original', 'classification', 'claims', 'gaps', 'child_references'}
    for row in manifest['records']:
        history.checkpoint(check)
        if type(row) is not dict or set(row) != record_fields: _fail('native_record_manifest_invalid', 503)
        body, receipt = _read_retained(application, repo, row['original'], scanner.MAX_RECORD_BYTES, check)
        total += len(body)
        if total > 2 * scanner.MAX_TOTAL_BYTES: _fail('native_received_byte_limit', 413)
        expected = {'origin': PROFILE, 'capture_job_id': job_id, 'member': 'native-record', 'record_digest': hashlib.sha512(body).hexdigest()}
        if receipt['metadata'] != expected: _fail('native_record_receipt_invalid', 503)
        records.append(scanner.CapturedNativeRecord(row['identity'], row['repository_id'], row['kind'], row['source_job_id'],
            row['reference'], body, row['classification'], tuple(canonical_bytes(c) for c in row['claims']),
            tuple(canonical_bytes(g) for g in row['gaps']), tuple(row['child_references'])))
    inventory = scanner.NativeInventory(manifest['profile'], tuple(records), manifest['inventory_digest'],
        manifest['inventory_complete'], manifest['replay_context_complete'], tuple(manifest['source_versions']), tuple(manifest['tracked_job_ids']),
        None if manifest['acquisition_renewal'] is None else scanner._encoded(manifest['acquisition_renewal']))
    if inventory.acquisition_renewal is not None and manifest['acquisition_renewal'].get('job_id') != job_id:
        _fail('native_acquisition_context_invalid', 503)
    if (inventory.inventory_digest != value['inventory_digest'] or scanner.inventory_source_digest(inventory) != value['source_digest']
            or inventory.inventory_complete != value['inventory_complete'] or inventory.replay_context_complete != value['replay_context_complete']):
        _fail('native_inventory_binding_invalid', 503)
    token = ('native-inventory', inventory.inventory_digest)
    if token not in memo:
        receiver = _HistoricalChildren(application, memo=memo)
        try: scanner.validate_captured_inventory(application, inventory, historical_children=receiver, check=check)
        finally: receiver.close()
        memo[token] = inventory
    elif memo[token] != inventory: _fail('native_inventory_digest_collision', 503)
    claims = tuple(row for record in inventory.records for row in record.claims)
    gaps = tuple(row for record in inventory.records for row in record.gaps)
    child_refs = {'original:' + repo + ':' + value['reference']['original_reference']['id']}
    for row in manifest['records']:
        child_refs.add('original:' + repo + ':' + row['original']['original_reference']['id'])
        child_refs.update(row['child_references'])
    return claims, gaps, tuple(sorted(child_refs))


def validate_entry_children(application, entry, memo, check):
    """Mandatory immutable source/corpus closure with recorded semantics only."""
    visit_key = ('history-entry', entry['id'], digest(entry))
    # A capture returns its complete reference set. An assessment records
    # references through reads on this store, including on nested SQL copies.
    # Cache only successful checks there. Recursion spans all projections.
    token = visit_key if entry['entry_kind'] == 'capture' else (*visit_key, application.jobs.store)
    visiting = memo.setdefault('history-visiting', set())
    if visit_key in visiting: _fail('historical_closure_cycle_or_depth', 503)
    if token in memo: return memo[token]
    if len(visiting) >= 16: _fail('historical_closure_cycle_or_depth', 503)
    visiting.add(visit_key)
    try:
        if entry['entry_kind'] != 'capture':
            from .assurance_join_jobs import validate_entry
            validate_entry(application, entry, memo=memo, check=check)
            memo[token] = None
            return None
        payload = entry['payload']; repo = entry['repository_id']; job_id = entry['publication']['job_id']
        from .assurance_proofs import MAX_SOURCE, SOURCE_PROFILE as IMPLEMENTATION_PROFILE
        implementation_raw, implementation_receipt = _read_retained(application, repo, payload['implementation'], MAX_SOURCE, check)
        from .application import strict_json
        implementation = strict_json(implementation_raw)
        if (type(implementation) is not dict or set(implementation) != {'schema_version', 'profile', 'files'}
                or implementation['schema_version'] != 1 or implementation['profile'] != IMPLEMENTATION_PROFILE
                or digest(implementation) != payload['domain_binding']
                or implementation_receipt['metadata'] != {'origin': PROFILE, 'capture_job_id': job_id, 'member': 'implementation', 'source_digest': payload['domain_binding']}):
            _fail('historical_implementation_invalid', 503)
        for name, row in implementation['files'].items():
            if (type(name) is not str or name.startswith('/') or '..' in name.split('/') or type(row) is not dict
                    or set(row) != {'sha256', 'content_utf8'} or hashlib.sha256(row['content_utf8'].encode()).hexdigest() != row['sha256']):
                _fail('historical_implementation_invalid', 503)
        if not {'scripts/lib/axiom_runtime/assurance_history.py', 'scripts/lib/axiom_runtime/assurance_history_jobs.py',
                'scripts/lib/axiom_runtime/assurance_history_sources.py', 'scripts/lib/axiom_runtime/assurance_native_history.py',
                'scripts/lib/result_ledger.py', 'schemas/evidence-trust-record.schema.json'} <= implementation['files'].keys():
            _fail('historical_implementation_incomplete', 503)
        descriptor_raw, receipt = _read_retained(application, repo, payload['descriptor_reference'], 8 * 1024**2, check)
        if (hashlib.sha512(descriptor_raw).hexdigest() != payload['frontier_digest']
                or payload['component_frontier'] != {'algorithm': 'sha256', 'value': hashlib.sha256(descriptor_raw).hexdigest()}
                or receipt['metadata'] != {'origin': PROFILE, 'capture_job_id': job_id, 'member': 'descriptor', 'source_frontier': payload['frontier_digest']}):
            _fail('descriptor_receipt_invalid', 503)
        from .application import strict_json
        descriptor = strict_json(descriptor_raw)
        fields = {'profile', 'source_id', 'source_profile', 'revision', 'immutable_identity', 'complete_roots',
            'inventory_complete', 'replay_context_complete', 'files'}
        from .assurance_history_sources import PROFILE as SOURCE_PROFILE, ROOTS, _domain, _classification
        if (type(descriptor) is not dict or set(descriptor) != fields or descriptor['profile'] != SOURCE_PROFILE
                or canonical_bytes(descriptor) != descriptor_raw or descriptor['source_id'] != payload['source_id']
                or descriptor['revision'] != payload['revision'] or descriptor['complete_roots'] != list(ROOTS)
                or descriptor['inventory_complete'] is not True or type(descriptor['files']) is not list or len(descriptor['files']) > 10000):
            _fail('descriptor_invalid', 503)
        retained = {}; origin_rows = []
        for row in payload['originals']:
            if type(row) is not dict or set(row) != {'path', 'classification', 'reference'}: _fail('source_member_manifest_invalid', 503)
            if row['classification'] == 'origin_proof': origin_rows.append(row); continue
            if row['path'] in retained: _fail('source_duplicate_member', 503)
            retained[row['path']] = row
        if len(origin_rows) != 1 or origin_rows[0]['path'] != 'origin': _fail('origin_reference_invalid', 503)
        origin_raw, receipt = _read_retained(application, repo, origin_rows[0]['reference'], MAX_ORIGIN, check)
        if receipt['metadata'] != {'origin': PROFILE, 'capture_job_id': job_id, 'member': 'origin', 'source_frontier': payload['frontier_digest']}:
            _fail('origin_receipt_invalid', 503)
        origin = strict_json(origin_raw)
        identity = descriptor['immutable_identity']['resolver_identity']
        if (identity['source_id'] != payload['source_id'] or identity['revision'] != payload['revision']
                or identity['origin_reference'] != 'sha512:' + digest(origin)):
            _fail('origin_identity_invalid', 503)
        members = {}; claims = []; gaps = []
        for facts in descriptor['files']:
            if (type(facts) is not dict or set(facts) != {'path', 'domain', 'size', 'mode', 'sha256', 'sha512', 'classification', 'gaps'}
                    or facts['path'] in members or facts['path'] not in retained or facts['domain'] != _domain(facts['path'])
                    or facts['mode'] not in (0o644, 0o755)):
                _fail('source_member_invalid', 503)
            row = retained[facts['path']]
            body, receipt = _read_retained(application, repo, row['reference'], 16 * 1024**2, check)
            if (len(body) != facts['size'] or hashlib.sha256(body).hexdigest() != facts['sha256'] or hashlib.sha512(body).hexdigest() != facts['sha512']
                    or row['classification'] != facts['classification']
                    or receipt['metadata'] != {'origin': PROFILE, 'capture_job_id': job_id, 'member': facts['path'],
                        'source_frontier': payload['frontier_digest'], 'classification': facts['classification']}):
                _fail('source_member_binding_invalid', 503)
            members[facts['path']] = (body, facts)
            if facts['classification'] == 'auxiliary':
                if _classification(facts['path']) != 'auxiliary' or facts['gaps']: _fail('source_auxiliary_invalid', 503)
                continue
            result = strict_json(body)
            trust_raw = canonical_bytes(result['trust']) if type(result) is dict and 'trust' in result else None
            member = type('HistoricalMember', (), {'classification': facts['classification'], 'trust_payload': trust_raw,
                'gaps': tuple(facts['gaps']), 'path': facts['path']})
            normalized = _normalize_legacy(member)
            if normalized is not None: claims.append(normalized)
            if facts['gaps']: gaps.append({'origin_reference': facts['path'], 'reasons': facts['gaps']})
        if set(members) != set(retained) or claims != payload['claims']: _fail('recorded_source_projection_invalid', 503)
        if descriptor['source_profile'] == 'pinned-git-tree-v1' and origin['profile'] == 'axiom-history-git-origin-v1':
            _git_origin_members(origin, members, check)
        elif descriptor['source_profile'] == 'admitted-package-manifest-v1' and origin['profile'] == 'axiom-history-package-origin-v1':
            _package_origin_members(origin, members, entry['recorded_at'], check)
        else: _fail('origin_profile_mismatch', 503)
        native_claims, native_gaps, native_refs = _native_retained(application, entry, memo, check)
        expected_gaps = [*gaps, *([] if payload['native_inventory']['replay_context_complete'] else ['native_inventory_context_incomplete'])]
        if (payload['gaps'] != expected_gaps or payload['inventory_complete'] != descriptor['inventory_complete']
                or payload['replay_context_complete'] != (descriptor['replay_context_complete'] and not native_gaps)):
            _fail('recorded_completeness_invalid', 503)
        references = set(native_refs)
        for projected in (payload['descriptor_reference'], payload['implementation'], *(row['reference'] for row in payload['originals'])):
            references.add('original:' + repo + ':' + projected['original_reference']['id'])
        if len(references) > 10000: _fail('historical_child_reference_limit', 413)
        answer = history.CaptureClosure(entry['id'], descriptor_raw, native_claims, native_gaps, tuple(sorted(references)))
        memo[token] = answer
        return answer
    finally: visiting.remove(visit_key)


def _snapshot_history(application, check):
    from .streaming_snapshots import _staged_history
    verified = _staged_history(application)
    if verified is not None:
        history.checkpoint(check)
        return verified
    memo = {}
    view = history.validate_store_snapshot(application, check=check, closure_memo=memo,
        validate_children=lambda e, m, c: validate_entry_children(application, e, m, c))
    return view, memo


def validate_snapshot(application, job, *, check=lambda: None):
    if job['kind'] != KIND: return
    _request(job['payload'], prepared=True)
    # No current configured source or signer is required for retained work.
    view, _ = _snapshot_history(application, check)
    entry = history.find_publication(view, job['id'])
    if job['state'] == 'succeeded' and (entry is None or job['result'] != projection(entry)):
        _fail('historical_result_mismatch', 503)
