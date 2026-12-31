"""Finite aggregate replay identities over authenticated assessment inputs.

The shared scanner supplies every original CI Trust group unchanged. Composite
input identities occupy a separate domain and never grant model CI replay or an
eligible first slot. These private functions receive already closed originals;
plain dictionaries are data, never acquisition or authorization capabilities.
"""
from copy import deepcopy
import hashlib
import json
import re
from .contracts import RuntimeFault, canonical_json

CI_PROFILE = 'axiom-native-ci-v1-aggregate-replay-group-v1'
INPUT_PROFILE = 'axiom-native-composite-input-replay-v1'
PROTOCOL = 'axiom-native-joined-replay-groups-v3'
RESERVATION = 'axiom-native-eligible-group-first-v3'
LINKED = 'axiom-native-linked-assurance-v2'
GAP_PROFILE = 'axiom-native-replay-gap-scope-v1'
CATEGORIES = ('ci_v1_aggregate', 'native_composite_inputs')
SERVICES = ('ha-sync', 'query-api', 'semantic-enrichment', 'world-model-chat', 'neo4j')
SUPPORT = ('subject.json', 'vulnerabilities.execution.json', 'sbom.execution.json',
           'archive.execution.json', 'trivy-version.log', 'trivy-version.execution.json')


def fail(code): raise RuntimeFault('assurance_groups_' + code, 503)


def reference(category, domain, trust):
    if category not in CATEGORIES: fail('category_invalid')
    profile = CI_PROFILE if category == CATEGORIES[0] else INPUT_PROFILE
    if (category == CATEGORIES[0] and domain not in ('generic', 'container_typed')) or (category == CATEGORIES[1] and domain != 'native_composite_inputs'):
        fail('domain_invalid')
    body = {'profile': profile, 'category': category, 'domain': domain, 'trust': trust}
    return 'grp_' + hashlib.sha256(canonical_json(body).encode()).hexdigest()


def scoped_gap(category, group_reference, reason):
    """Only a complete retained native group can establish this narrow scope.

    Callers must derive this value from closed group membership, and historical
    closure must reproduce it. Legacy/unknown/opaque gaps have no such marker.
    """
    if category not in CATEGORIES or not re.fullmatch('grp_[a-f0-9]{64}', group_reference): fail('gap_scope_invalid')
    if reason not in ('no_supported_v1_execution_group', 'independent_member_ci_context_unavailable'):
        fail('gap_reason_invalid')
    return {'profile': GAP_PROFILE, 'category': category, 'group_reference': group_reference, 'reason': reason}


def gap_applies(gap, candidate):
    if type(gap) is not dict or gap.get('profile') != GAP_PROFILE: return True
    if (set(gap) != {'profile', 'category', 'group_reference', 'reason'} or gap['category'] not in CATEGORIES
            or type(gap['group_reference']) is not str or not re.fullmatch('grp_[a-f0-9]{64}', gap['group_reference'])
            or gap['reason'] not in ('no_supported_v1_execution_group', 'independent_member_ci_context_unavailable')):
        fail('gap_scope_invalid')
    # This classifier is used only after the history child validator has
    # authenticated/reproduced the exact scoped gap. Unknown v1 remains global.
    return gap['category'] == candidate.get('category', 'ci_v1_aggregate')


def subject_id(role):
    raw = role.removeprefix('measured:')
    if raw in ('scan', 'subject'): return raw
    for service in SERVICES:
        prefix = 'image-' + service + '/'
        if raw.startswith(prefix):
            member = raw[len(prefix):]
            return service.replace('-', '_') + '_' + member.replace('.', '_').replace('-', '_')
    return None


def groups_for_result(job, base_result, facts, *, provider_original, check=None):
    """Return exact scanner groups plus complete, exact ID+digest membership.

    No producer signature/root/policy affects raw identity or member inclusion.
    Every scanner subject must match exactly one finite declared original role.
    """
    from .assurance_native_history import claims_for_result
    if job['kind'] not in ('verify_evidence', 'assess_measured', 'assess_consolidated'): fail('kind_invalid')
    field = 'verification' if job['kind'] == 'verify_evidence' else 'assessment'
    raw_groups, raw_gaps = claims_for_result({**job, 'result': {field: base_result}}, provider_original=provider_original)
    groups, members = {}, {}
    for raw in raw_groups:
        if check: check()
        original = json.loads(raw); claim = deepcopy(original)
        claim.update(profile=CI_PROFILE, category='ci_v1_aggregate', replay_protocol=PROTOCOL)
        claim['group_reference'] = reference(claim['category'], claim['domain'], claim['trust'])
        identifier = claim['group_reference']
        if identifier in groups: fail('duplicate_group')
        chosen = []
        for subject in claim['trust']['capture']['subjects']:
            matched = [role for role, value in facts.items() if subject_id(role) == subject['id']
                       and subject['algorithm'] == 'sha256' and value['sha256'] == subject['digest']]
            if len(matched) != 1: fail('group_subject_original_mismatch')
            chosen.append(matched[0])
        groups[identifier] = claim; members[identifier] = tuple(sorted(chosen))
    return groups, members, tuple(raw_groups), tuple(raw_gaps)


def composite(job, facts, *, revision):
    """Native worker/input-set identity with all original per-member edges.

    CI facts are not synthesized for SCM members. The retained descriptor binds
    each actual acquisition independently; no coverage archive labels it all CI.
    """
    if (type(job.get('id')) is not str or not re.fullmatch('job_[a-f0-9]{32}', job['id'])
            or type(job.get('attempt')) is not int or job['attempt'] < 1
            or type(revision) is not str or not re.fullmatch('[a-f0-9]{40}', revision) or not facts): fail('native_context_invalid')
    edges = []
    for role, value in sorted(facts.items()):
        if (type(value.get('reference')) is not dict or set(value['reference']) != {'profile', 'id'}
                or type(value.get('sha256')) is not str or not re.fullmatch('[a-f0-9]{64}', value['sha256'])
                or type(value.get('custody')) is not dict): fail('member_custody_missing')
        edges.append({'role': role, 'original_reference': deepcopy(value['reference']), 'sha256': value['sha256'],
                      'acquisition': deepcopy(value['custody'])})
    descriptor = {'profile': INPUT_PROFILE, 'native_job': {key: job[key] for key in ('id', 'kind', 'repository_id', 'attempt')},
                  'consumed_revision': revision, 'members': edges}
    raw = canonical_json(descriptor).encode()
    trust = {'model_id': 'evidence-trust-model-v1', 'capture': {'evidence_type': INPUT_PROFILE,
        'source': {'repository_id': job['repository_id'], 'commit_id': revision, 'workflow_name': 'native:' + job['kind'],
                   'run_id': job['id'], 'run_attempt': job['attempt'], 'artifact_name': 'native-assessment-input-set',
                   'artifact_digest': hashlib.sha256(raw).hexdigest()},
        'subjects': [{'id': row['role'], 'algorithm': 'sha256', 'digest': row['sha256']} for row in edges]}}
    claim = {'profile': INPUT_PROFILE, 'category': 'native_composite_inputs', 'replay_protocol': PROTOCOL,
             'group_reference': reference('native_composite_inputs', 'native_composite_inputs', trust),
             'domain': 'native_composite_inputs', 'trust': trust, 'origin_reference': 'native-job:' + job['id'] + ':inputs',
             'context_status': 'recorded', 'reserve_eligible': False, 'gaps': []}
    return claim, raw
