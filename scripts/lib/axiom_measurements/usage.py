"""Allowlisted usage metadata; Codex turns never masquerade as leaf calls."""
from __future__ import annotations

from collections import Counter
import json
import re

from .core import identifier

COUNTERS = ('input_tokens', 'output_tokens', 'cached_input_tokens', 'cache_write_input_tokens', 'reasoning_output_tokens')
FIELDS = {'observation_id', 'capture_id', 'execution_id', 'parent_execution_id', 'coverage_group', 'unit_id',
          'aggregation_level', 'provider', 'requested_model', 'observed_model', 'normalization_version',
          'outcome_id', 'criterion_id', 'profile', 'overhead_reason', 'attempt_status', 'counters',
          'counter_issues', 'synthetic', 'source_digest', 'allocation_version'}
FIELDS |= {'client_version'}


def model_name(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}', value) else None


def validate_usage(value):
    if set(value) != FIELDS:
        raise ValueError('usage metadata fields mismatch; no prompt/response/tool text allowed')
    for k in ('observation_id', 'capture_id', 'execution_id', 'coverage_group', 'unit_id'):
        identifier(value[k])
    if value['aggregation_level'] not in ('turn', 'leaf', 'cumulative'):
        raise ValueError('explicit usage aggregation level required')
    if value['outcome_id'] is None and not value['overhead_reason']:
        raise ValueError('unallocated overhead needs a reason')
    if value['outcome_id'] is not None and value['overhead_reason']:
        raise ValueError('capture cannot be fully allocated and overhead simultaneously')
    if set(value['counters']) != set(COUNTERS):
        raise ValueError('counter roster mismatch')
    for count in value['counters'].values():
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError('counter must be observed nonnegative integer or null')
    return value


class Normalizer:
    """One ordered CLI capture. Reimports reuse the capture and execution IDs.

    Provider unit IDs deduplicate redelivery. Without IDs, line positions are
    capture-local identities, not evidence of globally unique model calls.
    """
    def __init__(self, context):
        self.context = context
        self.model = None
        self.turn = None
        self.line = 0

    def accept(self, raw):
        self.line += 1
        try:
            event = json.loads(raw)
        except (ValueError, UnicodeError):
            return None
        if not isinstance(event, dict):
            return None
        kind = event.get('type')
        if kind in ('thread.started', 'turn.started'):
            self.model = model_name(event.get('model')) or self.model
            if kind == 'turn.started':
                self.turn = event.get('turn_id') or event.get('id')
        if kind not in ('turn.completed', 'turn.failed', 'turn.cancelled'):
            return None
        usage = event.get('usage')
        # A terminal turn without counters is still an observed missing unit.
        usage = usage if isinstance(usage, dict) else {}
        counters = {}; issues = []
        for key in COUNTERS:
            v = usage.get(key)
            counters[key] = v if type(v) is int and v >= 0 else None
            if v is not None and counters[key] is None:
                issues.append('invalid_' + key)
        for subset, whole in [('cached_input_tokens', 'input_tokens'), ('cache_write_input_tokens', 'input_tokens'),
                              ('reasoning_output_tokens', 'output_tokens')]:
            if counters[subset] is not None and counters[whole] is not None and counters[subset] > counters[whole]:
                issues.append('inconsistent_' + subset)
        unit = event.get('turn_id') or event.get('id') or self.turn or ('line-' + str(self.line))
        try:
            identifier(unit)
        except ValueError:
            unit = 'line-' + str(self.line)
        c = self.context
        return validate_usage({'observation_id': c['capture_id'] + '/' + unit,
            'capture_id': c['capture_id'], 'execution_id': c['execution_id'],
            'parent_execution_id': c.get('parent_execution_id'),
            'coverage_group': c.get('coverage_group', c['execution_id']), 'unit_id': unit,
            'aggregation_level': 'turn', 'provider': 'codex-cli',
            'requested_model': model_name(c.get('requested_model')), 'observed_model': self.model,
            'normalization_version': 'axiom-codex-terminal-turn/1', 'client_version': c.get('client_version'),
            'outcome_id': c.get('outcome_id'), 'criterion_id': c.get('criterion_id'),
            'profile': c.get('profile', 'local'),
            'overhead_reason': c.get('overhead_reason', 'shared_review') if c.get('outcome_id') is None else None,
            'attempt_status': kind.removeprefix('turn.'), 'counters': counters,
            'counter_issues': issues, 'synthetic': c.get('synthetic', False),
            'source_digest': c.get('source_digest'), 'allocation_version': 'single-owner-or-overhead/1'})


def summarize(rows, launches=(), terminals=(), allocations=()):
    groups = {}
    for level in ('turn', 'leaf', 'cumulative'):
        values = [r for r in rows if r['aggregation_level'] == level]
        groups[level] = {'observations': len(values), 'observed_partial_sums': {}, 'unknown_counts': {},
                         'complete_for_observed_units': bool(values)}
        for key in COUNTERS:
            present = [r['counters'][key] for r in values if r['counters'][key] is not None]
            groups[level]['observed_partial_sums'][key] = sum(present) if present else None
            groups[level]['unknown_counts'][key] = len(values) - len(present)
        groups[level]['complete_for_observed_units'] = bool(values) and all(
            r['counters']['input_tokens'] is not None and r['counters']['output_tokens'] is not None
            and not r['counter_issues'] for r in values)
    terminal_ids = {r['execution_id'] for r in terminals}
    used = {r['execution_id'] for r in rows}
    allocation = {r['observation_id']: r['outcome_id'] for r in allocations}
    by_allocation = Counter(allocation.get(r['observation_id'], r['outcome_id']) or 'unallocated_overhead' for r in rows)
    intervals = []
    by_id = {r['execution_id']: r for r in launches}
    from .core import instant
    for terminal in terminals:
        launch = by_id.get(terminal['execution_id'])
        if launch and launch.get('started_at'):
            a, b = instant(launch['started_at']).timestamp(), instant(terminal['finished_at']).timestamp()
            if b >= a:
                intervals.append((a, b))
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return {'aggregation_levels': groups,
            'launch_count': len(launches), 'terminal_count': len(terminals),
            'open_execution_ids': [r['execution_id'] for r in launches if r['execution_id'] not in terminal_ids],
            'executions_without_usage': [r['execution_id'] for r in launches if r['execution_id'] not in used],
            'attempt_counts': dict(Counter(r['attempt_status'] for r in rows)),
            'unallocated_overhead_observations': by_allocation['unallocated_overhead'],
            'observation_counts_by_allocation': dict(by_allocation),
            'synthetic_observations': sum(r['synthetic'] for r in rows),
            'scope_contains_synthetic_data': any(r['synthetic'] for r in rows),
            'summed_execution_wall_seconds': sum(b-a for a,b in intervals) if intervals else None,
            'union_execution_wall_seconds': sum(b-a for a,b in merged) if intervals else None,
            'execution_wall_is_not_active_agent_or_human_effort': True,
            'captured_counter_coverage_is_not_project_call_coverage': True,
            'full_project_total': None, 'token_volume_coverage_percent': None,
            'cache_is_input_subset_reasoning_is_output_subset': True,
            'turns_are_not_leaf_calls': True,
            'cumulative_observations_excluded_from_additive_totals': True}
