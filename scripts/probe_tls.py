"""TLS contract; smoke-prod prefixes certificate config, runs in salon stdlib."""

import json

import re
import socket
import ssl
import urllib.error
import urllib.request

config = globals()["config"]

context = ssl.create_default_context(cadata=config["certificate"])
context.minimum_version = ssl.TLSVersion.TLSv1_2


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    urllib.request.HTTPSHandler(context=context),
    NoRedirect(),
)


def request(path, expected=200, secure=True, headers=None):
    url = ("https://proxy:443" if secure else "http://proxy:80") + path
    # The TLS socket uses proxy DNS, but the certificate identity is localhost:
    # use a resolver mapping only for this process, preserving hostname verification.
    url = url.replace("https://proxy:443", "https://localhost:443")
    req = urllib.request.Request(url, headers=headers or {})
    try:
        response = opener.open(req, timeout=4)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read()
        assert response.code == expected, (path, response.code)
        return body, response.headers


original_resolve = socket.getaddrinfo


def resolve(host, *args, **kwargs):
    return original_resolve("proxy" if host == "localhost" else host, *args, **kwargs)


socket.getaddrinfo = resolve
_, headers = request("/unknown-page?a=1", 308, False, {"Host": "untrusted.invalid"})
assert (
    headers["Location"] == f"https://localhost:{config['https_port']}/unknown-page?a=1"
)
body, _ = request("/")
assert b'id="app"' in body
html = body
for asset in re.findall(rb'(?:src|href)="(/assets/[^\"]+)"', html):
    assert request(asset.decode())[0]
assert request("/unknown-page")[0] == html
request("/assets/missing-monitoring.js", 404)
for service in ("identity", "salon"):
    error, headers = request(f"/api/{service}/not-found", 404)
    assert json.loads(error) == {"detail": "Not Found"}
    assert "application/json" in headers.get("Content-Type", "")
for path in ("/metrics", "/api/identity/metrics", "/api/salon/metrics"):
    for suffix in ("", "/", "?secret=synthetic", "/?secret=synthetic"):
        request(path + suffix, 404)
for service in ("identity", "salon"):
    body, _ = request(
        f"/api/{service}/health/ready", headers={"X-Forwarded-Proto": "http"}
    )
    assert json.loads(body) == {"service": service, "status": "ready"}
# A wrong trust anchor must fail; a sibling stack certificate cannot satisfy this probe.
bad = ssl.create_default_context()
try:
    urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=bad)
    ).open("https://localhost:443/", timeout=4)
except urllib.error.URLError:
    pass
else:
    raise AssertionError("self-signed certificate unexpectedly trusted by system store")
print("PASS TLS | trusted certificate/hostname/redirect/port/external metrics denied")
