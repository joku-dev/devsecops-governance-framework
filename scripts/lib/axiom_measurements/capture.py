"""Durable metadata capture before result validation, with owned-process cleanup."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

from .core import Store, canonical, identifier, now
from .usage import Normalizer

MAX_LINE = 1024 * 1024


class Capture:
    def __init__(self, directory, context):
        allowed = {'capture_id', 'execution_id', 'parent_execution_id', 'coverage_group', 'outcome_id',
                   'criterion_id', 'profile', 'started_at', 'source_revision', 'source_context', 'role_id',
                   'requested_model', 'overhead_reason', 'cancellation_file', 'baseline_path', 'baseline_digest', 'synthetic',
                   'source_digest', 'normalization', 'central_store', 'client_version'}
        if set(context) - allowed:
            raise ValueError('capture context accepts metadata only')
        self.directory = Path(directory)
        self.context = context
        self.store = Store(self.directory / 'usage.sqlite3')
        self.central = Store(context['central_store']) if context.get('central_store') else None
        if context.get('baseline_digest'):
            from .core import digest, validate_baseline
            if self.central is None or context.get('baseline_path'):
                raise ValueError('one central baseline required')
            baseline = validate_baseline(self.central.baseline())
            if digest(baseline) != context['baseline_digest']:
                raise ValueError('capture baseline mismatch')
            self.store.put('baseline', baseline['baseline_id'], baseline)
        elif context.get('baseline_path'):
            baseline = json.loads(Path(context['baseline_path']).read_text())
            from .core import validate_baseline
            validate_baseline(baseline)
            self.store.put('baseline', baseline['baseline_id'], baseline)
        self.normalizer = Normalizer(context)
        self.errors = []
        self.store.put('launch', context['execution_id'], context)
        if self.central:
            self.central.put('launch', context['execution_id'], context)

    def accept(self, raw):
        value = self.normalizer.accept(raw)
        if value is not None:
            try:
                self.store.usage(value)  # FULL-synchronous commit before acknowledgement.
            except ValueError:
                from .core import digest
                self.store.put('usage_conflict', digest(value), value)
                self.errors.append('conflicting_usage_not_added')
                raise
            if self.central:
                self.central.usage(value)

    def reconcile(self, path):
        # Recovery/import is deterministic and idempotent, including interrupted tails.
        normalizer = Normalizer(self.context)
        if not Path(path).exists():
            return
        import hashlib
        self.store.put('capture_import', hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                       {'capture_id': self.context['capture_id'], 'source_sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest()})
        with Path(path).open('rb') as stream:
            while line := stream.readline(MAX_LINE + 1):
                if len(line) > MAX_LINE:
                    while line and not line.endswith(b'\n'):
                        line = stream.readline(MAX_LINE + 1)
                    normalizer.line += 1
                    continue
                value = normalizer.accept(line)
                if value is not None:
                    try:
                        self.store.usage(value)
                    except ValueError:
                        from .core import digest
                        self.store.put('usage_conflict', digest(value), value)
                        self.errors.append('conflicting_usage_not_added')

    def finish(self, *, code, timed_out=False, cancelled=False, process_started=False, validation='not_performed', error_type=None):
        value = {'execution_id': self.context['execution_id'], 'capture_id': self.context['capture_id'],
                 'finished_at': now(), 'exit_code': code, 'timed_out': timed_out, 'cancelled': cancelled,
                 'process_started': process_started, 'result_validation_status': validation,
                 'process_status': 'cancelled' if cancelled else ('failed' if timed_out or code not in (0, None)
                     or (not process_started and error_type) else ('succeeded' if code == 0 else 'unknown')),
                 'error_type': error_type, 'recorder_errors': self.errors}
        self.store.put('terminal', self.context['execution_id'], value)
        if self.central:
            self.central.put('terminal', self.context['execution_id'], value)
        return value

    def summary(self):
        return self.store.usage_summary()

    def publish(self, target):
        if not target:
            return
        store = Store(target)
        for kind in ('launch', 'usage', 'terminal'):
            for row in self.store.records(kind):
                if kind == 'usage':
                    store.usage(row)
                else:
                    store.put(kind, row['execution_id'], row)


def run_process(command, directory, context, timeout, *, prompt=None, raw_stdout=None, stderr=None, cancel_file=None, passthrough=False):
    """No shell; caller explicitly chooses the command. No provider is auto-started.

    Metadata is committed for each received terminal usage event. Raw review
    streams retain their pre-existing private destination, never the ledger.
    """
    capture = Capture(directory, context)
    started = time.monotonic(); process = None; code = None; timed_out = cancelled = False
    error = None; reader_error = []; thread = None; writer = None
    raw = Path(raw_stdout).open('xb') if raw_stdout else None
    err = Path(stderr).open('xb') if stderr else None
    for stream in (raw, err):
        if stream is not None:
            os.fchmod(stream.fileno(), 0o600)

    def stop():
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL); process.wait(timeout=5)
            except ProcessLookupError:
                process.wait(timeout=5)

    def pump():
        dropping = False
        try:
            while chunk := process.stdout.readline(MAX_LINE + 1):
                if raw:
                    raw.write(chunk); raw.flush()
                elif passthrough:
                    sys.stdout.buffer.write(chunk); sys.stdout.buffer.flush()
                if dropping or len(chunk) > MAX_LINE:
                    if not dropping:
                        capture.normalizer.line += 1
                        capture.errors.append('oversize_provider_line')
                    dropping = not chunk.endswith(b'\n')
                    continue
                capture.accept(chunk)
        except BaseException as exc:
            reader_error.append(type(exc).__name__)

    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE if prompt is not None else None,
                                   stdout=subprocess.PIPE, stderr=err, start_new_session=True)
        capture.store.put('process_started', context['execution_id'], {'execution_id': context['execution_id'], 'pid': process.pid, 'at': now()})
        thread = threading.Thread(target=pump, daemon=True); thread.start()
        if prompt is not None:
            def send_prompt():
                try:
                    process.stdin.write(prompt.encode())
                except (BrokenPipeError, OSError):
                    pass
                finally:
                    try:
                        process.stdin.close()
                    except (BrokenPipeError, OSError):
                        pass
            writer = threading.Thread(target=send_prompt, daemon=True); writer.start()
        while process.poll() is None:
            if cancel_file and Path(cancel_file).exists():
                cancelled = True; stop(); break
            if time.monotonic() - started >= timeout:
                timed_out = True; stop(); break
            if reader_error:
                raise ValueError('metadata recorder failed')
            time.sleep(.02)
        code = process.wait(timeout=5)
    except KeyboardInterrupt:
        cancelled = True; stop()
        code = process.returncode if process else None
    except BaseException as exc:
        error = type(exc).__name__; stop()
        code = process.returncode if process else None
    finally:
        if writer:
            writer.join(timeout=2)
        if thread:
            thread.join(timeout=5)
            if thread.is_alive():
                error = error or 'stdout_descendant_did_not_close'
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                thread.join(timeout=2)
        for stream in (raw, err):
            if stream:
                stream.flush(); os.fsync(stream.fileno()); stream.close()
        if process and process.stdout:
            process.stdout.close()
        capture.errors.extend(reader_error)
        capture.store.put('process_result', context['execution_id'], {
            'execution_id': context['execution_id'], 'exit_code': code, 'timed_out': timed_out,
            'cancelled': cancelled, 'process_started': process is not None,
            'error_type': error, 'elapsed_seconds': time.monotonic() - started})
    return capture, {'exit_code': code, 'timed_out': timed_out, 'cancelled': cancelled,
                     'process_started': process is not None, 'error_type': error}
