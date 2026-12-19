from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=4)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5)
    password: str = Field(min_length=8)
    name: str = Field(min_length=2, max_length=120)
    role: str = Field(default="FinOps Analyst", max_length=64)
    org: str = Field(default="Northwind Commerce", max_length=120)


class AuthUserOut(BaseModel):
    email: str
    name: str
    role: str
    org: str
    org_id: str
    token: str
    notify_budget: bool = True
    notify_anomaly: bool = True
    notify_weekly: bool = True
    landing_page: str = "overview"
    default_adoption_pct: int = 70
    show_quick_tips: bool = True


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=4)
    new_password: str = Field(min_length=8)
    confirm_password: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20)
    new_password: str = Field(min_length=8)
    confirm_password: str = Field(min_length=8)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = Field(default=None, max_length=64)
    notify_budget: bool | None = None
    notify_anomaly: bool | None = None
    notify_weekly: bool | None = None
    landing_page: str | None = None
    default_adoption_pct: int | None = Field(default=None, ge=10, le=100)
    show_quick_tips: bool | None = None


class WorkspaceConfigOut(BaseModel):
    app_name: str
    app_version: str
    currency: str
    idle_cpu_threshold_pct: float
    rightsizing_cpu_threshold_pct: float
    idle_days_threshold: int
    unattached_disk_min_age_days: int
    snapshot_max_age_days: int
    anomaly_spike_pct: float
    missing_tag_keys: list[str]
    sample_files: list[dict]


class SampleFileOut(BaseModel):
    name: str
    provider: str
    kind: str
    description: str
    download_url: str



class AccountCreate(BaseModel):
    name: str
    provider: str = Field(pattern="^(aws|azure)$")
    account_id: str


class AccountOut(BaseModel):
    id: int
    name: str
    provider: str
    account_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ResourceOut(BaseModel):
    id: int
    account_id: int
    provider: str
    resource_id: str
    resource_type: str
    name: str
    region: str
    status: str
    attached_to: Optional[str]
    instance_type: Optional[str] = None
    storage_gb: Optional[float] = None
    cpu_avg_7d: Optional[float]
    mem_avg_7d: Optional[float] = None
    last_activity_at: Optional[datetime]
    monthly_cost_usd: float

    model_config = {"from_attributes": True}


class FindingOut(BaseModel):
    id: int
    resource_id: Optional[int]
    provider: str
    category: str
    severity: str
    title: str
    description: str
    estimated_monthly_waste_usd: float
    remediation_cli: str
    remediation_api: str
    status: str
    owner: Optional[str] = None
    detected_at: datetime

    model_config = {"from_attributes": True}


class FindingStatusUpdate(BaseModel):
    status: str = Field(pattern="^(open|acknowledged|approved|remediated)$")


class BudgetCreate(BaseModel):
    name: str
    provider: Optional[str] = None
    monthly_limit_usd: float
    alert_threshold_pct: float = 80.0


class BudgetOut(BaseModel):
    id: int
    name: str
    provider: Optional[str]
    monthly_limit_usd: float
    alert_threshold_pct: float
    created_at: datetime
    spend_mtd_usd: float = 0.0
    burn_pct: float = 0.0
    alert: bool = False

    model_config = {"from_attributes": True}


class IngestJobOut(BaseModel):
    id: int
    source_filename: str
    provider: str
    format: str
    lines_imported: int
    resources_upserted: int
    status: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ScanResult(BaseModel):
    findings_created: int
    findings_open: int
    estimated_monthly_waste_usd: float
    by_category: dict[str, int]
    by_severity: dict[str, int]


class TrendPoint(BaseModel):
    period: str
    cost_usd: float


class FinOpsScore(BaseModel):
    overall: float
    grade: str
    waste_efficiency: float
    tagging_coverage: float
    hygiene: float
    spend_trend: float
    open_critical: int
    waste_to_spend_pct: float


class DashboardSummary(BaseModel):
    total_monthly_cost_usd: float
    estimated_waste_usd: float
    open_findings: int
    resources_tracked: int
    accounts: int
    cost_by_provider: dict[str, float]
    cost_by_service: dict[str, float]
    waste_by_category: dict[str, float]
    findings_by_severity: dict[str, int]
    top_findings: list[FindingOut]
    budget_alerts: list[BudgetOut]
    cost_trend: list[TrendPoint] = []
    cost_by_owner: dict[str, float] = {}
    finops_score: Optional[FinOpsScore] = None
    latest_period: Optional[str] = None


class RecommendationOut(BaseModel):
    title: str
    rationale: str
    estimated_monthly_savings_usd: float
    priority: str
    related_finding_ids: list[int]


class AnomalyOut(BaseModel):
    kind: str
    period: str
    provider: str
    service: str
    previous_usd: float
    current_usd: float
    delta_pct: float
    severity: str
    message: str


class AlertOut(BaseModel):
    id: int
    kind: str
    severity: str
    title: str
    payload_json: str
    delivery_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ActionLogOut(BaseModel):
    id: int
    action: str
    actor: str
    entity_type: str
    entity_id: Optional[str]
    detail: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ExecutiveReport(BaseModel):
    headline: str
    narrative: str
    bullets: list[str]
    score: FinOpsScore
    top_recommendation_titles: list[str]
    anomaly_count: int
    total_spend_usd: float
    recoverable_monthly_usd: float


class SavingsSimulation(BaseModel):
    adoption_pct: float
    open_waste_usd: float
    projected_monthly_savings_usd: float
    projected_annual_savings_usd: float
    by_category: dict[str, float]
    assumptions: list[str]


class SimulateRequest(BaseModel):
    adoption_pct: float = Field(default=70.0, ge=0, le=100)


class OpportunityOut(BaseModel):
    finding_id: int
    title: str
    category: str
    provider: str
    severity: str
    status: str
    monthly_savings_usd: float
    annual_savings_usd: float
    effort: str
    risk: str
    finops_capability: str
    owner: Optional[str] = None
    resource_name: Optional[str] = None
    resource_id: Optional[str] = None
    region: Optional[str] = None
    prechecks: list[str] = []
    remediation_cli: str = ""
    remediation_api: str = ""


class PortfolioSummary(BaseModel):
    recoverable_monthly_usd: float
    recoverable_annual_usd: float
    open_opportunities: int
    quick_wins: int
    high_risk: int
    by_capability: dict[str, float]

