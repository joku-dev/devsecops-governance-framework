"""Deterministic private diagnostics of existing logs; no recorder or execution."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shlex

TAIL_BYTES = 64 * 1024
PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT\S+\s+")
NATIVE_CONTEXT_PREFIX = 'AXIOM_NATIVE_INTAKE_CONTEXT '
CONTEXT_BYTES = 4096


def native_intake_context(value):
    """Finite test-only projection; no payload, actor, path or exception text."""
    if type(value) is not dict or value.get('profile') != 'axiom-native-intake-test/1':
        return None
    def choice(v, allowed): return v if type(v) is str and v in allowed else None
    def integer(v): return v if type(v) is int and 0 <= v <= 2147483647 else None
    def number(v): return v if type(v) in (int, float) and 0 <= v <= 2147483647 and math.isfinite(v) else None
    def identifier(v, pattern): return v if type(v) is str and re.fullmatch(pattern, v) else None
    states = ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'outcome_unknown')
    out = {'profile': 'axiom-native-intake-test/1', 'synthetic_fixture': True,
        'test_id': identifier(value.get('test_id'), r'test_axiom_runtime_native_measured_result_intake\.[A-Za-z0-9_.]{1,400}'),
        'source_kind': choice(value.get('source_kind'), ('assess_measured', 'assess_consolidated')),
        'state': choice(value.get('state'), states), 'expected_state': choice(value.get('expected_state'), states),
        'attempt': integer(value.get('attempt')), 'error_present': value.get('error_present') is True,
        'job_error': choice(value.get('job_error'), ('native_manual_deadline_exceeded', 'handler_failed', 'worker_lease_lost')),
        'exception_present': value.get('exception_present') is True,
        'elapsed_seconds': number(value.get('elapsed_seconds')),
        'elapsed_scope': 'fixture outer call, including enqueue/claim/handler/finish; not handler-only time',
        'last_completed_step': choice(value.get('last_completed_step'), ('parent', 'prepare_report', 'enqueue', 'run_one')),
        'handler_checkpoint': None, 'handler_seconds': None,
        'phase_seconds': {k: number(value.get('phase_seconds', {}).get(k)) if type(value.get('phase_seconds')) is dict else None
                          for k in ('parent', 'prepare_report', 'enqueue', 'run_one')},
        'events': None, 'receipt_slots': None}
    for key in ('parent_job_id', 'report_parent_job_id', 'report_job_id', 'queued_job_id', 'intake_job_id'):
        out[key] = identifier(value.get(key), r'job_[a-f0-9]{32}')
    if type(value.get('events')) is list:
        kinds = (*states, 'submitted', 'approved', 'approval_revoked', 'approval_required', 'started', 'lease_recovered', 'recovery_review_released')
        out['events'] = [{'sequence': integer(r.get('sequence')), 'kind': choice(r.get('kind'), kinds)}
                         for r in value['events'][-8:] if type(r) is dict]
    if type(value.get('receipt_slots')) is list:
        out['receipt_slots'] = [{
            'slot': choice(r.get('slot'), ('started', 'record', 'finished')),
            'expected_id': identifier(r.get('expected_id'), r'[a-f0-9]{32}'),
            'observed_id': identifier(r.get('observed_id'), r'[a-f0-9]{32}'),
            'phase': (choice(r.get('phase'), ('started', 'finished'))
                      if r.get('metadata_binding_ok') is True and r.get('present') is True
                      and r.get('read_status') == 'observed' and r.get('phase') == r.get('slot') else None),
            'present': r.get('present') if type(r.get('present')) is bool else None,
            'metadata_binding_ok': r.get('metadata_binding_ok') if type(r.get('metadata_binding_ok')) is bool else None,
            'read_status': choice(r.get('read_status'), ('observed', 'absent', 'unavailable'))}
            for r in value['receipt_slots'][:3] if type(r) is dict]
    return out if len(json.dumps(out, allow_nan=False).encode()) <= CONTEXT_BYTES else None


def _context_line(raw):
    line = PREFIX.sub('', raw.decode('utf-8', errors='replace'))
    if not line.startswith(NATIVE_CONTEXT_PREFIX): return False, None
    try: value = native_intake_context(json.loads(line[len(NATIVE_CONTEXT_PREFIX):]))
    except (ValueError, RecursionError): value = None
    return True, value


def summarize(log: Path, phase: str, *, command_file: Path | None = None,
              private_excerpt: bool = False) -> dict:
    if not phase or len(phase) > 160 or any(ord(c) < 32 for c in phase):
        raise ValueError("bounded diagnostic phase required")
    log = Path(log)
    if not log.is_file() or log.is_symlink():
        raise ValueError("regular existing log required")
    checksum = hashlib.sha256()
    tail_bytes = bytearray()
    size = 0
    pending = bytearray(); discard = False; marker_seen = False; context = None; prefix_unresolved = False
    with log.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
            size += len(chunk)
            tail_bytes.extend(chunk)
            if len(tail_bytes) > TAIL_BYTES:
                del tail_bytes[:-TAIL_BYTES]
            # The complete stream is already read for hashing. Retain one small
            # declared context even when later container cleanup eclipses the tail.
            parts = chunk.split(b'\n')
            for index, part in enumerate(parts):
                if not discard:
                    if len(pending) + len(part) > CONTEXT_BYTES:
                        head = (bytes(pending) + part[:CONTEXT_BYTES])[:CONTEXT_BYTES]
                        seen, _ = _context_line(head)
                        if seen:
                            marker_seen = True; context = None; prefix_unresolved = False
                        elif re.fullmatch(rb'\d{4}-\d\d-\d\dT\S+', head):
                            # A malformed unbounded timestamp can hide a later
                            # marker. Do not retain older context as the latest.
                            context = None; prefix_unresolved = True
                        pending.clear(); discard = True
                    else: pending.extend(part)
                if index < len(parts) - 1:
                    if not discard:
                        seen, parsed = _context_line(pending)
                        if seen: marker_seen = True; context = parsed; prefix_unresolved = False
                    pending.clear(); discard = False
    if pending and not discard:
        seen, parsed = _context_line(pending)
        if seen: marker_seen = True; context = parsed; prefix_unresolved = False
    # Hash and bounded tail must describe exactly the same consumed bytes.
    tail = tail_bytes.decode("utf-8", errors="replace")
    lines = [PREFIX.sub("", line) for line in tail.splitlines()]
    headers = [(i, line) for i, line in enumerate(lines) if re.match(r"^(FAIL|ERROR):\s+", line)]
    starts = [i for i, line in enumerate(lines) if line.startswith("Traceback (most recent call last):")]
    affected = headers[-1][1].split(":", 1)[1].strip()[:512] if headers else None
    successful = [line[:-7] for line in lines if line.startswith("test") and line.endswith(" ... ok")]
    durations = [re.fullmatch(r"Ran (\d+) tests? in ([0-9]+(?:\.[0-9]+)?)s", line) for line in lines]
    durations = [match for match in durations if match]
    errors = [re.match(r"^((?:[A-Za-z_][A-Za-z0-9_.]*)?(?:Error|Exception))(?::|$)", line) for line in lines]
    errors = [match.group(1) for match in errors if match]
    command = None
    command_ref = None
    if command_file:
        command_file = Path(command_file)
        if not command_file.is_file() or command_file.is_symlink():
            raise ValueError("regular command file required")
        with command_file.open("rb") as stream:
            raw = stream.read(TAIL_BYTES + 1)
        if len(raw) > TAIL_BYTES:
            raise ValueError("bounded command file required")
        value = json.loads(raw)
        if (not isinstance(value, list) or not 1 <= len(value) <= 128
                or any(not isinstance(arg, str) or len(arg) > 4096 or "\0" in arg for arg in value)):
            raise ValueError("command file must contain an argv array")
        command = shlex.join(value)
        command_ref = {"path": str(Path(command_file).resolve()), "sha256": hashlib.sha256(raw).hexdigest()}
    start = headers[-1][0] if headers else (starts[-1] if starts else None)
    return {"profile": "axiom-existing-log-diagnostic/1.0", "phase": phase,
            "phase_source": "explicit caller label; not inferred from log contents",
            "affected_test": affected, "last_successful_test": successful[-1] if successful else None,
            "test_count": int(durations[-1].group(1)) if durations else None,
            "test_suite_seconds": float(durations[-1].group(2)) if durations else None,
            "duration_scope": "last unittest footer only; not process or wall-clock time" if durations else "unknown",
            "error_type": errors[-1] if errors else None,
            "source_log": {"path": str(log.resolve()), "sha256": checksum.hexdigest(), "bytes": size},
            "inspected_tail_bytes": min(size, TAIL_BYTES), "tail_truncated": size > TAIL_BYTES,
            "private_excerpt": "\n".join(lines[start:start + 30])[:8192] if private_excerpt and start is not None else None,
            "reproduction_command": command, "command_source": command_ref,
            "execution_performed": False, "usage_recorded": False,
            "native_intake_context": context, "native_context_marker_seen": marker_seen,
            "native_context_prefix_unresolved": prefix_unresolved,
            "native_context_scope": "Last bounded marker in the same complete hashed stream; declared log data, not execution attestation. Invalid last marker or unresolved oversized timestamp prefix stays null.",
            "limits": ["Unknown test, prior phase or duration stays null; no inference from dots or file times.",
                       "Output is private and may contain sensitive argv or an explicitly requested excerpt.",
                       "Raw log remains the authority; the last bounded failure is not a full failure inventory."]}
