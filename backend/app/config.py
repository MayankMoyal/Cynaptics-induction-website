from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import EmailStr
from typing import Literal


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    firebase_project_id: str
    super_admin_email: EmailStr | Literal[""]
    admin_emails: str = ""
    allow_non_institute_admins: bool = False
    frontend_origin: str = "http://localhost:5173"
    # Public portal address including any base path, e.g. https://org.github.io/repo/.
    # The SDK opens <portal>/?sdk=CODE for browser approval.
    portal_url: str = ""
    # Ingress in front of the API. It decides which header carries the real client address.
    public_access_mode: Literal["", "tunnel", "caddy"] = ""
    # Per-address ceilings per minute. A campus network puts many students behind one NAT address.
    ip_per_minute: int = 6000
    sdk_start_per_minute: int = 60
    sdk_calls_per_minute: int = 1800
    database_path: str = "app.db"
    development: bool = False
    submissions_per_window: int = 3
    submission_window_hours: int = 24
    max_zip_mb: int = 300
    max_unzipped_mb: int = 1500
    min_free_disk_gb: float = 2
    max_queue: int = 500
    competition_start: int | None = None
    competition_end: int | None = None
    hold_flagged_from_leaderboard: bool = True
    pause_submissions: bool = False
    classes: list[str] = ["red","green","blue"]
    primary_metric: Literal["accuracy","macro_f1","weighted_f1"] = "accuracy"
    api_per_minute: int = 300
    uploads_per_hour: int = 15
    enable_private_leaderboard: bool = True
    split_seed: str = "demo"
    pred_agree: float = .995
    wrong_agree: float = .9
    sim_high: float = .85
    sim_low: float = .60
    evidence_retention_days: int = 30
    refund_on_user_error: bool = False
    min_free_gpu_mem_mb: int = 8192
    gpu_devices: str = "0"
    student_cores: str = "2-5"
    student_memory: str = "16g"
    run_timeout_s: int = 900
    install_timeout_s: int = 600
    smoke_timeout_s: int = 60
    batch_size: int = 16
    executor_mode: str = "docker"
    eval_image: str = "cynaptics/eval-base:cpu"

    @property
    def portal(self) -> str | None:
        """Portal advertised to the SDK. Development only advertises an explicit PORTAL_URL."""
        value = self.portal_url or ("" if self.development else self.frontend_origin)
        return value.rstrip("/") or None

    @property
    def owner(self) -> str:
        return self.super_admin_email.lower()


settings = Settings()
