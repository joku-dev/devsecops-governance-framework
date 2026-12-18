"""Bounded SYN timing for the new PostgreSQL compatibility child only.

No test result, backend privileges or runtime methods are changed. Only
completed calls on the initiating thread contribute to the nested totals.
"""
import re
import sys
import threading
import time

_PREFIX = 'SYN producer ms '
_FIELDS = ('elapsed', 'process_cpu', 'sql_calls', 'sql', 'commit_calls', 'commit',
           'closure', 'heartbeat')
_RECORD = re.compile(r'([a-z_]{1,32}) ([01])' + r' ([0-9]{1,9})' * len(_FIELDS))


def summary(stderr, stages):
    """Reconstruct numeric evidence only. Never echo a child line or SQL."""
    if isinstance(stderr, bytes):
        stderr = stderr.decode('utf-8', errors='replace')
    latest = {}
    # A kill can truncate a numeric field. Accept only newline-terminated records.
    for line in (stderr or '').split('\n')[:-1]:
        if len(line) > 160 or not line.startswith(_PREFIX):
            continue
        match = _RECORD.fullmatch(line[len(_PREFIX):])
        if match and match[1] in stages:
            stage, monitored, *values = match.groups()
            latest[stage] = (int(monitored), *map(int, values))
    if not latest:
        return None
    return ('SYN producer cumulative ms (stage monitored ' + ' '.join(_FIELDS) + '): ' +
            ' | '.join(stage + ' ' + ' '.join(map(str, values)) for stage, values in latest.items()))


class Timing:
    def __init__(self):
        self.start = time.monotonic_ns()
        self.cpu = time.process_time_ns()
        self.owner = threading.get_ident()
        self.stage = None
        self.last = self.start
        self.monitor = None
        self.pending = {}
        self.totals = dict(sql=0, commit=0, closure=0, heartbeat=0)
        self.calls = dict(sql=0, commit=0)

    def attach(self, execute, closure, heartbeat):
        """Use a free local monitoring slot, with wall/CPU fallback."""
        monitor = getattr(sys, 'monitoring', None)
        if monitor is None:
            return
        try:
            self.codes = {execute.__code__: 'sql', closure.__code__: 'closure',
                          heartbeat.__code__: 'heartbeat'}
            slot = 4
            monitor.use_tool_id(slot, 'AXIOM SYN producer timings')
            self.monitor = monitor, slot
            monitor.register_callback(slot, monitor.events.PY_START, self._enter)
            monitor.register_callback(slot, monitor.events.PY_RETURN, self._leave)
            for code in self.codes:
                monitor.set_local_events(slot, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        except Exception:
            self.close()

    def close(self):
        if self.monitor is not None:
            monitor, slot = self.monitor
            self.monitor = None
            try:
                for code in self.codes:
                    monitor.set_local_events(slot, code, 0)
                for event in (monitor.events.PY_START, monitor.events.PY_RETURN):
                    monitor.register_callback(slot, event, None)
                monitor.free_tool_id(slot)
            except Exception:
                pass  # Dedicated child exits next. Do not mask the test failure.

    def _enter(self, code, offset):
        if threading.get_ident() != self.owner:
            return
        key = self.codes[code]
        if key == 'sql':
            # No query text, parameter, local object or frame is retained.
            try:
                query = sys._getframe(1).f_locals.get('query')
                if type(query) is str and query == 'COMMIT':
                    key = 'commit'
            except Exception:
                pass
        self.pending[code] = (key, time.monotonic_ns())

    def _leave(self, code, offset, result):
        if threading.get_ident() != self.owner:
            return
        entry = self.pending.pop(code, None)
        if entry is None:
            return
        key, start = entry
        now = time.monotonic_ns()
        self.totals[key] += now - start
        if key in self.calls:
            self.calls[key] += 1
        if key == 'heartbeat' and now - self.last >= 30_000_000_000:
            self.mark(self.stage)

    def mark(self, stage):
        try:
            self.stage = stage
            self.last = time.monotonic_ns()
            values = [self.last - self.start, time.process_time_ns() - self.cpu]
            fields = [v // 1_000_000 for v in values]
            for key, duration in self.totals.items():
                if key in self.calls:
                    fields.append(self.calls[key])
                fields.append(duration // 1_000_000)
            print(_PREFIX + stage, int(self.monitor is not None), *fields, file=sys.stderr, flush=True)
        except Exception:
            pass  # The diagnostic stream must not decide the child outcome.
