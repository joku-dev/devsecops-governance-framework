"""Pure V1 Trust composition for privately resolved, exact-original proof joins.

These dataclasses are NOT authorization capabilities. The owning loader must
validate origin, same-repository custody, SQL job/witness closure and current
policy before constructing inputs. No request values, IO, roots or clocks here.
Old profiles and their scope guards remain separate and unchanged.
"""
from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import math
import re

from .contracts import RuntimeFault
from . import producer_context as producer

CHECK_IDS = ('subject_identity_complete', 'content_digest_verified', 'producer_run_resolved',
             'commit_matches_run', 'artifact_belongs_to_run', 'baseline_ref_resolved',
             'freshness_evaluated', 'replay_key_unique', 'custody_recorded',
             'attestation_signature_valid', 'attestation_issuer_trusted', 'attestation_subject_matches')
LEVELS = ('unverified', 'integrity_verified', 'provenance_verified', 'attested')
REQUIREMENTS = ((), CHECK_IDS[:2], CHECK_IDS[:9], CHECK_IDS)
DIMENSIONS = ((), ('identity', 'integrity'),
              ('identity', 'integrity', 'provenance', 'freshness', 'replay_resistance', 'chain_of_custody'),
              ('identity', 'integrity', 'provenance', 'authenticity', 'freshness', 'replay_resistance', 'chain_of_custody'))
LEGACY_IDS = ('trust_root_known', 'attestation_signature_valid', 'attestation_subject_matches',
              'attestation_context_matches', 'unsigned_time_plausible', 'root_eligible_at_observed_and_current_time')
CURRENT_IDS = ('authority_known', 'authority_scope', 'authority_valid_at_capture_and_verification',
               'record_admissible', 'same_verified_public_key', 'current_action_not_before_record')
RESULTS = ('pass', 'fail', 'not_evaluated')
MAX_ROLES, MAX_PROOFS, MAX_BYTES = 128, 8, 4 * 1024 * 1024


@dataclass(frozen=True)
class BoundCheck:
    id: str
    result: str
    evidence_refs: tuple[str, ...]
    reason_code: str


@dataclass(frozen=True)
class ResolvedRole:
    role: str
    subject_id: str
    subject_sha256: str
    original_reference: str
    base_checks: tuple[BoundCheck, ...]
    subject_role: str
    context_reference: str | None = None
    raw_v1_subject_id: str | None = None


@dataclass(frozen=True)
class ResolvedProof:
    proof_id: str
    subject_reference: str
    subject_id: str
    subject_sha256: str
    recorded_checks: tuple[BoundCheck, ...]
    producer_record: producer.VerificationRecord | None = None
    current_policy: producer.CurrentPolicyRecord | None = None


@dataclass(frozen=True)
class ResolvedReplay:
    check: BoundCheck
    coverage_complete: bool
    history_reference: str


@dataclass(frozen=True)
class ProofMetadata:
    proof_id: str
    profile: str
    record_digest: str | None
    artifact_job_association: str
    tested_revision_basis: str
    signing_time_authenticated: bool = False


@dataclass(frozen=True)
class RoleAssurance:
    role: str
    checks: tuple[BoundCheck, ...]
    recorded_checks: tuple[BoundCheck, ...]
    current_checks: tuple[BoundCheck, ...]
    effective_level: str
    proof_ids: tuple[str, ...]
    original_reference: str
    history_reference: str
    proof_metadata: tuple[ProofMetadata, ...] = ()
    context_reference: str | None = None


@dataclass(frozen=True)
class EvidenceAssurance:
    roles: tuple[RoleAssurance, ...]
    checks: tuple[BoundCheck, ...]
    effective_level: str
    references: tuple[str, ...]


def _fail(code):
    raise RuntimeFault('assurance_join_mapping_' + code, 409)


def _text(value, maximum=256):
    if type(value) is not str or not value or len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        _fail('text_invalid')
    return value


def _ref(value):
    if type(value) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}', value) is None:
        _fail('reference_invalid')
    return value


def _hex(value, size):
    if type(value) is not str or re.fullmatch('[0-9a-f]{' + str(size) + '}', value) is None:
        _fail('digest_invalid')


def _json(value):
    def walk(v, depth=0):
        if depth > 32: _fail('json_depth')
        if type(v) is dict:
            if any(type(k) is not str for k in v): _fail('json_invalid')
            for x in v.values(): walk(x, depth + 1)
        elif type(v) in (tuple, list):
            for x in v: walk(x, depth + 1)
        elif type(v) is float:
            if not math.isfinite(v): _fail('json_invalid')
        elif v is not None and type(v) not in (str, bool, int): _fail('json_invalid')
    walk(value)
    try:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    except (ValueError, TypeError, RecursionError, UnicodeError): _fail('json_invalid')
    if len(raw) > MAX_BYTES: _fail('json_size')
    return raw


def _model(value):
    if type(value) is not dict: _fail('model_invalid')
    value = json.loads(_json(value))
    try:
        if (value['model_id'] != 'evidence-trust-model-v1' or value['schema_version'] != '1.0.0'
                or value['status'] != 'active_report_only'
                or value['adoption']['enforcement'] != 'report_only'
                or value['adoption']['existing_snapshots_reclassified'] is not False): raise ValueError()
        rows = value['verification_checks']
        if type(rows) is not list or tuple(x['id'] for x in rows) != CHECK_IDS: raise ValueError()
        levels = value['trust_levels']
        if type(levels) is not list or len(levels) != 4: raise ValueError()
        for rank, row in enumerate(levels):
            if (row['id'] != LEVELS[rank] or type(row['rank']) is not int or row['rank'] != rank
                    or tuple(row['required_checks']) != REQUIREMENTS[rank]
                    or tuple(row['required_dimensions']) != DIMENSIONS[rank]): raise ValueError()
    except (KeyError, TypeError, ValueError): _fail('model_invalid')
    return value


def _checks(values, ids, allowed):
    if type(values) is not tuple or len(values) != len(ids): _fail('checks_invalid')
    result = {}
    for c in values:
        if (type(c) is not BoundCheck or c.id not in ids or c.id in result or c.result not in RESULTS
                or type(c.evidence_refs) is not tuple or len(c.evidence_refs) > 16
                or type(c.reason_code) is not str or re.fullmatch(r'[a-z][a-z0-9_]{0,95}', c.reason_code) is None):
            _fail('checks_invalid')
        for ref in c.evidence_refs:
            _ref(ref)
            if ref not in allowed: _fail('reference_not_bound')
        if len(set(c.evidence_refs)) != len(c.evidence_refs): _fail('checks_invalid')
        result[c.id] = c
    return result


def _and(values):
    return 'fail' if 'fail' in values else 'not_evaluated' if not values or 'not_evaluated' in values else 'pass'


def _row(identifier, result, refs, reason):
    return BoundCheck(identifier, result, tuple(sorted(set(refs))) if result == 'pass' else (), reason)


def _level(checks, model):
    values = {c.id: c.result for c in checks}; level = 'unverified'
    for row in model['trust_levels']:
        if all(values[k] == 'pass' for k in row['required_checks']): level = row['id']
    return level


def _current(value, record):
    if type(value) is not producer.CurrentPolicyRecord: _fail('current_policy_invalid')
    try: raw = asdict(value)
    except (TypeError, ValueError, RecursionError): _fail('current_policy_invalid')
    claimed = raw.pop('record_digest')
    _hex(claimed, 128)
    if hashlib.sha512(_json(raw)).hexdigest() != claimed: _fail('current_policy_invalid')
    if (value.profile != producer.POLICY_PROFILE or value.original_record_digest != record.record_digest
            or type(value.checks) is not tuple
            or any(type(c) is not producer.Check for c in value.checks)
            or tuple(c.id for c in value.checks) != CURRENT_IDS
            or any(c.result not in RESULTS or type(c.reason) is not str
                   or len(c.reason) > 1024 for c in value.checks)
            or type(value.eligible) is not bool or value.eligible != all(c.result == 'pass' for c in value.checks)):
        _fail('current_policy_invalid')
    try:
        _text(value.evaluated_at, 64)
        evaluated = datetime.fromisoformat(value.evaluated_at.replace('Z', '+00:00'))
        if evaluated.tzinfo is None: raise ValueError()
    except (ValueError, TypeError): _fail('current_policy_invalid')
    if value.eligible and (not record.admissible or value.authority_reference is None
            or evaluated < datetime.fromisoformat(record.verified_at.replace('Z', '+00:00'))):
        _fail('current_policy_invalid')
    # Structure/digest checks do not replace the private loader's witness/root authentication.
    if value.authority_reference is None:
        if value.authority_resource_sha512 is not None: _fail('current_policy_invalid')
    else:
        _text(value.authority_reference, 1024); _hex(value.authority_resource_sha512, 128)
    return value


def compose_role(role, *, proofs, replay, model, supporting=None):
    """Compose one exact original; current action policy never rewrites history."""
    model = _model(model)
    if type(role) is not ResolvedRole: _fail('role_invalid')
    _text(role.role); _text(role.subject_id); _hex(role.subject_sha256, 64); _ref(role.original_reference)
    if role.subject_role not in ('vulnerability_scan_report', 'sbom_document', 'evaluated_artifact', 'document_only'):
        _fail('role_invalid')
    if role.context_reference is not None: _ref(role.context_reference)
    if role.raw_v1_subject_id is not None:
        _text(role.raw_v1_subject_id)
        if supporting is None: _fail('raw_v1_subject_without_support')
        if role.subject_role != 'document_only' or role.subject_id != 'evaluated_artifact':
            _fail('supporting_semantic_role_mismatch')
    if type(proofs) is not tuple or len(proofs) > MAX_PROOFS: _fail('proofs_invalid')
    if type(replay) is not ResolvedReplay or type(replay.coverage_complete) is not bool: _fail('replay_invalid')
    _ref(replay.history_reference)
    allowed = {role.original_reference, replay.history_reference}
    if role.context_reference: allowed.add(role.context_reference)
    base = _checks(role.base_checks, CHECK_IDS, allowed)
    replay_check = _checks((replay.check,), ('replay_key_unique',), {replay.history_reference})['replay_key_unique']
    replay_result = replay_check.result
    if not replay.coverage_complete and replay_result != 'fail': replay_result = 'not_evaluated'
    contributions = {k: [] for k in ('commit_matches_run', 'artifact_belongs_to_run', *CHECK_IDS[9:])}
    recorded, current, metadata, ids = [], [], [], []
    for proof in proofs:
        if type(proof) is not ResolvedProof: _fail('proof_invalid')
        _ref(proof.proof_id)
        if proof.proof_id in ids: _fail('proof_duplicate')
        ids.append(proof.proof_id)
        if (proof.subject_reference != role.original_reference or proof.subject_id != role.subject_id
                or proof.subject_sha256 != role.subject_sha256): _fail('proof_subject_mismatch')
        allowed_proof = {proof.proof_id, role.original_reference}
        if role.context_reference: allowed_proof.add(role.context_reference)
        record = proof.producer_record
        expected = producer.CHECK_IDS if record is not None else LEGACY_IDS
        rows = _checks(proof.recorded_checks, expected, allowed_proof)
        recorded.extend(_row(proof.proof_id + ':' + k, rows[k].result, rows[k].evidence_refs,
                             rows[k].reason_code) for k in expected)
        if record is None:
            if proof.current_policy is not None: _fail('current_policy_without_record')
            contributions['attestation_signature_valid'].append(rows['attestation_signature_valid'].result)
            contributions['attestation_subject_matches'].append(_and([rows['attestation_subject_matches'].result,
                                                                         rows['attestation_context_matches'].result]))
            contributions['attestation_issuer_trusted'].append('not_evaluated')
            metadata.append(ProofMetadata(proof.proof_id, 'legacy_statement_only', None, 'not_evaluated', 'not_evaluated'))
            continue
        if type(record) is not producer.VerificationRecord: _fail('producer_record_invalid')
        record = producer.verification_from_dict(producer.to_dict(record))
        if (role.subject_role == 'document_only' or role.context_reference is None
                or record.context.context_reference != role.context_reference
                or record.context.subject_reference != role.original_reference
                or sum(s.role == role.subject_role and s.subject_id == role.subject_id
                       and s.sha256 == role.subject_sha256 for s in record.context.subjects) != 1):
            _fail('producer_binding_mismatch')
        if {c.id: c.result for c in record.checks} != {k: c.result for k, c in rows.items()}:
            _fail('producer_checks_mismatch')
        r = {c.id: c.result for c in record.checks}
        admitted = _and(list(r.values()))
        contributions['attestation_signature_valid'].append(r['signature_valid'])
        contributions['attestation_subject_matches'].append(_and([r['subject_matches'], r['context_matches']]))
        eligible = 'not_evaluated'
        if proof.current_policy is not None:
            policy = _current(proof.current_policy, record)
            current.extend(_row(proof.proof_id + ':' + c.id, c.result, (proof.proof_id,),
                                'current_' + c.id) for c in policy.checks)
            eligible = _and([c.result for c in policy.checks])
        # Fresh scoped-assertion provenance requires current issuer policy.
        # Revocation cannot erase an independent provider observation/base pass.
        commit = admitted
        artifact = admitted
        if admitted == 'pass' and eligible != 'pass':
            if record.tested_revision_basis == 'signed_scoped_assertion': commit = 'not_evaluated'
            if record.artifact_job_association == 'signed_scoped_assertion': artifact = 'not_evaluated'
        contributions['commit_matches_run'].append(commit)
        contributions['artifact_belongs_to_run'].append(artifact)
        contributions['attestation_issuer_trusted'].append(_and([admitted, eligible]))
        metadata.append(ProofMetadata(proof.proof_id, record.profile, record.record_digest,
                                     record.artifact_job_association, record.tested_revision_basis,
                                     record.signing_time_authenticated))
    if supporting is not None:
        from . import assurance_archive_support as archive
        support = archive.support_from_dict(archive.to_dict(supporting))
        member = support.member
        if (member.role != role.role.removeprefix('measured:') or member.original_reference != role.original_reference
                or member.subject_id != (role.raw_v1_subject_id if role.raw_v1_subject_id is not None else role.subject_id)
                or member.member_sha256 != role.subject_sha256):
            _fail('supporting_member_mismatch')
        for row in support.checks: contributions[row.id].append(row.result)
        for proof in support.proofs:
            if proof.proof_id in ids: _fail('proof_duplicate')
            ids.append(proof.proof_id)
            record = proof.record
            recorded.extend(_row(proof.proof_id + ':' + c.id, c.result, (proof.proof_id,),
                                 'supporting_recorded_' + c.id) for c in record.checks)
            admitted = _and([c.result for c in record.checks])
            eligible = 'not_evaluated'
            if proof.current_policy is not None:
                current.extend(_row(proof.proof_id + ':' + c.id, c.result, (proof.proof_id,),
                                    'supporting_current_' + c.id) for c in proof.current_policy.checks)
                eligible = _and([c.result for c in proof.current_policy.checks])
            commit, artifact = admitted, admitted
            if admitted == 'pass' and eligible != 'pass':
                if record.tested_revision_basis == 'signed_scoped_assertion': commit = 'not_evaluated'
                if record.artifact_job_association == 'signed_scoped_assertion': artifact = 'not_evaluated'
            contributions['commit_matches_run'].append(commit)
            contributions['artifact_belongs_to_run'].append(artifact)
            metadata.append(ProofMetadata(proof.proof_id, record.profile, record.record_digest,
                                         record.artifact_job_association, record.tested_revision_basis,
                                         record.signing_time_authenticated))
    composed = []
    for k in CHECK_IDS:
        original = base[k]; value = original.result; refs = list(original.evidence_refs)
        if k == 'replay_key_unique':
            value = 'fail' if original.result == 'fail' else replay_result
            refs = [replay.history_reference]
        elif k in contributions:
            joined = _and(contributions[k])
            if k in CHECK_IDS[9:]:
                value = 'fail' if original.result == 'fail' else joined
            elif contributions[k]:
                value = 'fail' if 'fail' in (original.result, joined) else (
                    'pass' if original.result == 'pass' or joined == 'pass' else 'not_evaluated')
            refs += ids
        composed.append(_row(k, value, refs, 'joined_check' if k in contributions or k == 'replay_key_unique' else original.reason_code))
    checks = tuple(composed)
    result = RoleAssurance(role.role, checks, tuple(recorded), tuple(current), _level(checks, model),
                           tuple(ids), role.original_reference, replay.history_reference, tuple(metadata), role.context_reference)
    _json(asdict(result))
    return result



def _validate_role_result(role):
    """Validate the entire safe projection, including diagnostic-only fields."""
    if type(role) is not RoleAssurance: _fail('result_invalid')
    _text(role.role); _ref(role.original_reference); _ref(role.history_reference)
    if role.context_reference is not None: _ref(role.context_reference)
    if (type(role.proof_ids) is not tuple or len(role.proof_ids) > MAX_PROOFS
            or type(role.proof_metadata) is not tuple or len(role.proof_metadata) != len(role.proof_ids)):
        _fail('result_invalid')
    for ref in role.proof_ids: _ref(ref)
    if len(set(role.proof_ids)) != len(role.proof_ids): _fail('result_invalid')
    own = {role.original_reference, role.history_reference, *role.proof_ids}
    if role.context_reference is not None: own.add(role.context_reference)
    for ref in own: _ref(ref)
    _checks(role.checks, CHECK_IDS, own)
    required_recorded = []
    optional_current = []
    for identifier, meta in zip(role.proof_ids, role.proof_metadata):
        if (type(meta) is not ProofMetadata or meta.proof_id != identifier
                or meta.signing_time_authenticated is not False): _fail('result_invalid')
        if meta.profile == 'legacy_statement_only':
            if (meta.record_digest is not None or meta.artifact_job_association != 'not_evaluated'
                    or meta.tested_revision_basis != 'not_evaluated'): _fail('result_invalid')
            ids = LEGACY_IDS
        elif meta.profile == producer.RECORD_PROFILE:
            _hex(meta.record_digest, 128)
            if (meta.artifact_job_association not in ('provider_observed', 'signed_scoped_assertion', 'not_evaluated')
                    or meta.tested_revision_basis not in ('provider_observed', 'signed_scoped_assertion', 'not_evaluated')):
                _fail('result_invalid')
            ids = producer.CHECK_IDS
            optional_current.extend(identifier + ':' + k for k in CURRENT_IDS)
        else: _fail('result_invalid')
        required_recorded.extend(identifier + ':' + k for k in ids)
    _checks(role.recorded_checks, tuple(required_recorded), own)
    if type(role.current_checks) is not tuple: _fail('result_invalid')
    current_ids = tuple(c.id for c in role.current_checks if type(c) is BoundCheck)
    if len(current_ids) != len(role.current_checks) or any(k not in optional_current for k in current_ids):
        _fail('result_invalid')
    for identifier in role.proof_ids:
        present = {k for k in current_ids if k.startswith(identifier + ':')}
        if present and present != {identifier + ':' + k for k in CURRENT_IDS}: _fail('result_invalid')
    _checks(role.current_checks, current_ids, own)
    for c in (*role.checks, *role.recorded_checks, *role.current_checks):
        if c.result != 'pass' and c.evidence_refs: _fail('result_invalid')
    fixed = {'trust_levels': [{'id': level, 'required_checks': required}
                              for level, required in zip(LEVELS, REQUIREMENTS)]}
    if role.effective_level != _level(role.checks, fixed): _fail('derived_level_mismatch')


def compose_evidence(roles, *, required_roles, model):
    """AND every contributing original, including dependency/staging additions."""
    model = _model(model)
    if (type(roles) is not tuple or type(required_roles) is not tuple or not roles
            or len(roles) > MAX_ROLES or len(required_roles) != len(roles)):
        _fail('roles_invalid')
    for name in required_roles: _text(name)
    if len(set(required_roles)) != len(required_roles): _fail('roles_invalid')
    names = []; refs = set()
    for role in roles:
        _validate_role_result(role)
        names.append(role.role)
        refs.update(c for row in role.checks if row.result == 'pass' for c in row.evidence_refs)
    if len(set(names)) != len(names) or set(names) != set(required_roles): _fail('roles_invalid')
    rows = tuple(_row(k, _and([next(c.result for c in r.checks if c.id == k) for r in roles]),
                      [ref for r in roles for c in r.checks if c.id == k for ref in c.evidence_refs],
                      'all_required_originals') for k in CHECK_IDS)
    result = EvidenceAssurance(roles, rows, _level(rows, model), tuple(sorted(refs)))
    _json(asdict(result))
    return result


def to_dict(value):
    """Detached safe projection; never emits producer records or replay contexts."""
    if type(value) not in (RoleAssurance, EvidenceAssurance): _fail('result_invalid')
    if type(value) is RoleAssurance:
        _validate_role_result(value)
    else:
        if type(value.roles) is not tuple or not value.roles or len(value.roles) > MAX_ROLES:
            _fail('result_invalid')
        for role in value.roles: _validate_role_result(role)
        if len({r.role for r in value.roles}) != len(value.roles): _fail('result_invalid')
        own = {ref for r in value.roles for ref in (r.original_reference, r.history_reference, *r.proof_ids)}
        own.update(r.context_reference for r in value.roles if r.context_reference is not None)
        _checks(value.checks, CHECK_IDS, own)
        for c in value.checks:
            if (c.result != _and([next(x.result for x in r.checks if x.id == c.id) for r in value.roles])
                    or (c.result != 'pass' and c.evidence_refs)): _fail('result_invalid')
        expected_refs = tuple(sorted({ref for r in value.roles for c in r.checks
                                      if c.result == 'pass' for ref in c.evidence_refs}))
        if value.references != expected_refs: _fail('result_invalid')
        fixed = {'trust_levels': [{'id': level, 'required_checks': required}
                                  for level, required in zip(LEVELS, REQUIREMENTS)]}
        if value.effective_level != _level(value.checks, fixed): _fail('derived_level_mismatch')
    return json.loads(_json(asdict(value)))
