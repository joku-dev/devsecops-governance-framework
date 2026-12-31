"""Reproducible AXIOM 1.1 baseline derived from the frozen 1.0 file and scope decision."""
import hashlib
import json
from pathlib import Path

from .core import digest

CORE_ID = 'AXIOM-V2.1-MEASUREMENT-1.1'
DECISION = 'measurements/axiom-v2.1/scope-changes/2026-12-16-core.json'
DECISION_SHA256 = 'e1213155f6ece9fdf78611e5c94837473408b111c098c038b3269d65ad25b480'
DEFERRED = 'AX21-O32'


def _read(root, name, expected):
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f'missing or aliased measurement input: {name}')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'measurement input changed: {name}')
    return json.loads(raw)


def core_baseline(root):
    """Build from pinned inputs only. No Git HEAD, clock, store or external API needed."""
    root = Path(root).resolve()
    decision = _read(root, DECISION, DECISION_SHA256)
    parent = decision['previous_baseline']
    original = _read(root, parent['path'], parent['sha256'])
    inventory = decision['frozen_inventory']
    reference = _read(root, inventory['path'], inventory['sha256'])
    if ({r['subject_id'] for r in reference['subjects']}
            != {r['subject_id'] for r in original['inventory_traceability']}):
        raise ValueError('scope inventory mismatch')

    # The archived assessments and evidence remain historical. Do not copy obsolete
    # derived reports, forecasts or release assertions into the new definition.
    data = {k: original[k] for k in (
        'schema_version', 'method', 'project', 'snapshot', 'profiles', 'weighting',
        'revision_applicability', 'scope_history', 'outcomes', 'criterion_assessments',
        'gates', 'evidence_registry', 'inventory_traceability', 'capture_plan')}
    data.update(
        baseline_id=CORE_ID, baseline_version='1.1', status='scope_defined_evidence_requires_review',
        parent_baseline=parent, scope_decision=decision, decision_sha256=DECISION_SHA256,
        scope_authority={'goal': decision['goal_document'], 'decision_id': decision['decision_id'],
                         'measurement_scope_established': False,
                         'reason': 'Core scope approved. No comparable effort weights agreed.'},
        profile_results={p: {'baseline_id': parent['id'], 'scope_changed': True,
                             'historical_result': v} for p, v in original['profile_results'].items()})
    data['scope_history'].append({'event': 'core_scope_decision', 'date': decision['decision_date'],
                                  'reference': DECISION, 'original_equals_current': False})
    data['project']['goal_source'] = decision['goal_document']
    data['weighting'].update(total_full=31, completeness_semantics=(
        '32 original outcome IDs retained. O32 is outside both current profiles. '
        'Unit counts describe contracts only. Do not add local and full results.'))
    full = data['profiles']['full']
    full['required_outcome_ids'].remove(DEFERRED)
    full.update(id='AXIOM-V2.1-CORE', outcome_count=31, required_technical_criterion_count=63,
                statement='Kernprodukt mit realem GitHub, GitHub Actions, isoliertem OIDC/HTTPS und allen erforderlichen Abnahmen.')
    for outcome in data['outcomes']:
        if outcome['id'] == DEFERRED:
            outcome['in_profiles'] = []
            for criterion in outcome['criteria']:
                criterion['in_profiles'] = []
        if outcome['id'] == 'AX21-O30':
            outcome['boundary'] = 'GitHub SCM with real runtime access, review, readback and refusal cases.'
        if outcome['id'] == 'AX21-O31':
            outcome['boundary'] = 'GitHub Actions with GitHub SCM. Further provider combinations are deferred.'
    rules = {key: rule['effect'] for rule in decision['measurement_transition']['scope_by_criterion']
             for key in rule['ids']}
    criteria = [c for o in data['outcomes'] for c in o['criteria']]
    criteria.extend(c for gate in data['gates'] for c in gate['criterion_specs'])
    for criterion in criteria:
        key = criterion['id']
        if key in rules:
            criterion['scope_rule'] = rules[key]
        if key == 'G06-C2':
            criterion['description'] = rules[key]
    for gate in data['gates']:
        if gate['id'] == 'G06':
            gate['criteria'] = [c['description'] for c in gate['criterion_specs']]
    exclusions = {key: row['reason'] for row in decision['deferred_entrypoints'] for key in row['ids']}
    for row in data['inventory_traceability']:
        key = row['subject_id']
        row['in_core_scope'] = key not in exclusions
        if key in exclusions:
            row['deferral_reason'] = exclusions[key]
    return data


def verify_core(baseline):
    if digest(baseline) != CORE_DIGEST:
        raise ValueError('core baseline differs from versioned definition')


# SHA-256 of canonical JSON for the fully resolved definition, independent of store or revision.
CORE_DIGEST = 'bb3f5f3ce07f46c773d9ebccdb1db66e69e07487dac3b228852b9c81cd643e54'
