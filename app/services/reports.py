"""Executive narrative and savings simulator."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BillingLine, Finding, Resource
from app.schemas import ExecutiveReport, SavingsSimulation
from app.services.analytics import compute_finops_score, cost_by_period
from app.services.anomalies import detect_spend_anomalies
from app.services.recommendations import generate_recommendations


def build_executive_report(db: Session, org_id: str) -> ExecutiveReport:
    score = compute_finops_score(db, org_id)
    open_findings = db.scalars(
        select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
    ).all()
    waste = sum(f.estimated_monthly_waste_usd for f in open_findings)
    spend = float(
        db.scalar(
            select(func.coalesce(func.sum(BillingLine.cost_usd), 0.0)).where(
                BillingLine.org_id == org_id
            )
        )
        or 0.0
    )
    resources = (
        db.scalar(select(func.count(Resource.id)).where(Resource.org_id == org_id)) or 0
    )
    anomalies = detect_spend_anomalies(db, org_id)
    recos = generate_recommendations(db, org_id)
    periods = cost_by_period(db, org_id)

    top = sorted(open_findings, key=lambda f: f.estimated_monthly_waste_usd, reverse=True)[:5]
    bullets = [
        f"FinOps score **{score.overall} ({score.grade})** — waste/spend {score.waste_to_spend_pct}%, "
        f"tagging coverage {score.tagging_coverage}%.",
        f"Tracked **{resources} resources** across ingested billing; open waste ≈ **${waste:,.0f}/mo**.",
        f"**{len(open_findings)} open findings** "
        f"({sum(1 for f in open_findings if f.severity == 'critical')} critical).",
    ]
    if periods:
        bullets.append(
            "Spend trend: "
            + " → ".join(f"{p.period} ${p.cost_usd:,.0f}" for p in periods[-4:])
        )
    if anomalies:
        bullets.append(f"Detected **{len(anomalies)} spend anomalies** MoM (threshold-based).")
    for finding in top[:3]:
        bullets.append(
            f"Priority: {finding.severity.upper()} · {finding.title} · ${finding.estimated_monthly_waste_usd:,.0f}/mo"
        )

    narrative = (
        "This estate shows recoverable FinOps opportunity concentrated in idle compute, "
        "unattached storage, and aged snapshots. Remediation packs are generated for human "
        "approval — nothing is auto-executed against live clouds. "
        f"Top recommendation: {recos[0].title if recos else 'Run an ingest + scan cycle'}."
    )

    return ExecutiveReport(
        headline=f"FinOps pulse: grade {score.grade} · ${waste:,.0f}/mo recoverable",
        narrative=narrative,
        bullets=bullets,
        score=score,
        top_recommendation_titles=[r.title for r in recos[:5]],
        anomaly_count=len(anomalies),
        total_spend_usd=round(spend, 2),
        recoverable_monthly_usd=round(waste, 2),
    )


def simulate_savings(
    db: Session, org_id: str, adoption_pct: float = 70.0
) -> SavingsSimulation:
    adoption = max(0.0, min(100.0, adoption_pct)) / 100.0
    open_findings = db.scalars(
        select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
    ).all()
    by_category: dict[str, float] = {}
    for finding in open_findings:
        by_category[finding.category] = by_category.get(finding.category, 0.0) + finding.estimated_monthly_waste_usd

    gross = sum(by_category.values())
    realized = round(gross * adoption, 2)
    annual = round(realized * 12, 2)
    return SavingsSimulation(
        adoption_pct=round(adoption * 100, 1),
        open_waste_usd=round(gross, 2),
        projected_monthly_savings_usd=realized,
        projected_annual_savings_usd=annual,
        by_category={k: round(v * adoption, 2) for k, v in by_category.items()},
        assumptions=[
            "Only open findings are considered.",
            "Adoption % is the share of recommended remediations actually completed.",
            "Rightsizing savings already use a 35% haircut in detection.",
            "No one-time migration labor costs modeled.",
        ],
    )
