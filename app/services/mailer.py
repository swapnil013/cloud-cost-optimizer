"""Outbound mail: always write to data/outbox; SMTP when configured."""

from __future__ import annotations

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.config import settings


def _outbox_dir() -> Path:
    path = settings.data_dir / "outbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


def send_mail(*, to: str, subject: str, text_body: str, html_body: str | None = None) -> dict:
    """Deliver mail via SMTP if configured; always persist a copy under data/outbox."""
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    safe_to = to.replace("@", "_at_").replace(".", "_")
    out_path = _outbox_dir() / f"{stamp}_{safe_to}.eml"
    out_path.write_bytes(msg.as_bytes())

    delivered_via = "outbox"
    smtp_error: str | None = None
    if settings.smtp_host:
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
                if settings.smtp_tls:
                    smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(msg)
            delivered_via = "smtp"
        except Exception as exc:  # noqa: BLE001 — surface delivery status to caller
            smtp_error = str(exc)
            delivered_via = "outbox_fallback"

    return {
        "ok": True,
        "to": to,
        "subject": subject,
        "outbox_path": str(out_path),
        "delivered_via": delivered_via,
        "smtp_error": smtp_error,
    }
