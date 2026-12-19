from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings as app_settings
from app.db import get_db
from app.models import (
    ActionLog,
    AlertEvent,
    Budget,
    CloudAccount,
    Finding,
    IngestJob,
    Resource,
    User,
    utcnow,
)
from app.schemas import (
    AccountCreate,
    AccountOut,
    ActionLogOut,
    AlertOut,
    AnomalyOut,
    AuthUserOut,
    BudgetCreate,
    BudgetOut,
    DashboardSummary,
    ExecutiveReport,
    FindingOut,
    FindingStatusUpdate,
    FinOpsScore,
    ForgotPasswordRequest,
    IngestJobOut,
    LoginRequest,
    OpportunityOut,
    PasswordChangeRequest,
    PortfolioSummary,
    ProfileUpdateRequest,
    RecommendationOut,
    RegisterRequest,
    ResetPasswordRequest,
    ResourceOut,
    SavingsSimulation,
    ScanResult,
    SimulateRequest,
    TrendPoint,
    WorkspaceConfigOut,
)
from app.services.alerts import run_alert_sweep
from app.services.analytics import (
    compute_finops_score,
    cost_by_period,
    dashboard_summary,
    enrich_budgets,
)
from app.services.anomalies import detect_spend_anomalies
from app.services.auth import (
    authenticate,
    change_password,
    ensure_seed_users,
    register_user,
    request_password_reset,
    reset_password_with_token,
    update_profile,
    user_from_token,
    user_to_auth,
)
from app.services.detection import scan_orphaned_resources
from app.services.ingest import ingest_bytes
from app.services.opportunities import list_opportunities
from app.services.recommendations import generate_recommendations
from app.services.reports import build_executive_report, simulate_savings
from app.services.runbooks import build_runbook_zip
from app.services.workspace import load_sample_estate

router = APIRouter(prefix="/api")


def _audit(
    db: Session,
    org_id: str,
    action: str,
    detail: str,
    entity_type: str = "",
    entity_id: str | None = None,
    actor: str = "system",
) -> None:
    db.add(
        ActionLog(
            org_id=org_id,
            action=action,
            actor=actor,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
        )
    )


def _current_user(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> User:
    ensure_seed_users(db)
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = user_from_token(db, token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def _latest_period(db: Session, org_id: str) -> str | None:
    periods = cost_by_period(db, org_id)
    return periods[-1].period if periods else None


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "aether-finops", "version": app_settings.app_version}


@router.post("/auth/login", response_model=AuthUserOut)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthUserOut:
    user = authenticate(db, payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    _audit(
        db,
        user.org_id,
        "login",
        f"email={payload.email.strip().lower()}",
        "user",
        payload.email,
        actor=user.email,
    )
    db.commit()
    return user


@router.post("/auth/register", response_model=AuthUserOut)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthUserOut:
    try:
        user = register_user(
            db,
            email=payload.email,
            password=payload.password,
            name=payload.name,
            role=payload.role,
            org=payload.org,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _audit(
        db,
        user.org_id,
        "register",
        f"email={user.email}",
        "user",
        user.email,
        actor=user.email,
    )
    db.commit()
    return user


@router.get("/auth/me", response_model=AuthUserOut)
def auth_me(user: User = Depends(_current_user)) -> AuthUserOut:
    return user_to_auth(user)


@router.patch("/auth/profile", response_model=AuthUserOut)
def patch_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> AuthUserOut:
    try:
        user = update_profile(
            db,
            user,
            name=payload.name,
            role=payload.role,
            notify_budget=payload.notify_budget,
            notify_anomaly=payload.notify_anomaly,
            notify_weekly=payload.notify_weekly,
            landing_page=payload.landing_page,
            default_adoption_pct=payload.default_adoption_pct,
            show_quick_tips=payload.show_quick_tips,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _audit(db, user.org_id, "update_profile", f"email={user.email}", "user", user.email, actor=user.email)
    db.commit()
    return user_to_auth(user)


@router.post("/auth/password")
def post_password(
    payload: PasswordChangeRequest,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New password confirmation does not match")
    try:
        change_password(db, user, payload.current_password, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _audit(db, user.org_id, "change_password", f"email={user.email}", "user", user.email, actor=user.email)
    db.commit()
    return {"ok": True, "message": "Password updated. Use the new password next sign-in."}


@router.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict:
    result = request_password_reset(db, payload.email)
    email_n = payload.email.strip().lower()
    _audit(db, "org_system", "forgot_password", f"email={email_n}", "user", email_n)
    db.commit()
    return result


@router.post("/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Password confirmation does not match")
    try:
        reset_password_with_token(db, payload.token, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _audit(db, "org_system", "reset_password", "password reset via email link", "user", None)
    db.commit()
    return {"ok": True, "message": "Password updated. Sign in with your new password."}


_SAMPLE_CATALOG = [
    {
        "name": "aws_billing.csv",
        "provider": "aws",
        "kind": "billing",
        "description": "Multi-month AWS CUR-like billing lines (EC2, EBS, RDS, NAT, snapshots).",
    },
    {
        "name": "aws_inventory.json",
        "provider": "aws",
        "kind": "inventory",
        "description": "AWS resource inventory with CPU, attachment, and tag fields for detection.",
    },
    {
        "name": "azure_billing.csv",
        "provider": "azure",
        "kind": "billing",
        "description": "Azure Cost Management–style billing export for VMs, disks, and networking.",
    },
    {
        "name": "azure_inventory.json",
        "provider": "azure",
        "kind": "inventory",
        "description": "Azure inventory including idle VMs, unattached disks, and public IPs.",
    },
]


@router.get("/workspace/config", response_model=WorkspaceConfigOut)
def workspace_config(user: User = Depends(_current_user)) -> WorkspaceConfigOut:
    samples = [
        {**item, "download_url": f"/api/samples/{item['name']}"} for item in _SAMPLE_CATALOG
    ]
    return WorkspaceConfigOut(
        app_name=app_settings.app_name,
        app_version=app_settings.app_version,
        currency=app_settings.currency,
        idle_cpu_threshold_pct=app_settings.idle_cpu_threshold_pct,
        rightsizing_cpu_threshold_pct=app_settings.rightsizing_cpu_threshold_pct,
        idle_days_threshold=app_settings.idle_days_threshold,
        unattached_disk_min_age_days=app_settings.unattached_disk_min_age_days,
        snapshot_max_age_days=app_settings.snapshot_max_age_days,
        anomaly_spike_pct=app_settings.anomaly_spike_pct,
        missing_tag_keys=[k.strip() for k in app_settings.missing_tag_keys.split(",") if k.strip()],
        sample_files=samples,
    )


@router.post("/workspace/load-samples")
def workspace_load_samples(
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = load_sample_estate(db, user.org_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _audit(
        db,
        user.org_id,
        "load_samples",
        result["message"],
        "workspace",
        user.org_id,
        actor=user.email,
    )
    db.commit()
    return result


@router.get("/samples/{filename}")
def download_sample(filename: str) -> Response:
    allowed = {item["name"] for item in _SAMPLE_CATALOG}
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="Sample file not found")
    path = Path(app_settings.sample_dir) / filename
    if not path.is_file():
        path = Path(__file__).resolve().parents[2] / "sample_data" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Sample file missing on disk")
    media = "text/csv" if filename.endswith(".csv") else "application/json"
    return Response(
        content=path.read_bytes(),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/summary", response_model=DashboardSummary)
def get_summary(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> DashboardSummary:
    return dashboard_summary(db, user.org_id)


@router.get("/score", response_model=FinOpsScore)
def get_score(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> FinOpsScore:
    return compute_finops_score(db, user.org_id)


@router.get("/trends", response_model=list[TrendPoint])
def get_trends(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> list[TrendPoint]:
    return cost_by_period(db, user.org_id)


@router.get("/anomalies", response_model=list[AnomalyOut])
def get_anomalies(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> list[AnomalyOut]:
    return detect_spend_anomalies(db, user.org_id)


@router.get("/report", response_model=ExecutiveReport)
def get_report(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> ExecutiveReport:
    return build_executive_report(db, user.org_id)


@router.post("/simulate", response_model=SavingsSimulation)
def post_simulate(
    payload: SimulateRequest,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> SavingsSimulation:
    result = simulate_savings(db, user.org_id, adoption_pct=payload.adoption_pct)
    _audit(db, user.org_id, "simulate_savings", f"adoption={payload.adoption_pct}", actor=user.email)
    db.commit()
    return result


@router.post("/alerts/sweep", response_model=list[AlertOut])
def post_alert_sweep(
    user: User = Depends(_current_user), db: Session = Depends(get_db)
) -> list[AlertEvent]:
    return run_alert_sweep(db, user.org_id)


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> list[AlertEvent]:
    return list(
        db.scalars(
            select(AlertEvent)
            .where(AlertEvent.org_id == user.org_id)
            .order_by(AlertEvent.id.desc())
            .limit(100)
        ).all()
    )


@router.get("/audit", response_model=list[ActionLogOut])
def list_audit(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> list[ActionLog]:
    return list(
        db.scalars(
            select(ActionLog)
            .where(ActionLog.org_id == user.org_id)
            .order_by(ActionLog.id.desc())
            .limit(100)
        ).all()
    )


@router.get("/runbooks/download")
def download_runbooks(
    status: str = "open",
    ids: str | None = Query(default=None, description="Comma-separated finding IDs"),
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> Response:
    finding_ids: list[int] | None = None
    if ids:
        try:
            finding_ids = [int(part.strip()) for part in ids.split(",") if part.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="ids must be comma-separated integers") from exc
        if not finding_ids:
            raise HTTPException(status_code=400, detail="Provide at least one finding id")
    content = build_runbook_zip(
        db, org_id=user.org_id, status=status, finding_ids=finding_ids
    )
    detail = f"ids={ids}" if finding_ids else f"status={status}"
    _audit(db, user.org_id, "download_runbook", detail, actor=user.email)
    db.commit()
    return Response(
        content=content,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=finops-runbook-pack.zip"},
    )


@router.post("/accounts", response_model=AccountOut)
def create_account(
    payload: AccountCreate,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> CloudAccount:
    existing = db.scalar(
        select(CloudAccount).where(
            CloudAccount.org_id == user.org_id,
            CloudAccount.provider == payload.provider,
            CloudAccount.account_id == payload.account_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Account already exists")
    account = CloudAccount(org_id=user.org_id, **payload.model_dump())
    db.add(account)
    _audit(db, user.org_id, "create_account", payload.name, "account", actor=user.email)
    db.commit()
    db.refresh(account)
    return account


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(
    user: User = Depends(_current_user), db: Session = Depends(get_db)
) -> list[CloudAccount]:
    return list(
        db.scalars(
            select(CloudAccount)
            .where(CloudAccount.org_id == user.org_id)
            .order_by(CloudAccount.id)
        ).all()
    )


@router.get("/resources", response_model=list[ResourceOut])
def list_resources(
    provider: str | None = None,
    resource_type: str | None = None,
    q: str | None = None,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> list[Resource]:
    stmt = (
        select(Resource)
        .where(Resource.org_id == user.org_id)
        .order_by(Resource.monthly_cost_usd.desc())
    )
    if provider:
        stmt = stmt.where(Resource.provider == provider.lower())
    if resource_type:
        stmt = stmt.where(Resource.resource_type == resource_type)
    resources = list(db.scalars(stmt).all())
    if q:
        needle = q.lower()
        resources = [
            r
            for r in resources
            if needle in r.name.lower()
            or needle in r.resource_id.lower()
            or needle in (r.instance_type or "").lower()
        ]
    return resources


@router.post("/ingest", response_model=IngestJobOut)
async def ingest_file(
    provider: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> IngestJob:
    filename = file.filename or "upload.bin"
    suffix = Path(filename).suffix.lower()
    fmt = "json" if suffix == ".json" else "csv" if suffix == ".csv" else None
    if not fmt:
        raise HTTPException(status_code=400, detail="Only .csv or .json uploads are supported")
    content = await file.read()
    try:
        job = ingest_bytes(
            db,
            filename=filename,
            content=content,
            provider=provider,
            fmt=fmt,
            org_id=user.org_id,
        )
        _audit(
            db,
            user.org_id,
            "ingest",
            f"{filename} ({provider})",
            "ingest_job",
            str(job.id),
            actor=user.email,
        )
        db.commit()
        db.refresh(job)
        return job
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ingest/jobs", response_model=list[IngestJobOut])
def list_ingest_jobs(
    user: User = Depends(_current_user), db: Session = Depends(get_db)
) -> list[IngestJob]:
    return list(
        db.scalars(
            select(IngestJob)
            .where(IngestJob.org_id == user.org_id)
            .order_by(IngestJob.id.desc())
            .limit(50)
        ).all()
    )


@router.post("/scan", response_model=ScanResult)
def run_scan(
    clear_open: bool = False,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> ScanResult:
    result = scan_orphaned_resources(db, org_id=user.org_id, clear_open=clear_open)
    _audit(
        db,
        user.org_id,
        "scan",
        f"created={result.findings_created} open={result.findings_open}",
        actor=user.email,
    )
    db.commit()
    return result


@router.get("/findings", response_model=list[FindingOut])
def list_findings(
    status: str | None = "open",
    severity: str | None = None,
    category: str | None = None,
    owner: str | None = None,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> list[Finding]:
    stmt = (
        select(Finding)
        .where(Finding.org_id == user.org_id)
        .order_by(Finding.estimated_monthly_waste_usd.desc())
    )
    if status:
        stmt = stmt.where(Finding.status == status)
    if severity:
        stmt = stmt.where(Finding.severity == severity.lower())
    if category:
        stmt = stmt.where(Finding.category == category)
    if owner:
        stmt = stmt.where(Finding.owner == owner)
    return list(db.scalars(stmt).all())


@router.get("/findings/{finding_id}", response_model=FindingOut)
def get_finding(
    finding_id: int,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> Finding:
    finding = db.get(Finding, finding_id)
    if not finding or finding.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Finding not found")
    return finding


@router.patch("/findings/{finding_id}", response_model=FindingOut)
def update_finding(
    finding_id: int,
    payload: FindingStatusUpdate,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> Finding:
    finding = db.get(Finding, finding_id)
    if not finding or finding.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Finding not found")
    finding.status = payload.status
    finding.updated_at = utcnow()
    _audit(
        db,
        user.org_id,
        "update_finding",
        f"status={payload.status}",
        "finding",
        str(finding_id),
        actor=user.email,
    )
    db.commit()
    db.refresh(finding)
    return finding


@router.post("/findings/bulk-acknowledge", response_model=dict)
def bulk_acknowledge(
    severity: str | None = Query(default=None),
    ids: str | None = Query(default=None, description="Comma-separated finding IDs"),
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Finding).where(Finding.org_id == user.org_id, Finding.status == "open")
    if ids:
        try:
            finding_ids = [int(part.strip()) for part in ids.split(",") if part.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="ids must be comma-separated integers") from exc
        if not finding_ids:
            raise HTTPException(status_code=400, detail="Provide at least one finding id")
        stmt = stmt.where(Finding.id.in_(finding_ids))
    elif severity:
        stmt = stmt.where(Finding.severity == severity.lower())
    findings = list(db.scalars(stmt).all())
    for finding in findings:
        finding.status = "acknowledged"
        finding.updated_at = utcnow()
    _audit(
        db,
        user.org_id,
        "bulk_acknowledge",
        f"count={len(findings)} severity={severity or 'all'} ids={ids or 'n/a'}",
        actor=user.email,
    )
    db.commit()
    return {"updated": len(findings)}


@router.get("/recommendations", response_model=list[RecommendationOut])
def recommendations(
    user: User = Depends(_current_user), db: Session = Depends(get_db)
) -> list[RecommendationOut]:
    return generate_recommendations(db, user.org_id)


@router.get("/opportunities", response_model=list[OpportunityOut])
def opportunities(
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> list[OpportunityOut]:
    return list_opportunities(db, user.org_id, limit=limit)


@router.get("/opportunities/portfolio", response_model=PortfolioSummary)
def opportunities_portfolio(
    user: User = Depends(_current_user), db: Session = Depends(get_db)
) -> PortfolioSummary:
    items = list_opportunities(db, user.org_id, limit=200)
    by_cap: dict[str, float] = {}
    for item in items:
        by_cap[item.finops_capability] = by_cap.get(item.finops_capability, 0.0) + item.monthly_savings_usd
    monthly = sum(i.monthly_savings_usd for i in items)
    return PortfolioSummary(
        recoverable_monthly_usd=round(monthly, 2),
        recoverable_annual_usd=round(monthly * 12, 2),
        open_opportunities=len(items),
        quick_wins=sum(1 for i in items if i.effort == "low" and i.risk == "low"),
        high_risk=sum(1 for i in items if i.risk == "high"),
        by_capability={k: round(v, 2) for k, v in by_cap.items()},
    )


@router.post("/budgets", response_model=BudgetOut)
def create_budget(
    payload: BudgetCreate,
    user: User = Depends(_current_user),
    db: Session = Depends(get_db),
) -> BudgetOut:
    budget = Budget(org_id=user.org_id, **payload.model_dump())
    db.add(budget)
    db.commit()
    db.refresh(budget)
    enriched = enrich_budgets(db, user.org_id)
    return next(b for b in enriched if b.id == budget.id)


@router.get("/budgets", response_model=list[BudgetOut])
def list_budgets(user: User = Depends(_current_user), db: Session = Depends(get_db)) -> list[BudgetOut]:
    return enrich_budgets(db, user.org_id, period=_latest_period(db, user.org_id))
