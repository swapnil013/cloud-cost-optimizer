"""End-to-end functional smoke for Aether FinOps."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
results: list[tuple[str, bool, str]] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    results.append((name, bool(cond), detail))


for path in ["/login", "/signup", "/forgot-password", "/reset-password", "/"]:
    r = c.get(path)
    check(f"GET {path}", r.status_code == 200, str(r.status_code))

r = c.post("/api/auth/login", json={"email": "alex@northwind.io", "password": "aether2024"})
check("login", r.status_code == 200, r.text[:120])
token = r.json().get("token") if r.status_code == 200 else None
h = {"Authorization": f"Bearer {token}"} if token else {}

for path in [
    "/api/health",
    "/api/summary",
    "/api/opportunities?limit=20",
    "/api/opportunities/portfolio",
    "/api/resources",
    "/api/accounts",
    "/api/budgets",
    "/api/anomalies",
    "/api/alerts",
    "/api/audit",
    "/api/report",
    "/api/workspace/config",
]:
    rr = c.get(path, headers=h)
    check(f"GET {path.split('?')[0]}", rr.status_code == 200, str(rr.status_code))

rr = c.post("/api/scan?clear_open=true", headers=h)
check("POST /api/scan", rr.status_code == 200, str(rr.status_code))

findings = c.get("/api/findings?status=open", headers=h)
check("GET /api/findings", findings.status_code == 200, str(findings.status_code))
if findings.status_code == 200 and findings.json():
    fid = findings.json()[0]["id"]
    pr = c.patch(f"/api/findings/{fid}", headers=h, json={"status": "acknowledged"})
    check("PATCH finding", pr.status_code == 200, str(pr.status_code))
    c.patch(f"/api/findings/{fid}", headers=h, json={"status": "open"})

opps = c.get("/api/opportunities?limit=3", headers=h).json() if token else []
ids = ",".join(str(o["finding_id"]) for o in opps[:2]) if opps else ""
if ids:
    br = c.post(f"/api/findings/bulk-acknowledge?ids={ids}", headers=h)
    check("bulk-acknowledge", br.status_code == 200, br.text[:80])
    for o in opps[:2]:
        c.patch(f"/api/findings/{o['finding_id']}", headers=h, json={"status": "open"})

rb = c.get("/api/runbooks/download", headers=h)
check(
    "runbook zip",
    rb.status_code == 200 and "application/" in (rb.headers.get("content-type") or ""),
    rb.headers.get("content-type") or "",
)
if ids:
    rb2 = c.get(f"/api/runbooks/download?ids={ids}", headers=h)
    check("runbook selected", rb2.status_code == 200, str(rb2.status_code))

sw = c.post("/api/alerts/sweep", headers=h)
check("alert sweep", sw.status_code == 200, str(sw.status_code))
me = c.get("/api/auth/me", headers=h)
check("auth me", me.status_code == 200, str(me.status_code))

failed = [x for x in results if not x[1]]
print(f"PASS {len(results) - len(failed)}/{len(results)}")
for name, ok, detail in results:
    print(("OK" if ok else "FAIL"), name, detail)
raise SystemExit(1 if failed else 0)
