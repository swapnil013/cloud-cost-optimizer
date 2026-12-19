"""Detect month-over-month spend anomalies and service spikes."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import BillingLine
from app.schemas import AnomalyOut


def detect_spend_anomalies(db: Session, org_id: str) -> list[AnomalyOut]:
    rows = db.execute(
        select(
            BillingLine.billing_period,
            BillingLine.provider,
            BillingLine.service,
            BillingLine.cost_usd,
        ).where(BillingLine.org_id == org_id)
    ).all()

    by_period_total: dict[str, float] = defaultdict(float)
    by_period_service: dict[tuple[str, str, str], float] = defaultdict(float)
    for period, provider, service, cost in rows:
        by_period_total[period] += float(cost)
        by_period_service[(period, provider, service)] += float(cost)

    periods = sorted(by_period_total.keys())
    anomalies: list[AnomalyOut] = []
    if len(periods) < 2:
        return anomalies

    prev_p, curr_p = periods[-2], periods[-1]
    prev_total, curr_total = by_period_total[prev_p], by_period_total[curr_p]
    if prev_total > 0:
        delta_pct = ((curr_total - prev_total) / prev_total) * 100
        if delta_pct >= settings.anomaly_spike_pct:
            anomalies.append(
                AnomalyOut(
                    kind="total_spend_spike",
                    period=curr_p,
                    provider="all",
                    service="all",
                    previous_usd=round(prev_total, 2),
                    current_usd=round(curr_total, 2),
                    delta_pct=round(delta_pct, 2),
                    severity="critical" if delta_pct >= 60 else "high",
                    message=(
                        f"Total cloud spend rose {delta_pct:.1f}% from {prev_p} "
                        f"(${prev_total:.0f}) to {curr_p} (${curr_total:.0f})."
                    ),
                )
            )

    # Service-level spikes
    services = {(prov, svc) for (_p, prov, svc) in by_period_service}
    for provider, service in services:
        prev = by_period_service.get((prev_p, provider, service), 0.0)
        curr = by_period_service.get((curr_p, provider, service), 0.0)
        if prev <= 5:
            continue
        delta_pct = ((curr - prev) / prev) * 100
        if delta_pct >= settings.anomaly_spike_pct:
            anomalies.append(
                AnomalyOut(
                    kind="service_spike",
                    period=curr_p,
                    provider=provider,
                    service=service,
                    previous_usd=round(prev, 2),
                    current_usd=round(curr, 2),
                    delta_pct=round(delta_pct, 2),
                    severity="high" if delta_pct >= 50 else "medium",
                    message=(
                        f"{provider.upper()} · {service} +{delta_pct:.1f}% "
                        f"(${prev:.0f} → ${curr:.0f}) in {curr_p}."
                    ),
                )
            )

    anomalies.sort(key=lambda a: (-a.delta_pct, a.service))
    return anomalies
