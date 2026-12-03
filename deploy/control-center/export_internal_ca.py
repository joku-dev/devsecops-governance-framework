#!/usr/bin/env python3
"""Export only the bundled HTTPS service's public root CA certificate.

Requires Python 3, OpenSSL and Docker Compose. Does not install client trust or
copy any CA private key. An existing, different destination is never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys


ROOT_CERTIFICATE = "/data/caddy/pki/authorities/local/root.crt"


def validate_certificate(content: str) -> tuple[str, str]:
    certificate = content.strip() + "\n"
    if not re.fullmatch(
        r"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\r\n]+\n-----END CERTIFICATE-----\n",
        certificate,
    ):
        raise ValueError("Export must contain exactly one public PEM certificate")
    der = ssl.PEM_cert_to_DER_cert(certificate)
    decoded = subprocess.run(
        ["openssl", "x509", "-noout", "-text"], input=certificate,
        capture_output=True, text=True, check=True,
    )
    if not re.search(r"\bCA:TRUE\b", decoded.stdout):
        raise ValueError("Exported certificate is not a certificate authority")
    fingerprint = ":".join(f"{byte:02X}" for byte in hashlib.sha256(der).digest())
    return certificate, fingerprint


def export_root(compose: list[str], output: Path) -> str:
    result = subprocess.run(
        [*compose, "exec", "-T", "https", "cat", ROOT_CERTIFICATE],
        capture_output=True, text=True, check=True,
    )
    certificate, fingerprint = validate_certificate(result.stdout)
    # Exclusive creation also prevents following an existing destination symlink.
    try:
        descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        if output.is_symlink() or not output.is_file() or output.read_text() != certificate:
            raise ValueError("Destination already exists with different content; choose a new output path") from None
    else:
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            stream.write(certificate)
    return fingerprint


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--project-name", help="The same Compose project name used at installation")
    parser.add_argument("--issuer-ca", action="store_true", help="Include the optional identity-provider CA overlay")
    args = parser.parse_args()
    deployment = Path(__file__).resolve().parent
    compose = ["docker", "compose", "--env-file", str(args.env_file.resolve())]
    if args.project_name:
        compose += ["--project-name", args.project_name]
    for name in ("compose.yaml", "compose.oidc.yaml", "compose.internal-https.yaml"):
        compose += ["-f", str(deployment / name)]
    if args.issuer_ca:
        compose += ["-f", str(deployment / "compose.oidc-ca.yaml")]
    try:
        fingerprint = export_root(compose, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        # Do not print arbitrary captured container/command output.
        print(f"Public CA export failed: {error}", file=sys.stderr)
        return 1
    print(f"Public root certificate: {args.output.resolve()}")
    print(f"SHA-256 fingerprint: {fingerprint}")
    print("Verify this fingerprint when distributing trust. No private key was exported.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
