"""FinOps savings opportunity pipeline — ranked, risk-aware decommission candidates."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Finding, Resource
from app.schemas import OpportunityOut


EFFORT = {
    "unattached_disk": ("low", "low"),
    "unattached_ip": ("low", "low"),
    "old_snapshot": ("low", "medium"),
    "unused_nat": ("medium", "medium"),
    "idle_vm": ("medium", "medium"),
    "stopped_instance_billed": ("low", "medium"),
    "oversized_compute": ("medium", "medium"),
    "idle_database": ("high", "high"),
    "missing_tags": ("low", "low"),
}

FINOPS_CAPABILITY = {
    "unattached_disk": "Reduce / Optimize",
    "unattached_ip": "Reduce",
    "old_snapshot": "Reduce",
    "unused_nat": "Reduce",
    "idle_vm": "Reduce / Optimize",
    "stopped_instance_billed": "Reduce",
    "oversized_compute": "Optimize / Rightsize",
    "idle_database": "Reduce",
    "missing_tags": "Allocate / Inform",
}


def list_opportunities(db: Session, org_id: str, limit: int = 25) -> list[OpportunityOut]:
    findings = db.scalars(
        select(Finding)
        .where(
            Finding.org_id == org_id,
            Finding.status.in_(["open", "acknowledged", "approved"]),
        )
        .order_by(Finding.estimated_monthly_waste_usd.desc())
    ).all()

    out: list[OpportunityOut] = []
    for finding in findings[:limit]:
        resource = db.get(Resource, finding.resource_id) if finding.resource_id else None
        effort, risk = EFFORT.get(finding.category, ("medium", "medium"))
        out.append(
            OpportunityOut(
                finding_id=finding.id,
                title=finding.title,
                category=finding.category,
                provider=finding.provider,
                severity=finding.severity,
                status=finding.status,
                monthly_savings_usd=finding.estimated_monthly_waste_usd,
                annual_savings_usd=round(finding.estimated_monthly_waste_usd * 12, 2),
                effort=effort,
                risk=risk,
                finops_capability=FINOPS_CAPABILITY.get(finding.category, "Optimize"),
                owner=finding.owner,
                resource_name=resource.name if resource else None,
                resource_id=resource.resource_id if resource else None,
                region=resource.region if resource else None,
                prechecks=_prechecks(finding.category),
                remediation_cli=finding.remediation_cli,
                remediation_api=finding.remediation_api,
            )
        )
    return out


def _prechecks(category: str) -> list[str]:
    mapping = {
        "unattached_disk": [
            "Confirm volume state is available/unattached",
            "Create snapshot or verify backup retention",
            "Check no pending attach automation (ASG/k8s PV)",
        ],
        "idle_vm": [
            "Validate CPU/network metrics for ≥7 days",
            "Confirm no scheduled batch windows",
            "Prefer stop/deallocate before terminate",
        ],
        "idle_database": [
            "Take final snapshot / export",
            "Validate restore procedure",
            "Confirm no read replicas or dependents",
        ],
        "unattached_ip": [
            "Ensure address is not reserved for failover",
            "Update DNS if pointed at this IP",
        ],
        "oversized_compute": [
            "Review app latency/error budgets after resize",
            "Change in maintenance window",
        ],
        "old_snapshot": [
            "Keep last-N for critical volumes",
            "Confirm compliance retention days",
        ],
        "unused_nat": [
            "Confirm no private subnet egress dependency",
            "Consider consolidating to shared NAT",
        ],
        "stopped_instance_billed": [
            "Inventory attached volumes before terminate",
            "Confirm instance is not a warm standby",
        ],
        "missing_tags": [
            "Apply Owner, Env, costCenter before showback",
        ],
    }
    return mapping.get(
        category,
        ["Peer review CLI before execution", "Record change ticket"],
    )
