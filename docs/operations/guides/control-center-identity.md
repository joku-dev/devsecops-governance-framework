# Control Center: identity and repository access

## Implemented boundary

The protected profile adds OIDC login and server-side repository read grants to the
existing Control Center. It still serves the selected public AXIOM snapshot. This
is a configurable implementation for WP-CC-02; an actual enterprise IdP connection,
private-data approval and production operation require separate acceptance.

Use the [public pilot guide](control-center.md) for local anonymous use and the
[identity ADR](../planning/control-center-identity-adr.md) for the design decisions.
Application access enforcement does not change AXIOM's governance report-only or
baseline semantics. Persistent audit assessments and findings remain later work.

## Provider and ingress prerequisites

Supply a confidential OIDC client at a trusted HTTPS issuer. This increment supports
Authorization Code with PKCE S256, `client_secret_basic` and RS256 ID tokens.
Discovery must explicitly advertise `S256` in `code_challenge_methods_supported`;
the strict pilot does not assume support when that field is absent. The
audience must be the client ID, either a string or a one-item array; `azp`, if
present, must match. A provider using a different signing algorithm, token client
authentication method or multi-audience profile needs a reviewed extension.

For an initial Keycloak configuration, enable Client Authentication and Standard
Flow, register the exact HTTPS callback, require PKCE S256 and use RS256. Keep
implicit and direct-password flows disabled for this client. If using group grants,
configure the chosen group claim in the ID token. The
[Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/index.html)
describes the provider controls; this configuration guidance is not evidence that
a particular realm has already been connected or accepted.

Provide a trusted TLS reverse proxy on the same origin for the UI and `/api/`.
For an installation without an existing ingress, the optional
[internal HTTPS profile](control-center-internal-https.md) packages Caddy, a local
CA, persistent certificate storage and public-root export with the application.
Client trust and the real identity provider still need operator configuration.
For `https://control-center.example.invalid`, register exactly:

```text
https://control-center.example.invalid/api/v1/auth/callback
```

Replace the example domain before use. `AXIOM_PUBLIC_ORIGIN` uses a canonical
lowercase ASCII/Punycode host, omits the default `:443`, and has no trailing slash
or path; noncanonical values fail startup. No callback wildcard or user-supplied
return URL is needed. An operator-managed reverse
proxy forwards the complete application to the packaged loopback web port; the
bundled internal HTTPS profile instead reaches the web service over the private
Compose network and removes that host port. API
redirects use the configured origin; they do not trust `Host`/Forwarded headers.
Secure cookies require a browser HTTPS connection. Do not disable cookie security
or TLS verification to make a plain HTTP deployment appear usable.

At the outer proxy, disable or redact query strings in both access and error logs
for `/api/`, particularly
`/api/v1/auth/callback`; do not log Authorization, Cookie or Set-Cookie headers.
The included Nginx configuration disables API access and error logs; Uvicorn access
logging is disabled. Use readiness and sanitized application errors for this pilot.
A separate ingress
must preserve that boundary because authorization codes and state appear in callback
queries. Durable application audit logging is not implemented in this increment.

## Configuration

| API setting | Meaning |
| --- | --- |
| `AXIOM_AUTH_MODE` | Required: exactly `public` or `oidc`; the overlays set it explicitly. |
| `AXIOM_PUBLIC_ORIGIN` | Exact externally visible HTTPS origin for login and CSRF. |
| `AXIOM_OIDC_ISSUER` | Exact configured HTTPS issuer, including a realm/tenant path if applicable. |
| `AXIOM_OIDC_CLIENT_ID` | Confidential application's client ID. |
| `AXIOM_OIDC_CLIENT_SECRET_FILE` | API-visible file containing the secret; never a frontend environment variable. |
| `AXIOM_AUTHORIZATION_FILE` | API-visible JSON policy file described below. |
| `AXIOM_OIDC_GROUP_CLAIM` | Optional top-level claim name; default `groups`. |
| `AXIOM_SESSION_TTL_SECONDS` | Absolute application lifetime; default 900, permitted 60–3600 seconds. |
| `AXIOM_OIDC_ALLOWED_ENDPOINT_ORIGINS` | Optional comma-separated additional HTTPS origins for the trusted provider's endpoints. Defaults to the issuer origin only. |
| `AXIOM_OIDC_CA_FILE` | Optional PEM trust bundle for a private issuer CA; verification remains enabled. |

The secret, grant file and optional CA are read at startup. Invalid configuration
aborts startup. Secret files and authorization data belong outside the checkout,
images and frontend bundle. Do not put secrets in command lines or the Compose
environment file.

### Grant policy

Start from `deploy/control-center/authorization.example.json`. Each entry uses
exactly one `subject` or `group`, the exact configured issuer, `role: reader`, and
explicit repository names:

```json
{
  "version": 1,
  "grants": [
    {
      "issuer": "https://identity.example.invalid/realms/axiom",
      "subject": "verified-stable-subject",
      "role": "reader",
      "repositories": ["joku-dev/ha-CPsWMS"]
    }
  ]
}
```

To use a group, replace `subject` with `group` and supply the exact verified group
value. Do not substitute an email address or UI display name for the issuer/subject
identity. A group grant applies only to group values present in a validated ID
token; the application does not resolve directory overage/distributed-claim links.
An authenticated user without a matching grant sees no repositories. Unknown or
disallowed object URLs produce the same generic `404` boundary. No wildcard,
administrator override or audit-write role is implemented.

### Docker start

Create an environment file from `deploy/control-center/.env.oidc.example`, then set
the real origin, issuer, client ID and absolute host paths:

- `AXIOM_OIDC_SECRET_PATH`: client-secret file, mounted at `/run/secrets/oidc_client_secret`.
- `AXIOM_AUTHORIZATION_PATH`: policy file, mounted read-only at `/run/axiom/authorization.json`.
- `AXIOM_OIDC_CA_PATH`: only needed with the optional CA overlay.

Restrict host access to the operator and the API runtime identity. The image runs
as UID/GID `65532:65532`; bind-mounted files must actually be readable by that
identity. For example, a Linux operator may provision files owned by root with
group `65532` and mode `0440`, with searchable parent directories. Compose file
secrets use host file mounts here; do not assume declared container ownership can
repair inaccessible host permissions. Use the equivalent permissions for the host
runtime in use. Never copy a real client secret into the example JSON or Git.

From the repository root, with a completed environment file at an operator-chosen
path:

```bash
docker compose --env-file /srv/axiom-control-center/control-center.env -f deploy/control-center/compose.yaml -f deploy/control-center/compose.oidc.yaml config --quiet
docker compose --env-file /srv/axiom-control-center/control-center.env -f deploy/control-center/compose.yaml -f deploy/control-center/compose.oidc.yaml up --build --wait
```

If the issuer uses a private CA, set `AXIOM_OIDC_CA_PATH` and append
`-f deploy/control-center/compose.oidc-ca.yaml` to **both** commands before the
Compose action. The bundle must contain the roots required for the configured
issuer and its permitted endpoints. System trust is used when no bundle is set.

Open the configured HTTPS origin through the configured proxy. With the external-ingress profile, the web container
still binds only `127.0.0.1:8088` by default; the API is internal. Reuse the complete
same Compose/environment argument set for status, restart, logs and shutdown.
Starting only the base file explicitly selects the public pilot; it is not the
protected deployment command.

The [internal HTTPS guide](control-center-internal-https.md) supplies the additional
overlay, local-CA lifecycle and device-enrollment steps for the bundled alternative.

Run exactly one API worker and one API replica. Pending flows and sessions are
in-memory and cannot be shared between replicas. The supplied image starts one
worker. Do not add `--workers`, horizontal scaling or a multi-process runner without
implementing shared session state first.

## Session operation and revocation

The API stores an opaque application session. The browser receives `Secure`,
`HttpOnly`, `SameSite=Lax`, `__Host-` cookies; provider tokens never reach frontend
storage. Session expiry is absolute and no later than the ID token's expiry.
There is no silent refresh. API restart invalidates all local sessions and login
flows, so restarting a pilot requires users to sign in again.

To remove a repository grant immediately, update the policy and restart the API
using the protected Compose arguments. New sessions then use the new policy.
Provider-side group changes are seen at a new login; existing local sessions are
not continuously introspected. Their maximum remaining lifetime is the configured
short session lifetime. A requirement for instantaneous upstream revocation or
multiple replicas needs a later design increment.

The UI removes loaded data on logout, expiry, an identity change or `401`, and checks
the session again on focus/visibility changes. A logout failure leaves the display
closed with a retry action. Application logout does not terminate enterprise SSO;
a subsequent sign-in may reuse the provider's session.

## API and failure states

| Operation | Behavior |
| --- | --- |
| `GET /api/v1/auth/session` | Access mode, authentication state, minimal identity, absolute expiry and in-memory CSRF token; anonymous response is `200` without a principal. |
| `GET /api/v1/auth/login` | Browser redirect to the configured OIDC provider; no arbitrary return URL. |
| `GET /api/v1/auth/callback` | Validates the single-use flow; successful fixed redirect to `/`, generic failure flag otherwise. |
| `POST /api/v1/auth/logout` | Requires exact Origin and `X-CSRF-Token`; invalidates the app session and returns `204`. |
| Protected repository/control reads | `401` without a valid session; list filtered by grants; unavailable/forbidden object is `404`. |
| `GET /api/v1/health` in OIDC mode | Readiness only, without source revision or record metadata; it does not probe the IdP. |

All API responses are `no-store`. Provider details and token contents are not sent
to the UI in login errors. An unavailable provider prevents login, but health can
still report that the application snapshot loaded. Diagnose provider reachability,
issuer equality, registered callback, trust roots and client/profile compatibility
from operator configuration; do not enable callback/token logging as a shortcut.

## Verification and remaining acceptance

Run the API/unit/DOM checks from the public guide. The browser check additionally
needs Chromium and OpenSSL:

```bash
npm --prefix apps/control-center run build
cd apps/control-center
npx playwright install --with-deps chromium
AXIOM_TEST_PYTHON="$PWD/../../services/control-center-api/.venv/bin/python" npm run test:browser
```

The harness creates temporary TLS material, a test client secret and grant policy,
starts the real API plus a test-only HTTPS OIDC provider, and runs the browser flow.
The test provider signs real ID tokens and enforces code/PKCE binding. It is excluded
from runtime images. Browser TLS relaxation applies only to the ephemeral local
test environment, never to production provider validation.

The `Control Center` CI workflow separately checks the public Compose journey and
the packaged protected mode's startup, anonymous denials and metadata redaction.
Consult the run for the exact commit before calling these checks passed.

Before a protected shared pilot, record the actual IdP/client configuration and a
successful HTTPS login, an authorized and unauthorized user, scope isolation,
logout/expiry, permission removal, restart behavior and ingress log handling. Review
private source selection separately; this increment has not changed the public
snapshot data contract. Persistent audits, multi-instance sessions and production
backup/restore remain follow-up work.
