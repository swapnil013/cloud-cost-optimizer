"""Detect orphaned / wasteful cloud resources and open findings."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Finding, Resource
from app.schemas import ScanResult
from app.services.remediation import build_remediation, suggest_rightsize


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _resource_group_from_azure_id(resource_id: str) -> str:
    parts = resource_id.split("/")
    if "resourceGroups" in parts:
        idx = parts.index("resourceGroups")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return "rg-finops"


def _owner_from_tags(tags_json: str) -> str | None:
    try:
        tags = json.loads(tags_json or "{}")
    except json.JSONDecodeError:
        return None
    for key in ("Owner", "owner", "team", "Team"):
        if tags.get(key):
            return str(tags[key])
    return None


def _missing_required_tags(tags_json: str) -> list[str]:
    try:
        tags = json.loads(tags_json or "{}")
    except json.JSONDecodeError:
        tags = {}
    required = [k.strip() for k in settings.missing_tag_keys.split(",") if k.strip()]
    missing = []
    for key in required:
        if not any(str(k).lower() == key.lower() and v for k, v in tags.items()):
            missing.append(key)
    return missing


def _existing_open(db: Session, org_id: str, resource_pk: int, category: str) -> Finding | None:
    return db.scalar(
        select(Finding).where(
            Finding.org_id == org_id,
            Finding.resource_id == resource_pk,
            Finding.category == category,
            Finding.status == "open",
        )
    )


def _add_finding(
    db: Session,
    resource: Resource,
    *,
    category: str,
    severity: str,
    title: str,
    description: str,
    waste: float,
) -> Finding | None:
    if _existing_open(db, resource.org_id, resource.id, category):
        return None
    rg = _resource_group_from_azure_id(resource.resource_id)
    cli, api = build_remediation(
        resource.provider,
        category,
        resource.resource_id,
        region=resource.region,
        resource_group=rg,
        instance_type=resource.instance_type,
    )
    finding = Finding(
        org_id=resource.org_id,
        resource_id=resource.id,
        provider=resource.provider,
        category=category,
        severity=severity,
        title=title,
        description=description,
        estimated_monthly_waste_usd=round(waste, 2),
        remediation_cli=cli,
        remediation_api=api,
        status="open",
        owner=_owner_from_tags(resource.tags_json),
        updated_at=_utcnow(),
    )
    db.add(finding)
    return finding


def scan_orphaned_resources(
    db: Session, *, org_id: str, clear_open: bool = False
) -> ScanResult:
    if clear_open:
        for finding in db.scalars(
            select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
        ).all():
            db.delete(finding)
        db.flush()

    resources = db.scalars(select(Resource).where(Resource.org_id == org_id)).all()
    created = 0
    now = _utcnow()
    idle_cutoff = now - timedelta(days=settings.idle_days_threshold)
    disk_age_cutoff = now - timedelta(days=settings.unattached_disk_min_age_days)
    snap_cutoff = now - timedelta(days=settings.snapshot_max_age_days)

    for resource in resources:
        rtype = resource.resource_type.lower()
        status = (resource.status or "").lower()

        if rtype in {"ebs_volume", "managed_disk", "disk", "volume"}:
            unattached = resource.attached_to in (None, "", "none", "null")
            available = status in {"available", "unattached", "unattacheddisk", "active"}
            aged = resource.last_activity_at is None or resource.last_activity_at <= disk_age_cutoff
            if unattached and (available or status == "unknown") and aged:
                waste = resource.monthly_cost_usd or 0.0
                severity = "high" if waste >= 50 else "medium"
                if _add_finding(
                    db,
                    resource,
                    category="unattached_disk",
                    severity=severity,
                    title=f"Unattached disk: {resource.name}",
                    description=(
                        f"{resource.provider.upper()} disk `{resource.resource_id}` in "
                        f"{resource.region or 'unknown-region'} has no attachment and costs "
                        f"${waste:.2f}/month."
                    ),
                    waste=waste,
                ):
                    created += 1

        if rtype in {"ec2_instance", "virtual_machine", "vm", "instance"}:
            cpu = resource.cpu_avg_7d
            idle_cpu = cpu is not None and cpu <= settings.idle_cpu_threshold_pct
            stale = resource.last_activity_at is not None and resource.last_activity_at <= idle_cutoff
            running = status in {"running", "active", "poweredon", "unknown"}
            if running and (idle_cpu or stale):
                waste = resource.monthly_cost_usd or 0.0
                severity = "critical" if waste >= 200 else "high" if waste >= 80 else "medium"
                reason = []
                if idle_cpu:
                    reason.append(f"avg CPU {cpu:.1f}% over 7d")
                if stale:
                    reason.append(f"no activity since {resource.last_activity_at.date()}")
                if _add_finding(
                    db,
                    resource,
                    category="idle_vm",
                    severity=severity,
                    title=f"Idle VM: {resource.name}",
                    description=(
                        f"{resource.provider.upper()} compute `{resource.resource_id}` appears idle "
                        f"({', '.join(reason) or 'low utilization'}). Estimated waste ${waste:.2f}/month."
                    ),
                    waste=waste,
                ):
                    created += 1

            # Rightsizing: running but chronically underutilized (above idle, below threshold)
            if (
                running
                and cpu is not None
                and settings.idle_cpu_threshold_pct < cpu <= settings.rightsizing_cpu_threshold_pct
            ):
                target = suggest_rightsize(resource.instance_type)
                waste = round((resource.monthly_cost_usd or 0.0) * 0.35, 2)
                if _add_finding(
                    db,
                    resource,
                    category="oversized_compute",
                    severity="medium",
                    title=f"Rightsize candidate: {resource.name}",
                    description=(
                        f"`{resource.instance_type or 'unknown-size'}` averages {cpu:.1f}% CPU. "
                        f"Candidate target `{target}` (~35% savings ≈ ${waste:.2f}/month)."
                    ),
                    waste=waste,
                ):
                    created += 1

            if status in {"stopped", "deallocated"}:
                waste = resource.monthly_cost_usd or (resource.storage_gb or 100) * 0.08
                if _add_finding(
                    db,
                    resource,
                    category="stopped_instance_billed",
                    severity="medium",
                    title=f"Stopped instance still billed: {resource.name}",
                    description=(
                        f"`{resource.resource_id}` is {status} but attached storage/IPs may still "
                        f"incur ~${waste:.2f}/month. Terminate or delete disks if obsolete."
                    ),
                    waste=waste,
                ):
                    created += 1

        if rtype in {"elastic_ip", "public_ip", "eip"}:
            unattached = resource.attached_to in (None, "", "none", "null")
            if unattached:
                waste = resource.monthly_cost_usd or 3.65
                if _add_finding(
                    db,
                    resource,
                    category="unattached_ip",
                    severity="medium",
                    title=f"Unattached public IP: {resource.name}",
                    description=(
                        f"Public IP `{resource.resource_id}` is not associated with a running "
                        f"instance/NIC and incurs ~${waste:.2f}/month."
                    ),
                    waste=waste,
                ):
                    created += 1

        if rtype in {"rds_instance", "sql_database", "database"}:
            cpu = resource.cpu_avg_7d
            idle_cpu = cpu is not None and cpu <= settings.idle_cpu_threshold_pct
            stale = resource.last_activity_at is not None and resource.last_activity_at <= idle_cutoff
            if idle_cpu or stale:
                waste = resource.monthly_cost_usd or 0.0
                if _add_finding(
                    db,
                    resource,
                    category="idle_database",
                    severity="high" if waste >= 100 else "medium",
                    title=f"Idle database: {resource.name}",
                    description=(
                        f"Database `{resource.resource_id}` shows near-zero utilization "
                        f"(CPU={cpu}%). Candidate for snapshot + decommission. "
                        f"Estimated waste ${waste:.2f}/month."
                    ),
                    waste=waste,
                ):
                    created += 1

        if rtype in {"ebs_snapshot", "snapshot"}:
            aged = resource.last_activity_at is not None and resource.last_activity_at <= snap_cutoff
            if aged or resource.last_activity_at is None:
                waste = resource.monthly_cost_usd or max(1.0, (resource.storage_gb or 50) * 0.05)
                if _add_finding(
                    db,
                    resource,
                    category="old_snapshot",
                    severity="low" if waste < 20 else "medium",
                    title=f"Aged snapshot: {resource.name}",
                    description=(
                        f"Snapshot `{resource.resource_id}` is older than "
                        f"{settings.snapshot_max_age_days} days (or undated). "
                        f"Est. storage waste ${waste:.2f}/month."
                    ),
                    waste=waste,
                ):
                    created += 1

        if rtype in {"nat_gateway", "nat"}:
            # Low activity NATs are expensive fixed cost
            stale = resource.last_activity_at is not None and resource.last_activity_at <= idle_cutoff
            low_use = (resource.cpu_avg_7d or 0) <= 1.0  # reuse field as relative utilization proxy
            if stale or low_use:
                waste = resource.monthly_cost_usd or 32.0
                if _add_finding(
                    db,
                    resource,
                    category="unused_nat",
                    severity="high",
                    title=f"Low-use NAT gateway: {resource.name}",
                    description=(
                        f"NAT `{resource.resource_id}` shows little recent traffic and costs "
                        f"~${waste:.2f}/month. Consider consolidating or deleting."
                    ),
                    waste=waste,
                ):
                    created += 1

        missing = _missing_required_tags(resource.tags_json)
        if missing and resource.monthly_cost_usd >= 20:
            if _add_finding(
                db,
                resource,
                category="missing_tags",
                severity="low",
                title=f"Missing FinOps tags: {resource.name}",
                description=(
                    f"Resource lacks required tags: {', '.join(missing)}. "
                    "Tagging gaps block showback/chargeback and owner routing."
                ),
                waste=0.0,
            ):
                created += 1

    db.commit()

    open_findings = db.scalars(
        select(Finding).where(Finding.org_id == org_id, Finding.status == "open")
    ).all()
    by_category = Counter(f.category for f in open_findings)
    by_severity = Counter(f.severity for f in open_findings)
    waste_total = sum(f.estimated_monthly_waste_usd for f in open_findings)

    return ScanResult(
        findings_created=created,
        findings_open=len(open_findings),
        estimated_monthly_waste_usd=round(waste_total, 2),
        by_category=dict(by_category),
        by_severity=dict(by_severity),
    )
