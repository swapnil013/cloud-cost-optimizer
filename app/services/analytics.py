"""Dashboard aggregations, trends, budgets, and FinOps score."""

from __future__ import annotations

import json
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import BillingLine, Budget, CloudAccount, Finding, Resource
from app.schemas import BudgetOut, DashboardSummary, FindingOut, FinOpsScore, TrendPoint


def cost_by_provider(db: Session, org_id: str, period: str | None = None) -> dict[str, float]:
    stmt = select(BillingLine.provider, func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
        BillingLine.org_id == org_id
    )
    if period:
        stmt = stmt.where(BillingLine.billing_period == period)
    stmt = stmt.group_by(BillingLine.provider)
    rows = db.execute(stmt).all()
    return {provider: round(float(total), 2) for provider, total in rows}


def cost_by_service(
    db: Session, org_id: str, limit: int = 12, period: str | None = None
) -> dict[str, float]:
    stmt = select(BillingLine.service, func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
        BillingLine.org_id == org_id
    )
    if period:
        stmt = stmt.where(BillingLine.billing_period == period)
    stmt = (
        stmt.group_by(BillingLine.service)
        .order_by(func.sum(BillingLine.cost_usd).desc())
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    return {service: round(float(total), 2) for service, total in rows}


def cost_by_period(db: Session, org_id: str) -> list[TrendPoint]:
    rows = db.execute(
        select(BillingLine.billing_period, func.coalesce(func.sum(BillingLine.cost_usd), 0.0))
        .where(BillingLine.org_id == org_id)
        .group_by(BillingLine.billing_period)
        .order_by(BillingLine.billing_period.asc())
    ).all()
    return [TrendPoint(period=period, cost_usd=round(float(total), 2)) for period, total in rows]


def cost_by_owner(db: Session, org_id: str) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for resource in db.scalars(select(Resource).where(Resource.org_id == org_id)).all():
        try:
            tags = json.loads(resource.tags_json or "{}")
        except json.JSONDecodeError:
            tags = {}
        owner = tags.get("Owner") or tags.get("team") or tags.get("Team") or "untagged"
        totals[str(owner)] += resource.monthly_cost_usd or 0.0
    return {k: round(v, 2) for k, v in sorted(totals.items(), key=lambda x: -x[1])}


def enrich_budgets(db: Session, org_id: str, period: str | None = None) -> list[BudgetOut]:
    spend_map: dict[str | None, float] = defaultdict(float)
    for provider, total in cost_by_provider(db, org_id, period=period).items():
        spend_map[provider] += total
        spend_map[None] += total

    out: list[BudgetOut] = []
    for budget in db.scalars(
        select(Budget).where(Budget.org_id == org_id).order_by(Budget.id)
    ).all():
        if budget.provider is None:
            spend = round(spend_map[None], 2)
        else:
            spend = round(spend_map.get(budget.provider, 0.0), 2)
        burn = round((spend / budget.monthly_limit_usd) * 100, 2) if budget.monthly_limit_usd else 0.0
        out.append(
            BudgetOut(
                id=budget.id,
                name=budget.name,
                provider=budget.provider,
                monthly_limit_usd=budget.monthly_limit_usd,
                alert_threshold_pct=budget.alert_threshold_pct,
                created_at=budget.created_at,
                spend_mtd_usd=spend,
                burn_pct=burn,
                alert=burn >= budget.alert_threshold_pct,
            )
        )
    return out


def compute_finops_score(db: Session, org_id: str) -> FinOpsScore:
    open_findings = db.scalars(
        select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
    ).all()
    resources = db.scalars(select(Resource).where(Resource.org_id == org_id)).all()
    waste = sum(f.estimated_monthly_waste_usd for f in open_findings)
    periods = cost_by_period(db, org_id)
    latest = periods[-1].period if periods else None
    if latest:
        spend = float(
            db.scalar(
                select(func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
                    BillingLine.org_id == org_id,
                    BillingLine.billing_period == latest,
                )
            )
            or 0.0
        )
    else:
        spend = float(
            db.scalar(
                select(func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
                    BillingLine.org_id == org_id
                )
            )
            or 0.0
        )

    waste_ratio = (waste / spend) if spend else 0.0
    waste_score = max(0, 100 - min(100, waste_ratio * 200))

    tagged = 0
    required = [k.strip() for k in settings.missing_tag_keys.split(",") if k.strip()]
    for r in resources:
        try:
            tags = json.loads(r.tags_json or "{}")
        except json.JSONDecodeError:
            tags = {}
        missing = 0
        for key in required:
            if not any(str(k).lower() == key.lower() and v for k, v in tags.items()):
                missing += 1
        if missing == 0:
            tagged += 1
    tag_score = (tagged / len(resources) * 100) if resources else 100.0

    critical = sum(1 for f in open_findings if f.severity == "critical")
    hygiene_score = max(0, 100 - critical * 15 - len(open_findings) * 2)

    trend_score = 70.0
    if len(periods) >= 2:
        prev, curr = periods[-2].cost_usd, periods[-1].cost_usd
        if prev > 0:
            delta = (curr - prev) / prev
            trend_score = max(0, min(100, 80 - delta * 100))

    overall = round(
        waste_score * 0.35 + tag_score * 0.25 + hygiene_score * 0.25 + trend_score * 0.15, 1
    )
    grade = (
        "A"
        if overall >= 85
        else "B"
        if overall >= 70
        else "C"
        if overall >= 55
        else "D"
        if overall >= 40
        else "F"
    )
    return FinOpsScore(
        overall=overall,
        grade=grade,
        waste_efficiency=round(waste_score, 1),
        tagging_coverage=round(tag_score, 1),
        hygiene=round(hygiene_score, 1),
        spend_trend=round(trend_score, 1),
        open_critical=critical,
        waste_to_spend_pct=round(waste_ratio * 100, 2),
    )


def dashboard_summary(db: Session, org_id: str) -> DashboardSummary:
    periods = cost_by_period(db, org_id)
    latest = periods[-1].period if periods else None
    if latest:
        total_cost = float(
            db.scalar(
                select(func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
                    BillingLine.org_id == org_id,
                    BillingLine.billing_period == latest,
                )
            )
            or 0.0
        )
    else:
        total_cost = 0.0

    open_findings = db.scalars(
        select(Finding)
        .where(Finding.org_id == org_id, Finding.status == "open")
        .order_by(Finding.estimated_monthly_waste_usd.desc())
    ).all()
    waste = sum(f.estimated_monthly_waste_usd for f in open_findings)
    waste_by_category: dict[str, float] = defaultdict(float)
    findings_by_severity: dict[str, int] = defaultdict(int)
    for finding in open_findings:
        waste_by_category[finding.category] += finding.estimated_monthly_waste_usd
        findings_by_severity[finding.severity] += 1

    return DashboardSummary(
        total_monthly_cost_usd=round(total_cost, 2),
        estimated_waste_usd=round(waste, 2),
        open_findings=len(open_findings),
        resources_tracked=db.scalar(
            select(func.count(Resource.id)).where(Resource.org_id == org_id)
        )
        or 0,
        accounts=db.scalar(
            select(func.count(CloudAccount.id)).where(CloudAccount.org_id == org_id)
        )
        or 0,
        cost_by_provider=cost_by_provider(db, org_id, period=latest),
        cost_by_service=cost_by_service(db, org_id, period=latest),
        waste_by_category={k: round(v, 2) for k, v in waste_by_category.items()},
        findings_by_severity=dict(findings_by_severity),
        top_findings=[FindingOut.model_validate(f) for f in open_findings[:8]],
        budget_alerts=[b for b in enrich_budgets(db, org_id, period=latest) if b.alert],
        cost_trend=periods,
        cost_by_owner=cost_by_owner(db, org_id),
        finops_score=compute_finops_score(db, org_id),
        latest_period=latest,
    )
