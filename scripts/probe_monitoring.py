"""Read-only assertions; smoke-prod prefixes config, uses stdlib in salon."""

import base64
import json
import math

import time
import urllib.error
import urllib.parse
import urllib.request

config = globals()["config"]

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
auth = (
    "Basic "
    + base64.b64encode(("admin:" + config["grafana_password"]).encode()).decode()
)


def get(url, authenticated=False):
    req = urllib.request.Request(
        url, headers={"Authorization": auth} if authenticated else {}
    )
    with opener.open(req, timeout=4) as response:
        return json.load(response)


for attempt in range(18):
    targets = get("http://prometheus:9090/api/v1/targets")["data"]["activeTargets"]
    if (
        len(targets) == 2
        and {t["labels"]["job"] for t in targets} == {"identity", "salon"}
        and all(t["health"] == "up" for t in targets)
    ):
        break
    time.sleep(2)
else:
    raise AssertionError("both API targets must be up")
assert get("http://grafana:3000/api/health")["database"] == "ok"
source = get("http://grafana:3000/api/datasources/uid/prometheus", True)
assert source["url"] == "http://prometheus:9090" and source["isDefault"]
dashboard = get("http://grafana:3000/api/dashboards/uid/sunrise-api", True)["dashboard"]
assert len(dashboard["panels"]) == 4
for panel in dashboard["panels"]:
    expression = urllib.parse.urlencode({"query": panel["targets"][0]["expr"]})
    result = get("http://prometheus:9090/api/v1/query?" + expression)["data"]["result"]
    if "p95" not in panel["title"]:
        assert {row["metric"]["job"] for row in result} == {"identity", "salon"}
    # p95 may be absent until requests are observed; present values must be finite.
    assert all(math.isfinite(float(row["value"][1])) for row in result)
rules = get("http://grafana:3000/api/v1/provisioning/alert-rules", True)
assert {r["uid"] for r in rules} == {
    "identity-scrape-unavailable",
    "salon-scrape-unavailable",
}
assert all(
    rule["for"] == "30s"
    and rule["noDataState"] == "Alerting"
    and rule["execErrState"] == "Alerting"
    for rule in rules
)
groups = get("http://grafana:3000/api/ruler/grafana/api/v1/rules", True)
assert all(
    group["interval"] == "20s"
    for folder_groups in groups.values()
    for group in folder_groups
)
try:
    get("http://grafana:3000/api/dashboards/uid/sunrise-api")
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError("anonymous dashboard access allowed")
print("PASS monitoring | targets/datasource/dashboard/rules/auth")
