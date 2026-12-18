"""Owner approval of exact requirement actions using pinned public authority.

No signing or remote identity lookup occurs here. The configured authority is a
reviewed trust root; request actor strings and ordinary Git signatures are not
approval evidence. Historical receipts retain their immutable authority version.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

NAMESPACE = 'axiom-requirement-owner-v1'
MAX_PAYLOAD = 8 * 1024 * 1024
MAX_SIGNATURE = 16384
AUTHORITY_CONFIG = 'config/requirement-owner-authority.json'
AUTHORITY_PATTERN = r'model/requirements/owner-authorities/[0-9]{8}\.json'
RECEIPT_ROOT = 'model/requirements/owner-approvals'
IDENTIFIER = r'[A-Za-z0-9._:-]{1,128}'


def canonical(value):
    raw = (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()
    if len(raw) > MAX_PAYLOAD:
        raise ValueError('owner approval payload exceeds 8 MiB')
    return raw


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def strict_json(raw):
    if len(raw) > MAX_PAYLOAD:
        raise ValueError('owner input exceeds 8 MiB')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate owner input key')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('nonfinite owner input')
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('invalid owner input') from exc


def public_fingerprint(key):
    if type(key) is not str or '\n' in key or '\r' in key:
        raise ValueError('invalid owner public key')
    parts = key.split()
    if len(parts) != 2 or parts[0] not in {'ssh-ed25519', 'ssh-rsa', 'ecdsa-sha2-nistp256'}:
        raise ValueError('unsupported owner public key')
    try:
        raw = base64.b64decode(parts[1], validate=True)
    except ValueError as exc:
        raise ValueError('invalid owner public key') from exc
    return 'SHA256:' + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')


def authority(root, read, *, reference=None):
    """read is supplied by the controlled operator and observes publication inputs."""
    if reference is None:
        config = strict_json(read(Path(root) / AUTHORITY_CONFIG))
        if (type(config) is not dict or set(config) != {'schema_version', 'authority_ref'}
                or type(config['schema_version']) is not int or config['schema_version'] != 1):
            raise ValueError('invalid active owner authority configuration')
        reference = config['authority_ref']
    if type(reference) is not str or not re.fullmatch(AUTHORITY_PATTERN, reference):
        raise ValueError('owner authority reference is outside controlled versions')
    raw = read(Path(root) / reference)
    profile = strict_json(raw)
    if (type(profile) is not dict or set(profile) != {'schema_version', 'authority_id', 'repository_id', 'assignment_ref', 'principals'}
            or type(profile['schema_version']) is not int or profile['schema_version'] != 1
            or type(profile['principals']) is not list or not profile['principals']):
        raise ValueError('invalid owner authority')
    for field in ('authority_id', 'repository_id', 'assignment_ref'):
        if type(profile[field]) is not str or not profile[field].strip():
            raise ValueError('invalid owner authority metadata')
    subjects, logins, keys = set(), set(), set()
    for item in profile['principals']:
        if type(item) is not dict or set(item) != {'subject_id', 'login', 'groups', 'public_key', 'fingerprint', 'identity_source'}:
            raise ValueError('invalid owner principal')
        for field in ('subject_id', 'login'):
            if type(item[field]) is not str or not re.fullmatch(IDENTIFIER, item[field]):
                raise ValueError('invalid owner principal identity')
        if (type(item['groups']) is not list or not item['groups']
                or any(type(g) is not str or not re.fullmatch(IDENTIFIER, g) for g in item['groups'])
                or len(item['groups']) != len(set(item['groups']))):
            raise ValueError('invalid owner group grants')
        if public_fingerprint(item['public_key']) != item['fingerprint']:
            raise ValueError('owner public key fingerprint mismatch')
        if item['subject_id'] in subjects or item['login'] in logins or item['fingerprint'] in keys:
            raise ValueError('ambiguous owner principal/key')
        if type(item['identity_source']) is not str or not item['identity_source']:
            raise ValueError('owner identity source required')
        subjects.add(item['subject_id']); logins.add(item['login']); keys.add(item['fingerprint'])
    return {'reference': reference, 'sha256': hashlib.sha256(raw).hexdigest(), 'profile': profile}


def principal(policy, group, actor):
    matches = [p for p in policy['profile']['principals']
               if group in p['groups'] and actor in (p['subject_id'], p['login'])]
    if len(matches) != 1:
        raise ValueError('actor is not assigned to this source owner group')
    return matches[0]


def payload(policy, group, actor, purpose, context, request, effect):
    if purpose not in {'decide', 'activate', 'complete_migration'}:
        raise ValueError('unsupported owner approval purpose')
    owner = principal(policy, group, actor)
    return {'schema_version': 1, 'namespace': NAMESPACE, 'purpose': purpose,
            'repository_id': policy['profile']['repository_id'],
            'authority_ref': policy['reference'], 'authority_sha256': policy['sha256'],
            'owner_group': group, 'principal_id': owner['subject_id'],
            'context': context, 'request': request, 'effect': effect}


def verify(policy, plan, signature):
    """Verify a plan reconstructed from current trusted state by the caller.

    Do not pass an untrusted request's plan/policy as an assertion of freshness.
    The operator builds its expected plan itself; only signature bytes come from
    its caller. Historical receipt verification below intentionally is separate.
    """
    fields = {'schema_version', 'namespace', 'purpose', 'repository_id', 'authority_ref', 'authority_sha256',
              'owner_group', 'principal_id', 'context', 'request', 'effect'}
    if (type(plan) is not dict or set(plan) != fields or type(plan.get('schema_version')) is not int or plan.get('schema_version') != 1
            or plan.get('purpose') not in {'decide', 'activate', 'complete_migration'}
            or type(plan.get('context')) is not dict or type(plan.get('request')) is not dict
            or type(plan.get('effect')) is not dict or plan.get('namespace') != NAMESPACE
            or plan.get('authority_ref') != policy['reference'] or plan.get('authority_sha256') != policy['sha256']
            or plan.get('repository_id') != policy['profile']['repository_id']):
        raise ValueError('owner approval authority binding mismatch')
    source = plan['context'].get('source')
    if type(source) is not dict or source.get('owner') != plan['owner_group']:
        raise ValueError('owner approval source group mismatch')
    return signed_receipt(policy, plan, signature, NAMESPACE)


def signed_receipt(policy, plan, signature, namespace):
    """Shared SSHSIG primitive; callers must validate/reconstruct their domain plan.

    This verifies a signature and pinned grant, not current action freshness.
    Domain-specific action and historical-record checks remain with the caller.
    """
    if (namespace not in {NAMESPACE, 'axiom-requirement-derivation-v1'}
            or plan.get('namespace') != namespace
            or plan.get('repository_id') != policy['profile']['repository_id']
            or plan.get('authority_ref') != policy['reference']
            or plan.get('authority_sha256') != policy['sha256']):
        raise ValueError('owner signature authority/namespace mismatch')
    owner = principal(policy, plan['owner_group'], plan['principal_id'])
    if type(signature) is not bytes or not 1 <= len(signature) <= MAX_SIGNATURE:
        raise ValueError('owner signature missing or exceeds 16 KiB')
    with tempfile.TemporaryDirectory(prefix='axiom-owner-verify-') as name:
        directory = Path(name)
        allowed = directory / 'allowed-signers'
        proof = directory / 'approval.sig'
        allowed.write_text(owner['subject_id'] + ' namespaces="' + namespace + '" ' + owner['public_key'] + '\n')
        proof.write_bytes(signature)
        try:
            result = subprocess.run(['ssh-keygen', '-Y', 'verify', '-f', str(allowed), '-I', owner['subject_id'],
                '-n', namespace, '-s', str(proof)], input=canonical(plan), stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError('owner signature verifier unavailable') from exc
        if result.returncode:
            raise ValueError('owner signature does not approve the current exact action')
    return {'schema_version': 1, 'payload': plan, 'signature': base64.b64encode(signature).decode('ascii')}


def receipt_name(receipt):
    return f'{RECEIPT_ROOT}/{sha(receipt)}.json'


def verify_receipt(root, read, receipt):
    """Check historical cryptographic evidence, not current action permission."""
    if (type(receipt) is not dict or set(receipt) != {'schema_version', 'payload', 'signature'}
            or type(receipt['schema_version']) is not int or receipt['schema_version'] != 1):
        raise ValueError('invalid owner receipt')
    plan = receipt['payload']
    if type(plan) is not dict:
        raise ValueError('invalid owner receipt payload')
    policy = authority(root, read, reference=plan.get('authority_ref'))
    try:
        signature = base64.b64decode(receipt['signature'], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('invalid owner receipt signature') from exc
    verify(policy, plan, signature)
    return receipt_name(receipt)
