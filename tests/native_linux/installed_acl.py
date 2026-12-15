"""Read SYNTHETIC root-owned ACL fixtures as the installed service account."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys


def check_read(reader, path, allowed):
    # A kernel refusal alone cannot demonstrate a decision by the application.
    expected = b'SYNTHETIC private configuration'
    if path.read_bytes() != expected:
        raise ValueError('acl_fixture_unreadable')
    try:
        observed = reader(path)
    except ValueError as exc:
        if allowed or exc.args != ('runtime_configuration_requires_private_regular_file',):
            raise
    else:
        if not allowed or observed != expected:
            raise ValueError('installed_acl_decision_mismatch')


def probe(release, directory, uid, digest):
    if uid <= 0 or os.getuid() != uid or os.geteuid() != uid:
        raise ValueError('installed_service_identity_required')
    path = release / 'scripts/lib/axiom_runtime/permissions.py'
    if path.resolve(strict=True) != path or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('installed_reader_source_mismatch')
    spec = importlib.util.spec_from_file_location('installed_permissions', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases = {'reader': True, 'masked-user': True, 'extra-user': False,
             'owning-group': False, 'named-group': False}
    for name, allowed in cases.items():
        check_read(module.read_private_configuration, directory / name, allowed)
    return {'reader_sha256': digest, 'cases': list(cases), 'passed': True}


if __name__ == '__main__':
    print(json.dumps(probe(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4])))
