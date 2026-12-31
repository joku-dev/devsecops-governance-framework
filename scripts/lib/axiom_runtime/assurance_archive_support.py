"""Pure private hash-transitive archive-member joins; typed data is not authority.

The receiver MUST authenticate the original full ZIP/member bytes, receipts,
producer job/witness and current policy before constructing these inputs. This
module does not read files, verify new signatures, consult roots, or confer any
other V1 check. Its nested records are private, never a public projection.
"""
from dataclasses import dataclass, fields
import hashlib
import json
import re

from . import producer_context as producer
from . import assurance_join_mapping as mapping
from .contracts import JobCancelled, RuntimeFault

PROFILE = 'axiom-native-signed-archive-supporting-member-v1'
MAX_BYTES = 512 * 1024
MAX_DEPTH = 32
MAX_NODES = 20000
SAFE_INT = (1 << 53) - 1
SERVICES = ('ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j')
CHECK_IDS = ('attestation_signature_valid', 'attestation_issuer_trusted', 'attestation_subject_matches')
SUBJECT_CHECK_IDS = ('context_matches', 'subject_matches', 'job_association', 'tested_checkout_consistent')
REASON = 'hash_transitive_archive_member'
_SUPPORT = {'subject.json': ('vulnerability_scan', 'sbom'),
            'vulnerabilities.execution.json': ('vulnerability_scan',),
            'sbom.execution.json': ('sbom',),
            'archive.execution.json': ('vulnerability_scan', 'sbom'),
            'trivy-version.log': ('vulnerability_scan', 'sbom'),
            'trivy-version.execution.json': ('vulnerability_scan', 'sbom')}
_PRIMARY = {'vulnerability_scan': ('vulnerabilities.json', 'image.tar'),
            'sbom': ('sbom.cyclonedx.json', 'image.tar')}
_PRIMARY_ROLES = {'vulnerabilities.json': 'vulnerability_scan_report',
                  'sbom.cyclonedx.json': 'sbom_document', 'image.tar': 'evaluated_artifact'}


@dataclass(frozen=True)
class ArchiveContext:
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
    source_revision: str
    tested_revision: str
    checkout_kind: str
    artifact_id: str
    artifact_name: str
    archive_sha256: str


@dataclass(frozen=True)
class MemberFacts:
    role: str
    member_name: str
    subject_id: str
    member_sha256: str
    original_reference: str
    archive_reference: str
    archive_context: ArchiveContext
    custody_binding_sha512: str


@dataclass(frozen=True)
class PrimaryProof:
    role: str
    job_id: str
    proof_id: str
    record: producer.VerificationRecord
    current_policy: producer.CurrentPolicyRecord | None


@dataclass(frozen=True)
class SupportCheck:
    id: str
    result: str
    reason_code: str


@dataclass(frozen=True)
class SupportingRecord:
    profile: str
    member: MemberFacts
    required_primary_roles: tuple[str, ...]
    proofs: tuple[PrimaryProof, ...]
    missing_primary_roles: tuple[str, ...]
    checks: tuple[SupportCheck, ...]
    record_digest: str


def _fail(code, status=409):
    raise RuntimeFault('assurance_archive_support_' + code, status)


def _cancel(check):
    if check is not None:
        if not callable(check): _fail('callback_invalid')
        if check(): raise JobCancelled(cleanup_confirmed=True)


def _canonical(value):
    try:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError, UnicodeError): _fail('json_invalid')
    if len(raw) > MAX_BYTES: _fail('byte_limit', 413)
    return raw


def _wire(value, *, internal=False):
    """Bound the tree before conversion/serialization, including cyclic inputs."""
    count = 0
    text_bytes = 0
    known = (ArchiveContext, MemberFacts, PrimaryProof, SupportCheck, SupportingRecord,
             producer.VerificationRecord, producer.ResolvedContext, producer.SubjectBinding,
             producer.Check, producer.CurrentPolicyRecord)
    def walk(v, depth):
        nonlocal count, text_bytes
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES: _fail('json_limit', 413)
        if internal and type(v) in known:
            return {f.name: walk(getattr(v, f.name), depth + 1) for f in fields(v)}
        if type(v) is dict:
            result = {}
            for k, child in v.items():
                if type(k) is not str: _fail('json_invalid')
                text_bytes += len(k.encode('utf-8', errors='strict'))
                result[k] = walk(child, depth + 1)
            return result
        if type(v) is list or (internal and type(v) is tuple):
            return [walk(child, depth + 1) for child in v]
        if type(v) is str:
            try: text_bytes += len(v.encode('utf-8'))
            except UnicodeError: _fail('json_invalid')
            if text_bytes > MAX_BYTES: _fail('byte_limit', 413)
            return v
        if type(v) is int:
            if not -SAFE_INT <= v <= SAFE_INT: _fail('number_invalid')
            return v
        if v is None or type(v) is bool: return v
        _fail('json_invalid')
    try: result = walk(value, 0)
    except (RecursionError, UnicodeError): _fail('json_invalid')
    _canonical(result)
    return result


def _shape(value, cls):
    if type(value) is not dict or set(value) != {f.name for f in fields(cls)}:
        _fail('shape_invalid')
    return value


def _text(value, maximum=1024):
    if (type(value) is not str or not 1 <= len(value) <= maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        _fail('text_invalid')


def _hex(value, size):
    if type(value) is not str or re.fullmatch('[a-f0-9]{' + str(size) + '}', value) is None:
        _fail('digest_invalid')


def _ref(value):
    if (type(value) is not str or len(value) > 256 or
            re.fullmatch(r'(?:axiom-evidence-v1|axiom-original-stream-v1):[a-f0-9]{32}', value) is None):
        _fail('reference_invalid')


def _role(role, members):
    if type(role) is not str: _fail('role_invalid')
    for service in SERVICES:
        for member in members:
            if role == 'image-' + service + '/' + member: return service, member
    _fail('role_invalid')


def _subject(service, member):
    return service.replace('-', '_') + '_' + member.replace('.', '_').replace('-', '_')


def required_primary_roles(role):
    service, member = _role(role, _SUPPORT)
    return tuple(sorted({'image-' + service + '/' + name
                         for group in _SUPPORT[member] for name in _PRIMARY[group]}))


def _member(value):
    if type(value) is not MemberFacts or type(value.archive_context) is not ArchiveContext:
        _fail('member_invalid')
    service, member = _role(value.role, _SUPPORT)
    if value.member_name != member or value.subject_id != _subject(service, member): _fail('member_mismatch')
    _hex(value.member_sha256, 64); _hex(value.custody_binding_sha512, 128)
    _ref(value.original_reference); _ref(value.archive_reference)
    if value.original_reference == value.archive_reference: _fail('member_mismatch')
    c = value.archive_context
    for f in fields(c):
        if f.name not in ('run_attempt',): _text(getattr(c, f.name))
    if type(c.run_attempt) is not int or not 1 <= c.run_attempt <= SAFE_INT: _fail('attempt_invalid')
    for revision in (c.source_revision, c.tested_revision):
        if re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', revision) is None: _fail('revision_invalid')
    if c.checkout_kind not in ('git_commit', 'git_merge_commit'): _fail('checkout_invalid')
    _hex(c.archive_sha256, 64)
    return value


def _policy(value, record):
    if value is None: return None
    if type(value) is not producer.CurrentPolicyRecord: _fail('policy_invalid')
    # The existing structural/digest validator does not read or re-evaluate roots.
    return mapping._current(value, record)


def _primary(value, member, required):
    if type(value) is not PrimaryProof or value.role not in required: _fail('proof_role_invalid')
    if type(value.job_id) is not str or re.fullmatch(r'job_[a-f0-9]{32}', value.job_id) is None: _fail('job_invalid')
    if type(value.proof_id) is not str or re.fullmatch(r'proof_[a-f0-9]{64}', value.proof_id) is None: _fail('proof_invalid')
    if (type(value.record) is not producer.VerificationRecord
            or type(value.record.context) is not producer.ResolvedContext
            or type(value.record.checks) is not tuple
            or any(type(c) is not producer.Check for c in value.record.checks)
            or type(value.record.context.subjects) is not tuple
            or any(type(s) is not producer.SubjectBinding for s in value.record.context.subjects)
            or type(value.record.context.observed_job_ids) is not tuple): _fail('record_invalid')
    record = producer.verification_from_dict(_wire(value.record, internal=True))
    policy = _policy(value.current_policy, record)
    service, name = _role(value.role, _PRIMARY_ROLES)
    expected_role = _PRIMARY_ROLES[name]
    if not any(s.role == expected_role and s.subject_id == _subject(service, name)
               and s.service == service for s in record.context.subjects): _fail('primary_subject_mismatch')
    c = record.context
    for f in fields(member.archive_context):
        actual_name = 'artifact_sha256' if f.name == 'archive_sha256' else f.name
        if getattr(member.archive_context, f.name) != getattr(c, actual_name): _fail('archive_context_mismatch')
    return PrimaryProof(value.role, value.job_id, value.proof_id, record, policy)


def _and(values):
    return 'fail' if 'fail' in values else 'not_evaluated' if not values or 'not_evaluated' in values else 'pass'


def bind_member(member, *, primaries, check=None):
    """Bind only authenticated private inputs; no new authority is established."""
    _cancel(check)
    _wire((member, primaries), internal=True)
    member = _member(member)
    required = required_primary_roles(member.role)
    if type(primaries) is not tuple or len(primaries) > len(required): _fail('proofs_invalid')
    validated = []
    roles, ids = set(), set()
    for value in primaries:
        _cancel(check)
        proof = _primary(value, member, required)
        if proof.role in roles or proof.proof_id in ids: _fail('proof_duplicate')
        roles.add(proof.role); ids.add(proof.proof_id); validated.append(proof)
    proofs = tuple(sorted(validated, key=lambda p: p.role))
    missing = tuple(role for role in required if role not in roles)
    signature, issuer, subject = [], [], []
    for proof in proofs:
        checks = {c.id: c.result for c in proof.record.checks}
        signature.append(checks['signature_valid'])
        issuer.extend(c.result for c in proof.record.checks)
        issuer.extend(c.result for c in proof.current_policy.checks) if proof.current_policy else issuer.append('not_evaluated')
        subject.extend(checks[key] for key in SUBJECT_CHECK_IDS)
    if missing:
        signature.append('not_evaluated'); issuer.append('not_evaluated'); subject.append('not_evaluated')
    checks = tuple(SupportCheck(k, _and(values), REASON)
                   for k, values in zip(CHECK_IDS, (signature, issuer, subject)))
    result = SupportingRecord(PROFILE, member, required, proofs, missing, checks, '')
    raw = _wire(result, internal=True); raw.pop('record_digest')
    result = SupportingRecord(PROFILE, member, required, proofs, missing, checks,
                              hashlib.sha512(_canonical(raw)).hexdigest())
    _wire(result, internal=True)
    _cancel(check)
    return result


def _restore(value):
    _shape(value, SupportingRecord)
    m = _shape(value['member'], MemberFacts)
    c = _shape(m['archive_context'], ArchiveContext)
    member = MemberFacts(**{**m, 'archive_context': ArchiveContext(**c)})
    if type(value['proofs']) is not list: _fail('proofs_invalid')
    proofs = []
    for raw in value['proofs']:
        p = _shape(raw, PrimaryProof)
        record = producer.verification_from_dict(p['record'])
        current = p['current_policy']
        if current is not None:
            _shape(current, producer.CurrentPolicyRecord)
            if type(current['checks']) is not list: _fail('policy_invalid')
            checks = tuple(producer.Check(**_shape(row, producer.Check)) for row in current['checks'])
            current = producer.CurrentPolicyRecord(**{**current, 'checks': checks})
        proofs.append(PrimaryProof(p['role'], p['job_id'], p['proof_id'], record, current))
    result = bind_member(member, primaries=tuple(proofs))
    # Exact comparison rejects unknown, altered, reordered or invented derived fields.
    if _canonical(value) != _canonical(_wire(result, internal=True)): _fail('record_mismatch')
    return result


def support_from_dict(value):
    """Structural rehydration only; the private receiver authenticates custody."""
    return _restore(_wire(value))


def to_dict(record):
    """Detached, bounded private serialization; never a public context projection."""
    if (type(record) is not SupportingRecord
            or any(type(getattr(record, name)) is not tuple for name in
                   ('required_primary_roles', 'proofs', 'missing_primary_roles', 'checks'))
            or any(type(c) is not SupportCheck for c in record.checks)):
        _fail('record_invalid')
    for proof in record.proofs:
        _primary(proof, _member(record.member), required_primary_roles(record.member.role))
    value = _wire(record, internal=True)
    _restore(value)
    return value
