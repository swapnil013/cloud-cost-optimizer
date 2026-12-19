from __future__ import annotations

import json
from pathlib import Path

from app.services.detection import scan_orphaned_resources
from app.services.ingest import ingest_bytes


def _login(test_client, email="alex@northwind.io", password="aether2024"):
    res = test_client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}, res.json()


def _seed_samples(test_client, headers):
    sample = Path(__file__).resolve().parents[1] / "sample_data"
    for name, provider in [
        ("aws_inventory.json", "aws"),
        ("aws_billing.csv", "aws"),
        ("azure_inventory.json", "azure"),
        ("azure_billing.csv", "azure"),
    ]:
        path = sample / name
        files = {"file": (path.name, path.read_bytes(), "application/octet-stream")}
        res = test_client.post(
            "/api/ingest", data={"provider": provider}, files=files, headers=headers
        )
        assert res.status_code == 200, res.text


def test_health(client):
    test_client, _ = client
    res = test_client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_demo_login(client):
    test_client, _ = client
    bad = test_client.post("/api/auth/login", json={"email": "x@y.com", "password": "nope"})
    assert bad.status_code == 401

    headers, user = _login(test_client)
    assert user["role"] == "FinOps Analyst"
    assert user["token"].startswith("aether_")
    assert user["org_id"] == "org_northwind"

    me = test_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alex@northwind.io"

    profile = test_client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"name": "Alex R.", "notify_weekly": False},
    )
    assert profile.status_code == 200
    assert profile.json()["name"] == "Alex R."
    assert profile.json()["notify_weekly"] is False

    pw = test_client.post(
        "/api/auth/password",
        headers=headers,
        json={
            "current_password": "aether2024",
            "new_password": "northwind99",
            "confirm_password": "northwind99",
        },
    )
    assert pw.status_code == 200

    old = test_client.post(
        "/api/auth/login",
        json={"email": "alex@northwind.io", "password": "aether2024"},
    )
    assert old.status_code == 401

    headers, _ = _login(test_client, password="northwind99")

    reg = test_client.post(
        "/api/auth/register",
        json={
            "email": "sam@example.com",
            "password": "samsecure1",
            "name": "Sam Patel",
            "role": "FinOps Analyst",
            "org": "Example Co",
        },
    )
    assert reg.status_code == 200
    assert reg.json()["email"] == "sam@example.com"
    assert reg.json()["org_id"].startswith("org_")

    samples = test_client.get("/api/workspace/config", headers=headers)
    assert samples.status_code == 200
    assert len(samples.json()["sample_files"]) >= 4
    csv = test_client.get("/api/samples/aws_billing.csv")
    assert csv.status_code == 200
    assert b"billing_period" in csv.content

    forgot = test_client.post(
        "/api/auth/forgot-password",
        json={"email": "jordan@northwind.io"},
    )
    assert forgot.status_code == 200
    body = forgot.json()
    assert body["ok"] is True
    assert "dev_reset_url" in body
    token = body["dev_reset_url"].split("token=")[-1]

    reset = test_client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "jordanreset1",
            "confirm_password": "jordanreset1",
        },
    )
    assert reset.status_code == 200
    assert (
        test_client.post(
            "/api/auth/login",
            json={"email": "jordan@northwind.io", "password": "aether2024"},
        ).status_code
        == 401
    )
    assert (
        test_client.post(
            "/api/auth/login",
            json={"email": "jordan@northwind.io", "password": "jordanreset1"},
        ).status_code
        == 200
    )


def test_ingest_scan_and_summary(client):
    test_client, _ = client
    headers, _ = _login(test_client)
    _seed_samples(test_client, headers)

    scan = test_client.post("/api/scan?clear_open=true", headers=headers)
    assert scan.status_code == 200
    body = scan.json()
    assert body["findings_open"] >= 10
    assert body["estimated_monthly_waste_usd"] > 0
    assert "oversized_compute" in body["by_category"] or "idle_vm" in body["by_category"]

    summary = test_client.get("/api/summary", headers=headers)
    assert summary.status_code == 200
    data = summary.json()
    assert data["resources_tracked"] >= 14
    assert data["finops_score"]["grade"] in {"A", "B", "C", "D", "F"}
    assert len(data["cost_trend"]) >= 3

    findings = test_client.get("/api/findings?status=open", headers=headers)
    assert findings.status_code == 200
    first = findings.json()[0]
    detail = test_client.get(f"/api/findings/{first['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["remediation_cli"]

    patched = test_client.patch(
        f"/api/findings/{first['id']}",
        headers={**headers, "Content-Type": "application/json"},
        content=json.dumps({"status": "approved"}),
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "approved"

    anomalies = test_client.get("/api/anomalies", headers=headers)
    assert anomalies.status_code == 200
    assert isinstance(anomalies.json(), list)

    report = test_client.get("/api/report", headers=headers)
    assert report.status_code == 200
    assert report.json()["headline"]

    sim = test_client.post(
        "/api/simulate",
        headers={**headers, "Content-Type": "application/json"},
        content=json.dumps({"adoption_pct": 80}),
    )
    assert sim.status_code == 200
    assert sim.json()["projected_annual_savings_usd"] > 0

    alerts = test_client.post("/api/alerts/sweep", headers=headers)
    assert alerts.status_code == 200

    runbook = test_client.get("/api/runbooks/download", headers=headers)
    assert runbook.status_code == 200
    assert runbook.headers["content-type"].startswith("application/zip")
    assert runbook.content[:2] == b"PK"

    opps = test_client.get("/api/opportunities", headers=headers)
    assert opps.status_code == 200
    assert len(opps.json()) >= 5
    assert "remediation_cli" in opps.json()[0]

    portfolio = test_client.get("/api/opportunities/portfolio", headers=headers)
    assert portfolio.status_code == 200
    assert portfolio.json()["recoverable_annual_usd"] > 0


def test_detection_unit(client):
    _, Session = client
    sample = Path(__file__).resolve().parents[1] / "sample_data" / "aws_inventory.json"
    db = Session()
    ingest_bytes(
        db,
        filename=sample.name,
        content=sample.read_bytes(),
        provider="aws",
        fmt="json",
        org_id="org_test",
    )
    result = scan_orphaned_resources(db, org_id="org_test", clear_open=True)
    assert result.findings_created >= 6
    db.close()


def test_dashboard_html(client):
    test_client, _ = client
    res = test_client.get("/")
    assert res.status_code == 200
    assert "Aether" in res.text
    assert "Overview" in res.text
    assert "Import" in res.text
    assert "Resources" in res.text
    assert "Accounts" in res.text
    assert "Waste" in res.text
    assert "Spend" in res.text
    assert "Alerts" in res.text
    assert "btn-export-cli" in res.text
    assert "empty-workspace" in res.text
    assert "btn-load-samples" in res.text
    assert "inv-sort" in res.text
    assert "cost-filters" in res.text
    assert "c-provider" in res.text
    assert "acct-sort" in res.text

    login = test_client.get("/login")
    assert login.status_code == 200
    assert "Sign in" in login.text
    assert "Forgot password?" in login.text
    assert 'href="/signup"' in login.text
    assert "demo-creds" in login.text
    assert "alex@northwind.io" in login.text

    signup = test_client.get("/signup")
    assert signup.status_code == 200
    assert "Sign up" in signup.text

    forgot_page = test_client.get("/forgot-password")
    assert forgot_page.status_code == 200
    assert "Send reset email" in forgot_page.text

    reset_page = test_client.get("/reset-password")
    assert reset_page.status_code == 200
    assert "Choose a new password" in reset_page.text or "New password" in reset_page.text


def test_tenant_isolation_and_empty_workspace(client):
    test_client, _ = client

    # New org starts empty
    reg_a = test_client.post(
        "/api/auth/register",
        json={
            "email": "alice@acme.test",
            "password": "securepass1",
            "name": "Alice",
            "org": "Acme Cloud",
        },
    )
    assert reg_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {reg_a.json()['token']}"}
    org_a = reg_a.json()["org_id"]
    assert org_a != "org_northwind"

    empty = test_client.get("/api/summary", headers=headers_a)
    assert empty.status_code == 200
    assert empty.json()["resources_tracked"] == 0
    assert empty.json()["open_findings"] == 0
    assert empty.json()["estimated_waste_usd"] == 0

    findings_empty = test_client.get("/api/findings", headers=headers_a)
    assert findings_empty.status_code == 200
    assert findings_empty.json() == []

    # Load samples into Acme only
    loaded = test_client.post("/api/workspace/load-samples", headers=headers_a)
    assert loaded.status_code == 200
    assert loaded.json()["findings_open"] >= 5
    assert loaded.json()["org_id"] == org_a

    summary_a = test_client.get("/api/summary", headers=headers_a)
    assert summary_a.json()["resources_tracked"] > 0
    waste_a = summary_a.json()["estimated_waste_usd"]
    assert waste_a > 0

    # Second org remains empty and cannot see Acme findings
    reg_b = test_client.post(
        "/api/auth/register",
        json={
            "email": "bob@other.test",
            "password": "securepass1",
            "name": "Bob",
            "org": "Other Corp",
        },
    )
    headers_b = {"Authorization": f"Bearer {reg_b.json()['token']}"}
    summary_b = test_client.get("/api/summary", headers=headers_b)
    assert summary_b.json()["resources_tracked"] == 0
    assert summary_b.json()["open_findings"] == 0

    finding_id = test_client.get("/api/findings", headers=headers_a).json()[0]["id"]
    cross = test_client.get(f"/api/findings/{finding_id}", headers=headers_b)
    assert cross.status_code == 404

    # Northwind demo login also does not see Acme data until it loads its own
    headers_n, _ = _login(test_client)
    north = test_client.get("/api/summary", headers=headers_n)
    assert north.json()["resources_tracked"] == 0
