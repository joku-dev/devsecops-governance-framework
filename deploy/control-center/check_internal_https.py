#!/usr/bin/env python3
"""Run the actual internal-CA containers in a unique disposable Compose project.

Uses generated test-only identity material. Requires Docker Compose, OpenSSL and
host port 443 on loopback. Never disables TLS verification. Only this test project's
volumes are removed; normal installation/update commands must preserve the CA.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import uuid

from export_internal_ca import validate_certificate


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    deployment = root / "deploy/control-center"
    project = "axiom-https-test-" + uuid.uuid4().hex[:12]
    issuer = "https://idp.axiom.test:9444"
    origin = "https://axiom.test"
    # Existing operator environment variables must not override disposable inputs.
    environment = {key: value for key, value in os.environ.items() if not key.startswith("AXIOM_")}
    with tempfile.TemporaryDirectory(prefix=project + "-") as directory:
        folder = Path(directory)
        folder.chmod(0o755)
        test_secret_path, policy = folder / "secret", folder / "authorization.json"
        test_secret_path.write_text("disposable-https-test-client-secret", encoding="ascii")
        policy.write_text(json.dumps({"version": 1, "grants": [{
            "issuer": issuer, "group": "axiom-readers", "role": "reader",
            "repositories": ["joku-dev/ha-CPsWMS"],
        }]}), encoding="utf-8")
        cert, key = folder / "idp.crt", folder / "idp.key"
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=idp.axiom.test", "-addext", "subjectAltName=DNS:idp.axiom.test",
            "-addext", "basicConstraints=critical,CA:TRUE", "-keyout", str(key), "-out", str(cert),
        ], check=True, capture_output=True)
        for path in (test_secret_path, policy, cert, key):
            path.chmod(0o444)  # Disposable test material only; readable by container UID 65532.
        env_file = folder / "test.env"
        env_file.write_text("\n".join([
            f"AXIOM_PUBLIC_ORIGIN={origin}", "AXIOM_HTTPS_BIND_ADDRESS=127.0.0.1",
            f"AXIOM_OIDC_ISSUER={issuer}", "AXIOM_OIDC_CLIENT_ID=axiom-https-test",
            f"AXIOM_OIDC_SECRET_PATH={test_secret_path}", f"AXIOM_AUTHORIZATION_PATH={policy}",
            f"AXIOM_OIDC_CA_PATH={cert}", "",
        ]), encoding="utf-8")

        provider = (
            "from pathlib import Path; import uvicorn; from oidc_test_provider import TestProvider; "
            f"app=TestProvider(issuer={issuer!r}, client_id='axiom-https-test', "
            "client_secret=Path('/test/secret').read_text(), "
            f"redirect_uri={origin + '/api/v1/auth/callback'!r}).app; "
            "uvicorn.run(app, host='0.0.0.0', port=9444, ssl_certfile='/test/idp.crt', "
            "ssl_keyfile='/test/idp.key', access_log=False, log_level='warning')"
        )
        test_override = folder / "compose.test.json"
        test_override.write_text(json.dumps({"services": {
            "api": {"depends_on": {"test-idp": {"condition": "service_healthy"}}},
            "test-idp": {
                "build": {"context": str(root), "dockerfile": "deploy/control-center/Dockerfile.api"},
                "command": ["python", "-c", provider],
                "environment": {"PYTHONPATH": "/test-provider"},
                "networks": {"default": {"aliases": ["idp.axiom.test"]}},
                "volumes": [
                    {"type": "bind", "source": str(folder), "target": "/test", "read_only": True},
                    {"type": "bind", "source": str(root / "services/control-center-api/tests"),
                     "target": "/test-provider", "read_only": True},
                ],
                "init": True, "read_only": True, "cap_drop": ["ALL"],
                "security_opt": ["no-new-privileges:true"],
                "tmpfs": ["/tmp:rw,noexec,nosuid,size=16m,mode=1777"],
                "healthcheck": {"test": ["CMD", "python", "-c",
                    "import ssl,urllib.request; urllib.request.urlopen('" + issuer
                    + "/.well-known/openid-configuration', context=ssl.create_default_context(cafile='/test/idp.crt'), timeout=3)"],
                    "interval": "3s", "timeout": "5s", "retries": 20},
            },
        }}), encoding="utf-8")
        common = ["docker", "compose", "--env-file", str(env_file), "--project-name", project]
        compose = list(common)
        for name in ("compose.yaml", "compose.oidc.yaml", "compose.internal-https.yaml", "compose.oidc-ca.yaml"):
            compose += ["-f", str(deployment / name)]
        compose += ["-f", str(test_override)]

        def run(*arguments, check=True, capture=False):
            return subprocess.run([*compose, *arguments], cwd=root, env=environment,
                                  check=check, text=True, capture_output=capture)

        def export(name):
            output = folder / name
            subprocess.run([
                sys.executable, str(deployment / "export_internal_ca.py"),
                "--env-file", str(env_file), "--project-name", project,
                "--issuer-ca", "--output", str(output),
            ], env=environment, check=True)
            content, fingerprint = validate_certificate(output.read_text())
            assert "PRIVATE KEY" not in content and content.count("BEGIN CERTIFICATE") == 1
            return output, content, fingerprint

        def request(path, ca=None, expected=200, hostname="axiom.test", headers=None):
            context = ssl.create_default_context(cafile=str(ca) if ca else None)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            with socket.create_connection(("127.0.0.1", 443), timeout=15) as connection:
                with context.wrap_socket(connection, server_hostname=hostname) as secured:
                    leaf_hash = hashlib.sha256(secured.getpeercert(binary_form=True)).hexdigest()
                    extra = "".join(f"{key}: {value}\r\n" for key, value in (headers or {}).items())
                    secured.sendall((f"GET {path} HTTP/1.1\r\nHost: {hostname}\r\n"
                                     f"Connection: close\r\n{extra}\r\n").encode("ascii"))
                    response = http.client.HTTPResponse(secured)
                    response.begin()
                    body = response.read()
                    assert response.status in (expected if isinstance(expected, tuple) else (expected,)), (path, response.status)
                    return body, leaf_hash

        try:
            configuration = json.loads(run("config", "--format", "json", capture=True).stdout)
            assert not configuration["services"]["api"].get("ports")
            assert not configuration["services"]["web"].get("ports")
            ports = configuration["services"]["https"]["ports"]
            assert len(ports) == 1 and ports[0]["target"] == 8443 and str(ports[0]["published"]) == "443"
            run("build")

            # Same disposable project/images; omitting the OIDC overlay cannot
            # accidentally expose the base anonymous service through HTTPS.
            incomplete = [*common, "-f", str(deployment / "compose.yaml"),
                          "-f", str(deployment / "compose.internal-https.yaml")]
            failed = subprocess.run([*incomplete, "up", "--no-build", "--wait", "--wait-timeout", "20"],
                                    env=environment, capture_output=True, text=True)
            assert failed.returncode != 0, "Missing identity overlay unexpectedly started"
            active = subprocess.run([*incomplete, "ps", "--status", "running", "--services"],
                                    env=environment, capture_output=True, text=True, check=True)
            assert "https" not in active.stdout.splitlines(), "HTTPS started without the identity boundary"
            subprocess.run([*incomplete, "down"], env=environment, check=True)

            run("up", "--no-build", "--wait", "--wait-timeout", "180")
            assert run("exec", "-T", "https", "id", "-u", capture=True).stdout.strip() == "65532"
            root_file, root_pem, fingerprint = export("root.crt")
            try:
                request("/api/v1/health")
                raise AssertionError("Untrusted CA was accepted")
            except ssl.SSLCertVerificationError:
                pass
            try:
                request("/api/v1/health", root_file, hostname="unconfigured.test")
                raise AssertionError("Unconfigured TLS hostname was accepted")
            except ssl.SSLError:
                pass
            body, leaf = request("/api/v1/health", root_file)
            assert json.loads(body) == {"status": "ready"}
            session = json.loads(request("/api/v1/auth/session", root_file)[0])
            assert session["mode"] == "oidc" and session["authenticated"] is False
            for path in ("/api/v1/repositories", "/api/v1/repositories/joku-dev/ha-CPsWMS/controls/DSCB-L1-REQ-001"):
                assert json.loads(request(path, root_file, 401)[0])["detail"]["code"] == "authentication_required"

            client = "APP_CA = " + repr(root_pem) + "\nIDP_CA = " + repr(cert.read_text()) + "\n"
            client += (deployment / "tests/internal_https_client.py").read_text()
            subprocess.run([*compose, "exec", "-T", "api", "python", "-"], input=client,
                           env=environment, check=True, text=True)

            run("up", "--no-build", "--no-deps", "--force-recreate", "--wait", "https")
            assert export("root-after-recreate.crt")[2] == fingerprint
            assert request("/api/v1/health", root_file)[1] == leaf
            run("down")  # No volume deletion: match the documented normal restart.
            run("up", "--no-build", "--wait", "--wait-timeout", "180")
            assert export("root-after-restart.crt")[2] == fingerprint
            assert json.loads(request("/api/v1/health", root_file)[0]) == {"status": "ready"}

            markers = {"code": "axiom-internal-code-not-for-logs", "state": "axiom-internal-state-not-for-logs",
                       "authorization": "axiom-internal-authorization-not-for-logs", "cookie": "axiom-internal-cookie-not-for-logs"}
            callback = "/api/v1/auth/callback?code=" + markers["code"] + "&state=" + markers["state"]
            headers = {"Authorization": "Bearer " + markers["authorization"], "Cookie": "test=" + markers["cookie"]}
            request(callback, root_file, 303, headers=headers)
            for service in ("api", "web"):
                run("stop", service)
                request(callback, root_file, (502, 503, 504), headers=headers)
            logs = run("logs", "--no-color", capture=True)
            assert all(value not in logs.stdout + logs.stderr for value in markers.values()), "Authentication material leaked into container logs"
            print(json.dumps({"internal_https": "passed", "untrusted_ca": "rejected", "hostname": "verified",
                              "public_root_export": "passed", "oidc": "passed", "ca_persistence": "passed",
                              "proxy_error_logs": "redacted", "missing_oidc_overlay": "closed",
                              "real_network_and_enterprise_idp": "not_accepted"}))
        except Exception:
            run("logs", "--no-color", check=False)
            raise
        finally:
            # Generated random project; never run this deletion against a real installation.
            run("down", "--volumes", "--remove-orphans", check=False)


if __name__ == "__main__":
    main()
