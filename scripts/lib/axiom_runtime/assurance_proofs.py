"""Server-resolved legacy signatures and atomic native physical replay receipts.

A verified legacy signature binds only its statement. Native provider/job IDs
and envelope timestamps are not signed. This ledger is narrower than complete
accepted-history/model replay; it never raises effective Trust or authority.
"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import math
from pathlib import Path
import re
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from .assurance_links import AUDIT_MEMBERS
from lib.evidence_attestation import assess_attestation
from lib.requirement_publication import Publication
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity
from . import measured_jobs as custody
from .provider_fact_jobs import CI_KIND, SCM_KIND

ROOT = Path(__file__).resolve().parents[3]
KIND = 'verify_assurance_proof'
LEGACY = 'native-legacy-subject-proof-v1'
CONTAINER = 'native-container-subject-proof-v1'
PRODUCER = 'native-producer-context-proof-v1'
PRODUCER_CLAIM_V2 = 'axiom-native-producer-semantic-claim-v2'
DEPENDENCY_CLAIM = 'axiom-native-producer-dependency-claim-v3'
CLAIM_PROFILES = (PRODUCER_CLAIM_V2, DEPENDENCY_CLAIM)
DEPENDENCY_MEMBERS = ('dependency-sbom-application.cyclonedx.json', 'dependency-sbom-ci.cyclonedx.json')
PRODUCER_CONTEXT_FIELDS = ('repository_id', 'scm_provider', 'scm_instance', 'native_repository_id',
    'repository_path', 'ci_provider', 'ci_instance', 'workflow_id', 'run_id', 'run_attempt',
    'attempt_semantics', 'source_revision', 'tested_revision', 'checkout_kind', 'artifact_id',
    'artifact_name', 'artifact_sha256', 'subjects', 'assertion_role')
PROFILE = 'axiom-native-assurance-proof-v1'
SOURCE_PROFILE = 'axiom-native-assurance-proof-source-v1'
REGISTRY = 'model/evidence/evidence-trust-roots.yaml'
MODEL = 'model/evidence/evidence-trust-model.yaml'
ATTESTATION_SCHEMA = 'schemas/evidence-attestation.schema.json'
REGISTRY_SCHEMA = 'schemas/evidence-trust-root-registry.schema.json'
SCHEMA = 'schemas/axiom-native-assurance-proof.schema.json'
SERVICES = ('ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j')
KINDS = ('vulnerability_scan_report', 'sbom_document', 'evaluated_artifact', *AUDIT_MEMBERS)
PUBLIC_FIELDS = frozenset(('profile', 'subject_kind', 'run_facts_job_id', 'source_job_id', 'attestation', 'subject'))
PREPARED_FIELDS = frozenset(('input_binding', 'domain_binding'))
MAX_ATTESTATION = 64 * 1024
MAX_AUDIT = 16 * 1024**2
MAX_SUBJECT = 256 * 1024**2
MAX_SOURCE = 4 * 1024**2
MAX_DOCUMENT = 4 * 1024**2
MAX_ROWS = 10000
MAX_PUBLIC = 128 * 1024
MISSING_SCOPE = ('native_scm_id', 'provider_instance', 'ci_job_id', 'envelope_signed_at', 'envelope_issuer_key_id_labels')
SOURCE_FILES = tuple(sorted({
    *(path.relative_to(ROOT).as_posix() for path in (ROOT / 'scripts/lib/axiom_runtime').glob('*.py')),
    *(path.relative_to(ROOT).as_posix() for path in (ROOT / 'releases/l1/v1.1.3').rglob('*') if path.is_file()),
    'scripts/lib/evidence_attestation.py', 'scripts/lib/evidence_trust.py',
    'scripts/lib/requirement_publication.py', 'scripts/lib/portable/adapters.py',
    'scripts/lib/portable/contracts.py', 'scripts/lib/portable/runtime.py',
    'scripts/lib/portable_intake/operations.py', 'scripts/lib/portable_intake/transport.py',
    'scripts/lib/portable_intake/bundle.py', 'scripts/lib/secure_http.py',
    'scripts/lib/consumer_github.py', 'scripts/lib/private_credentials.py',
    'scripts/lib/package_update_work.py',
    'scripts/lib/explicit_requirement_blocks_v2.py', 'scripts/lib/explicit_requirements.py', 'scripts/lib/source_document_text.py',
    'services/control-center-api/axiom_control_center/runtime_auth.py',
    'services/control-center-api/axiom_control_center/runtime_api.py', 'scripts/axiom_runtime.py',
    'schemas/axiom-runtime-package-update.schema.json',
    'scripts/collect_vulnerability_scan_evidence.py',
    'requirements-validation.lock', 'services/control-center-api/requirements-runtime.lock',
    REGISTRY, MODEL, ATTESTATION_SCHEMA, REGISTRY_SCHEMA, SCHEMA,
    'schemas/vulnerability-scan-input.schema.json',
    'schemas/axiom-producer-context-statement.schema.json',
    'schemas/evidence-trust-record.schema.json', 'scripts/lib/result_ledger.py',
    'scripts/lib/native_manual_result.py', 'scripts/lib/native_manual_domain_result.py', 'scripts/lib/native_manual_measured_result.py', 'scripts/lib/native_manual_joined_result.py',
    'schemas/axiom-native-manual-joined-result.schema.json',
    'scripts/lib/control_evidence_assurance.py', 'scripts/lib/container_typed_evidence.py',
    'scripts/lib/measured_l1.py', 'scripts/lib/measured_security.py', 'scripts/lib/consolidated_l1.py', 'scripts/lib/staging_deployment.py',
    'schemas/axiom-native-manual-result.schema.json', 'schemas/axiom-native-manual-domain-result.schema.json',
    'schemas/axiom-native-manual-measured-result.schema.json',
    'model/evidence/evidence-freshness-policies.yaml', 'model/evidence/control-evidence-assurance-profile.yaml',
    'model/evidence/evidence-types.yaml', 'schemas/axiom-measured-l1-assurance.schema.json',
    'schemas/measured-l1-assessment.schema.json', 'schemas/measured-container-security.schema.json',
    'schemas/control-evidence-assurance.schema.json', 'schemas/axiom-consolidated-l1-assurance.schema.json',
    'schemas/staging-deployment-result.schema.json', 'schemas/consolidated-l1-assessment.schema.json',
}))


def _fail(code, status=409):
    raise RuntimeFault('assurance_proof_' + code, status)


def _cancel(application, cancelled):
    application.assert_operating_lease()
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _raw(name, maximum=MAX_SOURCE):
    try:
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
            _fail('source_invalid', 503)
        for parent in path.relative_to(ROOT).parents:
            if (ROOT / parent).is_symlink(): _fail('source_invalid', 503)
        before = path.stat()
        if not path.is_file() or before.st_size > maximum: _fail('source_invalid', 503)
        raw = path.read_bytes(); after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            _fail('source_changed', 503)
        if len(raw) > maximum: _fail('source_invalid', 503)
        return raw
    except (OSError, ValueError):
        _fail('source_unavailable', 503)


_LOADED_CODE = {name: hashlib.sha256(_raw(name)).hexdigest() for name in SOURCE_FILES if name.endswith('.py')}


@contextmanager
def _source_guard():
    reader = Publication(ROOT, read_only=True)
    with ExitStack() as stack:
        try:
            reader.path(reader.state / 'lock'); present = reader.state.exists()
            if present:
                stack.enter_context(reader); reader.require_clean()
        except BlockingIOError:
            _fail('authoring_writer_active')
        except (OSError, ValueError):
            _fail('authoring_state_invalid', 503)
        yield
        try:
            reader.path(reader.state / 'lock')
            if present: reader.require_clean()
            elif reader.state.exists(): _fail('authoring_state_changed')
        except (OSError, ValueError):
            _fail('authoring_state_invalid', 503)


def _source_namespace_matches(module, raw):
    """A matching code object must execute in its actual source namespace."""
    import ast
    namespace = vars(module)
    def declarations(nodes, owner):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                actual = vars(owner).get(node.name)
                if not isinstance(actual, type) or not declarations(node.body, actual): return False
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                actual = vars(owner).get(node.name)
                functions = [actual.fget, actual.fset, actual.fdel] if isinstance(actual, property) else [actual]
                first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
                matched = []
                for function in functions:
                    if isinstance(function, (staticmethod, classmethod)): function = function.__func__
                    while hasattr(function, '__wrapped__'): function = function.__wrapped__
                    if getattr(getattr(function, '__code__', None), 'co_firstlineno', None) == first:
                        matched.append(function)
                if len(matched) != 1 or getattr(matched[0], '__globals__', None) is not namespace: return False
        return True
    try: return declarations(ast.parse(raw).body, module)
    except (ValueError, TypeError, SyntaxError, AttributeError, RecursionError): return False


def _loaded_source_matches(module, raw, name):
    from .evidence_assurance import _loaded_matches_source
    if not _source_namespace_matches(module, raw): return False
    if name == 'scripts/lib/measured_l1.py':
        # Reuse the existing exact, data-only final registry reconstruction.
        # Its intentional import-time update is not a stale-code substitution.
        from .measured_assurance import _registry_matches
        import types
        initial, valid = _registry_matches(raw)
        if not valid: return False
        # Every loaded alias retains its own function-global namespace. Do not
        # normalize away a changed alias registry while canonical data passes.
        from lib import measured_l1
        if any(getattr(module, key, None) != getattr(measured_l1, key) for key in
               ('LEGACY_FILES', 'FILES', 'IMAGE_FILES', 'DEPENDENCY_FILES', 'DEPENDENCY_PROFILES', 'SERVICES')):
            return False
        proxy = types.ModuleType(module.__name__)
        vars(proxy).update(vars(module)); proxy.LEGACY_FILES = initial
        module = proxy
    return _loaded_matches_source(module, raw)


def _source_snapshot(cancelled, *, producer_authority=None):
    # Full transitive native implementation bytes plus the shared primitives.
    # Loaded code is checked separately; hashing a replaced .py is insufficient.
    from .evidence_assurance import _loaded_matches_source
    records = {}
    loaded = {}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename is not None:
            try: relative = Path(filename).resolve().relative_to(ROOT.resolve()).as_posix()
            except (OSError, ValueError): continue
            loaded.setdefault(relative, []).append(module)
    for name in SOURCE_FILES:
        if cancelled(): raise JobCancelled(cleanup_confirmed=True)
        raw = _raw(name, 1024**2 if name == REGISTRY else MAX_SOURCE)
        checksum = hashlib.sha256(raw).hexdigest()
        if name in _LOADED_CODE:
            if checksum != _LOADED_CODE[name] or any(not _loaded_source_matches(module, raw, name) for module in loaded.get(name, ())):
                _fail('helper_reload_required', 503)
        records[name] = {'sha256': checksum, 'content_utf8': raw.decode('utf-8')}
    snapshot = {'schema_version': 1, 'profile': SOURCE_PROFILE, 'files': records}
    if producer_authority is not None:
        snapshot['producer_authority'] = producer_authority
    raw = canonical_json(snapshot).encode()
    if len(raw) > MAX_SOURCE: _fail('source_snapshot_byte_limit', 413)
    return snapshot, digest(snapshot)


def _json(raw):
    from .application import strict_json
    def bounded(value, depth=0):
        if depth > 64: _fail('json_depth_invalid', 400)
        if type(value) is float and not math.isfinite(value): _fail('json_nonfinite', 400)
        if type(value) is dict:
            for child in value.values(): bounded(child, depth + 1)
        elif type(value) is list:
            for child in value: bounded(child, depth + 1)
    try:
        value = strict_json(raw)
        bounded(value)
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _fail('json_invalid', 400)


def _validate(schema, value, code):
    def refs(item):
        if type(item) is dict:
            if '$ref' in item and (type(item['$ref']) is not str or not item['$ref'].startswith('#/')):
                _fail('schema_reference_invalid', 503)
            for child in item.values(): refs(child)
        elif type(item) is list:
            for child in item: refs(child)
    refs(schema)
    Draft202012Validator.check_schema(schema)
    if next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), None) is not None:
        _fail(code, 400)


def _request(payload, *, prepared=False):
    if type(payload) is not dict: _fail('request_invalid', 400)
    fields = PUBLIC_FIELDS | ({'service'} if payload.get('profile') == CONTAINER or
                             payload.get('profile') == PRODUCER and 'service' in payload else set())
    if prepared: fields |= PREPARED_FIELDS
    if prepared and payload.get('profile') == PRODUCER and 'claim_profile' in payload:
        fields |= {'claim_profile'}
    if (set(payload) != fields or payload.get('profile') not in (LEGACY, CONTAINER, PRODUCER)
            or payload.get('subject_kind') not in KINDS
            or payload['subject_kind'] in AUDIT_MEMBERS and (payload['profile'] != PRODUCER or 'service' in payload)
            or 'service' in payload and payload.get('service') not in SERVICES
            or 'claim_profile' in payload and payload['claim_profile'] not in CLAIM_PROFILES):
        _fail('request_invalid', 400)
    for key in ('run_facts_job_id', 'source_job_id'):
        if type(payload[key]) is not str or not re.fullmatch('job_[a-f0-9]{32}', payload[key]): _fail('parent_invalid', 400)
    for key in ('subject', 'attestation'): custody._reference(payload[key])
    return {key: deepcopy(value) for key, value in payload.items() if key not in PREPARED_FIELDS | {'claim_profile'}}


def _subject_limit(application, request):
    """Only a validated service image can use the streamed image budget."""
    if request['subject_kind'] in AUDIT_MEMBERS:
        return MAX_AUDIT
    if (request['profile'] in (CONTAINER, PRODUCER)
            and request.get('service') in SERVICES
            and request['subject_kind'] == 'evaluated_artifact'
            and request['subject']['profile'] == custody.STREAM_PROFILE):
        # _load already bound the service, image.tar and its archive. The
        # verifier hashes chunks without retaining or decoding the image.
        from lib.container_typed_evidence import MAX_IMAGE
        return min(MAX_IMAGE, application.originals.max_original_bytes)
    return MAX_SUBJECT


def _read_original(application, repo, reference, receipt, maximum, cancelled, *, retain=True):
    if receipt['size_bytes'] > maximum: _fail('original_byte_limit', 413)
    sha256 = hashlib.sha256(); sha512 = hashlib.sha512(); size = 0; chunks = []
    @contextmanager
    def reader():
        if reference['profile'] == custody.STREAM_PROFILE:
            with application.originals.open_verified(repo, reference['id'], check=lambda: _cancel(application, cancelled)) as original:
                yield original.stream
        else:
            raw, _ = application.evidence.get(repo, reference['id'])
            with io.BytesIO(raw) as stream: yield stream
    with reader() as stream:
        while chunk := stream.read(1024 * 1024):
            _cancel(application, cancelled); size += len(chunk)
            if size > maximum: _fail('original_byte_limit', 413)
            sha256.update(chunk); sha512.update(chunk)
            if retain: chunks.append(chunk)
    if size != receipt['size_bytes'] or sha512.hexdigest() != receipt['content_digest']['value']:
        _fail('original_changed')
    return b''.join(chunks) if retain else None, sha256.hexdigest()


def _member(receipt):
    member = receipt.get('metadata', {}).get('member')
    from .evidence_assurance import _safe_member
    if not _safe_member(member): _fail('provider_member_required')
    return member


def _role(payload, member):
    kind = payload['subject_kind']
    if kind in AUDIT_MEMBERS:
        if payload['profile'] != PRODUCER or 'service' in payload or member != AUDIT_MEMBERS[kind]:
            _fail('semantic_member_mismatch')
        return {'subject_kind': kind, 'signed_subject_id': kind,
                'evidence_type': 'vulnerability_scan' if kind == 'dependency_audit_report' else 'artifact',
                'member': member, 'service': None, 'profile': PRODUCER}
    evidence_type = {'vulnerability_scan_report': 'vulnerability_scan', 'sbom_document': 'sbom', 'evaluated_artifact': 'artifact'}[kind]
    if payload['profile'] == CONTAINER or payload['profile'] == PRODUCER and payload.get('service') is not None:
        expected = {'vulnerability_scan_report': 'vulnerabilities.json', 'sbom_document': 'sbom.cyclonedx.json', 'evaluated_artifact': 'image.tar'}[kind]
        if member != expected: _fail('semantic_member_mismatch')
        subject_id = payload['service'].replace('-', '_') + '_' + member.replace('.', '_').replace('-', '_')
    else:
        expected = {'vulnerability_scan_report': 'security/vulnerability-scan.json', 'sbom_document': 'sbom.cyclonedx.json'}.get(kind)
        allowed = {expected} if expected is not None else None
        if payload['profile'] == PRODUCER and kind == 'sbom_document':
            allowed.update(DEPENDENCY_MEMBERS)
        if allowed is not None and member not in allowed: _fail('semantic_member_mismatch')
        subject_id = kind
    return {'subject_kind': kind, 'signed_subject_id': subject_id, 'evidence_type': evidence_type,
            'member': member, 'service': payload.get('service'), 'profile': payload['profile']}


def _load(application, repo, payload, cancelled, *, historical=False):
    repository = application.jobs.repository(repo)
    if repository_identity(repository)[0] != repo: _fail('repository_mismatch')
    run_parent, run_receipt, observed, run_binding = custody._fact_parent(application, repo, payload['run_facts_job_id'], CI_KIND, cancelled, read=not historical)
    if historical:
        # Snapshot readers have no writable OriginalStore scratch capability.
        # Facts already have a small admission bound; authenticate that bounded
        # body through the existing read-only primitive instead of staging it.
        if run_binding['reference']['profile'] != custody.STREAM_PROFILE:
            _fail('historical_fact_profile_invalid', 503)
        if run_receipt['size_bytes'] > custody.FACT_LIMIT:
            _fail('historical_fact_byte_limit', 413)
        raw, _ = application.originals.read_verified(repo, run_binding['reference']['id'],
            maximum_bytes=custody.FACT_LIMIT, check=cancelled)
        observed = _json(raw)
        if type(observed) is not dict: _fail('historical_fact_invalid', 503)
    source_parent, _, _, source_binding = custody._fact_parent(application, repo, payload['source_job_id'], SCM_KIND, cancelled, read=False)
    ci = observed.get('ci'); source = source_parent['result']['source_facts']
    if (type(ci) is not dict or ci != run_parent['result']['ci'] or observed.get('repository_id') != repo
            or source.get('repository_id') != repo
            or payload['profile'] != PRODUCER and source.get('commit') != ci.get('revision')):
        _fail('provider_context_mismatch')
    parents = {run_parent['id']: digest(run_parent['result']), source_parent['id']: digest(source_parent['result'])}
    resolved = {}; receipts = {}
    for key in ('subject', 'attestation'):
        reference = payload[key]; receipt = custody._receipt(application, repo, reference)
        member = _member(receipt)
        acquired = custody._role_custody(application, repo, receipt, reference, 'proof/' + member, parents, cancelled)
        if any(acquired['ci'].get(field) != ci.get(field) for field in ('provider', 'instance', 'native_id', 'path', 'run_id', 'attempt', 'revision')):
            _fail('capture_context_mismatch')
        artifact = acquired['artifact']
        matches = [row for row in observed.get('artifacts', []) if str(row.get('id')) == str(artifact['id'])]
        observed_name = None
        if len(matches) == 1:
            if observed.get('profile') == 'github-actions-run-facts-v1':
                observed_name = matches[0].get('name')
            elif observed.get('profile') == 'gitlab-pipeline-facts-v1':
                observed_name = matches[0].get('artifacts_file', {}).get('filename')
        if observed_name != artifact['name']:
            _fail('observed_artifact_mismatch')
        resolved[key] = {**custody._projection(receipt, reference), 'custody': acquired}
        resolved[key].pop('verification', None); receipts[key] = receipt
    if not historical:
        custody.require_observed_archives(application, repo, observed,
                                          (row['custody'] for row in resolved.values()), cancelled)
    subject, attestation = resolved['subject'], resolved['attestation']
    # Signature is acquired alongside the exact subject archive, never an
    # unrelated same-byte upload or another artifact/run selected by a caller.
    if (payload['profile'] != PRODUCER and (subject['custody']['artifact'] != attestation['custody']['artifact']
            or subject['custody']['archive_sha256'] != attestation['custody']['archive_sha256'])):
        _fail('attestation_capture_mismatch')
    role = _role(payload, subject['custody']['member'])
    if role['subject_kind'] in AUDIT_MEMBERS and subject['custody']['artifact']['name'] != 'l1-source':
        _fail('semantic_artifact_mismatch')
    if payload.get('service') is not None and subject['custody']['artifact']['name'] != 'l1-image-' + payload['service']:
        _fail('semantic_artifact_mismatch')
    stable = {'repository_id': repo, 'run': run_binding, 'source': source_binding, 'parents': parents,
              'inputs': resolved, 'role': role}
    if payload['profile'] == PRODUCER:
        stable['producer_source'] = deepcopy(source)
    return stable, observed, receipts


def prepare(application, repo, payload, *, actor=None):
    request = _request(payload)
    stable, _, _ = _load(application, repo, request, lambda: False)
    with _source_guard():
        _, binding = _source_snapshot(lambda: False, producer_authority=_producer_authority(application) if request['profile'] == PRODUCER else None)
    return {**request, 'input_binding': digest(stable), 'domain_binding': binding,
        **({'claim_profile': _claim_profile(stable)} if request['profile'] == PRODUCER else {})}


def _time(value):
    if type(value) is not str: return None
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result.astimezone(timezone.utc) if result.tzinfo else None
    except (ValueError, OverflowError): return None


def _audit_command(command):
    """Match the measured pip-audit operation, independent of the runner path."""
    if (type(command) is not list or any(type(arg) is not str or not arg or '\0' in arg for arg in command)
            or len(command) < 3 or not re.fullmatch(r'python(?:3(?:[.]\d+)?)?', Path(command[0]).name)
            or command[1:3] != ['-m', 'pip_audit']):
        return False
    flags = {'--require-hashes', '--disable-pip'}
    options = {'--format': 'json', '--output': 'dependency-audit.json', '-r': 'application-requirements.lock'}
    arguments = iter(command[3:])
    spinner = False
    for option in arguments:
        if option in flags:
            flags.remove(option)
        elif option == '--progress-spinner' and not spinner:
            if next(arguments, None) != 'off':
                return False
            spinner = True
        elif option in options:
            argument = next(arguments, '')
            if (argument if option == '--format' else Path(argument).name) != options.pop(option):
                return False
        else:
            return False
    return not flags and not options


def audit_result(kind, raw):
    """Return whether this independently captured pip-audit output reports findings."""
    if len(raw) > MAX_AUDIT:
        _fail('audit_byte_limit', 413)
    value = _json(raw)
    if type(value) is not dict:
        _fail('audit_type_invalid', 400)
    if kind == 'dependency_audit_execution':
        code = value.get('exit_code')
        if (type(code) is not int or code not in (0, 1) or value.get('execution_ok') is not True
                or not _audit_command(value.get('command'))):
            _fail('audit_execution_invalid', 400)
        return code == 1
    rows = value.get('dependencies')
    if kind != 'dependency_audit_report' or type(rows) is not list or not rows:
        _fail('audit_report_invalid', 400)
    def named(row, key):
        return type(row) is dict and type(row.get(key)) is str and bool(row[key].strip())
    for row in rows:
        if (not named(row, 'name') or not named(row, 'version') or type(row.get('vulns')) is not list
                or any(not named(finding, 'id') for finding in row['vulns'])):
            _fail('audit_report_invalid', 400)
    return any(row['vulns'] for row in rows)


def _body_admission(payload, raw, snapshot):
    if payload['subject_kind'] in AUDIT_MEMBERS:
        audit_result(payload['subject_kind'], raw)
        return
    if payload['subject_kind'] == 'evaluated_artifact': return
    value = _json(raw)
    if type(value) is not dict: _fail('subject_type_invalid', 400)
    if payload['subject_kind'] == 'sbom_document':
        if (value.get('bomFormat') != 'CycloneDX' or value.get('specVersion') not in ('1.3', '1.4', '1.5', '1.6')
                or type(value.get('version')) is not int or value['version'] < 1
                or type(value.get('components')) is not list
                or any(type(row) is not dict or not isinstance(row.get('name'), str) or not row['name'] for row in value['components'])):
            _fail('sbom_type_invalid', 400)
    elif payload['profile'] == LEGACY or payload['profile'] == PRODUCER and payload.get('service') is None:
        schema = _json(snapshot['files']['schemas/vulnerability-scan-input.schema.json']['content_utf8'])
        _validate(schema, value, 'scan_type_invalid')
        if len(value['findings']) > 100000: _fail('scan_finding_limit', 413)
        from collect_vulnerability_scan_evidence import scan_observations
        try: scan_observations(value, Path('selected-immutable-subject'))
        except (ValueError, TypeError, KeyError): _fail('scan_semantics_invalid', 400)
    elif (type(value.get('SchemaVersion')) is not int or type(value.get('Results')) is not list
            or any(type(row) is not dict or type(row.get('Vulnerabilities', [])) is not list for row in value['Results'])):
        _fail('scan_type_invalid', 400)


def _producer_authority(application):
    """Private configured resource; selectors cannot supply a key or policy."""
    settings = application.operator_configuration().get('producer_context_authority')
    if settings is None:
        return {'reference': None, 'resource_sha512': None, 'raw_utf8': None}
    if (type(settings) is not dict or set(settings) != {'resource'} or type(settings['resource']) is not str
            or not Path(settings['resource']).is_absolute()):
        _fail('producer_authority_configuration_invalid', 503)
    from .permissions import read_private_configuration
    from . import producer_context as producer
    try: raw = read_private_configuration(Path(settings['resource']))
    except (OSError, ValueError): _fail('producer_authority_unavailable', 503)
    if len(raw) > producer.MAX_BYTES: _fail('producer_authority_byte_limit', 413)
    resource = producer._json(raw); producer._schema(resource, 'authority')
    checksum = hashlib.sha512(raw).hexdigest()
    return {'reference': 'authority:' + checksum, 'resource_sha512': checksum, 'raw_utf8': raw.decode('utf-8')}


def _claim_profile(stable):
    role = stable['role']
    if (role['profile'] == PRODUCER and role['subject_kind'] == 'sbom_document'
            and role['service'] is None and role['member'] in DEPENDENCY_MEMBERS):
        return DEPENDENCY_CLAIM
    return PRODUCER_CLAIM_V2


def _member_scope(stable, profile):
    if profile != DEPENDENCY_CLAIM:
        return {}
    if (_claim_profile(stable) != profile
            or stable['inputs']['subject']['custody']['member'] != stable['role']['member']):
        _fail('producer_dependency_member_invalid', 503)
    return {'dependency_member': stable['role']['member']}


def _producer_physical(stable, signed_job_id, profile=None):
    if type(signed_job_id) is not str or not 1 <= len(signed_job_id) <= 128:
        _fail('producer_signed_job_invalid', 503)
    acquired = stable['inputs']['subject']['custody']; ci = acquired['ci']; role = stable['role']
    return {**_member_scope(stable, profile), 'repository_id': stable['repository_id'],
        'ci': {key: ci[key] for key in ('provider', 'instance', 'native_id', 'run_id', 'attempt')},
        'job_id': signed_job_id, 'artifact_id': acquired['artifact']['id'],
        'semantic_role': {key: role[key] for key in ('profile', 'subject_kind', 'signed_subject_id', 'service')}}


def _producer_claim(stable, record, subject_sha256, profile=PRODUCER_CLAIM_V2):
    """Versioned execution meaning; custody references and clocks are separate."""
    from . import producer_context as producer
    context = producer.to_dict(record)['context']
    selected = {key: deepcopy(context[key]) for key in PRODUCER_CONTEXT_FIELDS}
    selected['subjects'] = sorted(selected['subjects'], key=canonical_json)
    return {**_member_scope(stable, profile), 'profile': profile, 'evidence_type': stable['role']['evidence_type'],
        'archive_sha256': stable['inputs']['subject']['custody']['archive_sha256'],
        'subject_sha256': subject_sha256, 'context': selected}


def _producer_claim_digest(value, *, compare_as=None):
    from . import producer_context as producer
    if value['input']['role']['profile'] != PRODUCER: _fail('producer_first_profile_invalid', 503)
    verification = value['verification']
    record = producer.verification_from_dict(verification['producer_record'])
    marker = verification.get('claim_profile')
    subject = verification['expected_subject']['digest']
    checksum = digest(_producer_claim(value['input'], record, subject, marker or PRODUCER_CLAIM_V2))
    if marker is not None:
        if (marker not in CLAIM_PROFILES or checksum != verification['claim_digest']
                or verification['execution_key'] != (digest(_producer_physical(value['input'], verification.get('signed_ci_job_id'), marker))
                    if verification['admissible'] else None)):
            _fail('producer_semantic_claim_invalid', 503)
    elif 'signed_ci_job_id' in verification:
        _fail('producer_semantic_claim_invalid', 503)
    if compare_as == DEPENDENCY_CLAIM and marker != DEPENDENCY_CLAIM:
        return digest(_producer_claim(value['input'], record, subject, DEPENDENCY_CLAIM))
    return checksum


def _claim_outcome(verification, initial):
    """The candidate's recorded version selects its comparison, never the first's."""
    if verification.get('claim_profile') in CLAIM_PROFILES:
        expected = _producer_claim_digest(initial, compare_as=verification['claim_profile'])
        return 'duplicate' if verification['claim_digest'] == expected else 'conflict'
    if 'claim_profile' in verification: _fail('producer_claim_profile_invalid', 503)
    return 'duplicate' if verification['claim_digest'] == initial['verification']['claim_digest'] else 'conflict'


def _producer_context(payload, stable, observed, subject_sha256):
    from . import producer_context as producer
    acquired = stable['inputs']['subject']['custody']; ci = acquired['ci']
    # The consumed SCM original, rather than a statement's chosen revision,
    # supplies the tested target. Provider source and tested identities differ.
    source_revision = ci['revision']
    tested_revision = stable['producer_source']['commit']
    role = stable['role']; repository = observed['repository']
    run = observed.get('run', {})
    if observed.get('profile') == 'github-actions-run-facts-v1':
        workflow = run.get('path')
    elif observed.get('profile') == 'gitlab-pipeline-facts-v1':
        # Current GitLab capture has no independently observed workflow
        # identity. A signed statement cannot supply its own expected scope.
        _fail('producer_workflow_unavailable')
    else: _fail('producer_provider_profile_unsupported')
    if type(workflow) is not str or not workflow: _fail('producer_workflow_unavailable')
    jobs = observed.get('jobs')
    if type(jobs) is not list or not 1 <= len(jobs) <= 256: _fail('producer_job_inventory_invalid')
    observed_jobs = tuple(str(row['id']) for row in jobs if type(row) is dict and type(row.get('id')) in (str, int))
    if len(observed_jobs) != len(jobs) or len(set(observed_jobs)) != len(jobs): _fail('producer_job_inventory_invalid')
    context = producer.ResolvedContext(repository_id=stable['repository_id'],
        scm_provider=repository['provider'], scm_instance=repository['instance'], native_repository_id=repository['native_id'],
        repository_path=repository['path'], ci_provider=ci['provider'], ci_instance=ci['instance'], workflow_id=workflow,
        run_id=ci['run_id'], run_attempt=ci['attempt'], attempt_semantics=ci['attempt_semantics'],
        observed_job_ids=observed_jobs, artifact_job_id=acquired['artifact'].get('job_id') if acquired['binding']['artifact_job'] == 'provider_observed' else None,
        provider_tested_revision=ci['revision'] if ci.get('revision_role') == 'tested' else None,
        source_revision=source_revision, tested_revision=tested_revision,
        # SCM capture validates an exact commit/blob. No merge topology is
        # observed by that port, so it cannot assert git_merge_commit here.
        checkout_kind='git_commit', artifact_id=acquired['artifact']['id'], artifact_name=acquired['artifact']['name'],
        artifact_sha256=acquired['archive_sha256'].removeprefix('sha256:'),
        subjects=(producer.SubjectBinding(role['subject_kind'], role['signed_subject_id'], subject_sha256, role['service']),),
        assertion_role=producer.SUBJECTS[role['subject_kind']][0], captured_at=observed['captured_at'],
        context_reference=payload['attestation']['profile'] + ':' + payload['attestation']['id'],
        subject_reference=payload['subject']['profile'] + ':' + payload['subject']['id'], binding_sha512=digest(stable))
    return producer._context(context)


def _producer_verification(payload, stable, observed, raw, subject_sha256, snapshot, evaluated_at, *, claim_profile=None):
    from . import producer_context as producer
    context = _producer_context(payload, stable, observed, subject_sha256)
    acquired = stable['inputs']['subject']['custody']; role = stable['role']
    selected = snapshot['producer_authority']
    authority = (None if selected['raw_utf8'] is None else producer.AuthoritySnapshot(selected['reference'],
        selected['resource_sha512'], selected['raw_utf8'].encode(), evaluated_at))
    record = producer.verify(raw, context=context, authority=authority, evaluated_at=evaluated_at)
    envelope = producer._json(raw)
    complete = record.admissible
    physical = _producer_physical(stable, envelope['statement']['ci']['job_id'], claim_profile)
    claim = {'evidence_type': role['evidence_type'], 'archive_sha256': acquired['archive_sha256'],
             'subject_sha256': subject_sha256, 'context': producer.to_dict(record)['context']}
    if claim_profile in CLAIM_PROFILES: claim = _producer_claim(stable, record, subject_sha256, claim_profile)
    elif claim_profile is not None: _fail('producer_claim_profile_invalid', 503)
    return {'checks': [{'id': row.id, 'result': row.result} for row in record.checks],
        'legacy_signature_status': 'pass' if record.admissible else 'fail', 'claimed_signed_at': record.signed_issued_at,
        'signing_time_authenticated': False, 'independently_captured_at': observed['captured_at'],
        'root_registry_sha256': hashlib.sha256(selected['raw_utf8'].encode()).hexdigest() if selected['raw_utf8'] is not None else None,
        'selected_root_public_key_sha256': record.public_key_sha256, 'expected_context': producer.to_dict(record)['context'],
        'expected_subject': {'id': role['signed_subject_id'], 'algorithm': 'sha256', 'digest': subject_sha256},
        'signed_scope_missing': ['independent_signing_time', 'live_target_execution', 'human_governance_approval'],
        'physical_identity_complete': complete, 'admissible': record.admissible,
        'execution_key': digest(physical) if complete else None, 'claim_digest': digest(claim), 'producer_record': producer.to_dict(record),
        **({'claim_profile': claim_profile, 'signed_ci_job_id': envelope['statement']['ci']['job_id']}
            if claim_profile is not None else {})}


def _verification(payload, stable, observed, attestation_raw, subject_sha256, snapshot, evaluated_at):
    attestation = _json(attestation_raw)
    files = snapshot['files']
    _validate(_json(files[ATTESTATION_SCHEMA]['content_utf8']), attestation, 'attestation_schema_invalid')
    registry = yaml.safe_load(files[REGISTRY]['content_utf8'])
    _validate(_json(files[REGISTRY_SCHEMA]['content_utf8']), registry, 'registry_schema_invalid')
    identities = [(row['issuer'], row['key_id']) for row in registry['roots']]
    if len(set(identities)) != len(identities): _fail('registry_identity_ambiguous', 503)
    acquired = stable['inputs']['subject']['custody']; ci = acquired['ci']
    expected_context = {'repository_id': ci['path'], 'commit_id': ci['revision'], 'run_id': ci['run_id'],
        'run_attempt': ci['attempt'], 'artifact_name': acquired['artifact']['name']}
    expected_subject = {'id': stable['role']['signed_subject_id'], 'algorithm': 'sha256', 'digest': subject_sha256}
    assessment = assess_attestation(attestation=attestation, registry=registry, expected_context=expected_context,
        expected_subject=expected_subject, evaluated_at=evaluated_at, attestation_ref=payload['attestation']['id'], current_effective_level='integrity_verified')
    checks = [{key: value for key, value in row.items() if key != 'reason'} for row in assessment['checks']]
    now = _time(evaluated_at); captured = _time(observed.get('captured_at')); claimed = _time(attestation['signed_at'])
    roots = [row for row in registry['roots'] if row['issuer'] == attestation['issuer'] and row['key_id'] == attestation['key_id']]
    root = roots[0] if roots else None
    valid_from = _time(root['valid_from']) if root else None
    plausible = claimed is not None and now is not None and claimed <= now
    # The envelope's unsigned date never supplies root validity. Independent
    # server capture and the actual current verification clock must both qualify.
    eligible = (root is not None and root['status'] == 'pilot' and root['algorithm'] == 'ed25519'
        and expected_context['repository_id'] in root['permitted_repositories'] and valid_from is not None
        and captured is not None and now is not None and valid_from <= captured <= now and valid_from <= now)
    checks.extend(({'id': 'unsigned_time_plausible', 'result': 'pass' if plausible else 'fail'},
                   {'id': 'root_eligible_at_observed_and_current_time', 'result': 'pass' if eligible else 'fail'}))
    complete = (acquired['binding']['artifact_job'] == 'provider_observed'
        and acquired['binding']['artifact_attempt'] in ('specific_run_attempt', 'current_pipeline_snapshot')
        and type(acquired['artifact'].get('job_id')) is str and bool(acquired['artifact']['job_id']))
    physical = {'repository_id': stable['repository_id'],
        'ci': {key: ci[key] for key in ('provider', 'instance', 'native_id', 'run_id', 'attempt')},
        'job_id': acquired['artifact'].get('job_id'), 'artifact_id': acquired['artifact']['id'],
        'semantic_role': {key: stable['role'][key] for key in ('profile', 'subject_kind', 'signed_subject_id', 'service')}}
    claim = {'evidence_type': stable['role']['evidence_type'], 'archive_sha256': acquired['archive_sha256'],
             'subject_sha256': subject_sha256, 'context': expected_context}
    return {'checks': checks, 'legacy_signature_status': assessment['status'],
        'claimed_signed_at': attestation['signed_at'], 'signing_time_authenticated': False,
        'independently_captured_at': observed.get('captured_at'), 'root_registry_sha256': files[REGISTRY]['sha256'],
        'selected_root_public_key_sha256': hashlib.sha256(root['public_key_pem'].encode()).hexdigest() if root else None,
        'expected_context': expected_context, 'expected_subject': expected_subject,
        'signed_scope_missing': list(MISSING_SCOPE), 'physical_identity_complete': complete,
        'admissible': complete and all(row['result'] == 'pass' for row in checks),
        'execution_key': digest(physical) if complete else None, 'claim_digest': digest(claim)}


def _decode(store, row):
    value = store.decode_document(row['document'], table='assurance_proofs', column='document', record_id=row['id'])
    if (type(value) is not dict or value.get('id') != row['id'] or value.get('repository_id') != row['repository_id']
            or value.get('request_digest') != row['request_digest'] or len(canonical_json(value).encode()) > MAX_DOCUMENT):
        _fail('indexed_document_mismatch', 503)
    return value


def _slot(store, row):
    record_id = row['repository_id'] + ':' + row['execution_key']
    value = store.decode_document(row['document'], table='assurance_replay', column='document', record_id=record_id)
    if type(value) is not dict or any(value.get(key) != row[key] for key in ('repository_id', 'execution_key', 'first_proof_id', 'claim_digest')):
        _fail('replay_indexed_document_mismatch', 503)
    return value


def _witness(application, session, value):
    witness = value.get('publication', {})
    row = application.jobs._row(session, witness.get('job_id'))
    application.jobs._validate_header(row)
    application.jobs._validate_state(session, row)
    application.jobs._approval(session, row)
    payload = application.jobs.store.decode_document(row['payload'], table='jobs', column='payload', record_id=row['id'])
    if (row['repository_id'] != value['repository_id'] or row['kind'] != KIND or row['actor'] != witness.get('actor')
            or digest(payload) != value['request_digest'] or payload.get('input_binding') != digest(value['input'])
            or payload.get('domain_binding') != value['source_digest']
            or payload.get('claim_profile') != value['verification'].get('claim_profile')):
        _fail('publication_witness_invalid', 503)
    if 'claim_profile' in value['verification']:
        _producer_claim_digest(value)
    matches = [event for event in application.jobs._events(session, row) if event['sequence'] == witness.get('event_sequence')]
    if (len(matches) != 1 or matches[0]['kind'] != 'assurance_proof_published'
            or matches[0]['actor'] != witness['actor'] or matches[0]['data'] != {'proof_id': value['id'], 'proof_digest': digest(value)}):
        _fail('publication_witness_invalid', 503)
    return value


def _lookup(application, session, repo, proof_id):
    row = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE repository_id=? AND id=?', (repo, proof_id)).fetchone()
    if row is None: _fail('not_found', 404)
    value = _witness(application, session, _decode(application.jobs.store, row))
    _replay_decision(application, session, value)
    return value


def _replay_row(session, repo, key):
    return session.execute('SELECT * FROM axiom_runtime_assurance_replay WHERE repository_id=? AND execution_key=?',
        (repo, key)).fetchone()


def _legacy_dependency_first(application, session, repo, stable, verification):
    """Fetch the shared v1/v2 slot even when its first use was the sibling."""
    if verification.get('claim_profile') != DEPENDENCY_CLAIM:
        return None
    key = digest(_producer_physical(stable, verification['signed_ci_job_id']))
    row = _replay_row(session, repo, key)
    if row is None:
        return None
    first = _slot(application.jobs.store, row)
    proof = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE repository_id=? AND id=?',
        (repo, first['first_proof_id'])).fetchone()
    if proof is None: _fail('replay_closure_invalid', 503)
    initial = _witness(application, session, _decode(application.jobs.store, proof))
    if (initial['verification'].get('claim_profile') == DEPENDENCY_CLAIM
            or initial['verification']['execution_key'] != key
            or initial['replay']['outcome'] != 'new'
            or initial['replay']['first_proof_id'] != initial['id']
            or initial['replay']['first_recorded_at'] != first['recorded_at']
            or initial['verification']['claim_digest'] != first['claim_digest']
            or initial['recorded_at'] != first['recorded_at']):
        _fail('replay_closure_invalid', 503)
    return first, initial


def _selected_first(application, session, repo, stable, verification, legacy):
    row = _replay_row(session, repo, verification['execution_key'])
    if legacy is not None and legacy[1]['input']['role']['member'] == stable['role']['member']:
        if row is not None: _fail('producer_duplicate_first', 503)
        return legacy[0]
    return None if row is None else _slot(application.jobs.store, row)


def _replay_decision(application, session, value):
    verification, replay = value['verification'], value['replay']
    if replay['outcome'] not in ('new', 'duplicate', 'conflict'):
        if verification['admissible'] or replay['first_proof_id'] is not None or replay['first_recorded_at'] is not None:
            _fail('replay_closure_invalid', 503)
        return
    legacy = _legacy_dependency_first(application, session, value['repository_id'], value['input'], verification)
    first = _selected_first(application, session, value['repository_id'], value['input'], verification, legacy)
    if first is None: _fail('replay_closure_invalid', 503)
    proof_row = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE repository_id=? AND id=?',
        (value['repository_id'], first['first_proof_id'])).fetchone()
    if proof_row is None: _fail('replay_closure_invalid', 503)
    initial = _witness(application, session, _decode(application.jobs.store, proof_row))
    outcome = 'new' if value['id'] == first['first_proof_id'] else _claim_outcome(verification, initial)
    if (not verification['admissible'] or replay['outcome'] != outcome or replay['first_proof_id'] != first['first_proof_id']
            or replay['first_recorded_at'] != first['recorded_at'] or initial['replay']['outcome'] != 'new'
            or initial['recorded_at'] != first['recorded_at'] or initial['verification']['execution_key'] != first['execution_key']
            or initial['verification']['claim_digest'] != first['claim_digest']): _fail('replay_closure_invalid', 503)


def validate_public_job(jobs, session, job):
    from types import SimpleNamespace
    application = SimpleNamespace(jobs=jobs)
    value = _lookup(application, session, job['repository_id'], job['result']['proof_id'])
    processing = job['result'].get('processing')
    if processing not in ('recorded', 'duplicate') or job['result'] != projection(value, processing=processing):
        _fail('historical_result_mismatch', 503)


def projection(value, *, processing='recorded'):
    verification = value['verification']; replay = value['replay']
    public = {'schema_version': 1, 'profile': PROFILE, 'proof_id': value['id'], 'repository_id': value['repository_id'],
        'recorded_at': value['recorded_at'], 'role': deepcopy(value['input']['role']),
        'checks': deepcopy(verification['checks']), 'legacy_signature_status': verification['legacy_signature_status'],
        'claimed_signed_at': verification['claimed_signed_at'], 'signing_time_authenticated': False,
        'signed_scope_missing': deepcopy(verification['signed_scope_missing']),
        'physical_identity_complete': verification['physical_identity_complete'], 'replay': deepcopy(replay),
        'processing': processing, 'model_replay_key_unique': 'not_evaluated', 'effective_level': 'integrity_verified',
        'enforcement': 'report_only', 'governance_acceptance': False, 'blocking_authorized': False,
        'official_compliance_result': False, 'production_approval': False, 'freshness_renewed': False}
    if 'claim_profile' in verification:
        public['claim_profile'] = verification['claim_profile']
    if len(canonical_json(public).encode()) > MAX_PUBLIC: _fail('public_byte_limit', 413)
    return public


def read(application, repo, proof_id):
    # Caller must enforce its CURRENT viewer ACL; no stored actor grant grants read.
    if type(proof_id) is not str or not re.fullmatch('proof_[a-f0-9]{64}', proof_id): _fail('not_found', 404)
    application.assert_operating_lease()
    with application.jobs.store.transaction(write=False) as session:
        return projection(_lookup(application, session, repo, proof_id))


def execute(application, job, cancelled):
    request = _request(job['payload'], prepared=True); repo = job['repository_id']
    request_digest = digest(job['payload']); proof_id = 'proof_' + request_digest[:64]
    store = application.jobs.store
    if not store.encrypted or store.schema_version not in (3, 4): _fail('schema3_encrypted_store_required', 503)
    with store.transaction(write=False) as session:
        old = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE repository_id=? AND id=?', (repo, proof_id)).fetchone()
        if old is not None:
            value = _witness(application, session, _decode(store, old))
            if value['request_digest'] != request_digest: _fail('request_collision', 503)
            return projection(value, processing='duplicate')
    _cancel(application, cancelled)
    stable, observed, receipts = _load(application, repo, request, cancelled)
    if request['profile'] == PRODUCER and job['payload'].get('claim_profile') != _claim_profile(stable):
        _fail('producer_claim_reprepare_required')
    if digest(stable) != job['payload']['input_binding']: _fail('input_binding_changed')
    with _source_guard():
        selected_authority = _producer_authority(application) if request['profile'] == PRODUCER else None
        snapshot, source_digest = _source_snapshot(cancelled, producer_authority=selected_authority)
        if source_digest != job['payload']['domain_binding']: _fail('source_binding_changed')
        attestation_limit = 128 * 1024 if request['profile'] == PRODUCER else MAX_ATTESTATION
        attestation_raw, _ = _read_original(application, repo, request['attestation'], receipts['attestation'], attestation_limit, cancelled)
        retain = request['subject_kind'] != 'evaluated_artifact'
        subject_raw, subject_sha256 = _read_original(application, repo, request['subject'], receipts['subject'],
            _subject_limit(application, request), cancelled, retain=retain)
        if retain: _body_admission(request, subject_raw, snapshot)
        evaluated_at = datetime.fromtimestamp(application.jobs.clock(), timezone.utc).isoformat()
        verifier = _producer_verification if request['profile'] == PRODUCER else _verification
        verification = verifier(request, stable, observed, attestation_raw, subject_sha256, snapshot, evaluated_at,
            **({'claim_profile': job['payload']['claim_profile']} if request['profile'] == PRODUCER else {}))
        _, after = _source_snapshot(cancelled, producer_authority=_producer_authority(application) if request['profile'] == PRODUCER else None)
        if after != source_digest: _fail('source_binding_changed')
    # Even a sibling in the old shared slot must have a complete historical
    # closure before it can be distinguished from the selected member. Bind
    # the checked slot and proof again in the publication transaction.
    legacy_binding = first_binding = None
    if verification.get('claim_profile') in CLAIM_PROFILES and verification['admissible']:
        with store.transaction(write=False) as session:
            legacy = _legacy_dependency_first(application, session, repo, stable, verification)
            row = _replay_row(session, repo, verification['execution_key'])
            current = None if row is None else _lookup(application, session, repo, _slot(store, row)['first_proof_id'])
        for prior in (legacy[1] if legacy else None, current):
            if prior is None: continue
            first_source = _historical(application, prior, lambda: _cancel(application, cancelled))
            if prior['verification'].get('claim_profile') is None:
                _authenticated_producer_claim(application, prior, first_source, lambda: _cancel(application, cancelled))
        if legacy:
            legacy_binding = digest(legacy[0]), digest(legacy[1])
        if current:
            first_binding = current['id'], digest(current)
    # Large retained implementation/registry bytes are authenticated and retained
    # before the short SQL fence. An orphan original is never an accepted proof.
    from .original_custody import retain_stream
    from .provider_fact_jobs import receipt_projection
    raw = canonical_json(snapshot).encode()
    with io.BytesIO(raw) as source:
        receipt = retain_stream(application, job, source, size_bytes=len(raw),
            content_digest={'algorithm': 'sha512', 'value': hashlib.sha512(raw).hexdigest()},
            sha256=hashlib.sha256(raw).hexdigest(), metadata={'origin': SOURCE_PROFILE, 'capture_job_id': job['id'], 'source_digest': source_digest},
            slot='verification-source', cancelled=cancelled)
    source_reference = receipt_projection(receipt)
    _cancel(application, cancelled)
    if application.authorize is not None: application.authorize(job)
    capability = getattr(cancelled, 'publication_session', None)
    if not callable(capability): _fail('fenced_session_required', 503)
    with capability() as session:
        if (getattr(session, 'publication_job_id', None) != job['id'] or getattr(session, 'publication_actor', None) != job['actor']):
            _fail('fenced_session_invalid', 503)
        if session.dialect == 'postgresql':
            session.execute("SET LOCAL lock_timeout='5s'")
            session.execute('SELECT pg_advisory_xact_lock(19800817,5)')
        existing = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE id=?', (proof_id,)).fetchone()
        if existing is not None:
            value = _witness(application, session, _decode(store, existing))
            if value['request_digest'] != request_digest or value['repository_id'] != repo: _fail('request_collision', 503)
            return projection(value, processing='duplicate')
        for table in ('axiom_runtime_assurance_proofs', 'axiom_runtime_assurance_replay'):
            if session.execute('SELECT COUNT(*) AS count FROM ' + table).fetchone()['count'] >= MAX_ROWS: _fail('row_limit', 413)
        replay = {'outcome': 'not_admitted' if verification['physical_identity_complete'] else 'not_evaluated',
                  'first_proof_id': None, 'first_recorded_at': None}
        first = None
        if verification['admissible']:
            legacy = _legacy_dependency_first(application, session, repo, stable, verification)
            if legacy_binding != ((digest(legacy[0]), digest(legacy[1])) if legacy else None):
                _fail('producer_first_context_changed')
            first = _selected_first(application, session, repo, stable, verification, legacy)
            if first is None:
                replay = {'outcome': 'new', 'first_proof_id': proof_id, 'first_recorded_at': evaluated_at}
            else:
                initial = _lookup(application, session, repo, first['first_proof_id'])
                if (verification.get('claim_profile') == PRODUCER_CLAIM_V2
                        and initial['verification'].get('claim_profile') is None
                        and first_binding != (initial['id'], digest(initial))):
                    _fail('producer_first_context_changed')
                replay = {'outcome': _claim_outcome(verification, initial),
                          'first_proof_id': first['first_proof_id'], 'first_recorded_at': first['recorded_at']}
        events = application.jobs._events(session, application.jobs._row(session, job['id']))
        value = {'schema_version': 1, 'profile': PROFILE, 'id': proof_id, 'repository_id': repo,
            'request_digest': request_digest, 'recorded_at': evaluated_at, 'input': stable,
            'verification': verification, 'replay': replay, 'source_snapshot': source_reference,
            'source_digest': source_digest, 'model_replay_key_unique': 'not_evaluated',
            'publication': {'job_id': job['id'], 'actor': job['actor'], 'event_sequence': len(events) + 1}}
        _validate(_json(snapshot['files'][SCHEMA]['content_utf8']), value, 'document_invalid')
        if len(canonical_json(value).encode()) > MAX_DOCUMENT: _fail('document_byte_limit', 413)
        encoded = store.encode_document(value, table='assurance_proofs', column='document', record_id=proof_id)
        session.execute('INSERT INTO axiom_runtime_assurance_proofs(id,repository_id,request_digest,document) VALUES (?,?,?,?)', (proof_id, repo, request_digest, encoded))
        if replay['outcome'] == 'new':
            slot = {'repository_id': repo, 'execution_key': verification['execution_key'], 'first_proof_id': proof_id,
                    'claim_digest': verification['claim_digest'], 'recorded_at': evaluated_at}
            encoded = store.encode_document(slot, table='assurance_replay', column='document', record_id=repo + ':' + slot['execution_key'])
            session.execute('INSERT INTO axiom_runtime_assurance_replay(repository_id,execution_key,first_proof_id,claim_digest,document) VALUES (?,?,?,?,?)', (repo, slot['execution_key'], proof_id, slot['claim_digest'], encoded))
        sequence = application.jobs._event(session, job['id'], 'assurance_proof_published', job['actor'], {'proof_id': proof_id, 'proof_digest': digest(value)})
        if sequence != value['publication']['event_sequence']: _fail('publication_witness_invalid', 503)
        _cancel(application, cancelled)
    return projection(value)


def _authenticated_producer_claim(application, value, snapshot, check):
    """Authenticate retained statement/key bytes, without today's policy or clock.

    The historical record keeps its original checks. In particular this is no
    new root-policy decision: a first accepted claim must still bind the actual
    original signed CI job, not a local receipt alias or a guessed observed job.
    """
    import base64
    import binascii
    import os
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from . import producer_context as producer
    check(); verification = value['verification']
    record = producer.verification_from_dict(verification['producer_record'])
    role = value['input']['role']
    request = {'profile': PRODUCER, 'subject_kind': role['subject_kind'],
        'run_facts_job_id': value['input']['run']['job_id'], 'source_job_id': value['input']['source']['job_id'],
        **{key: value['input']['inputs'][key]['reference'] for key in ('subject', 'attestation')},
        **({'service': role['service']} if role['service'] is not None else {})}
    # Reconstruct the ORIGINAL server expectation from authenticated immutable
    # facts/custody. The record's unsigned local binding digest is not a license
    # to pair a genuine signed statement with a different consumed target.
    stable, observed, receipts = _load(application, value['repository_id'], request,
        lambda: (check(), False)[1], historical=True)
    if stable != value['input']: _fail('historical_producer_input_mismatch', 503)
    subject = stable['inputs']['subject']; receipt = receipts['subject']
    if subject['reference']['profile'] == custody.STREAM_PROFILE:
        subject_sha256 = receipt['sha256']
    else:
        import os
        records = application.evidence; blobs = records._storage('blobs')
        try:
            checksum = receipt['content_digest']['value']
            body = records._decrypt(records._read(blobs, checksum + '.blob', MAX_SUBJECT + 32),
                ('AXIOM-BLOB-v1:sha512:' + checksum).encode('ascii'))
        finally: os.close(blobs)
        if len(body) != receipt['size_bytes'] or hashlib.sha512(body).hexdigest() != checksum:
            _fail('historical_producer_subject_mismatch', 503)
        subject_sha256 = hashlib.sha256(body).hexdigest()
    expected = _producer_context(request, stable, observed, subject_sha256)
    if (record.context != expected or verification['expected_subject'] != {
            'id': role['signed_subject_id'], 'algorithm': 'sha256', 'digest': subject_sha256}):
        _fail('historical_producer_context_mismatch', 503)
    facts = value['input']['inputs']['attestation']; reference = facts['reference']
    schema_name = 'schemas/axiom-producer-context-statement.schema.json'
    if schema_name not in snapshot['files']:
        _fail('producer_first_material_unsupported', 503)
    if facts['size_bytes'] > 128 * 1024: _fail('producer_first_material_unsupported', 503)
    if reference['profile'] == custody.STREAM_PROFILE:
        raw, _ = application.originals.read_verified(value['repository_id'], reference['id'], maximum_bytes=128 * 1024, check=check)
    else:
        # Authenticate the old immutable receipt/blob directly. EvidenceStore.get
        # supplies a present-day signer diagnostic, which is not historical time.
        records = application.evidence; receipt = records._record(value['repository_id'], reference['id'])
        if custody._receipt_digest(receipt) != facts['receipt_digest']: _fail('historical_receipt_mismatch', 503)
        blobs = records._storage('blobs')
        try:
            checksum = receipt['content_digest']['value']
            raw = records._decrypt(records._read(blobs, checksum + '.blob', 128 * 1024 + 32),
                ('AXIOM-BLOB-v1:sha512:' + checksum).encode('ascii'))
        finally: os.close(blobs)
    if len(raw) != facts['size_bytes'] or hashlib.sha512(raw).hexdigest() != record.raw_sha512:
        _fail('producer_first_original_mismatch', 503)
    envelope = _json(raw)
    schema = _json(snapshot['files'][schema_name]['content_utf8'])
    _validate(schema, envelope, 'historical_producer_statement_invalid')
    statement = envelope['statement']; unsigned = {key: item for key, item in envelope.items() if key != 'signature'}
    signed_bytes = producer.DOMAIN + producer._canonical(unsigned)
    if (hashlib.sha512(signed_bytes).hexdigest() != record.statement_sha512
            or statement['issuer'] != record.issuer or statement['key_id'] != record.key_id
            or statement['issued_at'] != record.signed_issued_at):
        _fail('producer_first_statement_mismatch', 503)
    signed_job = statement['ci']['job_id']
    if record.admissible:
        selected = snapshot['producer_authority']; resource = _json(selected['raw_utf8'].encode())
        roots = [root for root in resource['roots'] if root['issuer'] == record.issuer and root['key_id'] == record.key_id]
        if len(roots) != 1: _fail('producer_first_key_unavailable', 503)
        try:
            key = serialization.load_pem_public_key(roots[0]['public_key_pem'].encode())
            if not isinstance(key, Ed25519PublicKey): raise ValueError()
            checksum = hashlib.sha256(key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
            if checksum != record.public_key_sha256: raise ValueError()
            key.verify(base64.b64decode(envelope['signature'], validate=True), signed_bytes)
        except (ValueError, TypeError, binascii.Error, InvalidSignature):
            _fail('producer_first_signature_invalid', 503)
        context = record.context
        expected_ci = {'provider': context.ci_provider, 'instance': context.ci_instance, 'workflow_id': context.workflow_id,
            'run_id': context.run_id, 'job_id': signed_job, 'attempt': context.run_attempt, 'attempt_semantics': context.attempt_semantics}
        if (statement['repository'] != {'provider': context.scm_provider, 'instance': context.scm_instance,
                'native_id': context.native_repository_id, 'path': context.repository_path}
                or statement['ci'] != expected_ci or signed_job not in context.observed_job_ids
                or context.artifact_job_id is not None and context.artifact_job_id != signed_job
                or statement['source_revision'] != context.source_revision
                or statement['tested_checkout'] != {'commit': context.tested_revision, 'kind': context.checkout_kind}
                or statement['artifact'] != {'id': context.artifact_id, 'name': context.artifact_name, 'sha256': context.artifact_sha256}
                or sorted(statement['subjects'], key=canonical_json) != sorted(verification['expected_context']['subjects'], key=canonical_json)
                or statement['assertion_role'] != context.assertion_role
                or digest(_producer_physical(value['input'], signed_job, verification.get('claim_profile'))) != verification['execution_key']):
            _fail('producer_first_signed_context_mismatch', 503)
    marker = verification.get('claim_profile')
    if marker is None:
        old_claim = {'evidence_type': value['input']['role']['evidence_type'],
            'archive_sha256': value['input']['inputs']['subject']['custody']['archive_sha256'],
            'subject_sha256': verification['expected_subject']['digest'], 'context': producer.to_dict(record)['context']}
        if digest(old_claim) != verification['claim_digest']: _fail('producer_first_claim_mismatch', 503)
    elif marker not in CLAIM_PROFILES or verification.get('signed_ci_job_id') != signed_job:
        _fail('producer_semantic_claim_invalid', 503)
    result = _producer_claim_digest(value); check()
    return result


def _historical(application, value, check):
    repo = value['repository_id']; check()
    source = value['source_snapshot']; reference = source['original_reference']
    receipt = custody._receipt(application, repo, reference)
    from .provider_fact_jobs import receipt_projection
    if receipt_projection(receipt) != source: _fail('source_snapshot_receipt_mismatch', 503)
    raw, _ = application.originals.read_verified(repo, reference['id'], maximum_bytes=MAX_SOURCE, check=check)
    snapshot = _json(raw)
    if (type(snapshot) is not dict or snapshot.get('profile') != SOURCE_PROFILE or digest(snapshot) != value['source_digest']
            or snapshot.get('schema_version') != 1 or type(snapshot.get('files')) is not dict
            or receipt['metadata'] != {'origin': SOURCE_PROFILE, 'capture_job_id': value['publication']['job_id'], 'source_digest': value['source_digest']}):
        _fail('source_snapshot_invalid', 503)
    for name, row in snapshot['files'].items():
        if (type(name) is not str or name.startswith('/') or '..' in name.split('/') or type(row) is not dict
                or set(row) != {'sha256', 'content_utf8'} or hashlib.sha256(row['content_utf8'].encode()).hexdigest() != row['sha256']):
            _fail('source_snapshot_invalid', 503)
    for name in (REGISTRY, MODEL, ATTESTATION_SCHEMA, REGISTRY_SCHEMA, SCHEMA, 'scripts/lib/evidence_attestation.py', 'scripts/lib/axiom_runtime/assurance_proofs.py'):
        if name not in snapshot['files']: _fail('source_snapshot_incomplete', 503)
    _validate(_json(snapshot['files'][SCHEMA]['content_utf8']), value, 'historical_document_invalid')
    for key, binding in (('run', CI_KIND), ('source', SCM_KIND)):
        parent = application.jobs.get(value['input'][key]['job_id'])
        from .provider_fact_jobs import validate_snapshot
        validate_snapshot(application, parent)
        if parent['kind'] != binding or parent['repository_id'] != repo or parent['state'] != 'succeeded' or digest(parent['result']) != value['input']['parents'][parent['id']]:
            _fail('historical_parent_mismatch', 503)
        application.originals.verify_closure(repo, parent['result']['original_reference']['id'], check=check)
    for role, facts in value['input']['inputs'].items():
        reference = facts['reference']; current = custody._receipt(application, repo, reference)
        if custody._receipt_digest(current) != facts['receipt_digest']: _fail('historical_receipt_mismatch', 503)
        parents = {}; acquired = custody._role_custody(application, repo, current, reference, 'proof/' + facts['custody']['member'], parents, lambda: False)
        if acquired != facts['custody'] or any(value['input']['parents'].get(key) != result for key, result in parents.items()):
            _fail('historical_capture_mismatch', 503)
        if reference['profile'] == custody.STREAM_PROFILE: application.originals.verify_closure(repo, reference['id'], check=check)
    verification = value['verification']
    if value['input']['role']['profile'] == PRODUCER:
        from . import producer_context as producer
        record = producer.verification_from_dict(verification['producer_record'])
        facts = value['input']['inputs']; expected = producer.to_dict(record)['context']
        if (record.context.binding_sha512 != digest(value['input']) or record.context.repository_id != repo
                or record.raw_sha512 != facts['attestation']['content_digest']['value']
                or record.context.subject_reference != facts['subject']['reference']['profile'] + ':' + facts['subject']['reference']['id']
                or record.context.context_reference != facts['attestation']['reference']['profile'] + ':' + facts['attestation']['reference']['id']
                or verification['checks'] != [{'id': row.id, 'result': row.result} for row in record.checks]
                or verification['expected_context'] != expected or verification['admissible'] != record.admissible
                or verification['selected_root_public_key_sha256'] != record.public_key_sha256
                or record.verified_at != value['recorded_at']):
            _fail('historical_producer_record_mismatch', 503)
        selected = snapshot.get('producer_authority')
        if (type(selected) is not dict or set(selected) != {'reference', 'resource_sha512', 'raw_utf8'}
                or selected['reference'] != record.authority_reference or selected['resource_sha512'] != record.authority_resource_sha512
                or selected['raw_utf8'] is not None and hashlib.sha512(selected['raw_utf8'].encode()).hexdigest() != selected['resource_sha512']):
            _fail('historical_producer_authority_mismatch', 503)
        if verification.get('claim_profile') in CLAIM_PROFILES:
            _authenticated_producer_claim(application, value, snapshot, check)
    # Original checks/root policy/model are historical facts, never recomputed
    # under current roots, wall clock, helper installation or old actor grants.
    return snapshot


def validate_snapshot(application, job, *, check=lambda: None):
    if job['kind'] != KIND: return
    _request(job['payload'], prepared=True)
    # Prepared input custody remains part of every retained job's closure,
    # even when execution has not published a proof. This resolves immutable
    # facts/members only; historical roots, helpers and time are not refreshed.
    stable, _, _ = _load(application, job['repository_id'], job['payload'], lambda: (check(), False)[1], historical=True)
    if digest(stable) != job['payload']['input_binding']:
        _fail('historical_input_binding_mismatch', 503)
    if job['state'] == 'succeeded':
        with application.jobs.store.transaction(write=False) as session:
            value = _lookup(application, session, job['repository_id'], job['result']['proof_id'])
        if job['result'] != projection(value, processing=job['result'].get('processing')): _fail('historical_result_mismatch', 503)
        _historical(application, value, check)


def validate_store_snapshot(application, *, check=lambda: None):
    store = application.jobs.store
    with store.transaction(write=False) as session:
        rows = session.execute('SELECT * FROM axiom_runtime_assurance_proofs ORDER BY id').fetchmany(MAX_ROWS + 1)
        slots = session.execute('SELECT * FROM axiom_runtime_assurance_replay ORDER BY repository_id,execution_key').fetchmany(MAX_ROWS + 1)
        if len(rows) > MAX_ROWS or len(slots) > MAX_ROWS: _fail('row_limit', 413)
        proofs = {row['id']: _witness(application, session, _decode(store, row)) for row in rows}
        if len(proofs) != len(rows): _fail('duplicate_proof_row', 503)
        ledgers = {(row['repository_id'], row['execution_key']): _slot(store, row) for row in slots}
        if len(ledgers) != len(slots): _fail('duplicate_replay_row', 503)
        dependency_anchors = set()
        for value in proofs.values():
            check(); verification = value['verification']; replay = value['replay']
            if replay['outcome'] in ('new', 'duplicate', 'conflict'):
                if verification.get('claim_profile') == DEPENDENCY_CLAIM:
                    _replay_decision(application, session, value)
                    old_key = digest(_producer_physical(value['input'], verification['signed_ci_job_id']))
                    old = ledgers.get((value['repository_id'], old_key))
                    if old is not None: dependency_anchors.add(old['first_proof_id'])
                    continue
                first = ledgers.get((value['repository_id'], verification['execution_key']))
                if first is None or replay['first_proof_id'] != first['first_proof_id'] or replay['first_recorded_at'] != first['recorded_at']:
                    _fail('replay_closure_invalid', 503)
                initial = proofs.get(first['first_proof_id'])
                if initial is None: _fail('replay_closure_invalid', 503)
                outcome = 'new' if value['id'] == first['first_proof_id'] else _claim_outcome(verification, initial)
                if not verification['admissible'] or replay['outcome'] != outcome: _fail('replay_closure_invalid', 503)
        for key, first in ledgers.items():
            value = proofs.get(first['first_proof_id'])
            if (value is None or value['repository_id'] != key[0] or value['verification']['execution_key'] != key[1]
                    or value['verification']['claim_digest'] != first['claim_digest'] or value['recorded_at'] != first['recorded_at']
                    or value['replay']['outcome'] != 'new'): _fail('replay_closure_invalid', 503)
        # Every proof publication event must retain its row, including a crash
        # between SQL publication and generic worker completion.
        proof_jobs = session.execute("SELECT id FROM axiom_runtime_jobs WHERE kind=? ORDER BY id", (KIND,)).fetchmany(MAX_ROWS + 1)
        if len(proof_jobs) > MAX_ROWS: _fail('job_inventory_limit', 413)
        for row in proof_jobs:
            job = application.jobs._row(session, row['id'])
            for event in application.jobs._events(session, job):
                if event['kind'] == 'assurance_proof_published':
                    value = proofs.get(event['data'].get('proof_id'))
                    if value is None or value['publication']['job_id'] != row['id'] or digest(value) != event['data'].get('proof_digest'):
                        _fail('publication_closure_invalid', 503)
    old_firsts = {value['replay']['first_proof_id'] for value in proofs.values()
        if value['verification'].get('claim_profile') in CLAIM_PROFILES and value['verification']['admissible']}
    for value in proofs.values():
        snapshot = _historical(application, value, check)
        if (value['id'] in old_firsts or value['id'] in dependency_anchors) and value['verification'].get('claim_profile') is None:
            _authenticated_producer_claim(application, value, snapshot, check)


def migrate_state(config, *, subject):
    """Explicit exclusive 2→3 DDL; original six-table bytes stay unchanged.

    Anchored or pending input requires the explicit package successor action.
    This terminal-only route never admits work or rewrites an old authority.
    """
    from .store import SCHEMA_VERSION
    if SCHEMA_VERSION != 3: _fail('migration_target_controller_mismatch', 409)
    import base64
    import os
    import sqlite3
    import tempfile
    from .bootstrap import configured_policy
    from .snapshots import RuntimeLease, TABLES_V2
    from .store import PROOF_SCHEMA, SCHEMA_V2
    from .recovery import ExistingStore
    from . import streaming_snapshots as streams
    from .snapshot_closure import validate_closure
    from .originals import OriginalStore
    user = configured_policy(config).principal({'sub': subject}, config['oidc']['issuer'])
    if not config['repositories'] or any(not user.permits(repository_identity(repo)[0], 'operator') for repo in config['repositories']):
        _fail('migration_operator_required', 403)
    root = Path(config['state_root'])
    if not root.is_dir() or root.is_symlink(): _fail('migration_existing_state_required', 400)
    with RuntimeLease(root, exclusive=True, database=config['database'], create=False) as lease:
        store = ExistingStore(config, lease, schema_version=2)
        try:
            with store.transaction(write=False) as session:
                rows = {name: [list(row.values()) if hasattr(row, 'values') else list(row) for row in
                    session.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns)).fetchmany(MAX_ROWS + 1)]
                    for name, columns in TABLES_V2.items()}
            if any(len(values) > MAX_ROWS for values in rows.values()): _fail('migration_row_limit', 413)
            from .recovery import anchor
            for row in rows['axiom_runtime_repositories']:
                document = store.decode_document(row[2], table='repositories', column='document', record_id=row[0])
                if anchor(document) is not None: _fail('migration_successor_required', 409)
            state_index = TABLES_V2['axiom_runtime_jobs'].index('state')
            if any(row[state_index] not in ('succeeded', 'failed', 'cancelled', 'outcome_unknown') for row in rows['axiom_runtime_jobs']):
                _fail('migration_successor_required', 409)
            before = digest(rows)
            validate_migration_graph(config, lease, store, rows)
            with store.transaction() as session:
                if session.dialect == 'postgresql': session.execute('SELECT pg_advisory_xact_lock(19800817,1)')
                current = {name: [list(row.values()) if hasattr(row, 'values') else list(row) for row in
                    session.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns)).fetchmany(MAX_ROWS + 1)]
                    for name, columns in TABLES_V2.items()}
                if digest(current) != before: _fail('migration_source_changed', 503)
                for statement in PROOF_SCHEMA: session.execute(statement)
                changed = session.execute('UPDATE axiom_runtime_schema SET version=3 WHERE singleton=1 AND version=2')
                if changed.rowcount != 1: _fail('migration_source_changed', 503)
            return {'operation': 'explicit_assurance_state_migration', 'from_schema': 2, 'to_schema': 3,
                'original_rows_digest': before, 'original_six_table_rows_preserved': True,
                'schema_version_row_changed': True, 'empty_proof_tables_created': True,
                'existing_package_gates_present': False, 'queued_work_admitted': False,
                'whole_database_rollback_detected': False}
        finally: store.close()

def validate_migration_graph(config, lease, store, rows):
    """Full old2 closure under EX; staging never mutates the source."""
    import base64
    import os
    import sqlite3
    import tempfile
    from .snapshots import schema_for, DEFAULT_CLOSURE_PROFILES
    from . import streaming_snapshots as streams
    from .snapshot_closure import validate_closure
    version = store.schema_version
    schema, tables, _ = schema_for(version)
    if set(rows) != set(tables): _fail('migration_table_inventory_invalid', 503)
    # Validate the entire historical graph on a private portable stage;
    # the real native backend is changed only in the final SQL txn.
    with tempfile.TemporaryDirectory(prefix='axiom-assurance-migration-') as scratch:
        folder = Path(scratch); database = folder / 'runtime.sqlite3'
        db = sqlite3.connect(database)
        try:
            for statement in schema: db.execute(statement)
            for name, columns in tables.items():
                if name == 'axiom_runtime_sessions': continue
                db.executemany('INSERT INTO ' + name + '(' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')', rows[name])
            db.commit()
        finally: db.close()
        database.chmod(0o600)
        key = base64.b64decode(config['evidence_key_base64'], validate=True)
        selected = deepcopy(config)
        if 'originals' not in selected:
            selected['originals'] = {'deployment_id': 'schema-migration-validation', 'key_id': 'schema-migration-validation',
                'quota_bytes': 1024**3, 'max_original_bytes': 256 * 1024**2}
        selected['streaming_snapshot'] = {'max_bytes': streams.MAX_PAYLOAD_BYTES, 'max_files': 100000,
            'max_rows_per_table': MAX_ROWS, 'max_row_bytes': MAX_DOCUMENT * 8}
        for name in ('evidence', 'originals', 'evidence/blobs', 'evidence/receipts', 'originals/objects', 'originals/receipts', 'originals/staging'):
            (folder / name).mkdir(parents=True, mode=0o700, exist_ok=True)
        if 'originals' in config:
            iterator = streams._files(lease.root_fd, streams._limits(selected), queue=True)
            for name, stream, info in iterator:
                target = folder / name; target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                with target.open('xb') as output: streams._copy(stream, output, lease.assert_current, maximum=info.st_size)
                target.chmod(0o600)
        else:
            from .snapshots import _read_files
            for row in _read_files(lease):
                target = folder / 'evidence' / row['path']; target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                target.write_bytes(base64.b64decode(row['content_base64'], validate=True)); target.chmod(0o600)
        streams._validate_graph(selected, folder, validate_closure, lease.assert_current, True,
            # This private live-state validator implements the complete modern
            # closure. It does not reinterpret any incoming signed context.
            {'schema_version': version, 'required_closure_profiles': list(DEFAULT_CLOSURE_PROFILES)}, _migration=True)


def migrate_history_state(config, *, subject):
    """Explicit terminal, unanchored 2/3→4; no automatic upgrade or repair.

    All refusal/preflight reads are existing-only. A writable connection is
    opened only after complete historical closure under the exclusive lease.
    Anchored/pending sources require the controlled package successor operator.
    """
    from .bootstrap import configured_policy
    from .snapshots import RuntimeLease, schema_for
    from .store import PROOF_SCHEMA, HISTORY_SCHEMA
    from .recovery import ExistingStore, existing_schema_version, anchor
    principal = configured_policy(config).principal({'sub': subject}, config['oidc']['issuer'])
    if not config['repositories'] or any(not principal.permits(repository_identity(repo)[0], 'operator') for repo in config['repositories']):
        _fail('migration_operator_required', 403)
    root = Path(config['state_root'])
    if not root.is_dir() or root.is_symlink(): _fail('migration_existing_state_required', 400)
    with RuntimeLease(root, exclusive=True, database=config['database'], create=False) as lease:
        version = existing_schema_version(config, lease)
        if version not in (2, 3): _fail('history_migration_source_version', 409)
        _, tables, _ = schema_for(version)
        def read_rows(store, session=None):
            if session is None:
                with store.transaction(write=False) as selected: return read_rows(store, selected)
            result = {}
            for name, columns in tables.items():
                values = session.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY ' + ','.join(columns)).fetchmany(MAX_ROWS + 1)
                if len(values) > MAX_ROWS: _fail('migration_row_limit', 413)
                result[name] = [list(row.values()) if hasattr(row, 'values') else list(row) for row in values]
            return result
        observer = ExistingStore(config, lease, schema_version=version, writable=False)
        try:
            rows = read_rows(observer)
            for row in rows['axiom_runtime_repositories']:
                document = observer.decode_document(row[2], table='repositories', column='document', record_id=row[0])
                if anchor(document) is not None: _fail('migration_successor_required', 409)
            state_index = tables['axiom_runtime_jobs'].index('state')
            if any(row[state_index] not in ('succeeded', 'failed', 'cancelled', 'outcome_unknown') for row in rows['axiom_runtime_jobs']):
                _fail('migration_successor_required', 409)
            before = digest(rows)
            validate_migration_graph(config, lease, observer, rows)
        finally: observer.close()
        store = ExistingStore(config, lease, schema_version=version, writable=True)
        try:
            with store.transaction() as session:
                if session.dialect == 'postgresql': session.execute('SELECT pg_advisory_xact_lock(19800817,1)')
                if digest(read_rows(store, session)) != before: _fail('migration_source_changed', 503)
                if version == 2:
                    for statement in PROOF_SCHEMA: session.execute(statement)
                for statement in HISTORY_SCHEMA: session.execute(statement)
                if session.execute('UPDATE axiom_runtime_schema SET version=4 WHERE singleton=1 AND version=?', (version,)).rowcount != 1:
                    _fail('migration_source_changed', 503)
            return {'operation': 'explicit_assurance_history_state_migration', 'from_schema': version, 'to_schema': 4,
                'original_rows_digest': before, 'original_table_count': len(tables), 'original_table_rows_preserved_except_version': True,
                'schema_version_row_changed': True, 'empty_history_tables_created': True, 'existing_proof_rows_preserved': version == 3,
                'queued_work_admitted': False, 'whole_database_rollback_detected': False}
        finally: store.close()
