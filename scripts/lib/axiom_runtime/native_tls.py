"""Native TLS 1.3 transport; identity and repository authority remain separate."""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import os
from pathlib import Path
import ssl
import stat
import sys
import tempfile

from .permissions import read_private_configuration

MAXIMUM_BYTES = 512 * 1024
PROFILE = 'axiom-native-tls13-v1'


def _absolute(path):
    value = Path(path).expanduser()
    if not value.is_absolute():
        raise ValueError('native_tls_absolute_files_required')
    return value


def _certificate_bytes(path):
    path = _absolute(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('native_tls_material_invalid')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022
                or info.st_uid not in {0, os.geteuid()}):
            raise ValueError('native_tls_material_invalid')
        raw = stream.read(MAXIMUM_BYTES + 1)
        if not raw or len(raw) > MAXIMUM_BYTES:
            raise ValueError('native_tls_material_invalid')
        return raw


@dataclass(frozen=True)
class NativeTLS:
    context: ssl.SSLContext
    material_id: str


def _checked_material(certificate_file, private_key_file):
    """Check protected descriptors once, then load their exact bytes into SSL.

    Temporary PEMs use unlinked private descriptors, never an immutable release.
    Uvicorn receives the loaded context, not source paths
    that could change between permission checking and SSL's subsequent open.
    """
    if not ssl.HAS_TLSv1_3 or sys.platform not in ('linux', 'darwin'):
        raise ValueError('native_tls13_unavailable')
    try:
        certificate = _certificate_bytes(certificate_file)
        key = read_private_configuration(_absolute(private_key_file), maximum_bytes=MAXIMUM_BYTES)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        with tempfile.TemporaryFile() as certificate_stream, tempfile.TemporaryFile() as key_stream:
            for stream, raw in ((certificate_stream, certificate), (key_stream, key)):
                os.fchmod(stream.fileno(), 0o600)
                stream.write(raw); stream.flush(); stream.seek(0)
            descriptors = Path('/proc/self/fd' if sys.platform == 'linux' else '/dev/fd')
            context.load_cert_chain(descriptors/str(certificate_stream.fileno()),
                                    descriptors/str(key_stream.fileno()), password=lambda: b'')
        material_id = hashlib.sha512(PROFILE.encode()+b'\0'+len(certificate).to_bytes(8, 'big')+certificate+key).hexdigest()
        return NativeTLS(context, material_id), certificate, key
    except (OSError, ValueError, TypeError):
        # PEM, passphrase, paths and OS diagnostics stay out of public errors.
        raise ValueError('native_tls_material_invalid') from None


def load_server_tls(certificate_file, private_key_file):
    return _checked_material(certificate_file, private_key_file)[0]


def _deployment_selection(certificate_file, private_key_file, health_ca_file):
    selected, certificate, key = _checked_material(certificate_file, private_key_file)
    try:
        ca = _certificate_bytes(health_ca_file) if health_ca_file else b''
        if ca:
            ssl.create_default_context(cadata=ca.decode('ascii'))
    except (OSError, ValueError, UnicodeError, TypeError):
        raise ValueError('native_tls_material_invalid') from None
    metadata = {'profile': PROFILE,
                'bundle_id': hashlib.sha512(selected.material_id.encode()+b'\0'+ca).hexdigest(),
                'health_ca_provided': bool(ca)}
    files = {'server-certificate.pem': certificate, 'server-private-key.pem': key}
    if ca:files['health-ca.pem'] = ca
    return metadata, files


def deployment_metadata(certificate_file, private_key_file, health_ca_file=None):
    return _deployment_selection(certificate_file, private_key_file, health_ca_file)[0]


def deployment_material(certificate_file, private_key_file, health_ca_file=None):
    """Secret controller-to-Ansible data; every consumer must use no_log.

    Copy the checked descriptor bytes, never reopen the operator paths later.
    This function is not an API projection, ordinary diagnostic or public receipt.
    """
    metadata, files = _deployment_selection(certificate_file, private_key_file, health_ca_file)
    return {**metadata, 'files': [{'name': name, 'sha512': hashlib.sha512(raw).hexdigest(),
                'size_bytes': len(raw), 'content_base64': base64.b64encode(raw).decode()}
               for name, raw in files.items()]}
