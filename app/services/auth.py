"""Demo authentication backed by SQLite users (register + password change)."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import PasswordResetToken, User, utcnow
from app.schemas import AuthUserOut
from app.services.mailer import send_mail

_DEMO_SECRET = "aether-finops-demo-secret"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DEFAULT_PREFS = {
    "landing_page": "overview",
    "default_adoption_pct": 70,
    "show_quick_tips": True,
}

SEED_USERS = [
    {
        "email": "alex@northwind.io",
        "password": "aether2024",
        "name": "Alex Rivera",
        "role": "FinOps Analyst",
        "org": "Northwind Commerce",
        "org_id": "org_northwind",
        "notify_budget": True,
        "notify_anomaly": True,
        "notify_weekly": True,
    },
    {
        "email": "jordan@northwind.io",
        "password": "aether2024",
        "name": "Jordan Lee",
        "role": "Platform Engineer",
        "org": "Northwind Commerce",
        "org_id": "org_northwind",
        "notify_budget": True,
        "notify_anomaly": True,
        "notify_weekly": False,
    },
]


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return digest, salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    digest, _ = hash_password(password, salt=salt)
    return hmac.compare_digest(digest, password_hash)


def token_for(email: str) -> str:
    digest = hmac.new(
        _DEMO_SECRET.encode(),
        email.lower().encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"aether_{digest[:32]}"


def _prefs(user: User) -> dict:
    try:
        data = json.loads(user.preferences_json or "{}")
    except json.JSONDecodeError:
        data = {}
    return {**DEFAULT_PREFS, **data}


def ensure_seed_users(db: Session) -> None:
    for seed in SEED_USERS:
        existing = db.scalar(select(User).where(User.email == seed["email"]))
        if existing:
            continue
        digest, salt = hash_password(seed["password"])
        db.add(
            User(
                email=seed["email"],
                name=seed["name"],
                role=seed["role"],
                org=seed["org"],
                org_id=seed["org_id"],
                password_hash=digest,
                password_salt=salt,
                notify_budget=seed["notify_budget"],
                notify_anomaly=seed["notify_anomaly"],
                notify_weekly=seed["notify_weekly"],
                preferences_json=json.dumps(DEFAULT_PREFS),
            )
        )
    db.commit()


def user_to_auth(user: User, token: str | None = None) -> AuthUserOut:
    prefs = _prefs(user)
    return AuthUserOut(
        email=user.email,
        name=user.name,
        role=user.role,
        org=user.org,
        org_id=user.org_id,
        token=token or token_for(user.email),
        notify_budget=user.notify_budget,
        notify_anomaly=user.notify_anomaly,
        notify_weekly=user.notify_weekly,
        landing_page=str(prefs.get("landing_page", "overview")),
        default_adoption_pct=int(prefs.get("default_adoption_pct", 70)),
        show_quick_tips=bool(prefs.get("show_quick_tips", True)),
    )


def authenticate(db: Session, email: str, password: str) -> AuthUserOut | None:
    ensure_seed_users(db)
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user or not verify_password(password, user.password_hash, user.password_salt):
        return None
    return user_to_auth(user)


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    name: str,
    role: str = "FinOps Analyst",
    org: str = "Northwind Commerce",
) -> AuthUserOut:
    ensure_seed_users(db)
    email_n = email.strip().lower()
    if not _EMAIL_RE.match(email_n):
        raise ValueError("Enter a valid work email address")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    if len(name.strip()) < 2:
        raise ValueError("Name must be at least 2 characters")
    if db.scalar(select(User).where(User.email == email_n)):
        raise ValueError("An account with this email already exists")
    digest, salt = hash_password(password)
    org_id = "org_" + re.sub(r"[^a-z0-9]+", "_", org.strip().lower()).strip("_")[:40]
    user = User(
        email=email_n,
        name=name.strip(),
        role=role.strip() or "FinOps Analyst",
        org=org.strip() or "Northwind Commerce",
        org_id=org_id or "org_workspace",
        password_hash=digest,
        password_salt=salt,
        preferences_json=json.dumps(DEFAULT_PREFS),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user_to_auth(user)


def user_from_token(db: Session, token: str) -> User | None:
    if not token:
        return None
    ensure_seed_users(db)
    for user in db.scalars(select(User)).all():
        if hmac.compare_digest(token_for(user.email), token):
            return user
    return None


def change_password(db: Session, user: User, current: str, new_password: str) -> None:
    if not verify_password(current, user.password_hash, user.password_salt):
        raise ValueError("Current password is incorrect")
    if len(new_password) < 8:
        raise ValueError("New password must be at least 8 characters")
    digest, salt = hash_password(new_password)
    user.password_hash = digest
    user.password_salt = salt
    user.updated_at = utcnow()
    db.commit()


def _hash_reset_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def request_password_reset(db: Session, email: str) -> dict:
    """Create a reset token and trigger email when the account exists.

    Always returns a generic success message so callers cannot enumerate emails.
    """
    ensure_seed_users(db)
    email_n = email.strip().lower()
    generic = {
        "ok": True,
        "message": "If an account exists for that email, a reset link has been sent.",
    }
    if not _EMAIL_RE.match(email_n):
        return generic

    user = db.scalar(select(User).where(User.email == email_n))
    if not user:
        return generic

    # Invalidate prior unused tokens for this user
    now = utcnow()
    for row in db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    ).all():
        row.used_at = now

    raw = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=settings.password_reset_ttl_minutes)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_reset_token(raw),
            expires_at=expires,
        )
    )
    db.commit()

    reset_url = f"{settings.public_base_url.rstrip('/')}/reset-password?token={raw}"
    subject = "Reset your Aether FinOps password"
    text_body = (
        f"Hi {user.name},\n\n"
        "We received a request to reset your Aether FinOps password.\n"
        f"Open this link within {settings.password_reset_ttl_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email.\n"
    )
    html_body = (
        f"<p>Hi {user.name},</p>"
        "<p>We received a request to reset your Aether FinOps password.</p>"
        f'<p><a href="{reset_url}">Reset password</a></p>'
        f"<p>This link expires in {settings.password_reset_ttl_minutes} minutes.</p>"
        "<p>If you did not request this, ignore this email.</p>"
    )
    delivery = send_mail(to=user.email, subject=subject, text_body=text_body, html_body=html_body)

    result = {**generic, "delivered_via": delivery["delivered_via"]}
    if settings.mail_dev_expose_link:
        result["dev_reset_url"] = reset_url
        result["outbox_path"] = delivery["outbox_path"]
    return result


def reset_password_with_token(db: Session, token: str, new_password: str) -> None:
    if len(new_password) < 8:
        raise ValueError("Password must be at least 8 characters")
    raw = (token or "").strip()
    if len(raw) < 20:
        raise ValueError("Invalid or expired reset link")

    row = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == _hash_reset_token(raw)
        )
    )
    now = utcnow()
    if not row or row.used_at is not None or row.expires_at < now:
        raise ValueError("Invalid or expired reset link")

    user = db.get(User, row.user_id)
    if not user:
        raise ValueError("Invalid or expired reset link")

    digest, salt = hash_password(new_password)
    user.password_hash = digest
    user.password_salt = salt
    user.updated_at = now
    row.used_at = now
    db.commit()


def update_profile(
    db: Session,
    user: User,
    *,
    name: str | None = None,
    role: str | None = None,
    notify_budget: bool | None = None,
    notify_anomaly: bool | None = None,
    notify_weekly: bool | None = None,
    landing_page: str | None = None,
    default_adoption_pct: int | None = None,
    show_quick_tips: bool | None = None,
) -> User:
    if name is not None:
        cleaned = name.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        user.name = cleaned
    if role is not None and role.strip():
        user.role = role.strip()[:64]
    if notify_budget is not None:
        user.notify_budget = notify_budget
    if notify_anomaly is not None:
        user.notify_anomaly = notify_anomaly
    if notify_weekly is not None:
        user.notify_weekly = notify_weekly

    prefs = _prefs(user)
    if landing_page is not None:
        allowed = {
            "overview",
            "recommendations",
            "spend",
            "import",
            "monitors",
            "inventory",
            "accounts",
            "settings",
        }
        if landing_page not in allowed:
            raise ValueError("Invalid landing page")
        prefs["landing_page"] = landing_page
    if default_adoption_pct is not None:
        if not 10 <= int(default_adoption_pct) <= 100:
            raise ValueError("Adoption % must be between 10 and 100")
        prefs["default_adoption_pct"] = int(default_adoption_pct)
    if show_quick_tips is not None:
        prefs["show_quick_tips"] = bool(show_quick_tips)
    user.preferences_json = json.dumps(prefs)
    user.updated_at = utcnow()
    db.commit()
    db.refresh(user)
    return user
