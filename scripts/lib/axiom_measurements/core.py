"""Immutable baseline, evidence, work, inventory and period records (MC-01..07).

SQLite transactions coordinate concurrent writers; payloads are metadata only.
Historical declarations never become current executions merely through import.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
from urllib.parse import unquote, urlparse

VERSION = '1.0'
METHOD = 'axiom-measurement-infrastructure/1.0'
# This recorder does not invoke or discover an external skill installation.
ORIGINAL_SKILL_VALIDATION = 'not_run_by_project_recorder'
RESULTS = {'pass', 'fail', 'skip', 'unknown'}
STATES = {'ready': 'ready', 'started': 'active', 'continued': 'active', 'blocked': 'blocked',
          'unblocked': 'active', 'candidate': 'candidate', 'technically_verified': 'verified',
          'reopened': 'active', 'invalidated': 'invalidated', 'scope_changed': 'unknown'}


def now():
    return datetime.now(timezone.utc).isoformat()


def instant(value):
    if not isinstance(value, str):
        raise ValueError('timezone-aware timestamp required')
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('timezone-aware timestamp required')
    return result.astimezone(timezone.utc)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,255}', value):
        raise ValueError('bounded metadata identifier required')
    return value


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL, timeout=30)


def source_context(root):
    root = Path(root)
    dirty = git(root, 'status', '--porcelain=v1', '-z')
    # Bind local additions too, without storing their contents in measurement data.
    names = {p.decode() for p in git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').split(b'\0') if p}
    files = {}
    for name in sorted(names):
        p = root / name
        if p.is_file() and not p.is_symlink():
            files[name] = hashlib.sha256(p.read_bytes()).hexdigest()
        else:
            files[name] = 'absent_or_symlink'
    return {'revision': git(root, 'rev-parse', 'HEAD').decode().strip(),
            'tree': git(root, 'rev-parse', 'HEAD^{tree}').decode().strip(),
            'branch': git(root, 'branch', '--show-current').decode().strip(),
            'dirty': bool(dirty), 'status_digest': hashlib.sha256(dirty).hexdigest(),
            'working_files_digest': digest(files)}


def validate_baseline(baseline):
    if baseline.get('schema_version') != 'axiom-development-baseline/1.0':
        raise ValueError('unsupported baseline')
    from .core_scope import CORE_ID, verify_core
    is_core = baseline.get('baseline_id') == CORE_ID
    if is_core:
        verify_core(baseline)
    elif baseline.get('baseline_version') != '1.0' or 'scope_decision' in baseline:
        raise ValueError('unsupported measurement version')
    outcomes = baseline['outcomes']
    ids = [r['id'] for r in outcomes]
    if len(ids) != 32 or len(set(ids)) != len(ids):
        raise ValueError('32 unique original outcome IDs required')
    criteria = [c['id'] for r in outcomes for c in r['criteria']]
    gates = [c['id'] for g in baseline['gates'] for c in g['criterion_specs']]
    if len(criteria) != 65 or len(set(criteria + gates)) != len(criteria + gates):
        raise ValueError('unique criterion IDs required')
    if set(criteria) != set(baseline['criterion_assessments']):
        raise ValueError('criterion assessment roster mismatch')
    evidence_ids = {r['id'] for r in baseline['evidence_registry']['entries']}
    for row in outcomes:
        if row['weight'] != 1:
            raise ValueError('immutable baseline weight changed')
    for row in baseline['criterion_assessments'].values():
        if not set(row['evidence_ids']) <= evidence_ids:
            raise ValueError('orphan baseline evidence ID')
    for profile, count in [('local', 29), ('full', 31 if is_core else 32)]:
        required = baseline['profiles'][profile]['required_outcome_ids']
        if len(required) != count or len(set(required)) != count or not set(required) <= set(ids):
            raise ValueError('profile roster mismatch')
    subjects = [r['subject_id'] for r in baseline['inventory_traceability']]
    if len(subjects) != 210 or len(set(subjects)) != 210:
        raise ValueError('210 inventory subjects required')
    for row in baseline['inventory_traceability']:
        if not set(row['related_outcomes']) <= set(ids):
            raise ValueError('orphan inventory outcome')
    return baseline


def profile_input(baseline, profile):
    """Project-local input contract; external skill validation is a separate action."""
    validate_baseline(baseline)
    if profile not in ('local', 'full'):
        raise ValueError('unknown endpoint')
    return {'schema_version':'axiom-measurement-input/1', 'method':METHOD,
            'original_skill_validation':ORIGINAL_SKILL_VALIDATION,
            'baseline_id':baseline['baseline_id'], 'baseline_version':baseline['baseline_version'],
            'baseline_digest':digest(baseline), 'end_point':profile,
            'original_outcome_ids':[r['id'] for r in baseline['outcomes']],
            'required_outcome_ids':baseline['profiles'][profile]['required_outcome_ids'],
            'outcomes':[{**r, 'required_in_endpoint':profile in r['in_profiles']} for r in baseline['outcomes']],
            'gates':[g for g in baseline['gates'] if profile in g['profiles']],
            'historical_assessments':baseline['criterion_assessments'],
            'historical_assessments_are_current_execution':False}


def audit_references(root, baseline):
    """Resolve every reference, including missing scratch/skill/snapshot files.

    Remote execution URLs are declarations, not downloaded logs. Pinned repository
    links are checked against real Git blobs and current files (including line refs).
    """
    root = Path(root)
    refs = set()
    def walk(value, key=''):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, str):
            if value.startswith(('https://', '/workspace/', '/home/agent/')) or key in ('path', 'prior_audit_path', 'refresh_manifest', 'resolution_ref'):
                refs.add(value)
    walk(baseline)
    rows = []
    for ref in sorted(refs):
        parsed = urlparse(ref)
        match = re.fullmatch(r'/joku-dev/devsecops-governance-framework/blob/([a-f0-9]{40})/(.+)', parsed.path)
        row = {'reference': ref}
        if parsed.netloc == 'github.com' and match:
            revision, name = match.groups(); name = unquote(name)
            try:
                raw = git(root, 'show', revision + ':' + name)
                current = root / name
                row.update(status='resolved_pinned_git_blob', path=name,
                           blob=git(root, 'rev-parse', revision + ':' + name).decode().strip(),
                           current_bytes_equal=current.is_file() and current.read_bytes() == raw)
                line = re.fullmatch(r'L(\d+)(?:-L?(\d+))?', parsed.fragment)
                if line:
                    row['line_range_exists'] = 1 <= int(line[1]) <= int(line[2] or line[1]) <= len(raw.splitlines())
            except subprocess.CalledProcessError:
                row['status'] = 'missing_git_reference'
        elif parsed.scheme == 'https':
            row['status'] = 'external_execution_or_document_reference_not_authenticated_by_import'
        elif ref.startswith('/'):
            row['status'] = 'external_file_present' if Path(ref).is_file() else 'missing_external_file'
        else:
            path = root / ref
            row['status'] = 'local_file_present' if path.is_file() else 'unresolved_relative_reference'
        rows.append(row)
    context = source_context(root)
    tree = baseline['snapshot']['tree']
    return {'schema_version': VERSION, 'baseline_digest': digest(baseline), 'source': context,
            'historical_tree': tree, 'head_tree_equal': context['tree'] == tree,
            'working_tree_identity_established': context['tree'] == tree and not context['dirty'],
            'references': rows, 'counts': dict(Counter(r['status'] for r in rows)),
            'execution_claim': 'Imported historical declarations; no new run or transitive dependency equivalence inferred.'}


class Store:
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise ValueError('measurement store must not be a symlink')
        if self.path.exists() and (self.path.stat().st_uid != os.getuid() or stat.S_IMODE(self.path.stat().st_mode) & 0o077):
            raise ValueError('private owned measurement store required')
        with self.transaction() as con:
            con.execute('CREATE TABLE IF NOT EXISTS records(kind TEXT NOT NULL,id TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL,recorded_at TEXT NOT NULL,PRIMARY KEY(kind,id))')

    @contextmanager
    def transaction(self):
        con = sqlite3.connect(self.path, timeout=15)
        self.path.chmod(0o600)
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('PRAGMA synchronous=FULL')
        con.execute('BEGIN IMMEDIATE')
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback(); raise
        finally:
            con.close()

    def _put(self, con, kind, key, payload):
        identifier(key)
        raw = canonical(payload); mark = digest(payload)
        old = con.execute('SELECT digest FROM records WHERE kind=? AND id=?', (kind, key)).fetchone()
        if old:
            if old[0] != mark:
                raise ValueError('conflicting immutable record: ' + kind + '/' + key)
            return False
        con.execute('INSERT INTO records VALUES (?,?,?,?,?)', (kind, key, raw, mark, now()))
        return True

    def put(self, kind, key, payload):
        with self.transaction() as con:
            return self._put(con, kind, key, payload)

    def records(self, kind, *, cutoff=None, con=None):
        def read(c):
            rows = c.execute('SELECT payload,recorded_at,digest FROM records WHERE kind=? ORDER BY rowid', (kind,)).fetchall()
            values = []
            for raw, at, mark in rows:
                value = json.loads(raw)
                if digest(value) != mark:
                    raise ValueError('measurement record integrity mismatch')
                if cutoff is None or instant(at) <= instant(cutoff):
                    values.append(value)
            return values
        if con is not None:
            return read(con)
        with self.transaction() as c:
            return read(c)

    def baseline(self):
        rows = self.records('baseline')
        if len(rows) != 1:
            raise ValueError('initialize one immutable baseline per store; new scope uses a new store')
        return rows[0]

    def initialize(self, baseline, boundary):
        validate_baseline(baseline)
        with self.transaction() as c:
            old = self.records('baseline', con=c)
            if old and digest(old[0]) != digest(baseline):
                raise ValueError('baseline already frozen; explicit new scope/version/store required')
            self._put(c, 'baseline', baseline['baseline_id'], baseline)
            self._put(c, 'boundary', 'initial', boundary)

    def criterion(self, outcome, criterion, profile):
        baseline = self.baseline()
        if profile not in ('local', 'full'):
            raise ValueError('unknown profile')
        rows = [r for r in baseline['outcomes'] if r['id'] == outcome]
        if not rows:
            raise ValueError('orphan outcome ID')
        row = rows[0]
        if outcome not in baseline['profiles'][profile]['required_outcome_ids']:
            raise ValueError('outcome outside selected profile')
        if criterion is not None and not any(c['id'] == criterion and profile in c['in_profiles'] for c in row['criteria']):
            raise ValueError('orphan or wrong-profile criterion ID')
        return row

    def evidence(self, value):
        required = {'evidence_id', 'outcome_id', 'criterion_id', 'profile', 'result', 'observed_at',
                    'actual_tested_sha', 'tested_tree', 'applies_to_sha', 'environment', 'source_ref',
                    'applicability_basis', 'execution_id', 'change_kind', 'synthetic'}
        if set(value) - (required | {'run_id', 'run_attempt', 'job_id', 'test_case_id', 'artifact_digest', 'limitations', 'criterion_version'}) or not required <= set(value):
            raise ValueError('evidence fields do not match metadata contract')
        if value['outcome_id'] in {g['id'] for g in self.baseline()['gates']}:
            gate = next(g for g in self.baseline()['gates'] if g['id'] == value['outcome_id'])
            if not any(c['id'] == value['criterion_id'] and value['profile'] in c['in_profiles'] for c in gate['criterion_specs']):
                raise ValueError('orphan gate criterion')
        else:
            self.criterion(value['outcome_id'], value['criterion_id'], value['profile'])
        if value['result'] not in RESULTS or value['change_kind'] not in ('execution', 'newly_found_evidence', 'regression'):
            raise ValueError('invalid evidence result/change kind')
        instant(value['observed_at'])
        if instant(value['observed_at']) > instant(now()):
            raise ValueError('future evidence')
        if value.get('run_attempt') is not None and (type(value['run_attempt']) is not int or value['run_attempt'] < 1):
            raise ValueError('invalid run attempt')
        if type(value['synthetic']) is not bool:
            raise ValueError('synthetic flag required')
        for field in ('actual_tested_sha', 'applies_to_sha'):
            if not re.fullmatch('[a-f0-9]{40}', value[field]):
                raise ValueError('exact source revision required')
        if not value['source_ref'] or not value['environment'] or not value['applicability_basis']:
            raise ValueError('inspectable source, environment and applicability required')
        environment = value['environment']
        if not isinstance(environment, dict) or not {'platform', 'auth_mode', 'test_scope'} <= set(environment):
            raise ValueError('structured environment with platform/auth_mode/test_scope required')
        # `synthetic` marks a measurement self-test, not every real execution
        # that uses fixture input or a permitted local test identity provider.
        fixtures = environment.get('fixture_usage')
        if fixtures is not None and (type(fixtures) is not dict
                or set(fixtures) - {'identity', 'provider', 'input_data', 'consent', 'signing_key'}
                or any(type(flag) is not bool for flag in fixtures.values())):
            raise ValueError('fixture_usage must contain known boolean fixture dimensions')
        fixtures = fixtures or {}
        if value['result'] == 'pass':
            if value['outcome_id'] == 'H01' and (value['synthetic'] or environment.get('authority') != 'human'
                    or environment['test_scope'] != 'human_acceptance' or fixtures.get('identity') or fixtures.get('consent')):
                raise ValueError('human acceptance gate requires separate actual human evidence')
            if value['outcome_id'] in ('AX21-O30', 'AX21-O31') and (value['synthetic']
                    or environment['test_scope'] != 'real_target' or fixtures.get('provider')):
                raise ValueError('controlled adapter pass cannot qualify entire real target profile')
            if value['outcome_id'] == 'AX21-O32' and (environment['auth_mode'] != 'real'
                    or value['synthetic'] or fixtures.get('identity')):
                raise ValueError('test IdP cannot qualify actual IdP outcome')
            if value['criterion_id'] == 'AX21-O19-C3-FULL' and (environment.get('authority') != 'real'
                    or fixtures.get('consent') or fixtures.get('provider')):
                raise ValueError('full lifecycle authority requires real scoped resources')
            if value['outcome_id'] in ('AX21-O23', 'AX21-O24'):
                platform = 'macos' if value['outcome_id'] == 'AX21-O23' else 'linux'
                if environment['platform'] != platform or environment.get('installation_type') != 'native':
                    raise ValueError('container or wrong platform cannot qualify native package')
            if (value['outcome_id'] in ('AX21-O30', 'AX21-O31')
                    and self.baseline()['baseline_version'] == '1.1'):
                expected = 'github' if value['outcome_id'] == 'AX21-O30' else 'github-actions'
                if environment.get('provider') != expected:
                    raise ValueError('core evidence requires provider ' + expected)
        identifier(value['execution_id'])
        return self.put('evidence', value['evidence_id'], value)

    def work(self, event):
        allowed = {'event_id', 'outcome_id', 'episode_id', 'kind', 'occurred_at', 'source_ref', 'execution_id',
                   'regime_id', 'actor_kind', 'started_at', 'first_observed_at', 'reason', 'dependency',
                   'evidence_ids', 'profile', 'parent_episode_id', 'active_agent_seconds', 'human_effort_seconds',
                   'ci_execution_seconds', 'synthetic', 'verification_origin'}
        if set(event) - allowed:
            raise ValueError('work metadata fields not allowed')
        for key in ('event_id', 'episode_id', 'execution_id', 'regime_id'):
            identifier(event[key])
        profile = event.get('profile', 'local')
        outcome = self.criterion(event['outcome_id'], None, profile)
        kind = event['kind']; at = instant(event['occurred_at'])
        if kind not in STATES or at > instant(now()) or not event.get('source_ref'):
            raise ValueError('invalid work event/time/source')
        for key in ('active_agent_seconds', 'human_effort_seconds', 'ci_execution_seconds'):
            if event.get(key) is not None and (type(event[key]) not in (int, float) or event[key] < 0):
                raise ValueError('effort is nonnegative observed seconds or null')
        with self.transaction() as c:
            rows = [r for r in self.records('work', con=c) if r['outcome_id'] == event['outcome_id'] and r.get('profile', 'local') == profile]
            same = [r for r in rows if r['event_id'] == event['event_id']]
            if same:
                return self._put(c, 'work', event['event_id'], event)
            last = rows[-1] if rows else None
            if last and at < instant(last['occurred_at']):
                raise ValueError('work time must be monotonic')
            if last and event['episode_id'] != last['episode_id']:
                if kind != 'reopened' or event.get('parent_episode_id') != last['episode_id']:
                    raise ValueError('new episode requires explicit linked reopen')
            if kind == 'reopened' and (not last or event['episode_id'] == last['episode_id']):
                raise ValueError('reopen preserves old episode and creates a new one')
            if kind in ('unblocked',) and (not last or last['kind'] != 'blocked'):
                raise ValueError('unblock requires blocked work')
            if kind == 'continued' and last and last['kind'] == 'blocked':
                raise ValueError('explicit unblock required')
            if kind in ('candidate','technically_verified') and last and last['kind'] == 'blocked':
                raise ValueError('explicit unblock required before candidate/verification')
            if kind == 'blocked' and not event.get('reason'):
                raise ValueError('blocking reason required')
            if kind == 'technically_verified':
                ev = {r['evidence_id']: r for r in self.records('evidence', con=c)}
                refs = [ev.get(k) for k in event.get('evidence_ids', [])]
                required = {r['id'] for r in outcome['criteria'] if profile in r['in_profiles']}
                if (not refs or any(r is None or r['outcome_id'] != outcome['id'] or r['profile'] != profile
                                    or r['result'] != 'pass' or instant(r['observed_at']) > at for r in refs)
                        or {r['criterion_id'] for r in refs} != required):
                    raise ValueError('verification requires applicable passing evidence for every criterion')
                if len({r['applies_to_sha'] for r in refs}) != 1 or len({r['synthetic'] for r in refs}) != 1:
                    raise ValueError('mixed revisions or synthetic/real evidence cannot close outcome')
                if event.get('verification_origin') not in ('new_work', 'evidence_discovery', 'reverification'):
                    raise ValueError('verification origin must distinguish delivery and discovered evidence')
                if any(r['change_kind'] == 'newly_found_evidence' for r in refs) and event['verification_origin'] == 'new_work':
                    raise ValueError('newly found old evidence is not new implementation throughput')
            return self._put(c, 'work', event['event_id'], event)

    def regime(self, value):
        required = {'regime_id', 'effective_at', 'reason', 'model', 'context', 'reasoning', 'review',
                    'tools', 'allowed_agent_parallelism', 'available_human_capacity', 'unit_class'}
        if set(value) != required:
            raise ValueError('complete explicit capacity/workflow regime required')
        if value['effective_at'] == 'at_registration':
            previous = next((r for r in self.records('regime') if r['regime_id'] == value['regime_id']), None)
            value = {**value, 'effective_at': previous['effective_at'] if previous else now()}
        instant(value['effective_at'])
        return self.put('regime', value['regime_id'], value)

    def evidence_current(self, profile, context, cutoff):
        rows = [r for r in self.records('evidence', cutoff=cutoff) if r['profile'] == profile
                and instant(r['observed_at']) <= instant(cutoff)]
        selected = {}
        for r in rows:
            key = r['criterion_id']
            old = selected.get(key)
            if old:
                # Local checks have no CI run or attempt. Order them by observation,
                # just as for separate runs. Only compare attempts within one run.
                same_run = r.get('run_id') is not None and r['run_id'] == old.get('run_id')
                attempt = r.get('run_attempt') or 0
                previous = old.get('run_attempt') or 0
                if same_run and attempt != previous:
                    if attempt < previous:
                        continue
                elif instant(r['observed_at']) < instant(old['observed_at']):
                    continue
            selected[key] = r
        return {k: {**v, 'applicable_now': not context['dirty'] and v['applies_to_sha'] == context['revision']}
                for k, v in selected.items()}

    def snapshot(self, root, profile, cutoff, snapshot_id, *, period_days=7):
        cutoff_at = instant(cutoff)
        if cutoff_at > instant(now()) or type(period_days) is not int or not 1 <= period_days <= 366:
            raise ValueError('past/current cutoff and positive fixed UTC period required')
        baseline = self.baseline(); context = source_context(root)
        boundary = self.records('boundary')[0]
        outcomes = {r['id']: r for r in baseline['outcomes']}
        evidence = self.evidence_current(profile, context, cutoff)
        work = [r for r in self.records('work', cutoff=cutoff) if instant(r['occurred_at']) <= cutoff_at]
        ids = baseline['profiles'][profile]['required_outcome_ids']
        current = []
        for key in ids:
            required = [c['id'] for c in outcomes[key]['criteria'] if profile in c['in_profiles']]
            passed = all(c in evidence and evidence[c]['applicable_now'] and evidence[c]['result'] == 'pass'
                         and not evidence[c]['synthetic'] for c in required)
            rows = [r for r in work if r['outcome_id'] == key and r.get('profile', 'local') == profile]
            last = rows[-1] if rows else None
            if last and last['kind'] in ('reopened', 'invalidated', 'blocked'):
                passed = False
            start = next((r.get('started_at') for r in reversed(rows) if r.get('started_at')), None)
            first = next((r.get('first_observed_at', r['occurred_at']) for r in rows), boundary['window_start'])
            blocked_intervals = []; opened = None
            for event in rows:
                if event['kind'] == 'blocked' and opened is None:
                    opened = event
                elif event['kind'] == 'unblocked' and opened is not None:
                    blocked_intervals.append({'start':opened['occurred_at'],'end':event['occurred_at'],
                        'reason':opened['reason'],'dependency':opened.get('dependency'),
                        'seconds':(instant(event['occurred_at'])-instant(opened['occurred_at'])).total_seconds()})
                    opened = None
            if opened is not None:
                blocked_intervals.append({'start':opened['occurred_at'],'end':None,'reason':opened['reason'],
                    'dependency':opened.get('dependency'),'seconds':(cutoff_at-instant(opened['occurred_at'])).total_seconds()})
            current.append({'outcome_id': key, 'weight': 1, 'fully_current_verified': passed,
                            'state': STATES[last['kind']] if last else 'historical_start_unknown',
                            'episode_id': last['episode_id'] if last else None,
                            'started_at': start, 'first_observed_at': first,
                            'age_seconds': (cutoff_at - instant(start)).total_seconds() if start else None,
                            'age_basis': 'observed_start' if start else 'unknown_start',
                            'work_event_ids':[r['event_id'] for r in rows],
                            'episode_ids':list(dict.fromkeys(r['episode_id'] for r in rows)),
                            'blocked_intervals':blocked_intervals,
                            'blocked_reason': last.get('reason') if last and last['kind'] == 'blocked' else None})
        begin = instant(boundary['window_start']); periods = []; a = begin
        firsts = {}
        for row in work:
            historical_complete = all(baseline['criterion_assessments'][c['id']]['result'] == 'pass'
                for c in outcomes[row['outcome_id']]['criteria'] if profile in c['in_profiles'])
            if (row['kind'] == 'technically_verified' and row.get('profile', 'local') == profile
                    and row.get('verification_origin') == 'new_work' and not historical_complete):
                firsts.setdefault(row['outcome_id'], row)
        while a + timedelta(days=period_days) <= cutoff_at:
            end = a + timedelta(days=period_days)
            done = [k for k, r in firsts.items() if k in ids and a <= instant(r['occurred_at']) < end and not r.get('synthetic', False)]
            all_regimes = self.records('regime', cutoff=cutoff)
            active = [r for r in all_regimes if instant(r['effective_at']) <= a]
            regimes = ([max(active, key=lambda r: instant(r['effective_at']))['regime_id']] if active else [])
            regimes += [r['regime_id'] for r in all_regimes if a < instant(r['effective_at']) < end]
            periods.append({'start': a.isoformat(), 'end': end.isoformat(), 'duration_seconds': period_days * 86400,
                            'completed_count': len(done), 'first_verification_ids': done,
                            'regime_ids': regimes, 'zero_period_included': not done})
            a = end
        gates = []
        for gate in baseline['gates']:
            for c in gate['criterion_specs']:
                if profile in c['in_profiles'] and c['required'] and not c['conditional']:
                    ev = evidence.get(c['id'])
                    gates.append({'criterion_id': c['id'], 'pass': bool(ev and ev['applicable_now'] and ev['result'] == 'pass' and not ev['synthetic'])})
        report = {'schema_version': VERSION, 'method': METHOD, 'snapshot_id': snapshot_id, 'end_point': profile,
                  'cutoff_at': cutoff, 'baseline_digest': digest(baseline), 'baseline_version': baseline['baseline_version'],
                  'source': context, 'outcomes': current, 'period_days': period_days, 'periods': periods,
                  'historical_reference': baseline['profile_results'][profile],
                  'historical_results_are_current_execution': False,
                  'current_verified_outcomes': sum(r['fully_current_verified'] for r in current),
                  'criterion_evidence': {key: {
                      **{field: value.get(field) for field in ('evidence_id', 'result', 'actual_tested_sha', 'tested_tree',
                          'applies_to_sha', 'execution_id', 'observed_at', 'source_ref', 'applicability_basis', 'limitations',
                          'run_id', 'run_attempt', 'job_id', 'test_case_id', 'artifact_digest', 'change_kind')},
                      'applicable_now': value['applicable_now'], 'synthetic_measurement': value['synthetic'],
                      'environment': {field: value['environment'].get(field) for field in ('platform', 'runtime', 'provider',
                          'auth_mode', 'test_scope', 'installation_type', 'authority', 'fixture_usage')},
                  } for key, value in sorted(evidence.items())},
                  'gates': gates, 'milestone_ready': all(r['fully_current_verified'] for r in current) and all(g['pass'] for g in gates),
                  'milestone_reason': 'All required current criteria and separate mandatory gates must pass; historical declarations do not close current gates.',
                  'whole_goal_percent': None, 'usage': self.usage_summary(cutoff),
                  'capture_boundary': boundary, 'regimes': self.records('regime', cutoff=cutoff),
                  'readiness': self.readiness(profile, current, periods, cutoff),
                  'comparison_causes': dict(Counter(r['change_kind'] for r in evidence.values())),
                  'calibration_claim': 'not_established'}
        self.put('snapshot', snapshot_id, report)
        return report

    def usage(self, value):
        from .usage import validate_usage
        value = validate_usage(value)
        if value['outcome_id'] is not None:
            self.criterion(value['outcome_id'], value.get('criterion_id'), value.get('profile', 'local'))
        with self.transaction() as c:
            rows = self.records('usage', con=c)
            for old in rows:
                if (old['execution_id'] == value.get('parent_execution_id')
                        or old.get('parent_execution_id') == value['execution_id']):
                    raise ValueError('parent aggregate and child capture overlap is unresolved; do not count both')
                if old['coverage_group'] == value['coverage_group']:
                    if old['aggregation_level'] != value['aggregation_level']:
                        raise ValueError('overlapping aggregate and leaf/cumulative coverage')
                    if old['unit_id'] == value['unit_id'] and old['capture_id'] != value['capture_id']:
                        raise ValueError('unit already counted by another capture')
            return self._put(c, 'usage', value['observation_id'], value)

    def usage_summary(self, cutoff=None):
        from .usage import summarize
        return summarize(self.records('usage', cutoff=cutoff), self.records('launch', cutoff=cutoff),
                         self.records('terminal', cutoff=cutoff), self.records('allocation', cutoff=cutoff))

    def allocate(self, value):
        if set(value) != {'allocation_id', 'observation_id', 'outcome_id', 'criterion_id', 'profile', 'method', 'source_ref', 'occurred_at'}:
            raise ValueError('explicit single-owner allocation contract required')
        self.criterion(value['outcome_id'], value['criterion_id'], value['profile'])
        instant(value['occurred_at'])
        if value['method'] != 'single_owner_v1' or not value['source_ref']:
            raise ValueError('documented allocation method/source required')
        with self.transaction() as con:
            usage = next((r for r in self.records('usage', con=con) if r['observation_id'] == value['observation_id']), None)
            if usage is None or usage['outcome_id'] is not None:
                raise ValueError('only existing unallocated observations can be allocated')
            prior = [r for r in self.records('allocation', con=con) if r['observation_id'] == value['observation_id']]
            if prior and prior[0] != value:
                raise ValueError('observation already allocated exactly once')
            return self._put(con, 'allocation', value['allocation_id'], value)

    def collect_ci(self, export, mappings):
        """Consume explicit GitHub REST export; no token, network or CI dispatch.

        Mappings are inspected criterion receipts. Job success alone supplies no
        criterion semantics, so an unmapped green job grants no progress.
        """
        runs = export['workflow_runs']; checks = export['check_runs']
        for run in runs:
            if type(run['id']) is not int or type(run['run_attempt']) is not int or run['run_attempt'] < 1:
                raise ValueError('run and attempt identities required')
            row = {k: run.get(k) for k in ('id', 'run_attempt', 'head_sha', 'head_tree', 'status', 'conclusion', 'path', 'updated_at')}
            self.put('ci_run', str(run['id']) + '/' + str(run['run_attempt']) + '/' + digest(row), row)
        jobs = {(j['run_id'], j['run_attempt'], j['id']): j for j in export.get('jobs', [])}
        for receipt in mappings:
            row = dict(receipt); job = jobs[(row['run_id'], row['run_attempt'], row['job_id'])]
            run = next(r for r in runs if (r['id'], r['run_attempt']) == (row['run_id'], row['run_attempt']))
            if row['actual_tested_sha'] != run['head_sha'] or row['tested_tree'] != run['head_tree']:
                raise ValueError('CI checkout binding mismatch')
            conclusion = job['conclusion']
            if conclusion != 'success':
                row['result'] = 'skip' if conclusion == 'skipped' else ('unknown' if conclusion is None else 'fail')
            if job.get('target_cases_skipped') and row['result'] == 'pass':
                row['result'] = 'unknown'
            self.evidence(row)
        summary = {'workflow_runs': dict(Counter(r['conclusion'] for r in runs)),
                   'checks': dict(Counter(r['conclusion'] for r in checks)),
                   'run_count': len(runs), 'check_count': len(checks),
                   'observed_at': export['observed_at'], 'source_digest': digest(export),
                   'counts_are_not_progress': True}
        self.put('ci_export', summary['source_digest'], summary)
        return summary

    def readiness(self, profile, outcomes, periods, cutoff):
        baseline = self.baseline(); remaining = [r['outcome_id'] for r in outcomes if not r['fully_current_verified']]
        technical = [] if baseline['scope_authority'].get('measurement_scope_established') else ['scope_weights_proposed_not_agreed']
        calendar = list(technical)
        if not periods:
            calendar.append('no_complete_fixed_period_history')
        if not any(r['completed_count'] for r in periods):
            calendar.append('no_observed_comparable_first_verifications')
        regimes = self.records('regime', cutoff=cutoff)
        if len(regimes) != 1 or not regimes[0].get('unit_class') or regimes[0].get('available_human_capacity') is None:
            calendar.append('comparable_units_capacity_and_single_regime_not_established')
        if any(r['state'] in ('blocked', 'historical_start_unknown') for r in outcomes if r['outcome_id'] in remaining):
            calendar.append('remaining_work_blockers_or_start_unknown')
        tokens = list(technical)
        # v0.2 is a fresh-outcome model, not an estimator of residual started work.
        historical = baseline['criterion_assessments']
        for key in remaining:
            if any(k.startswith(key + '-') and (r.get('evidence_ids') or r.get('source_refs')) for k, r in historical.items()):
                tokens.append('v0.2_already_started_or_evidenced_remaining_work'); break
        if any(r['state'] != 'ready' for r in outcomes if r['outcome_id'] in remaining):
            tokens.append('v0.2_remaining_not_entirely_unstarted')
        boundary = self.records('boundary')[0]
        launches = self.records('launch', cutoff=cutoff)
        terminals = self.records('terminal', cutoff=cutoff)
        usage = self.records('usage', cutoff=cutoff)
        if (boundary.get('inventory_completeness') != 'complete'
                or not boundary.get('expected_launch_ids')
                or set(boundary['expected_launch_ids']) != {r['execution_id'] for r in launches}
                or {r['execution_id'] for r in launches} != {r['execution_id'] for r in terminals}):
            tokens.append('complete_launch_terminal_inventory_not_established')
        leaves = [r for r in usage if r['aggregation_level'] == 'leaf']
        if (not leaves or not boundary.get('expected_leaf_call_ids')
                or set(boundary['expected_leaf_call_ids']) != {r['unit_id'] for r in leaves}
                or any(r['counters']['input_tokens'] is None or r['counters']['output_tokens'] is None or r['counter_issues'] for r in leaves)):
            tokens.append('complete_observed_leaf_call_usage_not_established')
        if set(boundary.get('start_cohort_outcome_ids', [])) != set(baseline['profiles'][profile]['required_outcome_ids']):
            tokens.append('complete_start_cohort_including_failed_open_cases_not_established')
        if any(r['outcome_id'] in remaining for r in usage):
            tokens.append('v0.2_remaining_has_observed_usage')
        return {'technical_scope': {'ready': not technical, 'reasons': technical},
                'calendar': {'ready': not calendar, 'reasons': calendar},
                'tokens': {'ready': not tokens, 'reasons': tokens},
                'remaining_outcome_ids': remaining, 'numeric_forecast': None,
                'calibration_claim': 'not_established'}

    def forecast(self, value):
        required = {'forecast_id', 'snapshot_id', 'target_episode_id', 'end_point', 'issued_at', 'data_cutoff_at',
                    'method_version', 'seed', 'cohort_id', 'regime_id', 'source_refs', 'remaining_outcome_ids',
                    'conditions', 'unknowns', 'exclusions', 'p50', 'p85', 'kind'}
        if set(value) != required:
            raise ValueError('complete forecast provenance required')
        snapshots = {r['snapshot_id']: r for r in self.records('snapshot')}
        snap = snapshots.get(value['snapshot_id'])
        if snap is None or value['end_point'] != snap['end_point'] or value['data_cutoff_at'] != snap['cutoff_at']:
            raise ValueError('forecast must bind exact endpoint snapshot/cutoff')
        issued = instant(value['issued_at'])
        if not instant(value['data_cutoff_at']) <= issued <= instant(now()):
            raise ValueError('forecast must be prospective with a past data cutoff')
        if any(r['episode_id'] == value['target_episode_id'] and r['kind'] == 'technically_verified'
               and instant(r['occurred_at']) <= issued for r in self.records('work')):
            raise ValueError('target already verified; retrospective forecast is not prospective')
        if sorted(value['remaining_outcome_ids']) != sorted(snap['readiness']['remaining_outcome_ids']):
            raise ValueError('entire remaining roster required, not a cheap-success selection')
        if value['kind'] not in ('calendar', 'tokens'):
            raise ValueError('unsupported forecast kind')
        numeric = value['p50'] is not None or value['p85'] is not None
        if numeric:
            if not snap['readiness'][value['kind']]['ready']:
                raise ValueError('forecast prerequisites not met; no unsupported numeric forecast')
            if (type(value['p50']) not in (int, float) or type(value['p85']) not in (int, float)
                    or not 0 <= value['p50'] <= value['p85']):
                raise ValueError('ordered nonnegative model quantiles required')
            # MC-07 archives numbers from a separately qualified future model;
            # it does not calculate them or certify empirical calibration.
        if not value['conditions'] or not value['source_refs']:
            raise ValueError('blocked reasons and sources required')
        return self.put('forecast', value['forecast_id'], {**value, 'snapshot_digest': digest(snap),
                        'baseline_digest': snap['baseline_digest'], 'baseline_version': snap['baseline_version'],
                        'calibration_claim': 'not_established'})

    def observe_forecast(self, value):
        if set(value) - {'observation_id', 'forecast_id', 'status', 'observed_at', 'source_ref', 'completed_at'} or not {'observation_id', 'forecast_id', 'status', 'observed_at', 'source_ref'} <= set(value):
            raise ValueError('forecast observation metadata mismatch')
        forecast = next((r for r in self.records('forecast') if r['forecast_id'] == value['forecast_id']), None)
        if forecast is None or instant(value['observed_at']) < instant(forecast['issued_at']) or instant(value['observed_at']) > instant(now()):
            raise ValueError('unknown forecast or non-prospective observation')
        if value['status'] not in ('completed', 'open', 'scope_changed') or not value['source_ref']:
            raise ValueError('retain completed, open and scope-changed cases')
        if value.get('completed_at') and not instant(forecast['issued_at']) <= instant(value['completed_at']) <= instant(value['observed_at']):
            raise ValueError('completion must follow issue and precede observation')
        return self.put('forecast_observation', value['observation_id'], value)

    def calibration(self):
        groups = {}
        observations = self.records('forecast_observation')
        for f in self.records('forecast'):
            key = canonical([f['end_point'], f['baseline_digest'], f['cohort_id'], f['regime_id'], f['method_version']])
            group = groups.setdefault(key, {'issued': 0, 'completed': 0, 'open': 0, 'scope_changed': 0, 'late': 0})
            group['issued'] += 1
            rows = [r for r in observations if r['forecast_id'] == f['forecast_id']]
            latest = max(rows, key=lambda r: instant(r['observed_at'])) if rows else None
            status = latest['status'] if latest else 'open'
            group[status] += 1
            if status == 'completed' and f['kind'] == 'calendar' and f['p85'] is not None:
                when = instant(latest.get('completed_at', latest['observed_at']))
                group['late'] += when > instant(f['issued_at']) + timedelta(days=f['p85'])
        return {'groups': groups, 'observations_retained': len(observations), 'calibration_claim': 'not_established'}
