# Control Center: HTTPS in an internal network

## What this profile provides

The optional internal HTTPS profile runs Caddy alongside the existing web and API
containers. Caddy issues and renews the application certificate through its own
local certificate authority (CA). The installation does not need a purchased
domain, a public certificate service or a separate reverse-proxy host.

This is an application deployment option under
[GCR-2026-189](../../governance/change-requests/GCR-2026-189-control-center-internal-https.md),
covering part of CC-F23/CC-F24 and WP-CC-06. It retains the existing OIDC login,
repository read grants and selected historical public snapshot. It does not install
an identity provider or accept a private dataset, enterprise deployment or fully
isolated image-distribution environment.

Use the existing [identity guide](control-center-identity.md) if your network already
has an enterprise HTTPS ingress/PKI. The [local public pilot](control-center.md)
remains available on loopback without this profile.

## Prerequisites and one authoritative address

- Docker with a recent Compose plugin supporting the `!reset` merge tag, and build
  access to the pinned image/package dependencies or an approved local supply.
- A lowercase ASCII/Punycode DNS name resolvable by the client devices, for example
  `axiom.internal`, pointing to the Docker host's intended LAN address. A canonical
  IPv4 address is also supported. IPv6 literal origins and nonstandard external
  HTTPS ports use the separately configured ingress path in this increment.
- TCP port 443 available on the selected host interface. The profile defaults to
  `127.0.0.1`; choose the actual LAN IP explicitly for access from other devices.
- The real HTTPS OIDC issuer, confidential client, client secret and repository
  grant policy described in the identity guide. Configure exact callback
  `https://axiom.internal/api/v1/auth/callback`, replacing the example hostname.
- Python 3, OpenSSL and Docker Compose on the operator's machine for the public
  CA export command. Device administration or IT-managed certificate distribution
  is needed to establish client trust.

`AXIOM_PUBLIC_ORIGIN` is the single address used by the API and HTTPS service. For
this bundled profile use `https://hostname` with no explicit port, path or trailing
slash. The API validates its canonical origin; the HTTPS entrypoint separately
rejects malformed names, explicit ports and configuration syntax before starting.
Inside the container, Caddy listens on unprivileged port 8443; Docker maps host
port 443 to it. UI and `/api/` remain on the same browser origin.

The private CA handles certificate issuance locally. Application setup, image
builds, identity-provider reachability and any future data adapters have their own
network requirements; local TLS does not prove that the complete system is air-gapped.

## Configure and start

Copy `deploy/control-center/.env.internal-https.example` to an operator-controlled
location outside the checkout, for example
`/srv/axiom-control-center/control-center.env`. Set the actual origin, LAN bind IP,
issuer, client ID and absolute host paths to the secret and grant files. The example
issuer is deliberately unusable until replaced. Keep the secret itself out of the
environment file, shell command line and repository.

The API runs as UID/GID `65532:65532`; provision the mounted configuration files
with the permissions described in the [identity guide](control-center-identity.md#docker-start).
Configure internal DNS and the provider's exact callback before testing login.

From the repository root:

```bash
docker compose --env-file /srv/axiom-control-center/control-center.env -f deploy/control-center/compose.yaml -f deploy/control-center/compose.oidc.yaml -f deploy/control-center/compose.internal-https.yaml config --quiet
docker compose --env-file /srv/axiom-control-center/control-center.env -f deploy/control-center/compose.yaml -f deploy/control-center/compose.oidc.yaml -f deploy/control-center/compose.internal-https.yaml up --build --wait
```

If the identity provider uses a private CA, set `AXIOM_OIDC_CA_PATH` and append
`-f deploy/control-center/compose.oidc-ca.yaml` before the Compose action in **every**
command. That CA establishes the API's trust in the identity provider; it is
separate from the local CA that client devices trust for the Control Center.

The HTTPS overlay explicitly forces `AXIOM_AUTH_MODE=oidc`. Omitting the identity
overlay leaves missing configuration and fails startup. The documented combined
profile does not expose the anonymous public mode. Its default project name is
`axiom-control-center-internal`, separate from the local public pilot's project.
The web service loses its host port in this profile, the API
has no published port, and Caddy proxies to `web:8080` on the private Compose network.
Only TCP 443 on the selected host address is published. The Caddy admin API is
disabled, and its liveness endpoint is bound to container loopback.

Always use the complete protected Compose file set for this project. When using
an explicit project name, stop the protected stack with its complete arguments
before reusing that name for a public pilot, or choose a different project name.
Running only the base file against the same protected project can replace the API
with public mode while leaving an orphan HTTPS container attached.

Do not add `--workers` or replicas: the existing application session store still
supports exactly one API worker. The private CA does not change that constraint.

## Export and establish device trust

After the services are healthy, export the **public root certificate**:

```bash
python3 deploy/control-center/export_internal_ca.py --env-file /srv/axiom-control-center/control-center.env --output /srv/axiom-control-center/axiom-root-ca.crt
```

Add `--issuer-ca` if using the optional issuer-CA overlay. If installation used
`--project-name`, pass the identical value to the export helper and all subsequent
Compose commands. The default project name is `axiom-control-center-internal`.

The helper reads only `/data/caddy/pki/authorities/local/root.crt`, validates a
single public CA certificate and prints its SHA-256 fingerprint. It does not export
keys, overwrite a different destination, install trust or expose a download endpoint.
Compare the fingerprint when distributing the certificate through your managed
file-transfer channel. The CA directory is never served over HTTP.

Install the exported root certificate on each intended client:

- **macOS:** import it into the appropriate Keychain and explicitly trust it for
  SSL/TLS, or use your organization's managed certificate profile.
- **iPhone/iPad:** install the certificate profile and, for a manual installation,
  enable its SSL/TLS trust under Settings → General → About → Certificate Trust
  Settings. MDM/Apple Configurator can manage this distribution.
- **Other managed clients:** use the operating system/browser's approved trusted
  root store and the organization's distribution procedure.

The certificate installed on the clients is public. The private root/intermediate
keys stay in the HTTPS container's persistent storage. Docker cannot automatically
enroll remote clients. Browser warnings indicate that trust/name configuration is
not complete; the acceptance check uses real validation rather than a TLS bypass.

Now open the configured HTTPS address, sign in and verify a permitted repository.
Check an unauthorized user as well. A certificate establishes the server's HTTPS
identity; repository permissions still come from the configured OIDC grant policy.

## Update, restart and CA recovery

The named `internal_ca` volume stores CA keys, certificates and Caddy state. It is
mounted only by the HTTPS service and owned by UID/GID `65532:65532`. The runtime
uses a read-only root filesystem, drops all Linux capabilities and prevents new
privileges. Certificate renewal is handled by Caddy while it is running.

Use the **same project name and complete Compose/environment arguments** for an
update. For example, rerun the startup command after updating the reviewed checkout.
Ordinary `docker compose ... down` followed by `up --build --wait` preserves the
volume. Container replacement preserves the CA, so existing device trust remains
valid. Leaf certificates can renew without changing that trusted root.

Keep a protected backup of the complete CA volume, including private keys, according
to the installation's backup policy. Stop the HTTPS service before creating a
consistent volume backup. Restore the saved volume and its UID/GID permissions
before starting a replacement HTTPS service, and compare the exported root
fingerprint with the previously trusted one. This is CA recovery, not audit-database
backup; persistent audit storage is not implemented yet.

`down --volumes`, volume pruning or changing the Compose project name can remove or
select different CA storage. A new CA requires deliberate trust replacement on every
client. If the private key is compromised, create a new CA and remove the old trust;
restoring that key is not remediation. Keep private backups out of Git, CI artifacts
and the public certificate-distribution location.

## Diagnostics and verification boundary

The contained Nginx and Caddy intentionally omit HTTP access/request-error logs
that could disclose OIDC callback code/state or authorization/cookie headers. Caddy
retains non-HTTP startup/CA/TLS diagnostics. Check service health, configured names,
the exported CA fingerprint and sanitized application errors. Enabling request or
debug logging requires a separate review of secret redaction. Durable application
audit logging remains later work.

Run the actual container acceptance check in an isolated environment with loopback
port 443 available:

```bash
python3 deploy/control-center/check_internal_https.py
```

It creates a uniquely named disposable project and test identity provider. It checks
fail-closed startup, trusted HTTPS, rejection without trust, public-only export,
authenticated repository access and logout, CA persistence through replacement and
restart, and both proxy failure-log boundaries. It removes only its own test volumes.
The existing Chromium suite separately covers browser cookie/UI behavior. Read the
actual CI result for the intended commit; the test code alone is not a passed result.
Real LAN DNS, client enrollment, certificate lifecycle over time, enterprise IdP
acceptance, ARM and isolated-network distribution remain installation-specific
acceptance. CA backup restoration requires its own operational rehearsal.

## References

- [Caddy local HTTPS and client trust](https://caddyserver.com/docs/automatic-https#local-https)
- [Caddy internal certificate issuer](https://caddyserver.com/docs/caddyfile/directives/tls)
- [Caddy runtime logging](https://caddyserver.com/docs/caddyfile/options#log)
- [Docker Compose merge/reset behavior](https://docs.docker.com/reference/compose-file/merge/)
- [Apple: manually installed certificate trust](https://support.apple.com/en-us/102390)
