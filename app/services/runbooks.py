"""Build downloadable remediation runbook packs."""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Finding


def build_runbook_zip(
    db: Session,
    *,
    org_id: str,
    status: str = "open",
    finding_ids: list[int] | None = None,
) -> bytes:
    stmt = select(Finding).where(Finding.org_id == org_id)
    if finding_ids:
        stmt = stmt.where(Finding.id.in_(finding_ids))
    else:
        stmt = stmt.where(Finding.status == status)
    findings = db.scalars(stmt.order_by(Finding.estimated_monthly_waste_usd.desc())).all()

    buffer = io.BytesIO()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    scope = f"ids={','.join(str(i) for i in finding_ids)}" if finding_ids else f"status={status}"
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        index_lines = [
            f"# Remediation Runbook Pack — {stamp}",
            f"Findings included: {len(findings)} ({scope})",
            "",
            "| ID | Severity | Category | Waste/mo | Title |",
            "|----|----------|----------|----------|-------|",
        ]
        for finding in findings:
            safe = f"{finding.id:03d}_{finding.category}_{finding.provider}"
            index_lines.append(
                f"| {finding.id} | {finding.severity} | {finding.category} | "
                f"${finding.estimated_monthly_waste_usd:.2f} | {finding.title} |"
            )
            script = (
                f"#!/usr/bin/env bash\n"
                f"# Finding #{finding.id}: {finding.title}\n"
                f"# Severity: {finding.severity} | Est waste: ${finding.estimated_monthly_waste_usd}/mo\n"
                f"# REVIEW BEFORE EXECUTION — human-in-the-loop required\n"
                f"set -euo pipefail\n\n"
                f"{finding.remediation_cli}\n"
            )
            zf.writestr(f"scripts/{safe}.sh", script)
            zf.writestr(
                f"api/{safe}.py",
                f'"""API snippet for finding #{finding.id}: {finding.title}"""\n\n'
                f"{finding.remediation_api}\n",
            )
        zf.writestr("README.md", "\n".join(index_lines) + "\n")
        zf.writestr(
            "MANIFEST.json",
            __import__("json").dumps(
                [
                    {
                        "id": f.id,
                        "category": f.category,
                        "severity": f.severity,
                        "waste": f.estimated_monthly_waste_usd,
                        "title": f.title,
                    }
                    for f in findings
                ],
                indent=2,
            ),
        )
    return buffer.getvalue()
