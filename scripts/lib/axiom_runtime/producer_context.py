"""Pure producer-execution verification behind server-resolved private ports.

These dataclasses are NOT public request payloads or authority grants. The job
loader must authenticate their capture/authority references before constructing
them. A persisted record needs the owning authenticated job/witness as well as
the structural digest checked here. No network, mutable registry, local path,
caller clock or current-policy reevaluation is consulted during rehydration.
"""
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timezone
import base64
import binascii
import hashlib
import json
from pathlib import Path
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from jsonschema import Draft202012Validator, FormatChecker

from .contracts import JobCancelled, RuntimeFault
from .assurance_links import AUDIT_MEMBERS

PROFILE = 'axiom-producer-context-statement-v1'
RECORD_PROFILE = 'axiom-producer-context-verification-v1'
POLICY_PROFILE = 'axiom-producer-context-current-policy-v1'
AUTHORITY_PROFILE = 'axiom-producer-context-authority-v1'
DOMAIN = b'AXIOM-PRODUCER-CONTEXT-v1\x00'
MAX_BYTES = 128 * 1024
SERVICES = ('ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j')
ROLE_MEMBERS = {'vulnerability_scan_report': ('scan_execution', 'vulnerabilities.json'),
                'sbom_document': ('sbom_execution', 'sbom.cyclonedx.json'),
                'evaluated_artifact': ('build_execution', 'image.tar')}
SUBJECTS = {**ROLE_MEMBERS, **{kind: ('scan_execution', member) for kind, member in AUDIT_MEMBERS.items()}}
CHECK_IDS = ('signature_valid', 'context_matches', 'subject_matches', 'job_association',
             'tested_checkout_consistent', 'authority_known', 'authority_scope',
             'authority_valid_at_capture_and_verification', 'independent_capture_time',
             'issued_time_plausible')


def _fail(code, status=409):
    raise RuntimeFault('producer_context_' + code, status)


def _check(callback):
    if callback():
        raise JobCancelled(cleanup_confirmed=True)


def _canonical(value):
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError, UnicodeError):
        _fail('json_invalid', 400)


def _digest(value):
    return hashlib.sha512(_canonical(value)).hexdigest()


def _json(raw):
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        _fail('byte_limit', 413)
    def pairs(items):
        value = {}
        for key, child in items:
            if key in value:
                _fail('duplicate_key', 400)
            value[key] = child
        return value
    try:
        value = json.loads(raw, object_pairs_hook=pairs,
                           parse_constant=lambda _: _fail('nonfinite_json', 400))
        pending = [(value, 0)]; count = 0
        while pending:
            item, depth = pending.pop(); count += 1
            if depth > 16 or count > 10000:
                _fail('json_limit', 413)
            if type(item) is dict:
                pending.extend((v, depth + 1) for v in item.values())
            elif type(item) is list:
                pending.extend((v, depth + 1) for v in item)
            elif type(item) is float:
                _fail('number_invalid', 400)
        _canonical(value)
        return value
    except (ValueError, UnicodeError, RecursionError):
        _fail('json_invalid', 400)


def _schema(value, definition=None):
    path = Path(__file__).resolve().parents[3] / 'schemas/axiom-producer-context-statement.schema.json'
    schema = _json(path.read_bytes())
    if definition is not None:
        schema = schema['$defs'][definition]
    if not Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(value):
        _fail('authority_invalid' if definition else 'statement_invalid', 400)


def _text(value, maximum=1024):
    if (type(value) is not str or not 1 <= len(value) <= maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        _fail('context_invalid', 400)
    return value


def _hex(value, size):
    if type(value) is not str or not re.fullmatch('[a-f0-9]{' + str(size) + '}', value):
        _fail('context_invalid', 400)


def _revision(value):
    if type(value) is not str or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', value):
        _fail('context_invalid', 400)


def _time(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if type(value) is not str or parsed.tzinfo is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError, OverflowError):
        _fail('time_invalid', 400)


@dataclass(frozen=True)
class SubjectBinding:
    role: str
    subject_id: str
    sha256: str
    service: str | None = None


@dataclass(frozen=True)
class ResolvedContext:
    repository_id: str
    scm_provider: str
    scm_instance: str
    native_repository_id: str
    repository_path: str
    ci_provider: str
    ci_instance: str
    workflow_id: str
    run_id: str
    run_attempt: int
    attempt_semantics: str
    observed_job_ids: tuple[str, ...]
    artifact_job_id: str | None
    provider_tested_revision: str | None
    source_revision: str
    tested_revision: str
    checkout_kind: str
    artifact_id: str
    artifact_name: str
    artifact_sha256: str
    subjects: tuple[SubjectBinding, ...]
    assertion_role: str
    captured_at: str
    context_reference: str
    subject_reference: str
    binding_sha512: str


@dataclass(frozen=True)
class AuthoritySnapshot:
    reference: str
    resource_sha512: str
    raw: bytes
    captured_at: str


@dataclass(frozen=True)
class Check:
    id: str
    result: str
    reason: str


@dataclass(frozen=True)
class VerificationRecord:
    profile: str
    raw_sha512: str
    statement_sha512: str
    issuer: str
    key_id: str
    signed_issued_at: str
    public_key_sha256: str | None
    context: ResolvedContext
    authority_reference: str | None
    authority_resource_sha512: str | None
    authority_captured_at: str | None
    verified_at: str
    checks: tuple[Check, ...]
    admissible: bool
    artifact_job_association: str
    tested_revision_basis: str
    signing_time_authenticated: bool
    record_digest: str


@dataclass(frozen=True)
class CurrentPolicyRecord:
    profile: str
    original_record_digest: str
    authority_reference: str | None
    authority_resource_sha512: str | None
    evaluated_at: str
    checks: tuple[Check, ...]
    eligible: bool
    record_digest: str


def _context(value):
    if type(value) is not ResolvedContext:
        _fail('context_invalid', 400)
    for key in ('repository_id', 'scm_provider', 'scm_instance', 'native_repository_id',
                'repository_path', 'ci_provider', 'ci_instance', 'workflow_id', 'run_id',
                'artifact_id', 'artifact_name', 'context_reference', 'subject_reference'):
        _text(getattr(value, key))
    if (type(value.run_attempt) is not int or value.run_attempt < 1
            or value.attempt_semantics not in ('specific_run_attempt', 'current_pipeline_snapshot')
            or value.checkout_kind not in ('git_commit', 'git_merge_commit')
            or type(value.observed_job_ids) is not tuple or not 1 <= len(value.observed_job_ids) <= 256
            or any(type(job) is not str for job in value.observed_job_ids)
            or len(set(value.observed_job_ids)) != len(value.observed_job_ids)
            or type(value.subjects) is not tuple or not 1 <= len(value.subjects) <= 18):
        _fail('context_invalid', 400)
    for job in value.observed_job_ids:
        _text(job, 128)
    if value.artifact_job_id is not None:
        _text(value.artifact_job_id, 128)
    _revision(value.source_revision); _revision(value.tested_revision)
    if value.provider_tested_revision is not None:
        _revision(value.provider_tested_revision)
    _hex(value.artifact_sha256, 64); _hex(value.binding_sha512, 128); _time(value.captured_at)
    seen = set()
    for subject in value.subjects:
        if type(subject) is not SubjectBinding or subject.role not in SUBJECTS:
            _fail('subject_invalid', 400)
        role, member = SUBJECTS[subject.role]
        if subject.role in AUDIT_MEMBERS and (subject.service is not None or value.artifact_name != 'l1-source'
                                              or len(value.subjects) != 1):
            _fail('subject_invalid', 400)
        if subject.service is None:
            identifier = subject.role
        elif subject.service in SERVICES:
            identifier = subject.service.replace('-', '_') + '_' + member.replace('.', '_')
        else:
            _fail('subject_invalid', 400)
        if subject.subject_id != identifier or value.assertion_role != role or identifier in seen:
            _fail('subject_invalid', 400)
        seen.add(identifier); _hex(subject.sha256, 64)
    return value


def signing_bytes(value):
    """Versioned complete signature input, also usable by genuine producers."""
    if type(value) is not dict:
        _fail('statement_invalid', 400)
    envelope = dict(value)
    envelope.setdefault('signature', base64.b64encode(bytes(64)).decode())
    _schema(envelope)
    envelope.pop('signature')
    return DOMAIN + _canonical(envelope)


def _authority(snapshot, context, issuer, key_id, evaluated_at):
    if snapshot is None:
        return None, None, [Check(k, 'not_evaluated', 'Independent authority resource unavailable.')
                            for k in ('authority_known', 'authority_scope', 'authority_valid_at_capture_and_verification')]
    if type(snapshot) is not AuthoritySnapshot or type(snapshot.raw) is not bytes:
        _fail('authority_invalid', 400)
    _text(snapshot.reference); _hex(snapshot.resource_sha512, 128)
    _time(snapshot.captured_at)
    if hashlib.sha512(snapshot.raw).hexdigest() != snapshot.resource_sha512:
        _fail('authority_digest_mismatch', 409)
    resource = _json(snapshot.raw); _schema(resource, 'authority')
    roots = resource['roots']; identities = [(r['issuer'], r['key_id']) for r in roots]
    if len(set(identities)) != len(identities):
        _fail('authority_ambiguous', 409)
    roots = [r for r in roots if r['issuer'] == issuer and r['key_id'] == key_id]
    root = roots[0] if roots else None
    key = None; key_digest = None
    if root is not None:
        try:
            key = serialization.load_pem_public_key(root['public_key_pem'].encode())
            if not isinstance(key, Ed25519PublicKey):
                raise ValueError()
            key_digest = hashlib.sha256(key.public_bytes(serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
        except (ValueError, TypeError):
            _fail('authority_key_invalid', 409)
    def scoped(scope):
        exact = {'scm_provider': context.scm_provider, 'scm_instance': context.scm_instance,
                 'native_repository_id': context.native_repository_id, 'repository_path': context.repository_path,
                 'ci_provider': context.ci_provider, 'ci_instance': context.ci_instance}
        return (all(scope[k] == v for k, v in exact.items())
                and context.workflow_id in scope['workflow_ids']
                and context.assertion_role in scope['assertion_roles']
                and all(s.role in scope['subject_roles'] for s in context.subjects))
    observed = _time(context.captured_at); now = _time(evaluated_at)
    valid = (root is not None and root['status'] == 'active'
             and _time(root['valid_from']) <= observed <= now < _time(root['valid_until'])
             and _time(root['valid_from']) <= now
             and _time(snapshot.captured_at) <= now)
    rows = [Check('authority_known', 'pass' if root else 'fail', 'Exact issuer/key resource lookup.'),
            Check('authority_scope', 'pass' if root and any(scoped(s) for s in root['scopes']) else 'fail',
                  'Exact independently configured repository/provider/workflow/assertion/subject scope.'),
            Check('authority_valid_at_capture_and_verification', 'pass' if valid else 'fail',
                  'Root status and validity checked against independent capture and server verification time.')]
    return key, key_digest, rows


def _seal(record):
    value = asdict(record); value.pop('record_digest')
    return replace(record, record_digest=_digest(value))


def to_dict(record):
    if type(record) not in (VerificationRecord, CurrentPolicyRecord):
        _fail('record_invalid', 400)
    return json.loads(_canonical(asdict(record)))


def verify(raw, *, context, authority, evaluated_at, check=lambda: False):
    """Verify actual captured bytes using authenticated private loader facts."""
    _check(check); context = _context(context); now = _time(evaluated_at)
    envelope = _json(raw); _schema(envelope); statement = envelope['statement']
    issuer, key_id = statement['issuer'], statement['key_id']
    key, key_digest, rows = _authority(authority, context, issuer, key_id, evaluated_at)
    try:
        signature = base64.b64decode(envelope['signature'], validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode() != envelope['signature']:
            raise ValueError()
    except (ValueError, binascii.Error):
        _fail('signature_encoding_invalid', 400)
    valid_signature = False
    if key is not None:
        try:
            key.verify(signature, signing_bytes(envelope)); valid_signature = True
        except InvalidSignature:
            pass
    repository = statement['repository']; ci = statement['ci']; artifact = statement['artifact']
    expected_repository = {'provider': context.scm_provider, 'instance': context.scm_instance,
                           'native_id': context.native_repository_id, 'path': context.repository_path}
    expected_ci = {'provider': context.ci_provider, 'instance': context.ci_instance,
                   'workflow_id': context.workflow_id, 'run_id': context.run_id,
                   'attempt': context.run_attempt, 'attempt_semantics': context.attempt_semantics}
    same = (repository == expected_repository
            and {k: v for k, v in ci.items() if k != 'job_id'} == expected_ci
            and statement['source_revision'] == context.source_revision
            and statement['tested_checkout'] == {'commit': context.tested_revision, 'kind': context.checkout_kind}
            and artifact == {'id': context.artifact_id, 'name': context.artifact_name, 'sha256': context.artifact_sha256}
            and statement['assertion_role'] == context.assertion_role)
    subjects = sorted(statement['subjects'], key=lambda x: x['subject_id'])
    expected_subjects = sorted((asdict(s) for s in context.subjects), key=lambda x: x['subject_id'])
    job = ci['job_id']; associated = (job in context.observed_job_ids
        and (context.artifact_job_id is None or context.artifact_job_id == job))
    checkout = context.provider_tested_revision is None or context.provider_tested_revision == context.tested_revision
    captured = _time(context.captured_at)
    extra = [('signature_valid', valid_signature if key is not None else None, 'Actual domain-separated Ed25519 signature.'),
             ('context_matches', same, 'Exact captured repository/CI/source/tested/artifact/assertion context.'),
             ('subject_matches', subjects == expected_subjects, 'Exact finite subject roles, identities and original digests.'),
             ('job_association', associated, 'Signed job occurs in actual run inventory; known provider association must agree.'),
             ('tested_checkout_consistent', checkout, 'Provider-tested revision cannot contradict consumed target.'),
             ('independent_capture_time', captured <= now, 'Independent capture cannot be later than server verification.'),
             ('issued_time_plausible', _time(statement['issued_at']) <= captured <= now,
              'Signed issued_at is only a plausibility assertion, not independent time authority.')]
    rows += [Check(k, 'not_evaluated' if passed is None else 'pass' if passed else 'fail', reason)
             for k, passed, reason in extra]
    rows = tuple(sorted(rows, key=lambda x: CHECK_IDS.index(x.id)))
    admitted = all(r.result == 'pass' for r in rows)
    record = VerificationRecord(RECORD_PROFILE, hashlib.sha512(raw).hexdigest(),
        hashlib.sha512(signing_bytes(envelope)).hexdigest(), issuer, key_id, statement['issued_at'],
        key_digest, context, authority.reference if authority else None,
        authority.resource_sha512 if authority else None, authority.captured_at if authority else None,
        evaluated_at, rows, admitted,
        ('provider_observed' if context.artifact_job_id is not None else 'signed_scoped_assertion') if admitted else 'not_evaluated',
        ('provider_observed' if context.provider_tested_revision is not None else 'signed_scoped_assertion') if admitted else 'not_evaluated',
        False, '')
    _check(check)
    return _seal(record)


def verification_from_dict(value):
    """Rehydrate an already authenticated record; digest is not authentication."""
    try:
        if type(value) is not dict or set(value) != {f.name for f in fields(VerificationRecord)}:
            raise ValueError()
        raw = _canonical(value)
        if len(raw) > MAX_BYTES:
            raise ValueError()
        if type(value['context']) is not dict:
            raise ValueError()
        ctx = dict(value['context'])
        if set(ctx) != {f.name for f in fields(ResolvedContext)}:
            raise ValueError()
        if (type(ctx['observed_job_ids']) is not list or type(ctx['subjects']) is not list
                or type(value['checks']) is not list):
            raise ValueError()
        ctx['observed_job_ids'] = tuple(ctx['observed_job_ids'])
        ctx['subjects'] = tuple(SubjectBinding(**s) for s in ctx['subjects'])
        context = _context(ResolvedContext(**ctx))
        checks = tuple(Check(**row) for row in value['checks'])
        if (tuple(c.id for c in checks) != CHECK_IDS or any(c.result not in ('pass', 'fail', 'not_evaluated') for c in checks)
                or any(type(c.reason) is not str or len(c.reason) > 1024 for c in checks)):
            raise ValueError()
        record = VerificationRecord(**{**value, 'context': context, 'checks': checks})
        if (record.profile != RECORD_PROFILE or type(record.admissible) is not bool
                or record.admissible != all(c.result == 'pass' for c in checks)
                or record.signing_time_authenticated is not False):
            raise ValueError()
        for x in (record.raw_sha512, record.statement_sha512, record.record_digest): _hex(x, 128)
        _text(record.issuer, 256); _text(record.key_id, 128); _time(record.signed_issued_at); _time(record.verified_at)
        if record.public_key_sha256 is not None: _hex(record.public_key_sha256, 64)
        if record.authority_reference is None:
            if record.authority_resource_sha512 is not None or record.authority_captured_at is not None: raise ValueError()
        else:
            _text(record.authority_reference); _hex(record.authority_resource_sha512, 128); _time(record.authority_captured_at)
        association = ('provider_observed' if context.artifact_job_id is not None else 'signed_scoped_assertion') if record.admissible else 'not_evaluated'
        tested = ('provider_observed' if context.provider_tested_revision is not None else 'signed_scoped_assertion') if record.admissible else 'not_evaluated'
        if record.artifact_job_association != association or record.tested_revision_basis != tested:
            raise ValueError()
        if record.admissible and (record.public_key_sha256 is None or record.authority_reference is None): raise ValueError()
        if _seal(record).record_digest != record.record_digest: raise ValueError()
        return record
    except (ValueError, TypeError, KeyError, AttributeError):
        _fail('record_invalid', 409)


def evaluate_current_policy(record, *, authority, evaluated_at, check=lambda: False):
    """Fresh action eligibility is separate from unchanged recorded verification."""
    _check(check)
    if type(record) is not VerificationRecord:
        _fail('record_invalid', 400)
    record = verification_from_dict(to_dict(record))
    _, key_digest, rows = _authority(authority, record.context, record.issuer, record.key_id, evaluated_at)
    rows += [Check('record_admissible', 'pass' if record.admissible else 'fail', 'Original verified record must be admitted.'),
             Check('same_verified_public_key', 'pass' if key_digest is not None and key_digest == record.public_key_sha256 else 'fail',
                   'Current exact public-key digest must match recorded verification, not only issuer/key labels.'),
             Check('current_action_not_before_record', 'pass' if _time(evaluated_at) >= _time(record.verified_at) else 'fail',
                   'Current server evaluation cannot predate the retained verification record.')]
    eligible = all(c.result == 'pass' for c in rows)
    result = CurrentPolicyRecord(POLICY_PROFILE, record.record_digest,
        authority.reference if authority else None, authority.resource_sha512 if authority else None,
        evaluated_at, tuple(rows), eligible, '')
    _check(check)
    return _seal(result)
