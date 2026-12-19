"""Ingest AWS/Azure billing exports (CSV/JSON) and inventory snapshots."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BillingLine, CloudAccount, IngestJob, Resource


def _get_or_create_account(
    db: Session,
    org_id: str,
    provider: str,
    account_id: str,
    name: str | None = None,
) -> CloudAccount:
    account = db.scalar(
        select(CloudAccount).where(
            CloudAccount.org_id == org_id,
            CloudAccount.provider == provider,
            CloudAccount.account_id == account_id,
        )
    )
    if account:
        return account
    account = CloudAccount(
        org_id=org_id,
        name=name or f"{provider.upper()}-{account_id[-6:]}",
        provider=provider,
        account_id=account_id,
    )
    db.add(account)
    db.flush()
    return account


def _parse_dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
            try:
                return datetime.strptime(str(value), fmt)
            except ValueError:
                continue
    return None


def _upsert_resource(db: Session, account: CloudAccount, row: dict[str, Any]) -> Resource:
    resource_id = str(row.get("resource_id") or row.get("ResourceId") or "").strip()
    if not resource_id:
        raise ValueError("resource_id is required for inventory rows")

    existing = db.scalar(
        select(Resource).where(
            Resource.org_id == account.org_id,
            Resource.provider == account.provider,
            Resource.resource_id == resource_id,
        )
    )
    payload = {
        "org_id": account.org_id,
        "account_id": account.id,
        "provider": account.provider,
        "resource_id": resource_id,
        "resource_type": str(row.get("resource_type") or row.get("ResourceType") or "unknown"),
        "name": str(row.get("name") or row.get("Name") or resource_id),
        "region": str(row.get("region") or row.get("Region") or ""),
        "status": str(row.get("status") or row.get("Status") or "unknown"),
        "attached_to": row.get("attached_to") or row.get("AttachedTo") or None,
        "instance_type": row.get("instance_type") or row.get("InstanceType") or row.get("vm_size"),
        "storage_gb": _to_float(row.get("storage_gb") or row.get("StorageGb")),
        "cpu_avg_7d": _to_float(row.get("cpu_avg_7d") or row.get("CpuAvg7d")),
        "mem_avg_7d": _to_float(row.get("mem_avg_7d") or row.get("MemAvg7d")),
        "last_activity_at": _parse_dt(row.get("last_activity_at") or row.get("LastActivityAt")),
        "monthly_cost_usd": _to_float(row.get("monthly_cost_usd") or row.get("MonthlyCostUsd")) or 0.0,
        "tags_json": json.dumps(row.get("tags") or {}),
    }
    if existing:
        for key, value in payload.items():
            setattr(existing, key, value)
        return existing

    resource = Resource(**payload)
    db.add(resource)
    db.flush()
    return resource


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_billing_row(row: dict[str, Any], default_provider: str) -> dict[str, Any]:
    provider = str(row.get("provider") or row.get("Provider") or default_provider).lower()
    if provider not in {"aws", "azure"}:
        provider = default_provider.lower()
    account_id = str(
        row.get("account_id")
        or row.get("AccountId")
        or row.get("SubscriptionId")
        or row.get("LinkedAccountId")
        or row.get("lineItem/UsageAccountId")
        or row.get("SubscriptionId")
        or "unknown"
    )
    service = str(
        row.get("service")
        or row.get("Service")
        or row.get("ProductName")
        or row.get("product/ProductName")
        or row.get("MeterCategory")
        or row.get("ServiceName")
        or "Unknown"
    )
    resource_id = (
        row.get("resource_id")
        or row.get("ResourceId")
        or row.get("LineItem/ResourceId")
        or row.get("lineItem/ResourceId")
        or row.get("ResourceId")
        or row.get("InstanceId")
    )
    cost = _to_float(
        row.get("cost_usd")
        or row.get("CostUSD")
        or row.get("UnblendedCost")
        or row.get("lineItem/UnblendedCost")
        or row.get("CostInBillingCurrency")
        or row.get("PretaxCost")
        or row.get("Cost")
    ) or 0.0
    period = str(
        row.get("billing_period")
        or row.get("BillingPeriod")
        or row.get("bill/BillingPeriodStartDate")
        or row.get("BillingPeriodStartDate")
        or row.get("UsageDate")
        or datetime.now().strftime("%Y-%m")
    )[:7]
    if len(period) >= 10:
        period = period[:7]
    return {
        "provider": provider,
        "account_id": account_id,
        "account_name": row.get("account_name") or row.get("AccountName"),
        "service": service,
        "resource_id": str(resource_id) if resource_id else None,
        "usage_type": str(row.get("usage_type") or row.get("UsageType") or row.get("MeterName") or ""),
        "region": str(row.get("region") or row.get("Region") or row.get("ResourceLocation") or ""),
        "usage_amount": _to_float(row.get("usage_amount") or row.get("UsageAmount") or row.get("Quantity"))
        or 0.0,
        "cost_usd": cost,
        "billing_period": period,
        "raw": row,
    }


def _rows_from_payload(content: bytes, fmt: str) -> list[dict[str, Any]]:
    text = content.decode("utf-8-sig")
    if fmt == "json":
        data = json.loads(text)
        if isinstance(data, dict):
            if "resources" in data:
                return [{"__kind": "resource", **r} for r in data["resources"]]
            if "billing" in data:
                return [{"__kind": "billing", **r} for r in data["billing"]]
            if "lines" in data:
                return [{"__kind": "billing", **r} for r in data["lines"]]
            return [{"__kind": "billing", **data}]
        if isinstance(data, list):
            return [{"__kind": "auto", **r} for r in data]
        raise ValueError("Unsupported JSON structure")

    reader = csv.DictReader(io.StringIO(text))
    return [{"__kind": "auto", **row} for row in reader]


def _is_resource_row(row: dict[str, Any]) -> bool:
    keys = {k.lower() for k in row}
    return "resource_type" in keys or "resourcetype" in keys or row.get("__kind") == "resource"


def ingest_bytes(
    db: Session,
    *,
    filename: str,
    content: bytes,
    provider: str,
    fmt: str,
    org_id: str,
) -> IngestJob:
    provider = provider.lower()
    fmt = fmt.lower()
    if provider not in {"aws", "azure"}:
        raise ValueError("provider must be aws or azure")
    if fmt not in {"csv", "json"}:
        raise ValueError("format must be csv or json")
    if not org_id:
        raise ValueError("org_id is required")

    rows = _rows_from_payload(content, fmt)
    lines_imported = 0
    resources_upserted = 0

    for row in rows:
        kind = row.pop("__kind", "auto")
        if kind == "resource" or (kind == "auto" and _is_resource_row(row)):
            account_id = str(row.get("account_id") or row.get("AccountId") or "unknown")
            account = _get_or_create_account(
                db,
                org_id,
                provider,
                account_id,
                row.get("account_name") or row.get("AccountName"),
            )
            _upsert_resource(db, account, row)
            resources_upserted += 1
            continue

        normalized = _normalize_billing_row(row, provider)
        account = _get_or_create_account(
            db,
            org_id,
            normalized["provider"],
            normalized["account_id"],
            normalized.get("account_name"),
        )
        db.add(
            BillingLine(
                org_id=org_id,
                account_id=account.id,
                provider=normalized["provider"],
                service=normalized["service"],
                resource_id=normalized["resource_id"],
                usage_type=normalized["usage_type"],
                region=normalized["region"],
                usage_amount=normalized["usage_amount"],
                cost_usd=normalized["cost_usd"],
                billing_period=normalized["billing_period"],
                raw_json=json.dumps(normalized["raw"]),
            )
        )
        lines_imported += 1

    db.flush()
    _recompute_resource_costs_from_latest_period(db, org_id)

    job = IngestJob(
        org_id=org_id,
        source_filename=filename,
        provider=provider,
        format=fmt,
        lines_imported=lines_imported,
        resources_upserted=resources_upserted,
        status="completed",
        message=f"Imported {lines_imported} billing lines and upserted {resources_upserted} resources",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _recompute_resource_costs_from_latest_period(db: Session, org_id: str) -> None:
    from sqlalchemy import func

    latest = db.scalar(
        select(func.max(BillingLine.billing_period)).where(BillingLine.org_id == org_id)
    )
    if not latest:
        return
    totals: dict[tuple[str, str], float] = {}
    rows = db.execute(
        select(BillingLine.provider, BillingLine.resource_id, func.sum(BillingLine.cost_usd))
        .where(
            BillingLine.org_id == org_id,
            BillingLine.billing_period == latest,
            BillingLine.resource_id.is_not(None),
        )
        .group_by(BillingLine.provider, BillingLine.resource_id)
    ).all()
    for provider, resource_id, total in rows:
        if not resource_id:
            continue
        totals[(provider, resource_id)] = float(total or 0.0)

    for resource in db.scalars(select(Resource).where(Resource.org_id == org_id)).all():
        key = (resource.provider, resource.resource_id)
        if key in totals:
            resource.monthly_cost_usd = round(totals[key], 2)
