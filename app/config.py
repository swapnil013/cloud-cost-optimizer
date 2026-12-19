from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CCO_", env_file=".env", extra="ignore")

    app_name: str = "Aether FinOps — Cost Optimizer"
    app_version: str = "3.4.0"
    database_url: str = "sqlite:///./data/cost_optimizer.db"
    data_dir: Path = Path("data")
    sample_dir: Path = Path("sample_data")
    idle_cpu_threshold_pct: float = 5.0
    rightsizing_cpu_threshold_pct: float = 20.0
    idle_days_threshold: int = 14
    unattached_disk_min_age_days: int = 7
    snapshot_max_age_days: int = 90
    anomaly_spike_pct: float = 35.0
    missing_tag_keys: str = "Owner,Env,costCenter"
    webhook_url: str = ""  # optional simulated alert target
    currency: str = "USD"
    public_base_url: str = "http://127.0.0.1:8000"
    mail_from: str = "Aether FinOps <noreply@aether-finops.local>"
    smtp_host: str = ""  # set CCO_SMTP_HOST to send real mail
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: bool = True
    mail_dev_expose_link: bool = True  # include reset URL in API for local demo/tests
    password_reset_ttl_minutes: int = 60


settings = Settings()
