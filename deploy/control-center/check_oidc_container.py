#!/usr/bin/env python3
"""Exercise the packaged anonymous OIDC boundary with disposable configuration.

Requires the images built by the base Compose profile. This is not an enterprise
IdP acceptance or a substitute for the separate real-HTTPS browser flow.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid
from urllib.error import HTTPError
from urllib.request import urlopen


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    project = "axiom-oidc-test-" + uuid.uuid4().hex[:12]
    compose = ["docker", "compose", "--project-name", project, "-f", str(root / "deploy/control-center/compose.yaml"),
               "-f", str(root / "deploy/control-center/compose.oidc.yaml")]
    with tempfile.TemporaryDirectory(prefix="axiom-oidc-container-") as directory:
        folder = Path(directory)
        # Only generated test material; never loosen permissions of real secrets.
        folder.chmod(0o755)
        secret = folder / "client-secret"
        policy = folder / "authorization.json"
        secret.write_text("test-only-not-an-enterprise-credential", encoding="utf-8")
        policy.write_text(json.dumps({"version": 1, "grants": []}), encoding="utf-8")
        secret.chmod(0o444)
        policy.chmod(0o444)
        environment = dict(os.environ, AXIOM_CONTROL_CENTER_PORT="8088",
                           AXIOM_PUBLIC_ORIGIN="https://control-center.example.invalid",
                           AXIOM_OIDC_ISSUER="https://identity.example.invalid/realms/axiom",
                           AXIOM_OIDC_CLIENT_ID="axiom-container-test",
                           AXIOM_OIDC_SECRET_PATH=str(secret),
                           AXIOM_AUTHORIZATION_PATH=str(policy))

        def run(*arguments: str, check: bool = True) -> None:
            subprocess.run([*compose, *arguments], cwd=root, env=environment, check=check)

        def get(path: str, status: int = 200) -> dict:
            try:
                response = urlopen("http://127.0.0.1:8088" + path, timeout=15)
            except HTTPError as error:
                response = error
            with response:
                assert response.status == status, (path, response.status)
                assert response.headers.get("Cache-Control") == "no-store", path
                return json.load(response)

        try:
            run("config", "--quiet")
            run("build")
            run("up", "--no-build", "--wait", "--wait-timeout", "180")
            assert get("/api/v1/health") == {"status": "ready"}
            session = get("/api/v1/auth/session")
            assert session == {"mode": "oidc", "authenticated": False, "user": None,
                               "csrf_token": None, "expires_at": None, "runtime_enabled": False}
            for path in ("/api/v1/repositories", "/api/v1/repositories/joku-dev/ha-CPsWMS",
                         "/api/v1/repositories/joku-dev/ha-CPsWMS/controls/L1-001"):
                assert get(path, 401)["detail"]["code"] == "authentication_required"
            # Nginx error logs normally include the callback URI on upstream failure.
            # Prove that disposable code/state markers are absent even on that path.
            run("stop", "api")
            markers = ("axiom-test-code-must-not-be-logged", "axiom-test-state-must-not-be-logged")
            callback = "http://127.0.0.1:8088/api/v1/auth/callback?code=" + markers[0] + "&state=" + markers[1]
            try:
                with urlopen(callback, timeout=15):
                    raise AssertionError("Expected a failed upstream callback")
            except HTTPError as error:
                assert error.code in {502, 504}, error.code
            logs = subprocess.run([*compose, "logs", "--no-color", "web"], cwd=root,
                                  env=environment, check=True, capture_output=True, text=True)
            assert all(marker not in logs.stdout + logs.stderr for marker in markers), "Callback query leaked into logs"
            print(json.dumps({"status": "passed", "mode": "oidc", "anonymous_reads": "denied",
                              "health_metadata": "redacted", "callback_error_logs": "redacted",
                              "enterprise_idp": "not_connected"}))
        except Exception:
            run("logs", "--no-color", check=False)
            raise
        finally:
            run("down", check=False)


if __name__ == "__main__":
    main()
