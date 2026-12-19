"""Budget / anomaly alert simulation with optional webhook delivery."""

from __future__ import annotations

import json

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ActionLog, AlertEvent
from app.services.analytics import enrich_budgets
from app.services.anomalies import detect_spend_anomalies


def _log(
    db: Session,
    org_id: str,
    action: str,
    detail: str,
    entity_type: str = "",
    entity_id: str | None = None,
) -> None:
    db.add(
        ActionLog(
            org_id=org_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
        )
    )


def run_alert_sweep(db: Session, org_id: str) -> list[AlertEvent]:
    created: list[AlertEvent] = []
    budgets = enrich_budgets(db, org_id)
    for budget in budgets:
        if not budget.alert:
            continue
        payload = {
            "budget": budget.name,
            "burn_pct": budget.burn_pct,
            "spend": budget.spend_mtd_usd,
            "limit": budget.monthly_limit_usd,
        }
        event = AlertEvent(
            org_id=org_id,
            kind="budget_breach",
            severity="high" if budget.burn_pct >= 100 else "medium",
            title=f"Budget alert: {budget.name} at {budget.burn_pct}%",
            payload_json=json.dumps(payload),
            delivery_status=_deliver(payload),
        )
        db.add(event)
        created.append(event)
        _log(db, org_id, "alert_budget", event.title, "budget", str(budget.id))

    for anomaly in detect_spend_anomalies(db, org_id):
        if anomaly.severity not in {"high", "critical"}:
            continue
        payload = anomaly.model_dump()
        event = AlertEvent(
            org_id=org_id,
            kind="spend_anomaly",
            severity=anomaly.severity,
            title=anomaly.message[:240],
            payload_json=json.dumps(payload),
            delivery_status=_deliver(payload),
        )
        db.add(event)
        created.append(event)
        _log(db, org_id, "alert_anomaly", event.title, "anomaly", anomaly.kind)

    db.commit()
    for event in created:
        db.refresh(event)
    return created


def _deliver(payload: dict) -> str:
    if not settings.webhook_url:
        return "simulated"
    try:
        response = httpx.post(settings.webhook_url, json=payload, timeout=5.0)
        return f"delivered:{response.status_code}"
    except Exception as exc:  # noqa: BLE001
        return f"failed:{exc.__class__.__name__}"
