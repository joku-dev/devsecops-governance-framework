#!/bin/sh
set -eu
umask 077

# One authoritative origin, also used by the API and the registered callback.
# The bundled profile publishes host port 443 and listens on container port 8443.
# Reject explicit ports, paths and Caddyfile syntax in substituted configuration.
invalid_origin() {
    printf '%s\n' 'Internal HTTPS requires AXIOM_PUBLIC_ORIGIN=https://lowercase-host, without a port, path or trailing slash.' >&2
    exit 1
}
origin=${AXIOM_PUBLIC_ORIGIN:-}
case "$origin" in
    https://*) host=${origin#https://} ;;
    *) invalid_origin ;;
esac
case "$host" in
    ''|*[!a-z0-9.-]*|.*|*.|*..*) invalid_origin ;;
esac
[ "${#host}" -le 253 ] || invalid_origin
previous_ifs=$IFS
IFS=.
for label in $host; do
    case "$label" in ''|-*|*-) invalid_origin ;; esac
    [ "${#label}" -le 63 ] || invalid_origin
done
IFS=$previous_ifs

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
