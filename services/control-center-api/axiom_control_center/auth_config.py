"""Explicit, fail-closed identity configuration and local repository grants."""

from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
from typing import Literal
from urllib.parse import urlsplit

import idna
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


REPOSITORY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")


def _canonical_origin(parts) -> str:
    if ":" in parts.hostname:
        if "%" in parts.hostname:
            raise ValueError("Scoped IPv6 addresses are not supported HTTPS origins")
        host = "[" + ipaddress.IPv6Address(parts.hostname).compressed + "]"
    else:
        host = idna.encode(parts.hostname, uts46=True).decode("ascii").lower()
        # Browsers interpret hosts ending in a number as IPv4, including legacy
        # shorthand/octal/hex forms. Accept only unambiguous dotted decimal.
        last_label = host.rstrip(".").rsplit(".", 1)[-1]
        if re.fullmatch(r"[0-9]+|0x[0-9a-f]*", last_label):
            host = str(ipaddress.IPv4Address(host.rstrip(".")))
    port = f":{parts.port}" if parts.port is not None and parts.port != 443 else ""
    return f"https://{host}{port}"


def https_url(value: str, *, origin_only: bool = False) -> str:
    """Validate configuration URLs without normalizing an issuer identifier."""
    parts = urlsplit(value)
    if (not value or value != value.strip() or any(ord(c) < 33 for c in value)
            or "\\" in value or parts.scheme != "https" or not parts.hostname
            or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or (origin_only and parts.path)):
        raise ValueError("Expected an absolute HTTPS URL without credentials, query or fragment")
    # Accessing port also rejects malformed and out-of-range ports.
    _ = parts.port
    canonical = _canonical_origin(parts)
    if origin_only and value != canonical:
        raise ValueError("Origins must use lowercase ASCII/punycode hosts and omit the default HTTPS port")
    return value


def url_origin(value: str) -> str:
    parts = urlsplit(https_url(value))
    return _canonical_origin(parts)


def _identifier(value: str) -> str:
    if not value or len(value) > 512 or any(ord(c) < 32 for c in value) or "*" in value:
        raise ValueError("Expected a nonempty exact identifier without wildcards")
    return value


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    issuer: str
    subject: str | None = None
    group: str | None = None
    role: Literal["reader"]
    repositories: list[str] = Field(min_length=1, max_length=1000)

    @field_validator("issuer")
    @classmethod
    def valid_issuer(cls, value: str) -> str:
        return https_url(value)

    @field_validator("subject", "group")
    @classmethod
    def valid_principal(cls, value: str | None) -> str | None:
        return _identifier(value) if value is not None else None

    @field_validator("repositories")
    @classmethod
    def exact_repositories(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not REPOSITORY_ID.fullmatch(repo) for repo in value):
            raise ValueError("Repositories must be unique exact owner/name identifiers")
        return value

    @model_validator(mode="after")
    def one_principal_kind(self) -> Grant:
        if (self.subject is None) == (self.group is None):
            raise ValueError("A grant needs exactly one subject or group")
        return self


class AuthorizationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: Literal[1]
    grants: list[Grant] = Field(max_length=1000)

    @field_validator("version", mode="before")
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError("Policy version must be an integer")
        return value

    def repositories_for(self, issuer: str, subject: str, groups: frozenset[str]) -> frozenset[str]:
        return frozenset(
            repository
            for grant in self.grants
            if grant.issuer == issuer and (
                grant.subject == subject or grant.group is not None and grant.group in groups)
            for repository in grant.repositories
        )


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous JSON, including duplicate keys in policy/provider data."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def bounded_file(path: str, limit: int) -> bytes:
    with Path(path).open("rb") as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Configuration file exceeds size limit")
    return content


@dataclass(frozen=True)
class AuthSettings:
    mode: Literal["public", "oidc"]
    public_origin: str | None = None
    issuer: str | None = None
    client_id: str | None = None
    client_secret: str | None = field(default=None, repr=False)
    policy: AuthorizationPolicy | None = None
    ca_file: str | None = None
    group_claim: str = "groups"
    session_ttl_seconds: int = 900
    allowed_endpoint_origins: tuple[str, ...] = ()
    pinned_endpoints: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.mode not in {"public", "oidc"}:
            raise ValueError("AXIOM_AUTH_MODE must be explicitly public or oidc")
        if self.mode == "public":
            if any((self.public_origin, self.issuer, self.client_id, self.client_secret,
                    self.policy, self.ca_file, self.allowed_endpoint_origins, self.pinned_endpoints)):
                raise ValueError("Public mode cannot carry OIDC configuration")
            return
        if not all((self.public_origin, self.issuer, self.client_id, self.client_secret, self.policy)):
            raise ValueError("Incomplete protected identity configuration")
        https_url(self.public_origin, origin_only=True)
        https_url(self.issuer)
        _identifier(self.client_id)
        if not 1 <= len(self.client_secret) <= 4096 or any(ord(c) < 32 for c in self.client_secret):
            raise ValueError("Invalid OIDC client secret")
        if not 60 <= self.session_ttl_seconds <= 3600:
            raise ValueError("Session TTL must be between 60 and 3600 seconds")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", self.group_claim):
            raise ValueError("Group claim must be a simple top-level claim name")
        if any(grant.issuer != self.issuer for grant in self.policy.grants):
            raise ValueError("Every grant issuer must match the configured OIDC issuer exactly")
        for origin in self.allowed_endpoint_origins:
            https_url(origin, origin_only=True)
        if (len({name for name, _ in self.pinned_endpoints}) != len(self.pinned_endpoints)
                or any(name not in {"authorization_endpoint", "token_endpoint", "jwks_uri"}
                       for name, _ in self.pinned_endpoints)):
            raise ValueError("Invalid pinned identity endpoints")
        for _, endpoint in self.pinned_endpoints:
            https_url(endpoint)
        # Validate a configured CA bundle at startup. TLS verification is never disabled.
        self.tls_context()

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_origin}/api/v1/auth/callback"

    @property
    def trusted_endpoint_origins(self) -> frozenset[str]:
        return frozenset((url_origin(self.issuer), *self.allowed_endpoint_origins))

    def tls_context(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=self.ca_file)

    @classmethod
    def public(cls) -> AuthSettings:
        """Explicit local-public configuration for callers and tests."""
        return cls(mode="public")

    @classmethod
    def from_environment(cls) -> AuthSettings:
        mode = os.environ.get("AXIOM_AUTH_MODE")
        if mode == "public":
            conflicting = [name for name in os.environ if name.startswith("AXIOM_OIDC_")
                           or name in {"AXIOM_PUBLIC_ORIGIN", "AXIOM_AUTHORIZATION_FILE",
                                       "AXIOM_SESSION_TTL_SECONDS"}]
            if conflicting:
                raise ValueError("Public mode conflicts with protected-profile configuration")
            return cls.public()
        if mode != "oidc":
            raise ValueError("AXIOM_AUTH_MODE must be explicitly public or oidc")
        required = ("AXIOM_PUBLIC_ORIGIN", "AXIOM_OIDC_ISSUER", "AXIOM_OIDC_CLIENT_ID",
                    "AXIOM_OIDC_CLIENT_SECRET_FILE", "AXIOM_AUTHORIZATION_FILE")
        if any(not os.environ.get(name) for name in required):
            raise ValueError("Protected mode requires origin, issuer, client ID, secret file and grant file")
        if os.environ.get("WEB_CONCURRENCY", "1") != "1":
            raise ValueError("The in-memory identity pilot requires exactly one worker")
        secret = bounded_file(os.environ["AXIOM_OIDC_CLIENT_SECRET_FILE"], 4096).decode().rstrip("\r\n")
        policy = AuthorizationPolicy.model_validate(json.loads(
            bounded_file(os.environ["AXIOM_AUTHORIZATION_FILE"], 1024 * 1024),
            object_pairs_hook=unique_object,
        ))
        return cls(
            mode="oidc", public_origin=os.environ["AXIOM_PUBLIC_ORIGIN"],
            issuer=os.environ["AXIOM_OIDC_ISSUER"], client_id=os.environ["AXIOM_OIDC_CLIENT_ID"],
            client_secret=secret, policy=policy, ca_file=os.environ.get("AXIOM_OIDC_CA_FILE"),
            group_claim=os.environ.get("AXIOM_OIDC_GROUP_CLAIM", "groups"),
            session_ttl_seconds=int(os.environ.get("AXIOM_SESSION_TTL_SECONDS", "900")),
            allowed_endpoint_origins=tuple(filter(None, (
                item.strip() for item in os.environ.get("AXIOM_OIDC_ALLOWED_ENDPOINT_ORIGINS", "").split(",")
            ))),
        )
