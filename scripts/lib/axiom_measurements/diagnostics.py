"""Deterministic private diagnostics of existing logs; no recorder or execution."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shlex

TAIL_BYTES = 64 * 1024
PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT\S+\s+")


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
    with log.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
            size += len(chunk)
            tail_bytes.extend(chunk)
            if len(tail_bytes) > TAIL_BYTES:
                del tail_bytes[:-TAIL_BYTES]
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
            "limits": ["Unknown test, prior phase or duration stays null; no inference from dots or file times.",
                       "Output is private and may contain sensitive argv or an explicitly requested excerpt.",
                       "Raw log remains the authority; the last bounded failure is not a full failure inventory."]}
