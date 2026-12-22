"""Local operator CLI boundary for signed quiesced snapshots.

No network/HTTP request can select these paths or keys. Operator configuration
and independent backup trust/key material remain outside the restored state.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import uuid

from .backups import BackupError, MAX_BUNDLE_BYTES
from .crypto import CryptographySigner
from .packaging import load_trust_registry
from .snapshots import backup_runtime, declared_closure_profiles, restore_runtime, snapshot_context


def _read_private(path, limit, *, exact=None):
    path = Path(path)
    if not path.is_absolute():
        raise BackupError('backup_operator_absolute_path_required')
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                             | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_CLOEXEC', 0))
        info = os.fstat(descriptor)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1 or info.st_size > limit):
            raise BackupError('backup_operator_private_file_required')
        with os.fdopen(descriptor, 'rb') as stream:
            descriptor = None
            raw = stream.read(limit + 1)
        if len(raw) > limit or exact is not None and len(raw) != exact:
            raise BackupError('backup_operator_file_size_invalid')
        return raw
    except (OSError, ValueError) as error:
        if isinstance(error, BackupError):
            raise
        raise BackupError('backup_operator_file_unavailable') from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _publish(path, content):
    path = Path(path)
    if not path.is_absolute() or path.parent.is_symlink():
        raise BackupError('backup_operator_absolute_path_required')
    parent = descriptor = None
    try:
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
        info = os.fstat(parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise BackupError('backup_operator_private_directory_required')
        temporary = '.axiom-backup-' + uuid.uuid4().hex + '.tmp'
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                             | getattr(os, 'O_NOFOLLOW', 0), 0o600, dir_fd=parent)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                descriptor = None
                stream.write(content); stream.flush(); os.fsync(stream.fileno())
            # Atomic publication without replacing an existing operator file.
            os.link(temporary, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            os.fsync(parent)
        finally:
            os.unlink(temporary, dir_fd=parent)
    except (OSError, ValueError) as error:
        if isinstance(error, BackupError):
            raise
        raise BackupError('backup_operator_publish_failed') from None
    finally:
        if descriptor is not None: os.close(descriptor)
        if parent is not None: os.close(parent)



def _historical_context(config, args):
    path = getattr(args, 'snapshot_context_file', None)
    if path is None: return None
    if args.action != 'restore-runtime': raise BackupError('snapshot_operator_context_restore_only')
    from .application import strict_json
    from .contracts import canonical_json
    from . import streaming_snapshots as streams
    try:
        value = strict_json(_read_private(path, 256 * 1024))
        canonical_json(value)
        if type(value) is not dict or type(value.get('schema_version')) is not int or value['schema_version'] != 2:
            raise ValueError()
        selected = getattr(args, 'snapshot_profile', 'legacy-v2')
        baseargs = {key: getattr(args, key) for key in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        baseargs['signing_key_id'] = args.backup_signing_key_id
        # Private operator intent supplies this independently of archive bytes.
        # Absence means the historical contract, never today's default features.
        baseargs['closure_profiles'] = declared_closure_profiles(value)
        if selected == 'legacy-v2': expected = snapshot_context(config, schema_version=2, **baseargs)
        elif selected == 'stream-v1': expected = streams.snapshot_context(config, schema_version=2, **baseargs)
        elif selected == 'queue-v1':
            expected = streams._checkpoint_target_context(config, schema_version=2, **baseargs,
                source_identity=value['source_binding'], state_digest=value['source_state_digest'],
                package_binding=streams._historical_package_binding(value['package_binding']))
            import re
            if any(type(value[key]) is not str or not re.fullmatch('[a-f0-9]{128}', value[key]) for key in ('source_binding', 'source_state_digest')):
                raise ValueError()
        else: raise ValueError()
        if canonical_json(value) != canonical_json(expected): raise ValueError()
        return value
    except (ValueError, KeyError, TypeError, RecursionError):
        raise BackupError('snapshot_operator_historical_context_invalid') from None


def operate(config, args):
    fields = ['snapshot_file', 'backup_key_file', 'backup_trust_registry']
    if args.action == 'backup-runtime': fields.append('backup_signing_key')
    if getattr(args,'snapshot_context_file',None) is not None: fields.append('snapshot_context_file')
    historical = _historical_context(config, args)
    root = Path(config['state_root']).resolve()
    for field in fields:
        selected = Path(getattr(args, field))
        if not selected.is_absolute() or selected.resolve().is_relative_to(root):
            raise BackupError('backup_operator_external_absolute_path_required')
    key = _read_private(args.backup_key_file, 32, exact=32)
    verifier = CryptographySigner(load_trust_registry(args.backup_trust_registry))
    selected_profile = getattr(args, 'snapshot_profile', 'legacy-v2')
    if selected_profile == 'queue-v1':
        from . import streaming_snapshots as streaming
        from .snapshot_closure import validate_closure
        if args.action == 'backup-runtime':
            result = streaming.backup_checkpoint(config, args.snapshot_file,
                deployment_id=args.deployment_id, runtime_revision=args.runtime_revision,
                snapshot_id=args.snapshot_id, encryption_key=key, signer=verifier,
                key_id=args.backup_signing_key_id, private_key_path=args.backup_signing_key,
                validate_closure=validate_closure)
            return {'operation': 'backup', 'status': 'completed', 'snapshot_id': args.snapshot_id,
                'snapshot': result, 'scope': 'same_package_single_host_source_available_queue_checkpoint',
                'keys_included': False, 'configuration_included': False}
        from .bootstrap import load_config
        source_path = getattr(args, 'source_config', None)
        if historical is None and (not source_path or not Path(source_path).is_absolute()):
            raise BackupError('backup_operator_private_source_config_required')
        source = load_config(source_path) if historical is None else None
        expected = historical if historical is not None else streaming.checkpoint_context(source, deployment_id=args.deployment_id,
            runtime_revision=args.runtime_revision, snapshot_id=args.snapshot_id,
            signing_key_id=args.backup_signing_key_id)
        result = streaming.restore_checkpoint(config, args.snapshot_file, expected_context=expected,
            encryption_key=key, verifier=verifier, validate_closure=validate_closure)
        return {'operation': 'restore_to_fresh_gated_destination', 'status': 'completed',
            'snapshot_id': args.snapshot_id, 'restored': result,
            'scope': 'same_package_single_host_source_available_queue_checkpoint',
            'keys_included': False, 'configuration_included': False}
    if args.action == 'backup-runtime':
        from .recovery import require_terminal_snapshot
        require_terminal_snapshot(config)
    if selected_profile == 'stream-v1':
        from . import streaming_snapshots as streaming
        from .snapshot_closure import validate_closure
        if args.action == 'backup-runtime':
            result = streaming.backup_runtime(config, args.snapshot_file,
                deployment_id=args.deployment_id, runtime_revision=args.runtime_revision,
                snapshot_id=args.snapshot_id, encryption_key=key, signer=verifier,
                key_id=args.backup_signing_key_id, private_key_path=args.backup_signing_key,
                validate_closure=validate_closure)
            return {'operation': 'backup', 'status': 'completed', 'snapshot_id': args.snapshot_id,
                    'snapshot': result, 'scope': 'single_host_quiesced_native_runtime',
                    'keys_included': False, 'configuration_included': False}
        expected = historical if historical is not None else streaming.snapshot_context(config, deployment_id=args.deployment_id,
            runtime_revision=args.runtime_revision, snapshot_id=args.snapshot_id,
            signing_key_id=args.backup_signing_key_id)
        result = streaming.restore_runtime(config, args.snapshot_file, expected_context=expected,
            encryption_key=key, verifier=verifier, validate_closure=validate_closure)
        return {'operation': 'restore_to_fresh_destination', 'status': 'completed',
                'snapshot_id': args.snapshot_id, 'restored': result,
                'scope': 'single_host_quiesced_native_runtime',
                'sessions': 'reauthentication_required', 'production_acceptance': False}
    if selected_profile != 'legacy-v2':
        raise BackupError('snapshot_operator_profile_invalid')
    if args.action == 'backup-runtime':
        raw = backup_runtime(config, deployment_id=args.deployment_id, runtime_revision=args.runtime_revision,
            snapshot_id=args.snapshot_id, encryption_key=key, signer=verifier,
            key_id=args.backup_signing_key_id, private_key_path=args.backup_signing_key)
        _publish(args.snapshot_file, raw)
        return {'operation': 'backup', 'status': 'completed', 'snapshot_id': args.snapshot_id,
                'size_bytes': len(raw), 'scope': 'single_host_quiesced_native_runtime',
                'keys_included': False, 'configuration_included': False}
    expected = historical if historical is not None else snapshot_context(config, deployment_id=args.deployment_id, runtime_revision=args.runtime_revision,
        snapshot_id=args.snapshot_id, signing_key_id=args.backup_signing_key_id)
    raw = _read_private(args.snapshot_file, MAX_BUNDLE_BYTES)
    result = restore_runtime(config, raw, expected_context=expected, encryption_key=key, verifier=verifier)
    return {'operation': 'restore_to_fresh_destination', 'status': 'completed', 'snapshot_id': args.snapshot_id,
            'restored': result, 'scope': 'single_host_quiesced_native_runtime',
            'sessions': 'reauthentication_required', 'production_acceptance': False}
