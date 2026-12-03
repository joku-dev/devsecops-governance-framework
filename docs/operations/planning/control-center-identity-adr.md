# Control Center Identity ADR

## Status and scope

Implementation candidate, 3 December 2026. Related change:
[GCR-2026-188](../../governance/change-requests/GCR-2026-188-control-center-identity.md).
This follows the [foundation ADR](control-center-foundation-adr.md) and the merged
foundation at `7bddab2681723ba9762700fc8fd08db07e5bb286` (PR #446).

The decision adds an application access boundary to WP-CC-02. The selected source
records remain the same public, historical `public_snapshot` data. The presence of
an OIDC mode does not establish acceptance of an enterprise identity provider,
private dataset or production installation. Governance evaluation, accepted source
documents, report-only semantics and released baselines retain their existing
authority.

## Decisions

### An explicit runtime profile

Require `AXIOM_AUTH_MODE=public` or `oidc` at startup. The base local Compose file
sets `public`; the protected overlay sets `oidc`. Missing or invalid mode, incomplete
identity settings, an invalid authorization file or conflicting public/OIDC
configuration aborts startup. There is no authentication-error fallback to public
access.

The existing data field `meta.mode=public_snapshot` describes the source, not the
authentication mode. The new session endpoint separately reports the access mode.

### OIDC at the API boundary

Use the API as a backend for the browser. It performs Authorization Code with
PKCE S256, state and nonce, using Authlib and joserfc for protocol and cryptographic
operations. Provider tokens never become browser storage or application cookies.
After token validation, retain only the bounded local session facts required for
identity and repository access; do not retain refresh tokens or implement silent
renewal in this increment.

The initial supported provider profile is deliberately narrow:

- A configured HTTPS issuer with discovery and HTTPS authorization/token/JWKS
  endpoints on explicitly trusted origins.
- A confidential client using `client_secret_basic`, Authorization Code, S256 and
  RS256-signed ID tokens. Discovery explicitly advertises S256 support; omission
  does not enable an implicit compatibility exception. Audience is the configured client ID, as a string or
  one-element array; `azp`, if present, must match it.
- Validation of issuer, subject, signature, algorithm, nonce and token time claims.
  An optional `at_hash` is checked when present. Token-supplied key URLs are not
  trusted discovery inputs.
- One configured HTTPS public origin, with the exact callback
  `/api/v1/auth/callback`. Successful callbacks return to `/` on that origin;
  arbitrary return URLs are not supported.

Issuer/client/redirect settings come from operator configuration, never from a
browser role selector or forwarded identity headers. Provider redirects and remote
metadata errors cannot confer access. An inaccessible provider prevents a new
login; it does not turn an authenticated deployment into a public one.

### Bounded application sessions

Use unpredictable, opaque `__Host-` cookies with `Secure`, `HttpOnly`, `Path=/` and
`SameSite=Lax`. Pending login state and sessions reside in bounded server memory.
A login flow is bound to a browser cookie, expires and is consumed once before
the code exchange. A successful login rotates the application session identifier.

The default absolute session lifetime is 900 seconds, configurable from 60 to
3600 seconds, and no later than the ID token's remaining lifetime. That last
restriction is a conservative project choice, not a general OIDC requirement.
There is no sliding renewal. Restarting the API invalidates all sessions and
pending flows. The supported deployment has exactly one API process/worker;
multiple replicas and shared session storage are later work.

Logout requires POST, the exact configured Origin and a session-bound CSRF token.
It removes the local application session. It does not promise to end the upstream
enterprise SSO session. All application API responses use `Cache-Control: no-store`;
health in protected mode exposes only readiness, not source metadata. API and
in-container proxy access/error logging omit callback queries.

### Exact repository grants on the server

The principal is the pair of verified issuer and stable subject. Display name and
email are not authorization keys. A versioned local JSON policy grants the only
implemented role, `reader`, to either an exact subject or an exact group in the
validated ID token. Each grant enumerates exact `owner/name` repository IDs.
There are no wildcard grants, implicit administrative roles or write permissions.

The API filters repository lists and checks the same permission before repository,
control and bound-evidence reads. Anonymous protected reads return `401`. A signed-in
principal without matching grants sees an empty list. A direct disallowed object
request returns a generic `404`; it must not disclose whether the object exists.
External links to source artifacts retain their own provider's access controls.

Missing groups do not produce a grant. The application does not follow group-overage
or distributed-claim URLs, call a directory API or trust an arbitrary bearer token.
An explicit subject grant can still match. The policy is loaded at startup; a policy
change takes effect with an API restart, which also invalidates existing sessions.
IdP group membership changes are not continuously polled; a new login re-evaluates
them, with existing sessions bounded by the configured short expiry.

### A session-aware frontend

The browser resolves the session before requesting repositories. Public, signed-out,
signed-in, expired, unavailable and no-access states remain distinguishable.
Logout, expiry and `401` discard displayed data and in-flight work. Every asynchronous
data path also checks its request/session generation so a late response cannot
repopulate the screen after logout or an identity change.

The only optional saved navigation is a validated same-application hash route in
session storage, consumed once after login. Tokens, identity and grants are not
saved there. A tab-to-tab logout notification can invalidate another tab; it never
authenticates a tab or grants a role.

## Alternatives and consequences

| Choice | Consequence |
| --- | --- |
| Browser-managed provider tokens | Rejected for this increment; the API owns token validation and session authority. |
| Implicit public fallback | Rejected; configuration and login failure must remain visible and closed. |
| Proxy-provided user headers | Not accepted as identity; a future trusted-proxy integration needs its own reviewed contract. |
| Broad enterprise role hierarchy now | Deferred; only repository-scoped read access is implemented and testable. |
| Persistent/shared sessions now | Deferred; the bounded single-worker pilot establishes the access contract first. |
| Durable audit records | Remain WP-CC-03; application sessions and login tests are not an audit trail. |

HTTPS termination and callback-log redaction remain installation requirements.
The external-ingress profile leaves the packaged web port on loopback. The optional
[internal HTTPS profile](../guides/control-center-internal-https.md), added under
[GCR-2026-189](../../governance/change-requests/GCR-2026-189-control-center-internal-https.md),
instead packages a non-root Caddy service and local CA, removes the web host port
and publishes HTTPS on the configured host interface. It forces OIDC, shares the
single configured origin, preserves private CA storage through container updates,
and exports only the public root for explicit client trust. This profile uses
external port 443; operator-managed ingress remains available for other layouts.
Neither variant installs an identity provider. A first actual enterprise IdP
connection, private-data review, session-store
scaling and operational acceptance still need their own evidence.

## Verification

The focused tests cover signed tokens, code/PKCE binding, callback/state replay,
claim failures, CSRF/logout, expiry and cross-repository denials. A test-only HTTPS
OIDC provider exercises the browser redirect/code/cookie journey. It creates
ephemeral test keys and is excluded from runtime images. A separate container
check loads the protected configuration and verifies anonymous denials and redacted
health; it does not stand in for the HTTPS login test or a real enterprise IdP.

Read the validation results for the specific implementation revision. The test
design and a workflow definition alone are not evidence of a successful run.

## References

- [Operator configuration and acceptance boundaries](../guides/control-center-identity.md)
- [Source inventory and work packages](control-center-source-inventory.md)
- [OpenID Connect Core: ID token validation](https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation)
- [OAuth 2.0 Security Best Current Practice](https://www.rfc-editor.org/rfc/rfc9700.html)
- [Authlib installation and current dependencies](https://docs.authlib.org/en/stable/basic/install.html)
