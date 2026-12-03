"""TEST ONLY: real OIDC round trip through the packaged internal HTTPS ingress.

The container checker supplies APP_CA and IDP_CA public PEM strings before this
script. No TLS bypass or fake authentication is used. Only the application's
network destination changes from published host port 443 to container port 8443;
its HTTPS hostname, certificate validation, cookies and Origin remain unchanged.
"""

import http.cookiejar
from html.parser import HTMLParser
import json
import socket
import ssl
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request


ORIGIN = "https://axiom.test"
ISSUER = "https://idp.axiom.test:9444"
original_getaddrinfo = socket.getaddrinfo


def resolve_service(host, port, *args, **kwargs):
    if host == "axiom.test":
        return original_getaddrinfo("https", 8443, *args, **kwargs)
    return original_getaddrinfo(host, port, *args, **kwargs)


socket.getaddrinfo = resolve_service
context = ssl.create_default_context(cadata=APP_CA + IDP_CA)  # supplied by the disposable test harness
cookies = http.cookiejar.CookieJar(policy=http.cookiejar.DefaultCookiePolicy(
    strict_ns_domain=http.cookiejar.DefaultCookiePolicy.DomainStrictNonDomain,
))


class BoundaryHTTPSHandler(HTTPSHandler):
    def https_open(self, request):
        if request.host == "idp.axiom.test:9444":
            assert "__Host-" not in (request.get_header("Cookie") or ""), "Application cookie sent to IdP"
        return super().https_open(request)


opener = build_opener(ProxyHandler({}), BoundaryHTTPSHandler(context=context), HTTPCookieProcessor(cookies))


def read(path, expected=200):
    try:
        response = opener.open(ORIGIN + path, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == expected, (path, response.status)
        return json.load(response)


class TicketParser(HTMLParser):
    ticket = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "input" and attributes.get("name") == "request_id":
            self.ticket = attributes["value"]


def login(account):
    with opener.open(ORIGIN + "/api/v1/auth/login", timeout=15) as response:
        assert response.url.startswith(ISSUER + "/authorize?")
        parser = TicketParser()
        parser.feed(response.read().decode())
        assert parser.ticket
    with opener.open(ISSUER + "/test-login?" + urlencode({"request_id": parser.ticket, "account": account}), timeout=15) as response:
        assert response.url == ORIGIN + "/"
        assert response.status == 200
    session = read("/api/v1/auth/session")
    assert session["authenticated"] is True and session["mode"] == "oidc"
    session_cookies = [cookie for cookie in cookies if cookie.name.startswith("__Host-")]
    assert session_cookies and all(cookie.secure and cookie.path == "/" for cookie in session_cookies)
    return session


def logout(session):
    request = Request(ORIGIN + "/api/v1/auth/logout", data=b"", method="POST",
                      headers={"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
    with opener.open(request, timeout=15) as response:
        assert response.status == 204
    assert read("/api/v1/auth/session")["authenticated"] is False
    assert read("/api/v1/repositories", 401)["detail"]["code"] == "authentication_required"


read("/api/v1/repositories", 401)
reader = login("reader")
repositories = read("/api/v1/repositories")
assert "joku-dev/ha-CPsWMS" in json.dumps(repositories)
read("/api/v1/repositories/joku-dev/ha-CPsWMS/controls/DSCB-L1-REQ-001")
logout(reader)
no_access = login("noaccess")
assert "joku-dev/ha-CPsWMS" not in json.dumps(read("/api/v1/repositories"))
read("/api/v1/repositories/joku-dev/ha-CPsWMS", 404)
logout(no_access)
print(json.dumps({"signed_oidc": "passed", "reader_scope": "passed", "no_grant_account": "denied",
                  "logout": "passed", "tls_verification": "enabled"}))
