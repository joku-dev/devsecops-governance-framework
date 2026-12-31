"""Versioned per-role proof/history joins over the existing technical engines.

Old engine guards and profiles remain untouched. Only server-resolved immutable
facts and verified private proof/history ports supply these new profiles.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import yaml

from . import assurance_links as public, assurance_history as history
from .assurance_links import AUDIT_ROLES
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest

PROFILES = {'verify_evidence': public.STANDALONE, 'assess_measured': public.MEASURED, 'assess_consolidated': public.CONSOLIDATED}
JOIN_FIELDS = frozenset(('history_capture_job_id', 'proof_jobs', 'producer_context_jobs'))
PREPARED = frozenset(('input_binding', 'domain_binding', 'join_binding'))
MAX_SELECTORS = 128
MAX_SELECTOR_BYTES = 32768
ROOT = Path(__file__).resolve().parents[3]


def _fail(code, status=409): raise RuntimeFault('assurance_join_' + code, status)


def _check(application, cancelled):
    application.assert_operating_lease()
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)


def is_joined(kind, payload):
    return kind in PROFILES and type(payload) is dict and payload.get('profile') == PROFILES[kind]


def _family(kind):
    if kind == 'verify_evidence':
        from . import evidence_assurance_jobs as module
    elif kind == 'assess_measured':
        from . import measured_jobs as module
    elif kind == 'assess_consolidated':
        from . import consolidated_jobs as module
    else: _fail('kind_invalid', 400)
    return module


def _request(kind, payload, *, prepared=False):
    if kind not in PROFILES or type(payload) is not dict or payload.get('profile') != PROFILES[kind]: _fail('request_invalid', 400)
    module = _family(kind)
    allowed = module.PUBLIC_FIELDS | (getattr(module, 'OPTIONAL_FIELDS', frozenset())) | JOIN_FIELDS
    required = module.PUBLIC_FIELDS | JOIN_FIELDS
    if kind == 'verify_evidence': allowed |= {'run_facts_job_id', 'source_job_id'}; required |= {'run_facts_job_id', 'source_job_id'}
    if prepared: allowed |= PREPARED; required |= PREPARED
    if set(payload) - allowed or not required <= payload.keys(): _fail('request_invalid', 400)
    if kind == 'verify_evidence': roles = {'scan', 'subject'}
    elif kind == 'assess_measured':
        from . import measured_assurance as measured
        if payload.get('scope') not in measured.SCOPES: _fail('scope_invalid', 400)
        roles = measured.CONTAINER_ROLES if payload['scope'] == 'container_verified' else measured.SELECTED_ROLES
    else:
        from . import consolidated_assurance as consolidated
        roles = consolidated.ORIGINAL_ROLES
    for name in ('proof_jobs', 'producer_context_jobs'):
        value = payload[name]
        if type(value) is not dict or len(value) > MAX_SELECTORS or set(value) - roles: _fail('role_selectors_invalid', 400)
        for role, identifier in value.items():
            if type(identifier) is not str or not re.fullmatch('job_[a-f0-9]{32}', identifier): _fail('proof_selector_invalid', 400)
            if name == 'producer_context_jobs' and public.role_semantics(role)[0] == 'document_only': _fail('producer_role_unsupported', 400)
    selected = set(AUDIT_ROLES).intersection(payload['producer_context_jobs'])
    if selected and (len(selected) != 2 or selected.intersection(payload['proof_jobs'])
                     or len({payload['producer_context_jobs'][role] for role in selected}) != 2):
        _fail('audit_pair_required', 400)
    selectors = {key: payload[key] for key in JOIN_FIELDS}
    if len(canonical_json(selectors).encode()) > MAX_SELECTOR_BYTES: _fail('selector_byte_limit', 413)
    for key in ('history_capture_job_id', 'run_facts_job_id', 'source_job_id'):
        if key in payload and (type(payload[key]) is not str or not re.fullmatch('job_[a-f0-9]{32}', payload[key])): _fail('parent_selector_invalid', 400)
    base = {key: deepcopy(payload[key]) for key in module.PUBLIC_FIELDS | getattr(module, 'OPTIONAL_FIELDS', frozenset()) if key in payload}
    base['profile'] = module.PROFILE
    module._request(base)
    return base, tuple(sorted(roles))


def _view(application, repo, payload, cancelled, *, live=True):
    from .assurance_history_jobs import validate_entry_children, _configured
    parent = application.jobs.get(payload['history_capture_job_id'])
    if parent['repository_id'] != repo or parent['kind'] != 'capture_assurance_history' or parent['state'] != 'succeeded':
        _fail('history_parent_invalid')
    view = history.validate_store_snapshot(application, check=cancelled,
        validate_children=lambda e, m, c: validate_entry_children(application, e, m, c))
    capture = history.selected_capture(view, parent['id'])
    if live:
        from .assurance_history_jobs import validate_configuration
        config = application.operator_configuration(); validate_configuration(config)
        declared = {s['source_id']: s['revision'] for s in config.get('assurance_history', {}).get('sources', [])}
        bound = {s['source_id']: s['revision'] for s in json.loads(view.head)['legacy_sources']}
        if not declared or declared != bound: _fail('declared_legacy_sources_changed')
        _configured(application, {'source_id': capture['payload']['source_id'], 'revision': capture['payload']['revision']})
    return view, capture


def _current_authority(application, at):
    from .assurance_proofs import _producer_authority
    from .producer_context import AuthoritySnapshot
    selected = _producer_authority(application)
    value = None if selected['raw_utf8'] is None else AuthoritySnapshot(selected['reference'], selected['resource_sha512'], selected['raw_utf8'].encode(), at)
    return selected, value


@dataclass(frozen=True)
class _Proofs:
    # Detached canonical private bytes prevent mutation between read and fence.
    values: tuple[bytes, ...]
    bindings: tuple[bytes, ...]
    current_resource: bytes


def _audit_pair(payload, documents):
    """The report and its execution must describe one physical upload, also on replay."""
    for prefix in ('', 'measured:'):
        selected = payload['producer_context_jobs']
        names = [prefix + role for role in AUDIT_ROLES]
        if not any(name in selected for name in names):
            continue
        origins = set()
        for name in names:
            doc = documents.get(selected.get(name))
            if doc is None or doc['input']['role']['subject_kind'] != public.role_semantics(name.removeprefix(prefix))[0]:
                _fail('audit_pair_invalid')
            verification = doc['verification']
            context = verification['expected_context']
            origins.add((verification.get('signed_ci_job_id'), context['artifact_id'],
                         context['artifact_name'], context['artifact_sha256']))
        if len(origins) != 1 or not next(iter(origins))[0]:
            _fail('audit_origin_mismatch')


def _resolve_proofs(application, repo, payload, role_facts, cancelled, *, evaluated_at):
    from . import assurance_proofs as proof, producer_context as producer
    from .assurance_join_mapping import ResolvedProof, BoundCheck
    selected, authority = (_current_authority(application, evaluated_at) if payload['producer_context_jobs'] else
        ({'reference': None, 'resource_sha512': None, 'raw_utf8': None}, None))
    result = {}; frozen = {}; bindings = {}; parents = {}
    archives_by_run = {}
    audit_documents = {}
    for map_name in ('proof_jobs', 'producer_context_jobs'):
        for role, job_id in sorted(payload[map_name].items()):
            _check(application, cancelled)
            expected = role_facts[role]
            parent = application.jobs.get(job_id)
            if parent['repository_id'] != repo or parent['kind'] != proof.KIND or parent['state'] != 'succeeded': _fail('proof_parent_invalid')
            profile = parent['payload']['profile']
            if ((map_name == 'producer_context_jobs') != (profile == proof.PRODUCER)
                    or profile not in (proof.LEGACY, proof.CONTAINER, proof.PRODUCER)):
                _fail('proof_profile_mismatch')
            with application.jobs.store.transaction(write=False) as session:
                value = proof._lookup(application, session, repo, parent['result']['proof_id'])
                row = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE id=?', (value['id'],)).fetchone()
                document_hash = hashlib.sha512(row['document'].encode()).hexdigest()
            proof._historical(application, value, lambda: _check(application, cancelled))
            if profile == proof.PRODUCER and value['replay']['outcome'] == 'conflict':
                _fail('proof_physical_claim_conflict')
            subject = value['input']['inputs']['subject']
            for selector, binding in (('run_facts_job_id', 'run'), ('source_job_id', 'source')):
                if (selector in payload or 'expected_' + selector in expected) and value['input'][binding]['job_id'] != expected.get('expected_' + selector, payload.get(selector)):
                    _fail('proof_facts_or_consumed_source_mismatch')
            if (subject['reference'] != expected['reference'] or value['verification']['expected_subject']['digest'] != expected['sha256']
                    or value['input']['role']['signed_subject_id'] != expected['subject_id']
                    or value['input']['role']['service'] != expected['service']):
                _fail('proof_role_original_mismatch')
            # A staging proof can belong to a different producer run than
            # the measured parent. Use the proof's authenticated capture.
            run_job = value['input']['run']['job_id']
            archives_by_run.setdefault(run_job, []).extend(
                row['custody'] for row in value['input']['inputs'].values())
            private_record = value['verification'].get('producer_record')
            record = producer.verification_from_dict(private_record) if private_record is not None else None
            current = producer.evaluate_current_policy(record, authority=authority, evaluated_at=evaluated_at,
                check=cancelled) if record is not None else None
            own = subject['reference']['profile'] + ':' + subject['reference']['id']
            checks = tuple(BoundCheck(row['id'], row['result'], (value['id'], own),
                ('producer_' if record is not None else 'legacy_') + row['id']) for row in value['verification']['checks'])
            resolved = ResolvedProof(value['id'], own, expected['subject_id'], expected['sha256'], checks, record, current)
            result.setdefault(role, []).append((job_id, resolved))
            frozen[value['id']] = canonical_json(value).encode()
            bindings[value['id']] = canonical_json({'proof_id': value['id'], 'proof_job_id': job_id, 'proof_digest': digest(value),
                'document_sha512': document_hash, 'parent_result_digest': digest(parent['result']), 'parent_plan_digest': parent['plan_digest']}).encode()
            parents[job_id] = digest(parent['result'])
            if role.removeprefix('measured:') in AUDIT_ROLES:
                audit_documents[job_id] = value
    _audit_pair(payload, audit_documents)
    for run_job, archives in archives_by_run.items():
        from . import measured_jobs as custody, provider_fact_jobs
        _check(application, cancelled)
        _, _, observed, _ = custody._fact_parent(
            application, repo, run_job, provider_fact_jobs.CI_KIND, cancelled, read=True)
        custody.require_observed_archives(application, repo, observed, archives, cancelled)
    return result, _Proofs(tuple(frozen[k] for k in sorted(frozen)), tuple(bindings[k] for k in sorted(bindings)),
        canonical_json(selected).encode()), parents


def _base_load(application, kind, repo, base, cancelled, *, audit=False):
    module = _family(kind)
    if kind == 'verify_evidence':
        inputs, context, binding = module._load(application, repo, base, cancelled)
        from .evidence_assurance import prepare_verification
        domain = prepare_verification(inputs, context, cancelled=cancelled)
        facts = {}
        for role in ('scan', 'subject'):
            raw = inputs[role]['content']
            facts[role] = {'reference': {'profile': 'axiom-evidence-v1', 'id': base[role + '_evidence_id']},
                'sha256': hashlib.sha256(raw).hexdigest(), 'custody': context['acquisitions'][role]}
        parent = None
    elif kind == 'assess_measured':
        inputs, context, binding = module._load(application, repo, base, cancelled)
        from .measured_assurance import prepare_measured
        domain = prepare_measured(inputs, context, small_byte_budget=module._budget(application), cancelled=cancelled)
        facts = deepcopy(context['roles']); parent = None
    else:
        inputs, parent, context, binding = module._load(application, repo, base, cancelled, joined_parent=True)
        from .consolidated_assurance import prepare_consolidation
        domain = prepare_consolidation(inputs, parent, context, small_byte_budget=module._budget(application), cancelled=cancelled)
        facts = deepcopy(context['roles'])
    for role, value in facts.items():
        subject_role, subject_id, service = public.role_semantics(role, audit=audit)
        value.update(subject_role=subject_role, subject_id=subject_id, service=service)
    return inputs, parent, context, binding, domain, facts


def _standalone_facts(application, repo, payload, context, cancelled):
    from . import measured_jobs as custody, provider_fact_jobs
    run, _, observed, binding = custody._fact_parent(application, repo, payload['run_facts_job_id'], provider_fact_jobs.CI_KIND, cancelled, read=True)
    source, _, _, source_binding = custody._fact_parent(application, repo, payload['source_job_id'], provider_fact_jobs.SCM_KIND, cancelled, read=False)
    if source['result']['source_facts']['commit'] != payload['revision']: _fail('consumed_source_revision_mismatch')
    ci = observed['ci']
    for acquired in context['acquisitions'].values():
        if acquired is None: continue
        if any(acquired['ci'].get(k) != ci.get(k) for k in ('provider', 'instance', 'native_id', 'path', 'run_id', 'attempt', 'revision')):
            _fail('standalone_provider_context_mismatch')
    custody.require_observed_archives(application, repo, observed, context['acquisitions'].values(), cancelled)
    return observed, {'run': binding, 'source': source_binding}


def _inherited_material(application, repo, payload, view, cancelled):
    from .assurance_history_jobs import _read_retained
    parent = application.jobs.get(payload['measured_job_id'])
    if parent['kind'] != 'assess_measured' or parent['repository_id'] != repo or parent['state'] != 'succeeded':
        _fail('inherited_parent_invalid')
    result = parent['result']['assessment']; inner = result['measured_result']
    if parent['payload']['profile'] == public.MEASURED:
        entry = history.find_publication(view, parent['id'])
        if entry is None: _fail('inherited_parent_publication_required')
        raw, _ = _read_retained(application, repo, entry['payload']['context_reference'], 24 * 1024**2, cancelled)
        private = json.loads(raw)
        context = private['base_context']; facts = private['roles']; base_result = private['base_result']
        selectors = {name: parent['payload'][name] for name in ('proof_jobs', 'producer_context_jobs')}
    else:
        from . import measured_jobs
        base = {name: deepcopy(parent['payload'][name]) for name in measured_jobs.PUBLIC_FIELDS | measured_jobs.OPTIONAL_FIELDS if name in parent['payload']}
        _, context, binding = measured_jobs._load(application, repo, base, cancelled)
        if binding != parent['payload']['input_binding']: _fail('inherited_parent_input_changed')
        facts = deepcopy(context['roles']); base_result = result
        for role, value in facts.items():
            semantic, identifier, service = public.role_semantics(role, audit=False)
            value.update(subject_role=semantic, subject_id=identifier, service=service)
        selectors = {'proof_jobs': {}, 'producer_context_jobs': {}}
    return {'parent_job_id': parent['id'], 'parent_result_digest': digest(parent['result']),
        'parent_result': inner, 'base_result': base_result, 'context': context, 'facts': facts,
        'run_facts_job_id': parent['payload']['run_facts_job_id'], 'source_job_id': parent['payload']['source_job_id'],
        'selectors': deepcopy(selectors)}


def _effective_selectors(payload, inherited):
    value = deepcopy(payload)
    if inherited is not None:
        for name in ('proof_jobs', 'producer_context_jobs'):
            value[name] = {**value[name], **{'measured:' + role: identifier for role, identifier in inherited['selectors'][name].items()}}
    return value


def _material(application, kind, repo, payload, *, actor=None, cancelled=lambda: False):
    base, roles = _request(kind, payload)
    if application.jobs.store.schema_version != 4: _fail('schema4_required', 503)
    audit = AUDIT_ROLES[0] in payload['producer_context_jobs']
    inputs, parent, context, binding, domain, facts = _base_load(application, kind, repo, base, cancelled, audit=audit)
    fact_bindings = None
    if kind == 'verify_evidence': observed, fact_bindings = _standalone_facts(application, repo, payload, context, cancelled)
    elif kind == 'assess_measured': observed = context['confidence']['run']['observed_facts']
    else:
        measured_parent = application.jobs.get(payload['measured_job_id'])
        run_id = measured_parent['payload']['run_facts_job_id']
        from . import measured_jobs as custody, provider_fact_jobs
        _, _, observed, _ = custody._fact_parent(application, repo, run_id, provider_fact_jobs.CI_KIND, cancelled, read=True)
    view, capture = _view(application, repo, payload, cancelled)
    inherited = _inherited_material(application, repo, payload, view, cancelled) if kind == 'assess_consolidated' else None
    if inherited is not None:
        custody.require_observed_archives(application, repo, observed,
                                          (row['custody'] for row in inherited['facts'].values()), cancelled)
        for role, value in inherited['facts'].items():
            facts['measured:' + role] = {**deepcopy(value), 'inherited_role': role,
                'expected_run_facts_job_id': inherited['run_facts_job_id'], 'expected_source_job_id': inherited['source_job_id']}
    at = datetime.fromtimestamp(application.jobs.clock(), timezone.utc).isoformat()
    proofs, resolved, parents = _resolve_proofs(application, repo, _effective_selectors(payload, inherited), facts, cancelled, evaluated_at=at)
    from .assurance_proofs import _source_guard, _source_snapshot
    with _source_guard(): source_snapshot, source_digest = _source_snapshot(cancelled)
    join = {'version': 2, 'profile': PROFILES[kind], 'history_capture_job_id': payload['history_capture_job_id'],
        'legacy_frontier': capture['payload']['frontier_digest'], 'head_token': view.token,
        'proof_bindings': [json.loads(row) for row in resolved.bindings], 'proof_parents': parents,
        'source_digest': source_digest,
        'authority_resource': {key: value for key, value in json.loads(resolved.current_resource).items() if key != 'raw_utf8'},
        'standalone_fact_bindings': fact_bindings,
        'inherited_parent': None if inherited is None else {'job_id': inherited['parent_job_id'], 'result_digest': inherited['parent_result_digest']}}
    # Generic job payloads are public within the current repository. Retain
    # only a commitment here, never registry material or expected contexts.
    prepared = {**deepcopy(payload), 'input_binding': binding, 'domain_binding': domain, 'join_binding': digest(join)}
    return prepared, {'base': base, 'inputs': inputs, 'parent': parent, 'context': context, 'facts': facts,
        'observed': observed, 'view': view, 'capture': capture, 'at': at, 'proofs': proofs, 'resolved': resolved,
        'source_snapshot': source_snapshot, 'source_digest': source_digest, 'join': join, 'inherited': inherited}


def prepare(application, kind, repo, payload, *, actor=None):
    return _material(application, kind, repo, payload, actor=actor)[0]


def _technical(kind, result):
    if kind == 'verify_evidence':
        value = result['typed_result']
        return [{'id': 'vulnerability_scan', 'rating': 'findings' if value['observations']['finding_count'] else 'pass'},
                {'id': 'subject_integrity', 'rating': 'pass'}]
    key = 'measured_result' if kind == 'assess_measured' else 'consolidated_result'
    value = result[key]
    source = value['measured_assessment'] if kind == 'assess_measured' else value['technical_consolidation']
    allowed = {'pass', 'fail', 'not_tested', 'not_applicable', 'measured', 'partial', 'findings', 'gap', 'present', 'unknown'}
    return [{'id': row['control_id'], 'rating': row['assessment'] if row['assessment'] in allowed else 'unknown'} for row in source['controls']]


def _baseline(observed, baseline_run=None):
    from lib import container_typed_evidence as typed, evidence_trust
    from .assessments import _source_profile
    _, _, _, release = _source_profile('devsecops', 'released-l1')
    expected = release['baseline']['id']
    resolved = typed.resolve_baseline(observed['run'], {'reference_baseline': expected}, baseline_run=baseline_run)
    if not resolved.get('workflow_ref'):
        result = 'fail' if typed.baseline_reference_supplied(observed['run'], baseline_run) else 'not_evaluated'
        return result, {'profile': 'axiom-native-joined-baseline-v1', 'admitted_baseline': release,
            'workflow_resolution': resolved, 'result': result}
    row = evidence_trust._evaluate_baseline({'ref': resolved['workflow_ref'], 'sha': resolved['workflow_sha'],
        'evidence_refs': resolved['evidence_refs']}, expected)
    return row['result'], {'profile': 'axiom-native-joined-baseline-v1', 'admitted_baseline': release,
        'workflow_resolution': resolved, 'result': row['result']}


def _base_rows(kind, role, base_result, context, facts, baseline_result, at):
    from lib import evidence_trust
    if kind == 'verify_evidence': rows = base_result['typed_result']['trust']['checks']
    elif kind == 'assess_measured':
        from .measured_assurance import _checks
        rows = list(_checks(context).values())
        if role.startswith('image-') and role.rsplit('/', 1)[-1] in ('vulnerabilities.json', 'sbom.cyclonedx.json'):
            evidence_type = 'vulnerability_scan' if role.endswith('/vulnerabilities.json') else 'sbom'
            typed = base_result['measured_result']['container_evidence']['typed'].get(evidence_type)
            if typed is not None: rows = typed['trust']['checks']
    else:
        rows = [{'id': name, 'result': 'pass' if name in ('subject_identity_complete', 'content_digest_verified') else 'not_evaluated'}
                for name in evidence_trust.CHECK_IDS]
    result = {row['id']: row['result'] for row in rows if row['id'] in evidence_trust.CHECK_IDS}
    for key in ('subject_identity_complete', 'content_digest_verified'): result[key] = 'pass'
    if result['baseline_ref_resolved'] != 'fail': result['baseline_ref_resolved'] = baseline_result
    if kind == 'assess_measured' and role.startswith('image-'):
        measured = base_result['measured_result']; full = measured['coverage']['full_container_branch_executed']
        member = role.rsplit('/', 1)[-1]
        if member in ('vulnerabilities.json', 'sbom.cyclonedx.json'):
            evidence_type = 'vulnerability_scan' if member == 'vulnerabilities.json' else 'sbom'
            typed = measured['container_evidence']['typed'].get(evidence_type)
            if typed is not None:
                policy_id = 'freshness-vulnerability-scan-24h' if evidence_type == 'vulnerability_scan' else 'freshness-sbom-subject-bound'
                policy = evidence_trust.load_freshness_policy(ROOT / 'model/evidence/evidence-freshness-policies.yaml', policy_id)
                fresh = evidence_trust.evaluate_freshness(policy, produced_at=typed.get('produced_at'), evaluated_at=at,
                    subject_bound=True if evidence_type == 'sbom' and full else None)
                if result['freshness_evaluated'] != 'fail': result['freshness_evaluated'] = fresh['result']
        elif member == 'image.tar' and full:
            policy = evidence_trust.load_freshness_policy(ROOT / 'model/evidence/evidence-freshness-policies.yaml', 'freshness-artifact-subject-bound')
            fresh = evidence_trust.evaluate_freshness(policy, produced_at=None, evaluated_at=at, subject_bound=True)
            if result['freshness_evaluated'] != 'fail': result['freshness_evaluated'] = fresh['result']
    custody = facts.get('custody')
    if type(custody) is dict:
        if custody.get('origin') == 'scm_source_acquisition':
            recorded = bool(custody.get('source_facts', {}).get('git_blob_sha1'))
        else:
            recorded = (type(custody.get('archive_sha256')) is str and custody['archive_sha256'].startswith('sha256:')
                and type(custody.get('member')) is str and bool(custody['member'])
                and type(custody.get('ci', {}).get('reference')) is str)
        if recorded and result['custody_recorded'] != 'fail': result['custody_recorded'] = 'pass'
    if kind == 'assess_measured' and role.startswith('repository/'):
        # SCM capture supplies no producer CI job. The original source itself
        # does not acquire scan/build execution provenance by proximity.
        for name in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run'):
            if result[name] != 'fail': result[name] = 'not_evaluated'
    return result


def _replay_claim(role, facts, resolved_proofs):
    from .assurance_join_mapping import ResolvedProof
    producer = next((p for _, p in resolved_proofs if p.producer_record is not None), None)
    custody = facts.get('custody'); gaps = []
    if producer is not None:
        record = producer.producer_record; context = record.context
        good = record.admissible and producer.current_policy is not None and producer.current_policy.eligible
        ci = {'path': context.repository_path, 'revision': context.tested_revision, 'run_id': context.run_id,
            'attempt': context.run_attempt}
        workflow, name, archive = context.workflow_id, context.artifact_name, context.artifact_sha256
    else:
        good = False
        ci = custody.get('ci', {}) if type(custody) is dict else {}
        workflow = None; name = custody.get('artifact', {}).get('name') if type(custody) is dict else None
        archive = custody.get('archive_sha256', '').removeprefix('sha256:') if type(custody) is dict else None
        gaps.append('independent_producer_context_unavailable')
    # Complete server-resolved expected identity remains diagnostic history
    # even when signature/current issuer policy fails. Eligibility is separate.
    # Only genuinely missing context creates a coverage gap.
    source = {'repository_id': ci.get('path'), 'commit_id': ci.get('revision'), 'workflow_name': workflow,
        'run_id': ci.get('run_id'), 'run_attempt': ci.get('attempt'), 'artifact_name': name}
    if archive: source['artifact_digest'] = archive
    subject_role = facts['subject_role']
    evidence_type = {'vulnerability_scan_report': 'vulnerability_scan', 'sbom_document': 'sbom'}.get(subject_role, 'artifact')
    claim = {'domain': 'container_typed' if facts['service'] is not None else 'generic',
        'origin_reference': 'original:' + facts['reference']['profile'] + ':' + facts['reference']['id'],
        'context_status': 'verified' if good else 'recorded' if producer is not None else 'incomplete', 'reserve_eligible': False, 'gaps': sorted(set(gaps)),
        'trust': {'model_id': 'evidence-trust-model-v1', 'capture': {'evidence_type': evidence_type, 'source': source,
            'subjects': [{'id': facts['subject_id'], 'algorithm': 'sha256', 'digest': facts['sha256']}]}}}
    return history._claim(claim)


def _compose_v1(application, kind, payload, base_result, context, facts, observed, proofs, view, capture, at,
             *, recorded_base=None, recorded_baseline=None, model=None, check=None, inherited=None):
    from . import assurance_join_mapping as mapping
    if model is None: model = yaml.safe_load((ROOT / 'model/evidence/evidence-trust-model.yaml').read_bytes())
    baseline_result, baseline = (_baseline(observed, context.get('baseline_run')) if recorded_baseline is None else
        (recorded_baseline['result'], recorded_baseline))
    decisions = {}; claims = {}; composed = {}; custody_records = []; observed_base = {}
    corpus = history.replay_corpus(view, check=check)
    for role, value in sorted(facts.items()):
        provided = proofs.get(role, ())
        original = value['reference']['profile'] + ':' + value['reference']['id']
        if recorded_base is not None: base_checks = recorded_base[role]
        elif role.startswith('measured:'):
            if inherited is None or value.get('inherited_role') != role[len('measured:'):]: _fail('inherited_role_invalid', 503)
            base_checks = _base_rows('assess_measured', value['inherited_role'], inherited['base_result'], inherited['context'], value, baseline_result, at)
        else: base_checks = _base_rows(kind, role, base_result, context, value, baseline_result, at)
        if set(base_checks) != set(mapping.CHECK_IDS) or any(v not in mapping.RESULTS for v in base_checks.values()):
            _fail('historical_base_checks_invalid', 503)
        observed_base[role] = base_checks
        checks = tuple(mapping.BoundCheck(name, base_checks[name], (original,) if base_checks[name] == 'pass' else (),
            'independent_base_check') for name in mapping.CHECK_IDS)
        context_reference = next((p.producer_record.context.context_reference for _, p in provided if p.producer_record is not None), None)
        resolved = mapping.ResolvedRole(role, value['subject_id'], value['sha256'], original, checks, value['subject_role'], context_reference)
        claim = _replay_claim(role, value, provided); decision = history.assess_replay(claim, view, payload['history_capture_job_id'], corpus=corpus, check=check)
        replay = mapping.ResolvedReplay(mapping.BoundCheck('replay_key_unique', decision['check']['result'],
            (capture['id'],) if decision['check']['result'] == 'pass' else (), 'joined_replay'),
            not decision['coverage_gaps'], capture['id'])
        composed[role] = mapping.compose_role(resolved, proofs=tuple(p for _, p in provided), replay=replay, model=model)
        claim['reserve_eligible'] = composed[role].effective_level == 'attested'
        decision['reservation_eligible'] = claim['reserve_eligible'] and decision['check']['result'] == 'pass'
        claims[role], decisions[role] = claim, decision
        custody_records.append({'profile': 'axiom-native-joined-custody-v1', 'role': role, 'original_reference': value['reference'],
            'source_binding': value.get('custody'), 'collector': 'native-assurance-joined-v1', 'normalized_at': at,
            'normalized_digest': digest({'role': role, 'original': value['reference'], 'sha256': value['sha256'], 'base_result': digest(base_result)})})
    aggregate = mapping.compose_evidence(tuple(composed.values()), required_roles=tuple(composed), model=model)
    safe_roles = []
    for role, value in composed.items():
        diagnostic = mapping.to_dict(value); supplied = proofs.get(role, ())
        producer_ids = {p.proof_id for _, p in supplied if p.producer_record is not None}
        def projected(row, current=False):
            # Private diagnostic IDs include proof IDs. Public IDs are exact
            # finite semantic slots, and all supplied contributions are kept.
            proof_id, _, name = row['id'].partition(':')
            prefix = 'current.' if current else 'producer.' if proof_id in producer_ids else 'legacy.'
            return {'id': prefix + name, 'result': row['result'],
                'reason_code': 'current_producer_policy' if current else 'recorded_producer_check' if proof_id in producer_ids else 'recorded_legacy_check'}
        decision = history.public_decision(decisions[role])
        safe_roles.append({'role': role, 'proof_job_ids': [identifier for identifier, _ in supplied], 'proof_ids': list(value.proof_ids),
            'recorded_checks': [projected(row) for row in diagnostic['recorded_checks']],
            'current_policy_checks': [projected(row, True) for row in diagnostic['current_checks']],
            'effective_level': value.effective_level, 'replay': decision})
    linked = {'profile': public.LINKED, 'history': history.public_reference(capture), 'technical_summary': _technical(kind, base_result),
        'evidence_trust': aggregate.effective_level, 'roles': safe_roles,
        'authority': {key: False for key in ('governance_acceptance', 'blocking_authorized', 'production_approval', 'freshness_renewed')}}
    return linked, composed, claims, decisions, {'baseline': baseline, 'custody': custody_records, 'base_checks': observed_base,
        'role_assurance': {role: mapping.to_dict(value) for role, value in composed.items()}}


def _supporting_records(application, facts, proofs, observed, payload, inherited, *, check, repository_id):
    """Use actual already-closed archive members and immutable source parents.

    Family _load authenticated exact ZIP/body/receipt and captured job members;
    proof _lookup/_historical authenticated real producer rows and witnesses.
    No statement may choose its own expected source/archive/native context.
    """
    from . import assurance_archive_support as archive
    selected = {}; unavailable = {}
    repository = observed['repository']; workflow = observed.get('run', {}).get('path')
    for role, value in facts.items():
        raw_role = role.removeprefix('measured:')
        try: required = archive.required_primary_roles(raw_role)
        except RuntimeFault: continue
        history.checkpoint(check)
        custody = value.get('custody', {}); ci = custody.get('ci', {}); artifact = custody.get('artifact', {})
        if not workflow or not custody.get('archive_reference') or not custody.get('member'):
            unavailable[role] = 'independent_archive_context_unavailable'; continue
        source_id = inherited['source_job_id'] if role.startswith('measured:') else payload.get('source_job_id')
        if source_id is None:
            unavailable[role] = 'independent_consumed_source_unavailable'; continue
        source_parent = application.jobs.get(source_id)
        if source_parent['kind'] != 'capture_scm_source' or source_parent['repository_id'] != repository_id or source_parent['state'] != 'succeeded':
            _fail('supporting_source_parent_invalid', 503)
        consumed = source_parent['result']['source_facts']['commit']
        # All values below are actual original/facts/SCM fields, not copied
        # from a producer assertion. Source/job identity was separately bound.
        expected = archive.ArchiveContext(source_parent['repository_id'], repository['provider'], repository['instance'],
            repository['native_id'], repository['path'], ci['provider'], ci['instance'], workflow,
            ci['run_id'], ci['attempt'], ci['revision'], consumed, 'git_commit', artifact['id'], artifact['name'],
            custody['archive_sha256'].removeprefix('sha256:'))
        own = value['reference']['profile'] + ':' + value['reference']['id']
        reference = custody['archive_reference']; archive_ref = reference['profile'] + ':' + reference['id']
        member = archive.MemberFacts(raw_role, custody['member'], archive._subject(raw_role.split('/', 1)[0].removeprefix('image-'), custody['member']),
            value['sha256'], own, archive_ref, expected, digest(value))
        prefix = 'measured:' if role.startswith('measured:') else ''
        primaries = []
        for required_role in required:
            primary_role = prefix + required_role
            for job_id, proof in proofs.get(primary_role, ()):
                if proof.producer_record is not None:
                    primary_facts = facts[primary_role]
                    if (primary_facts['custody']['archive_reference'] != reference
                            or primary_facts['custody']['archive_sha256'] != custody['archive_sha256']):
                        _fail('supporting_primary_archive_mismatch', 503)
                    primaries.append(archive.PrimaryProof(required_role, job_id, proof.proof_id, proof.producer_record, proof.current_policy))
        selected[role] = archive.bind_member(member, primaries=tuple(primaries), check=check)
    return selected, unavailable


def _compose_v3(application, kind, payload, base_result, context, facts, observed, proofs, view, capture, at,
                *, recorded_base=None, recorded_baseline=None, model=None, check=None, inherited=None, native_job=None):
    from . import assurance_join_mapping as mapping, assurance_replay_groups as grouped
    from . import assurance_archive_support as archive
    if native_job is None: _fail('native_job_context_required', 503)
    if model is None: model = yaml.safe_load((ROOT / 'model/evidence/evidence-trust-model.yaml').read_bytes())
    baseline_result, baseline = (_baseline(observed, context.get('baseline_run')) if recorded_baseline is None else
        (recorded_baseline['result'], recorded_baseline))
    claims, membership, raw_groups, raw_gaps = grouped.groups_for_result(native_job, base_result, facts, provider_original=observed, check=check)
    all_members = set().union(*(set(row) for row in membership.values())) if membership else set()
    composites, input_members, composite_descriptors, scoped_gaps = {}, {}, {}, []
    extra = {role: value for role, value in facts.items() if role not in all_members and not role.startswith('measured:')}
    if extra:
        source_id = payload.get('source_job_id')
        if source_id is None and kind == 'assess_consolidated':
            # Consolidation target is the separately captured SCM compose
            # original; it does not acquire a staging provider CI identity.
            scm = next((v['custody'].get('source_facts') for v in extra.values() if v['custody'].get('origin') == 'scm_source_acquisition'), None)
            revision = scm['commit'] if scm is not None else None
        else:
            revision = application.jobs.get(source_id)['result']['source_facts']['commit'] if source_id else None
        if revision is None: _fail('consumed_input_revision_unavailable', 503)
        claim, descriptor = grouped.composite(native_job, extra, revision=revision)
        ref = claim['group_reference']; composites[ref] = claim; input_members[ref] = tuple(sorted(extra)); composite_descriptors[ref] = descriptor.decode()
        scoped_gaps.append(grouped.scoped_gap('native_composite_inputs', ref, 'no_supported_v1_execution_group'))
    if inherited is not None:
        extra_parent = {r: v for r, v in inherited['facts'].items() if 'measured:' + r not in all_members}
        if extra_parent:
            parent_job = application.jobs.get(inherited['parent_job_id'])
            parent_context = {key: parent_job[key] for key in ('id', 'kind', 'repository_id', 'attempt')}
            revision = application.jobs.get(inherited['source_job_id'])['result']['source_facts']['commit']
            claim, descriptor = grouped.composite(parent_context, extra_parent, revision=revision)
            ref = claim['group_reference']; composites[ref] = claim; input_members[ref] = tuple('measured:' + r for r in sorted(extra_parent)); composite_descriptors[ref] = descriptor.decode()
            scoped_gaps.append(grouped.scoped_gap('native_composite_inputs', ref, 'no_supported_v1_execution_group'))
    claims.update(composites)
    if len(claims) > 4: _fail('replay_group_limit', 413)
    corpus = history.replay_corpus(view, check=check)
    decisions = {ref: history.assess_replay(claim, view, payload['history_capture_job_id'], corpus=corpus, check=check) for ref, claim in claims.items()}
    support, unsupported_support = _supporting_records(application, facts, proofs, observed, payload, inherited, check=check, repository_id=native_job['repository_id'])
    composed, observed_base, custody_records, safe_roles = {}, {}, [], []
    for role, value in sorted(facts.items()):
        history.checkpoint(check)
        supplied = proofs.get(role, ())
        own = value['reference']['profile'] + ':' + value['reference']['id']
        if recorded_base is not None: base_checks = recorded_base[role]
        elif role.startswith('measured:'):
            base_checks = _base_rows('assess_measured', value['inherited_role'], inherited['base_result'], inherited['context'], value, baseline_result, at)
        else: base_checks = _base_rows(kind, role, base_result, context, value, baseline_result, at)
        record = support.get(role)
        if record is not None and recorded_base is None:
            # Actual immutable archive/member closure establishes the explicit
            # artifact-subject binding; this is not authenticated signing time
            # or a claim that execution logs establish scan/build freshness.
            if base_checks['freshness_evaluated'] != 'fail':
                from lib import evidence_trust
                policy = evidence_trust.load_freshness_policy(ROOT / 'model/evidence/evidence-freshness-policies.yaml', 'freshness-artifact-subject-bound')
                base_checks['freshness_evaluated'] = evidence_trust.evaluate_freshness(policy, produced_at=None, evaluated_at=at, subject_bound=True)['result']
        if set(base_checks) != set(mapping.CHECK_IDS) or any(v not in mapping.RESULTS for v in base_checks.values()): _fail('historical_base_checks_invalid', 503)
        observed_base[role] = base_checks
        checks = tuple(mapping.BoundCheck(name, base_checks[name], (own,) if base_checks[name] == 'pass' else (), 'independent_base_check') for name in mapping.CHECK_IDS)
        ci_refs = tuple(sorted(ref for ref, members in membership.items() if role in members))
        input_refs = tuple(sorted(ref for ref, members in input_members.items() if role in members))
        result = 'fail' if base_checks['replay_key_unique'] == 'fail' else mapping._and([decisions[ref]['check']['result'] for ref in ci_refs])
        replay = mapping.ResolvedReplay(mapping.BoundCheck('replay_key_unique', result, (capture['id'],) if result == 'pass' else (), 'joined_replay'),
            bool(ci_refs) and all(not decisions[ref]['coverage_gaps'] for ref in ci_refs), capture['id'])
        # Preserve the signed semantic namespace separately from the unchanged
        # raw V1 aggregate member identity supplied by authenticated support.
        subject = value['subject_id']
        context_reference = next((p.producer_record.context.context_reference for _, p in supplied if p.producer_record is not None), None)
        resolved = mapping.ResolvedRole(role, subject, value['sha256'], own, checks, value['subject_role'], context_reference,
            record.member.subject_id if record is not None else None)
        composed[role] = mapping.compose_role(resolved, proofs=tuple(p for _, p in supplied), replay=replay, model=model, supporting=record)
        diagnostics = []
        for job_id, proof in supplied:
            producer = proof.producer_record
            diagnostics.append({'job_id': job_id, 'proof_id': proof.proof_id, 'scope': 'direct_subject' if producer else 'legacy_statement_only',
                'recorded_checks': [{'id': ('producer.' if producer else 'legacy.') + c.id, 'result': c.result, 'reason_code': 'recorded_producer_check' if producer else 'recorded_legacy_check'} for c in proof.recorded_checks],
                'current_policy_checks': [] if proof.current_policy is None else [{'id': 'current.' + c.id, 'result': c.result, 'reason_code': 'current_producer_policy'} for c in proof.current_policy.checks]})
        if record is not None:
            for proof in record.proofs:
                diagnostics.append({'job_id': proof.job_id, 'proof_id': proof.proof_id, 'scope': 'hash_transitive_archive_member',
                    'recorded_checks': [{'id': 'producer.' + c.id, 'result': c.result, 'reason_code': 'recorded_producer_check'} for c in proof.record.checks],
                    'current_policy_checks': [] if proof.current_policy is None else [{'id': 'current.' + c.id, 'result': c.result, 'reason_code': 'current_producer_policy'} for c in proof.current_policy.checks]})
        if len(diagnostics) > 4: _fail('role_proof_limit', 413)
        value_composed = composed[role]
        safe_roles.append({'role': role, 'proof_job_ids': [d['job_id'] for d in diagnostics], 'proof_ids': [d['proof_id'] for d in diagnostics],
            'proof_diagnostics': diagnostics, 'model_checks': [{'id': c.id, 'result': c.result, 'reason_code': 'joined_model_check'} for c in value_composed.checks],
            'effective_level': value_composed.effective_level,
            'replay': {'check': {'id': 'replay_key_unique', 'result': result, 'reason_code': {'pass': 'ci_groups_no_conflict', 'fail': 'ci_groups_conflict', 'not_evaluated': 'ci_groups_incomplete'}[result]}, 'base_check_result': base_checks['replay_key_unique'], 'ci_group_references': list(ci_refs)},
            'input_group_references': list(input_refs)})
        custody_records.append({'profile': 'axiom-native-joined-custody-v1', 'role': role, 'original_reference': value['reference'],
            'source_binding': value.get('custody'), 'collector': 'native-assurance-joined-v1', 'normalized_at': at,
            'normalized_digest': digest({'role': role, 'original': value['reference'], 'sha256': value['sha256'], 'base_result': digest(base_result)})})
    for ref, members in membership.items():
        eligible = bool(members) and all(composed[r].effective_level == 'attested' for r in members) and decisions[ref]['check']['result'] == 'pass' and not decisions[ref]['coverage_gaps']
        claims[ref]['reserve_eligible'] = eligible
        if eligible: claims[ref]['context_status'] = 'verified'
        decisions[ref]['reservation_eligible'] = eligible
    public_groups = []
    for ref in sorted(claims):
        claim = claims[ref]; decision = history.public_decision(decisions[ref])
        if claim['category'] == 'native_composite_inputs': decision['kernel_v1_input_set_check'] = decision.pop('raw_v1_check')
        public_groups.append({'reference': ref, 'category': claim['category'], 'scope_profile': claim['profile'], 'decision': decision})
    aggregate = mapping.compose_evidence(tuple(composed.values()), required_roles=tuple(composed), model=model)
    linked = {'profile': grouped.LINKED, 'history': history.public_reference(capture), 'technical_summary': _technical(kind, base_result),
        'evidence_trust': aggregate.effective_level, 'roles': safe_roles, 'replay_groups': public_groups,
        'coverage': {'native_input_inventory_complete': True,
            'typed_v1_groups_complete': bool(membership) and all(not c['gaps'] for ref, c in claims.items() if ref in membership),
            'ci_execution_complete': bool(membership) and all_members == set(facts) and all(not c['gaps'] for ref, c in claims.items() if ref in membership)},
        'authority': {key: False for key in ('governance_acceptance', 'blocking_authorized', 'production_approval', 'freshness_renewed')}}
    if len(canonical_json(linked).encode()) > 512 * 1024: _fail('linked_byte_limit', 413)
    return linked, composed, claims, decisions, {'baseline': baseline, 'custody': custody_records, 'base_checks': observed_base,
        'role_assurance': {role: mapping.to_dict(value) for role, value in composed.items()}, 'replay_protocol': grouped.PROTOCOL,
        'native_job': {key: native_job[key] for key in ('id', 'kind', 'repository_id', 'attempt')},
        'original_ci_groups': [json.loads(raw) for raw in raw_groups], 'original_ci_gaps': [json.loads(raw) for raw in raw_gaps],
        'group_members': {ref: list(row) for ref, row in membership.items()}, 'composite_descriptors': composite_descriptors,
        'supporting_records': {r: archive.to_dict(v) for r, v in support.items()}, 'supporting_unavailable': unsupported_support, 'scoped_gaps': scoped_gaps}


def _compose(*args, replay_protocol='axiom-native-joined-replay-groups-v3', native_job=None, **kwargs):
    if replay_protocol == 'axiom-native-joined-replay-v1': return _compose_v1(*args, **kwargs)
    if replay_protocol != 'axiom-native-joined-replay-groups-v3': _fail('replay_protocol_invalid', 503)
    return _compose_v3(*args, native_job=native_job, **kwargs)


def _technical_core(kind, material, payload, cancelled):
    if kind == 'verify_evidence':
        from .evidence_assurance import verify
        return verify(material['inputs'], material['context'], expected_binding=payload['domain_binding'],
            verified_at=material['at'], cancelled=cancelled)
    if kind == 'assess_measured':
        from .measured_assurance import assess_measured
        if AUDIT_ROLES[0] in payload['producer_context_jobs']:
            from .assurance_proofs import audit_result, MAX_AUDIT
            outcomes = []
            for role in AUDIT_ROLES:
                with material['inputs'][role].open_reader() as stream:
                    raw = stream.read(MAX_AUDIT + 1)
                facts = material['facts'][role]
                if hashlib.sha256(raw).hexdigest() != facts['sha256']:
                    _fail('audit_original_mismatch')
                outcomes.append(audit_result(facts['subject_role'], raw))
            if outcomes[0] != outcomes[1]:
                _fail('audit_result_mismatch')
        return assess_measured(material['inputs'], material['context'], expected_binding=payload['domain_binding'],
            verified_at=material['at'], small_byte_budget=material['budget'], cancelled=cancelled)
    from .consolidated_assurance import assess_consolidation
    return assess_consolidation(material['inputs'], material['parent'], material['context'], expected_binding=payload['domain_binding'],
        verified_at=material['at'], small_byte_budget=material['budget'], cancelled=cancelled)


def _joined_body(kind, base_result, linked, roles, *, model=None, inherited=None):
    from . import assurance_join_mapping as mapping
    result = deepcopy(base_result)
    key = {'verify_evidence': 'typed_result', 'assess_measured': 'measured_result', 'assess_consolidated': 'consolidated_result'}[kind]
    inner = result[key]; inner['base_result'] = deepcopy(inner)
    inner['profile'] = PROFILES[kind]; inner['linked_assurance'] = linked
    if inherited is not None: inner['measured_result'] = deepcopy(inherited['parent_result'])
    if model is None: model = yaml.safe_load((ROOT / 'model/evidence/evidence-trust-model.yaml').read_bytes())
    aggregate = mapping.compose_evidence(tuple(roles.values()), required_roles=tuple(roles), model=model)
    if kind == 'verify_evidence':
        inner['trust'] = {**inner['trust'], 'effective_level': aggregate.effective_level,
            'checks': [{'id': row.id, 'result': row.result, 'evidence_refs': list(row.evidence_refs), 'reason_code': row.reason_code} for row in aggregate.checks],
            'producer_provenance': 'independently_joined_recorded_proofs'}
        result['evidence_trust'] = aggregate.effective_level
    else:
        inner['control_assurance'] = _control_rows(kind, inner['base_result'], roles, model)
    # Original dimensions remain in base_result. The joined view changes only
    # signals actually established by these independent ports.
    old_unknowns = list(inner.get('scope_unknowns', []))
    resolved = {name: all(next(c.result for c in value.checks if c.id == name) == 'pass' for value in roles.values()) for name in mapping.CHECK_IDS}
    resolved_names = {'replay_not_evaluated': resolved['replay_key_unique'],
        'attestation_not_evaluated': all(resolved[k] for k in mapping.CHECK_IDS[9:]),
        'producer_identity_unverified': resolved['attestation_issuer_trusted'],
        'governance_baseline_not_verified': resolved['baseline_ref_resolved'],
        'full_timed_normalized_custody_not_evaluated': resolved['custody_recorded']}
    inner['scope_unknowns'] = [name for name in old_unknowns if not resolved_names.get(name, False)]
    if kind == 'verify_evidence':
        inner['findings'] = [row for row in inner['findings'] if row.get('code') != 'verification_scope_unknown'] + [
            {'code': 'verification_scope_unknown', 'scope': name} for name in inner['scope_unknowns']]
    inner['result_digest'] = digest({k: v for k, v in inner.items() if k != 'result_digest'})
    return result


def _control_rows(kind, base, roles, model):
    """The unchanged shared coverage core ANDs every explicit contribution."""
    from lib import control_evidence_assurance as shared
    from . import assurance_join_mapping as mapping
    original = {row['control_id']: row for row in base['control_assurance']['controls']}
    def present(profile, control, assessment, typed, at):
        item = deepcopy(next(row for row in original[control['control_id']]['evidence'] if row['status'] == 'present'))
        names = []
        for reference in control['evidence_refs']:
            name = reference
            if kind == 'assess_consolidated' and reference.startswith('staging:'): name = reference[len('staging:'):]
            if name not in roles:
                item.update(effective_level='unverified', provenance='not_evaluated', replay='not_evaluated', custody='not_evaluated', attestation='not_evaluated')
                return item
            names.append(name)
        # Keep the six measured references intact. An opted-in audit also
        # depends on the independently verified execution for every Trust check.
        for prefix in ('', 'measured:'):
            report, execution = (prefix + role for role in AUDIT_ROLES)
            if report in names and roles[report].context_reference is not None:
                if execution not in roles or roles[execution].context_reference is None:
                    _fail('audit_pair_required')
                if execution not in names:
                    names.append(execution)
        subset = tuple(roles[name] for name in names)
        joined = mapping.compose_evidence(subset, required_roles=tuple(names), model=model)
        checks = {row.id: row.result for row in joined.checks}
        and_values = lambda values: 'fail' if 'fail' in values else 'pass' if values and all(v == 'pass' for v in values) else 'not_evaluated'
        item.update(effective_level=joined.effective_level, replay=checks['replay_key_unique'], custody=checks['custody_recorded'],
            provenance=and_values([checks[k] for k in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run')]),
            attestation=and_values([checks[k] for k in mapping.CHECK_IDS[9:]]))
        return item
    if kind == 'assess_measured':
        core = shared.build_assurance_core(base['measured_assessment'], [], verified_at=base['verified_at'], present_item_factory=present)
    else:
        core = shared.build_consolidated_assurance_core(base['technical_consolidation'], [], verified_at=base['verified_at'], present_item_factory=present)
    return {**deepcopy(base['control_assurance']), **core}


def _private_context(kind, material, base_result, facts, role_context, composed, claims, decisions):
    from . import producer_context as producer
    return {'profile': 'axiom-native-joined-assurance-context-v1', 'kind': kind, 'recorded_at': material['at'],
        'source_snapshot': material['source_snapshot'], 'source_digest': material['source_digest'],
        'join_commitment': material['join'], 'base_result_digest': digest(base_result), 'base_result': base_result,
        'base_context': material['context'], 'observed_facts': material['observed'], 'roles': facts, 'inherited': material['inherited'],
        'independent_base': role_context, 'claims': claims, 'decisions': decisions,
        'current_authority': json.loads(material['resolved'].current_resource),
        'proofs': {role: [{'job_id': job_id, 'proof_id': value.proof_id,
            'producer_record': None if value.producer_record is None else producer.to_dict(value.producer_record),
            'current_policy': None if value.current_policy is None else producer.to_dict(value.current_policy)} for job_id, value in values]
            for role, values in material['proofs'].items()},
        'proof_documents': [json.loads(row) for row in material['resolved'].values]}


def _cipher_hash(session, expression):
    if session.dialect == 'postgresql': return "encode(sha512(convert_to(" + expression + ", 'UTF8')), 'hex')"
    session.connection.create_function('axiom_join_sha512', 1, lambda value: None if value is None else hashlib.sha512(value.encode()).hexdigest(), deterministic=True)
    return 'axiom_join_sha512(' + expression + ')'


def _proof_guard(application, session, material):
    # Only small hash projections cross the driver while holding the live fence.
    # Original bodies, signatures, source trees and policy IO happened earlier.
    from .assurance_proofs import _witness
    for raw, binding in zip(material['resolved'].values, material['resolved'].bindings):
        value = json.loads(raw); expected = json.loads(binding)
        row = session.execute('SELECT id,repository_id,request_digest,' + _cipher_hash(session, 'document') +
            ' AS body_digest FROM axiom_runtime_assurance_proofs WHERE id=?', (value['id'],)).fetchone()
        if (row is None or row['repository_id'] != value['repository_id'] or row['request_digest'] != value['request_digest']
                or row['body_digest'] != expected['document_sha512']): _fail('proof_changed_before_publication')
        _witness(application, session, value)


def execute(application, job, cancelled):
    from .assurance_history_jobs import _retain, _read_retained
    from .assurance_proofs import _source_guard, _source_snapshot
    payload = job['payload']; kind = job['kind']; repo = job['repository_id']
    _request(kind, payload, prepared=True); _check(application, cancelled)
    # A retained publication is the original completed decision even when a
    # worker died before generic finish. It does not get a new verification time.
    view, _ = _view(application, repo, payload, cancelled, live=False)
    existing = history.find_publication(view, job['id'])
    if existing is not None:
        raw, _ = _read_retained(application, repo, existing['payload']['result_reference'], 24 * 1024**2, cancelled)
        return {**json.loads(raw), 'assurance_history': history.public_reference(existing)}
    public_payload = {key: deepcopy(value) for key, value in payload.items() if key not in PREPARED}
    with _source_guard():
        prepared, material = _material(application, kind, repo, public_payload, actor=job['actor'], cancelled=cancelled)
        if any(prepared[key] != payload[key] for key in PREPARED): _fail('prepared_binding_changed')
        material['budget'] = _family(kind)._budget(application) if kind != 'verify_evidence' else None
        base_result = _technical_core(kind, material, payload, cancelled)
        linked, composed, claims, decisions, independent = _compose(application, kind, payload, base_result,
            material['context'], material['facts'], material['observed'], material['proofs'], material['view'], material['capture'], material['at'], check=cancelled, inherited=material['inherited'], native_job=job)
        body = _joined_body(kind, base_result, linked, composed, inherited=material['inherited'])
        private = _private_context(kind, material, base_result, material['facts'], independent, composed, claims, decisions)
        _, after = _source_snapshot(cancelled)
        if after != material['source_digest']: _fail('source_changed')
    _check(application, cancelled)
    if application.authorize is not None: application.authorize(job)
    field = 'verification' if kind == 'verify_evidence' else 'assessment'
    metadata = {'origin': linked['profile'], 'profile': PROFILES[kind], 'source_job_id': job['id'],
        'input_binding': payload['input_binding'], 'join_binding': payload['join_binding']}
    # Body custody precedes the small SQL fence. An orphan receipt is never
    # an accepted result: admission requires the atomic history/job witness.
    receipt = application.evidence.put(repo, canonical_json(body).encode(), metadata)
    r0 = {field: body, field + '_evidence_id': receipt['id'], field + '_content_digest': receipt['content_digest'],
        'derivation_authorized': False, 'blocking_authorized': False}
    result_reference = _retain(application, job, canonical_json(r0).encode(), 'joined-result',
        {'origin': linked['profile'], 'profile': PROFILES[kind], 'capture_job_id': job['id'], 'member': 'result'}, cancelled)
    context_reference = _retain(application, job, canonical_json(private).encode(), 'joined-context',
        {'origin': linked['profile'], 'profile': PROFILES[kind], 'capture_job_id': job['id'], 'member': 'context'}, cancelled)
    ordered = tuple(sorted(claims))
    compact = [{'role': role, 'check': {'id': 'replay_key_unique', 'result': decisions[role]['check']['result']},
        'outcome': decisions[role]['outcome'], 'decision_digest': digest(decisions[role])} for role in ordered]
    entry_payload = {'history_capture_job_id': payload['history_capture_job_id'],
        'legacy_frontier': material['capture']['payload']['frontier_digest'], 'semantic_result_digest': digest(r0),
        'result_reference': result_reference, 'context_reference': context_reference,
        'decision_id': history.decision_id(job, material['view']), 'claims': [claims[role] for role in ordered], 'decisions': compact,
        'accepted_claim': bool([r for r in ordered if claims[r]['category'] == 'ci_v1_aggregate']) and all(claims[r]['reserve_eligible'] and decisions[r]['check']['result'] == 'pass' for r in ordered if claims[r]['category'] == 'ci_v1_aggregate'),
        'gaps': [*sorted({gap for claim in claims.values() for gap in claim['gaps']}), *independent['scoped_gaps']],
        'proof_bindings': [{key: value for key, value in json.loads(row).items() if key != 'document_sha512'} for row in material['resolved'].bindings],
        'replay_protocol': 'axiom-native-joined-replay-groups-v3'}
    # Recheck observed configuration/resource/source bytes after body custody,
    # before the small SQL fence. The retained policy is an evaluation-time
    # snapshot, never a claim of linearizable control of external policy files.
    with _source_guard():
        _, final_source = _source_snapshot(cancelled)
        if final_source != material['source_digest']: _fail('source_changed')
        if _effective_selectors(payload, material['inherited'])['producer_context_jobs']:
            selected, _ = _current_authority(application, material['at'])
            if canonical_json(selected).encode() != material['resolved'].current_resource:
                _fail('current_authority_changed_before_publication')
        declared = {row['source_id']: row['revision'] for row in application.operator_configuration().get('assurance_history', {}).get('sources', [])}
        bound = {row['source_id']: row['revision'] for row in json.loads(material['view'].head)['legacy_sources']}
        if declared != bound: _fail('declared_legacy_sources_changed')
        entry = history.publish(application, job, cancelled, material['view'], entry_kind='assessment', payload=entry_payload,
            compare_proofs=lambda session: _proof_guard(application, session, material))
    return {**r0, 'assurance_history': history.public_reference(entry)}


def _historical_inputs(application, job, check, memo=None):
    """Existing immutable custody validators; no policy/root/time refresh."""
    payload = job['payload']; kind = job['kind']; repo = job['repository_id']
    base, roles = _request(kind, payload, prepared=True)
    module = _family(kind)
    checkpoint = lambda: (history.checkpoint(check), False)[1]
    if kind == 'verify_evidence':
        _, _, binding = module._load(application, repo, base, checkpoint)
    elif kind == 'assess_measured':
        _, _, binding = module._load(application, repo, base, checkpoint, read=False, verify_originals=True)
    else:
        _, _, _, binding = module._load(application, repo, base, checkpoint, read=False, verify_parent=True, check=check, joined_parent=True, historical_memo=memo)
    if binding != payload['input_binding']: _fail('historical_input_binding_changed', 503)
    from . import assurance_proofs as proof, provider_fact_jobs
    for name in ('proof_jobs', 'producer_context_jobs'):
        for role, identifier in payload[name].items():
            history.checkpoint(check)
            parent = application.jobs.get(identifier)
            if parent['kind'] != proof.KIND or parent['repository_id'] != repo or parent['state'] != 'succeeded':
                _fail('historical_proof_parent_invalid', 503)
            proof.validate_snapshot(application, parent, check=lambda: history.checkpoint(check))
    if kind == 'verify_evidence':
        for name, expected in (('run_facts_job_id', provider_fact_jobs.CI_KIND), ('source_job_id', provider_fact_jobs.SCM_KIND)):
            parent = application.jobs.get(payload[name]); provider_fact_jobs.validate_snapshot(application, parent)
            if parent['repository_id'] != repo or parent['kind'] != expected or parent['state'] != 'succeeded':
                _fail('historical_facts_parent_invalid', 503)
    return base, roles


def _historical_proofs(application, job, private, check):
    from . import assurance_proofs as proof, producer_context as producer, assurance_join_mapping as mapping
    repo = job['repository_id']; payload = _effective_selectors(job['payload'], private['inherited']); result = {}; documents = {}
    for value in private['proof_documents']:
        if type(value) is not dict or value.get('id') in documents: _fail('historical_proof_document_invalid', 503)
        with application.jobs.store.transaction(write=False) as session:
            current = proof._lookup(application, session, repo, value['id'])
        if current != value: _fail('historical_proof_document_changed', 503)
        proof._historical(application, value, lambda: history.checkpoint(check)); documents[value['id']] = value
    selected = private['current_authority']
    if (type(selected) is not dict or set(selected) != {'reference', 'resource_sha512', 'raw_utf8'}
            or (selected['raw_utf8'] is None) != (selected['reference'] is None)
            or selected['raw_utf8'] is not None and hashlib.sha512(selected['raw_utf8'].encode()).hexdigest() != selected['resource_sha512']):
        _fail('historical_current_resource_invalid', 503)
    seen = set()
    for role, rows in private['proofs'].items():
        if role not in private['roles'] or type(rows) is not list: _fail('historical_proof_role_invalid', 503)
        expected = private['roles'][role]; own = expected['reference']['profile'] + ':' + expected['reference']['id']
        for row in rows:
            if type(row) is not dict or set(row) != {'job_id', 'proof_id', 'producer_record', 'current_policy'}:
                _fail('historical_proof_record_invalid', 503)
            value = documents.get(row['proof_id']); record = None; current = None
            if value is None or value['publication']['job_id'] != row['job_id']: _fail('historical_proof_record_invalid', 503)
            profile = value['input']['role']['profile']; name = 'producer_context_jobs' if profile == proof.PRODUCER else 'proof_jobs'
            if payload[name].get(role) != row['job_id'] or (role, name) in seen: _fail('historical_proof_selector_invalid', 503)
            seen.add((role, name))
            subject = value['input']['inputs']['subject']
            if (subject['reference'] != expected['reference'] or value['verification']['expected_subject']['digest'] != expected['sha256']
                    or value['input']['role']['signed_subject_id'] != expected['subject_id']
                    or value['input']['role']['service'] != expected['service']): _fail('historical_proof_original_invalid', 503)
            if row['producer_record'] is not None:
                record = producer.verification_from_dict(row['producer_record'])
                if value['verification'].get('producer_record') != producer.to_dict(record): _fail('historical_producer_record_changed', 503)
                data = row['current_policy']
                if type(data) is not dict or type(data.get('checks')) is not list: _fail('historical_current_policy_invalid', 503)
                try: current = producer.CurrentPolicyRecord(**{**data, 'checks': tuple(producer.Check(**item) for item in data['checks'])})
                except (TypeError, KeyError): _fail('historical_current_policy_invalid', 503)
                mapping._current(current, record)
                retained_authority = None if selected['raw_utf8'] is None else producer.AuthoritySnapshot(
                    selected['reference'], selected['resource_sha512'], selected['raw_utf8'].encode(), private['recorded_at'])
                # Reproduce the original action policy from its retained exact
                # resource and original evaluation time, never today's file,
                # roots, actor grants, model or wall clock. Digest-only shape
                # rehydration cannot authenticate arbitrary replacement checks.
                expected_current = producer.evaluate_current_policy(record, authority=retained_authority,
                    evaluated_at=private['recorded_at'], check=lambda: (history.checkpoint(check), False)[1])
                if producer.to_dict(current) != producer.to_dict(expected_current): _fail('historical_current_policy_semantics_invalid', 503)
                if (current.evaluated_at != private['recorded_at'] or current.authority_reference != selected['reference']
                        or current.authority_resource_sha512 != selected['resource_sha512']): _fail('historical_current_policy_binding_invalid', 503)
            elif row['current_policy'] is not None or profile == proof.PRODUCER: _fail('historical_producer_record_missing', 503)
            checks = tuple(mapping.BoundCheck(item['id'], item['result'], (value['id'], own),
                ('producer_' if record is not None else 'legacy_') + item['id']) for item in value['verification']['checks'])
            result.setdefault(role, []).append((row['job_id'], mapping.ResolvedProof(value['id'], own, expected['subject_id'], expected['sha256'], checks, record, current)))
    required = {(role, name) for name in ('proof_jobs', 'producer_context_jobs') for role in payload[name]}
    if seen != required or {row['proof_id'] for values in private['proofs'].values() for row in values} != set(documents):
        _fail('historical_proof_inventory_invalid', 503)
    _audit_pair(payload, {doc['publication']['job_id']: doc for doc in documents.values()})
    return result


def _historical_source(private):
    from .assurance_proofs import SOURCE_PROFILE, MODEL
    snapshot = private['source_snapshot']
    if (type(snapshot) is not dict or set(snapshot) != {'schema_version', 'profile', 'files'}
            or snapshot['schema_version'] != 1 or snapshot['profile'] != SOURCE_PROFILE
            or digest(snapshot) != private['source_digest'] or type(snapshot['files']) is not dict):
        _fail('historical_implementation_invalid', 503)
    for name, row in snapshot['files'].items():
        if (type(name) is not str or name.startswith('/') or '..' in name.split('/')
                or type(row) is not dict or set(row) != {'sha256', 'content_utf8'}
                or type(row['content_utf8']) is not str or hashlib.sha256(row['content_utf8'].encode()).hexdigest() != row['sha256']):
            _fail('historical_implementation_invalid', 503)
    required = {MODEL, 'scripts/lib/result_ledger.py', 'scripts/lib/axiom_runtime/assurance_join_jobs.py',
        'scripts/lib/axiom_runtime/assurance_history.py', 'scripts/lib/axiom_runtime/assurance_join_mapping.py',
        'scripts/lib/axiom_runtime/producer_context.py'}
    if not required <= snapshot['files'].keys(): _fail('historical_implementation_incomplete', 503)
    # Pure composition uses the originally retained model, never current roots.
    return yaml.safe_load(snapshot['files'][MODEL]['content_utf8'])


def _job_fingerprint(job):
    # Payload and result have separate byte limits. Do not combine their
    # bodies under a single document limit. Bind every public field.
    return digest({name: digest(value) for name, value in job.items()})


def _publication_key(application, entry):
    return ('validated_joined_job', id(application.jobs.store), entry['id'], digest(entry))


def require_validated_job(application, job, entry, memo):
    """Match both the supplied and freshly read job to this completed entry."""
    expected = memo.get(_publication_key(application, entry))
    if (entry['entry_kind'] != 'assessment' or entry['publication']['job_id'] != job['id']
            or job['state'] != 'succeeded' or expected is None
            or _job_fingerprint(job) != expected
            or _job_fingerprint(application.jobs.get(job['id'])) != expected):
        _fail('historical_job_changed', 503)


def validate_entry(application, entry, *, memo, check=None):
    """Recorded exact-prefix decision and complete immutable child graph.

    This is also used on the scanner's query-only captured SQL projection. No
    current job state, actor grants, source roots or authority files are loaded.
    """
    from .assurance_history_jobs import _read_retained
    if entry['entry_kind'] != 'assessment': _fail('historical_entry_kind_invalid', 503)
    job = application.jobs.get(entry['publication']['job_id']); repo = job['repository_id']; kind = job['kind']
    if not is_joined(kind, job['payload']) or repo != entry['repository_id']: _fail('historical_entry_job_invalid', 503)
    _historical_inputs(application, job, check, memo=memo)
    raw, receipt = _read_retained(application, repo, entry['payload']['result_reference'], 24 * 1024**2, check)
    context_raw, context_receipt = _read_retained(application, repo, entry['payload']['context_reference'], 24 * 1024**2, check)
    from .assurance_proofs import _json
    result, private = _json(raw), _json(context_raw)
    if canonical_json(result).encode() != raw or canonical_json(private).encode() != context_raw: _fail('historical_canonical_invalid', 503)
    origin = 'axiom-native-linked-assurance-v2' if private.get('join_commitment', {}).get('version') == 2 else public.LINKED
    for selected, member in ((receipt, 'result'), (context_receipt, 'context')):
        if selected['metadata'] != {'origin': origin, 'profile': PROFILES[kind], 'capture_job_id': job['id'], 'member': member}:
            _fail('historical_retained_metadata_invalid', 503)
    required = {'profile', 'kind', 'recorded_at', 'source_snapshot', 'source_digest', 'join_commitment',
        'base_result_digest', 'base_result', 'base_context', 'observed_facts', 'roles', 'inherited', 'independent_base', 'claims',
        'decisions', 'current_authority', 'proofs', 'proof_documents'}
    if (type(private) is not dict or set(private) != required or private['profile'] != 'axiom-native-joined-assurance-context-v1'
            or private['kind'] != kind or private['join_commitment']['profile'] != PROFILES[kind]
            or digest(private['join_commitment']) != job['payload']['join_binding']
            or digest(result) != entry['payload']['semantic_result_digest']
            or digest(private['base_result']) != private['base_result_digest']): _fail('historical_record_binding_invalid', 503)
    inherited = private['inherited']
    if inherited is not None:
        parent = application.jobs.get(job['payload']['measured_job_id'])
        if (kind != 'assess_consolidated' or inherited['parent_job_id'] != parent['id']
                or inherited['parent_result_digest'] != digest(parent['result'])
                or inherited['parent_result'] != parent['result']['assessment']['measured_result']
                or inherited['selectors'] != {name: parent['payload'].get(name, {}) for name in ('proof_jobs', 'producer_context_jobs')}
                or inherited['run_facts_job_id'] != parent['payload']['run_facts_job_id']
                or inherited['source_job_id'] != parent['payload']['source_job_id']): _fail('historical_inherited_parent_changed', 503)
    elif kind == 'assess_consolidated': _fail('historical_inherited_parent_missing', 503)
    model = _historical_source(private)
    view = memo.get(('authenticated_history_view', id(application.jobs.store)))
    if type(view) is not history.HistoryView: _fail('authenticated_history_prefix_required', 503)
    prefix = history.prefix_view(view, entry['sequence'] - 1)
    if private['join_commitment']['head_token'] != prefix.token: _fail('historical_frontier_binding_invalid', 503)
    capture = history.selected_capture(prefix, job['payload']['history_capture_job_id'])
    if entry['payload']['legacy_frontier'] != capture['payload']['frontier_digest']: _fail('historical_frontier_binding_invalid', 503)
    if private['join_commitment']['version'] == 2:
        native = private['independent_base'].get('native_job')
        events = application.jobs.events(job['id'])[:entry['publication']['event_sequence']]
        if (type(native) is not dict or set(native) != {'id', 'kind', 'repository_id', 'attempt'}
                or any(native[k] != job[k] for k in ('id', 'kind', 'repository_id'))
                or native['attempt'] != sum(event['kind'] == 'started' for event in events)):
            _fail('historical_native_attempt_invalid', 503)
    proofs = _historical_proofs(application, job, private, check)
    linked, composed, claims, decisions, independent = _compose(application, kind, job['payload'], private['base_result'],
        private['base_context'], private['roles'], private['observed_facts'], proofs, prefix, capture, private['recorded_at'],
        recorded_base=private['independent_base']['base_checks'], recorded_baseline=private['independent_base']['baseline'], model=model, check=check, inherited=inherited,
        replay_protocol=private['independent_base'].get('replay_protocol', 'axiom-native-joined-replay-v1'),
        native_job=private['independent_base'].get('native_job'))
    if claims != private['claims'] or decisions != private['decisions'] or independent != private['independent_base']:
        _fail('historical_decision_changed', 503)
    ordered = tuple(sorted(claims))
    compact = [{'role': role, 'check': {'id': 'replay_key_unique', 'result': decisions[role]['check']['result']},
        'outcome': decisions[role]['outcome'], 'decision_digest': digest(decisions[role])} for role in ordered]
    if entry['payload']['claims'] != [claims[role] for role in ordered] or entry['payload']['decisions'] != compact:
        _fail('historical_admission_changed', 503)
    field = 'verification' if kind == 'verify_evidence' else 'assessment'
    expected = _joined_body(kind, private['base_result'], linked, composed, model=model, inherited=inherited)
    body, body_receipt = application.evidence.get(repo, result[field + '_evidence_id'])
    if (result[field] != expected or body != canonical_json(expected).encode()
            or body_receipt['content_digest'] != result[field + '_content_digest']
            or body_receipt['metadata'] != {'origin': origin, 'profile': PROFILES[kind], 'source_job_id': job['id'],
                'input_binding': job['payload']['input_binding'], 'join_binding': job['payload']['join_binding']}):
        _fail('historical_result_changed', 503)
    if job['state'] == 'succeeded' and job['result'] != {**result, 'assurance_history': history.public_reference(entry)}:
        _fail('historical_job_result_changed', 503)
    if job['state'] == 'succeeded':
        memo[_publication_key(application, entry)] = _job_fingerprint(job)
    return True


def validate_snapshot(application, job, *, check=None):
    if not is_joined(job['kind'], job['payload']): _fail('historical_job_kind_invalid', 503)
    from .assurance_history_jobs import _snapshot_history
    # A successful job must be covered by validate_entry, including its
    # historical inputs and measured parent. Unpublished jobs need their
    # own input check even when the history contains no entry for them.
    succeeded = job['state'] == 'succeeded'
    if not succeeded:
        _historical_inputs(application, job, check)
    view, memo = _snapshot_history(application, check)
    entry = history.find_publication(view, job['id'])
    if succeeded:
        if entry is None: _fail('historical_publication_missing', 503)
        require_validated_job(application, job, entry, memo)
