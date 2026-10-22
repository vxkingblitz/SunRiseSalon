"""Run via stdin in salon with Python stdlib; never requires host Python."""
import json
import re
import urllib.error
import urllib.request


def request(path, expected=200):
    try:
        with urllib.request.urlopen("http://frontend" + path, timeout=4) as response:
            status, body, content_type = response.status, response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        status, body, content_type = error.code, error.read(), error.headers.get("Content-Type", "")
    assert status == expected, (path, status, expected)
    return body, content_type


html, content_type = request("/")
assert "text/html" in content_type and b'id="app"' in html
assets = re.findall(rb'(?:src|href)="(/assets/[^\"]+)"', html)
assert assets
for asset in assets:
    body, _ = request(asset.decode())
    assert body
assert request("/unknown-page")[0] == html
request("/assets/missing-bootstrap.js", 404)
for service in ("identity", "salon"):
    for route, state in (("live", "alive"), ("ready", "ready")):
        body, content_type = request(f"/api/{service}/health/{route}")
        assert "application/json" in content_type
        assert json.loads(body) == {"service": service, "status": state}
    body, content_type = request(f"/api/{service}/not-found", 404)
    assert "application/json" in content_type
    assert json.loads(body) == {"detail": "Not Found"}
    body, _ = request(f"/api/{service}/openapi.json")
    required = {"/health/live", "/health/ready"}
    required |= {"/auth/login", "/users"} if service == "identity" else {"/appointments"}
    assert required <= set(json.loads(body)["paths"])
request("/api/identity/auth/me", 401)
request("/api/identity/users", 401)
request("/api/salon/appointments", 401)
request("/api/identity/internal/auth/introspect", 404)
print("PASS HTTP | HTML/assets/SPA/API health/JSON 404/domain OpenAPI/anonymous denial")
