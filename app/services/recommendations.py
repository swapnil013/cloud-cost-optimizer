"""Heuristic FinOps recommendations derived from open findings."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Finding
from app.schemas import RecommendationOut

PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def generate_recommendations(db: Session, org_id: str) -> list[RecommendationOut]:
    findings = db.scalars(
        select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
    ).all()
    if not findings:
        return [
            RecommendationOut(
                title="No open waste findings",
                rationale="Ingest billing/inventory and run a scan to surface orphaned resources.",
                estimated_monthly_savings_usd=0.0,
                priority="low",
                related_finding_ids=[],
            )
        ]

    by_category: dict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        by_category[finding.category].append(finding)

    recommendations: list[RecommendationOut] = []

    def add(cat: str, title: str, rationale: str, priority: str | None = None) -> None:
        items = by_category.get(cat)
        if not items:
            return
        savings = sum(f.estimated_monthly_waste_usd for f in items)
        recommendations.append(
            RecommendationOut(
                title=title,
                rationale=rationale.format(n=len(items), savings=savings),
                estimated_monthly_savings_usd=round(savings, 2),
                priority=priority
                or ("critical" if savings >= 300 else "high" if savings >= 100 else "medium"),
                related_finding_ids=[f.id for f in items],
            )
        )

    add(
        "unattached_disk",
        "Snapshot then delete unattached disks",
        "{n} unattached volumes/disks detected. Create final snapshots, then decommission via generated CLI.",
    )
    add(
        "idle_vm",
        "Right-size or stop idle compute",
        "{n} VMs show sustained low CPU / stale activity. Prefer stop/deallocate first, then reassess.",
    )
    add(
        "unattached_ip",
        "Release unused public IPs",
        "{n} elastic/public IPs are unassociated — release to cut idle networking charges.",
        "medium",
    )
    add(
        "idle_database",
        "Park or retire idle databases",
        "{n} databases look idle. Snapshot, validate restore, then delete or move to serverless.",
    )
    add(
        "oversized_compute",
        "Execute rightsizing wave",
        "{n} instances are chronically under ~20% CPU. Apply suggested SKU changes in a change window.",
    )
    add(
        "old_snapshot",
        "Garbage-collect aged snapshots",
        "{n} snapshots exceed retention policy. Keep last-N for critical volumes only.",
        "medium",
    )
    add(
        "unused_nat",
        "Consolidate low-traffic NAT gateways",
        "{n} NAT gateways look underutilized — consolidate AZ/path or delete.",
    )
    add(
        "stopped_instance_billed",
        "Terminate obsolete stopped instances",
        "{n} stopped/deallocated VMs still accrue storage costs.",
        "medium",
    )
    add(
        "missing_tags",
        "Enforce mandatory FinOps tags",
        "{n} costly resources lack Owner/Env/costCenter — block deploy without tags.",
        "low",
    )

    total_waste = sum(f.estimated_monthly_waste_usd for f in findings)
    recommendations.append(
        RecommendationOut(
            title="Establish weekly FinOps remediation cadence",
            rationale=(
                f"Current open waste is ~${total_waste:.2f}/month. Automate ingest→scan→ticket "
                "with owner tags and a 14-day SLA for high/critical findings."
            ),
            estimated_monthly_savings_usd=round(total_waste * 0.15, 2),
            priority="medium",
            related_finding_ids=[f.id for f in findings[:10]],
        )
    )

    recommendations.sort(
        key=lambda r: (PRIORITY_ORDER.get(r.priority, 9), -r.estimated_monthly_savings_usd)
    )
    return recommendations
