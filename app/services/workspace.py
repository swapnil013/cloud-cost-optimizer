"""Workspace helpers: load sample estate into the caller's org only."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Budget
from app.services.alerts import run_alert_sweep
from app.services.detection import scan_orphaned_resources
from app.services.ingest import ingest_bytes


def _sample_root() -> Path:
    path = Path(settings.sample_dir)
    if path.is_dir():
        return path
    return Path(__file__).resolve().parents[2] / "sample_data"


def load_sample_estate(db: Session, org_id: str) -> dict:
    """Ingest bundled AWS/Azure samples, seed budgets, scan, and alert — scoped to org_id."""
    sample = _sample_root()
    files = [
        ("aws", "json", sample / "aws_inventory.json"),
        ("aws", "csv", sample / "aws_billing.csv"),
        ("azure", "json", sample / "azure_inventory.json"),
        ("azure", "csv", sample / "azure_billing.csv"),
    ]
    jobs = []
    for provider, fmt, path in files:
        if not path.is_file():
            raise FileNotFoundError(f"Sample missing: {path.name}")
        job = ingest_bytes(
            db,
            filename=path.name,
            content=path.read_bytes(),
            provider=provider,
            fmt=fmt,
            org_id=org_id,
        )
        jobs.append(
            {
                "file": path.name,
                "lines": job.lines_imported,
                "resources": job.resources_upserted,
            }
        )

    if db.scalar(select(Budget).where(Budget.org_id == org_id).limit(1)) is None:
        db.add_all(
            [
                Budget(
                    org_id=org_id,
                    name="Company Monthly Cloud Cap",
                    provider=None,
                    monthly_limit_usd=2200,
                ),
                Budget(
                    org_id=org_id,
                    name="AWS Monthly",
                    provider="aws",
                    monthly_limit_usd=1400,
                    alert_threshold_pct=75,
                ),
                Budget(
                    org_id=org_id,
                    name="Azure Monthly",
                    provider="azure",
                    monthly_limit_usd=900,
                    alert_threshold_pct=80,
                ),
            ]
        )
        db.commit()

    scan = scan_orphaned_resources(db, org_id=org_id, clear_open=True)
    alerts = run_alert_sweep(db, org_id)
    return {
        "ok": True,
        "org_id": org_id,
        "jobs": jobs,
        "findings_created": scan.findings_created,
        "findings_open": scan.findings_open,
        "estimated_monthly_waste_usd": scan.estimated_monthly_waste_usd,
        "alerts": len(alerts),
        "message": (
            f"Sample estate loaded for workspace {org_id}: "
            f"{scan.findings_open} open findings, "
            f"${scan.estimated_monthly_waste_usd:,.0f}/mo recoverable."
        ),
    }
