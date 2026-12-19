"""Auth pages, password reset mail, and settings shell coverage."""

from __future__ import annotations

from pathlib import Path

from app.config import settings


def test_auth_pages_are_separate(client):
    test_client, _ = client

    login = test_client.get("/login")
    assert login.status_code == 200
    assert "Sign in" in login.text
    assert 'href="/signup"' in login.text
    assert 'href="/forgot-password"' in login.text
    assert "register-form" not in login.text
    assert "demo-creds" in login.text
    assert "alex@northwind.io" in login.text
    assert "auth-login.js" in login.text

    signup = test_client.get("/signup")
    assert signup.status_code == 200
    assert "Create your account" in signup.text or "Sign up" in signup.text
    assert "register-form" in signup.text
    assert 'href="/login"' in signup.text
    assert "auth-signup.js" in signup.text

    forgot = test_client.get("/forgot-password")
    assert forgot.status_code == 200
    assert "forgot-form" in forgot.text
    assert "auth-forgot.js" in forgot.text

    reset = test_client.get("/reset-password")
    assert reset.status_code == 200
    assert "reset-form" in reset.text
    assert "auth-reset.js" in reset.text


def test_forgot_password_writes_outbox_and_resets(client, tmp_path, monkeypatch):
    test_client, _ = client
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "mail_dev_expose_link", True)
    monkeypatch.setattr(settings, "public_base_url", "http://127.0.0.1:8000")

    # Unknown email still returns generic ok (no enumeration)
    unknown = test_client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["ok"] is True
    assert "dev_reset_url" not in unknown.json()

    forgot = test_client.post(
        "/api/auth/forgot-password",
        json={"email": "alex@northwind.io"},
    )
    assert forgot.status_code == 200
    body = forgot.json()
    assert body["ok"] is True
    assert body["delivered_via"] in {"outbox", "outbox_fallback", "smtp"}
    assert "dev_reset_url" in body
    assert "token=" in body["dev_reset_url"]

    eml_files = list(outbox.glob("*.eml"))
    assert len(eml_files) >= 1
    eml = eml_files[-1].read_text(encoding="utf-8", errors="ignore")
    assert "alex@northwind.io" in eml
    assert "Reset" in eml or "reset" in eml

    token = body["dev_reset_url"].split("token=")[-1]
    bad_confirm = test_client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "newpass123",
            "confirm_password": "mismatch1",
        },
    )
    assert bad_confirm.status_code == 400

    reset = test_client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "newpass123",
            "confirm_password": "newpass123",
        },
    )
    assert reset.status_code == 200

    # Token is one-time
    reuse = test_client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "anotherpass1",
            "confirm_password": "anotherpass1",
        },
    )
    assert reuse.status_code == 400

    assert (
        test_client.post(
            "/api/auth/login",
            json={"email": "alex@northwind.io", "password": "aether2024"},
        ).status_code
        == 401
    )
    assert (
        test_client.post(
            "/api/auth/login",
            json={"email": "alex@northwind.io", "password": "newpass123"},
        ).status_code
        == 200
    )


def test_settings_shell_in_dashboard(client):
    test_client, _ = client
    res = test_client.get("/")
    assert res.status_code == 200
    html = res.text
    assert "settings-shell" in html
    assert "settings-tab" in html
    assert 'data-settings="profile"' in html
    assert 'data-settings="security"' in html
    assert 'data-settings="prefs"' in html
    assert 'data-settings="notify"' in html
    assert "toggle-ui" in html
    assert "Save profile" in html
    assert "Update password" in html
    assert 'data-view="overview"' in html
    assert 'data-view="recommendations"' in html
    assert 'data-view="spend"' in html
    assert 'data-view="import"' in html
    assert "drawer-tabs" in html
    assert 'data-dtab="commands"' in html


def test_register_then_login_home_flow(client):
    test_client, _ = client
    email = "qa.user@example.com"
    reg = test_client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "securepass1",
            "name": "QA User",
            "role": "FinOps Analyst",
            "org": "QA Org",
        },
    )
    assert reg.status_code == 200
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = test_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["landing_page"] == "overview"
    assert me.json()["org_id"].startswith("org_")

    # New tenant has no FinOps data
    summary = test_client.get("/api/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["resources_tracked"] == 0

    login = test_client.post(
        "/api/auth/login",
        json={"email": email, "password": "securepass1"},
    )
    assert login.status_code == 200
    assert login.json()["name"] == "QA User"

    cfg = test_client.get("/api/workspace/config", headers=headers)
    assert cfg.status_code == 200
    assert len(cfg.json()["sample_files"]) >= 4
