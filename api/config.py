"""App settings, read from .env (see .env.example for what each variable means)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent

# Exact refusal string required by Case 4 / CLAUDE.md. Never change or decorate it.
REFUSAL = "Not found in the documents provided."

# Narrowest Google scopes that do the job (CLAUDE.md "Data sources and access").
# Keep is added only when GOOGLE_KEEP_ENABLED is true. Never add compose/send/modify or full drive.
GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]
GOOGLE_KEEP_SCOPE = "https://www.googleapis.com/auth/keep.readonly"

TIMEZONE = "Asia/Kolkata"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- App ---
    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"  # where the browser loads the web app
    api_base_url: str = "http://localhost:8000"
    allowed_email: str = ""  # the ONLY account that may sign in
    session_secret: str = ""  # signs the session cookie; falls back to a dev-only value in development
    session_max_age_days: int = 30
    dev_login: bool = False  # development-only shortcut login (refused outside development)
    fixtures: bool = False  # seed clearly-labelled fixture data (refused outside development)

    # --- Database ---
    # "embedded" = local Postgres+pgvector via the pgserver package (no Docker needed), data in .pgdata/
    database_url: str = "embedded"
    embedded_pg_dir: str = str(REPO_ROOT / ".pgdata")
    # Connection pooling: "queue" = a normal SQLAlchemy pool (long-running server), "null" = open and
    # close a connection per session (serverless + Neon's PgBouncer pooler). "auto" = "null" when
    # SCHEDULER_ENABLED=false (serverless mode), else "queue".
    db_pool: Literal["auto", "queue", "null"] = "auto"

    # --- Encryption (Fernet). Comma-separated: first key encrypts, all keys decrypt (rotation). ---
    data_encryption_key: str = ""

    # --- Google OAuth ---
    google_client_id: str = ""
    google_client_secret: str = ""
    google_keep_enabled: bool = False

    # --- LLM / embeddings ---
    llm_provider: Literal["gemini", "fake"] = "fake"
    gemini_api_keys: str = ""  # comma-separated; later keys are used when the first is rate-limited
    # fixtures_only: real personal text (Gmail/Drive/laptop/Granola/Keep/Nexus) never goes to the LLM
    #   or embedding API. Required for free-tier keys (Google may use free-tier data). Command-box text
    #   and fixture documents still go to the LLM.
    # all: everything the features need may be sent (only with a PAID-tier key).
    gemini_data_policy: Literal["fixtures_only", "all"] = "fixtures_only"
    llm_model_fast: str = "gemini-3.5-flash-lite"  # router, per-file descriptions
    llm_model_smart: str = "gemini-3.5-flash"  # presence check + answers, key points, drafts
    llm_timeout_s: float = 30.0
    embeddings_provider: Literal["gemini", "local"] = "local"
    embedding_model: str = "gemini-embedding-2"
    embedding_dim: int = 768  # must match the passages.embedding column (migration 0002)

    # --- Web Push (VAPID) ---
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@localhost"

    # --- Laptop helper ---
    agent_max_passages_per_request: int = 500

    # --- Scheduler ---
    scheduler_enabled: bool = True
    sync_interval_min: int = 15  # Gmail / Drive / Nexus
    slow_sync_interval_min: int = 60  # Granola / Keep
    reminder_interval_min: int = 5
    reminder_early_min: int = 0  # send reminders this many minutes early (set to the timer interval - 1 on serverless)
    brief_hour_ist: int = 8
    brief_minute_ist: int = 0
    # Serverless mode (SCHEDULER_ENABLED=false): an external timer calls /api/cron/tick with
    # "Authorization: Bearer <CRON_SECRET>". Empty = the endpoint always answers 401.
    cron_secret: str = ""
    # A tick stops STARTING new interval jobs once this many seconds have passed (reminders and the
    # brief always run first). cron-job.org gives up on a request after 30 s.
    cron_time_budget_s: float = 20.0
    sync_time_budget_s: float = 150.0  # one source sync stops after this long, saves progress, resumes next run

    # --- Feature flags per source (CLAUDE.md rule 6). Off until configured and verified. ---
    source_gmail_enabled: bool = False
    source_drive_enabled: bool = False
    source_calendar_enabled: bool = False
    source_keep_enabled: bool = False
    source_nexus_enabled: bool = False  # stays off until docs/NEXUS.md access method is approved
    source_granola_enabled: bool = False
    source_laptop_enabled: bool = True
    nexus_mcp_url: str = ""  # token URL from Nexus -> Developer MCP Access (secret; server env only)
    circleback_webhook_secret: str = ""  # Circleback automation "signing secret"; empty = webhook answers 503
    granola_api_key: str = ""  # Business/Enterprise only (UNVERIFIED); stored encrypted if saved via Settings

    # --- Source scoping (Q5 / Q7) ---
    drive_folder_ids: str = ""  # comma-separated Drive folder IDs; empty = nothing synced
    drive_include_shared: bool = False
    gmail_since: str = ""  # YYYY-MM-DD; empty = nothing synced
    gmail_attachment_max_mb: int = 20

    # --- Calendar ---
    calendar_id: str = "primary"

    # --- Drafts ---
    email_signoff: str = "Best regards,\nShashank"

    @model_validator(mode="before")
    @classmethod
    def _blank_means_default(cls, data: Any) -> Any:
        """A blank line such as DEV_LOGIN= (copied from .env.example) means "use the default".

        Done after sources merge, so a blank env var still overrides .env (tests rely on it).
        """
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v != ""}
        return data

    @field_validator("allowed_email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def is_prod(self) -> bool:
        return self.app_env == "production"

    @property
    def gemini_keys(self) -> list[str]:
        return [k.strip() for k in self.gemini_api_keys.split(",") if k.strip()]

    @property
    def personal_data_to_llm_allowed(self) -> bool:
        return self.gemini_data_policy == "all"

    @property
    def db_null_pool(self) -> bool:
        return self.db_pool == "null" or (self.db_pool == "auto" and not self.scheduler_enabled)

    @property
    def cookie_secure(self) -> bool:
        return self.app_base_url.startswith("https://")

    def google_scopes(self) -> list[str]:
        scopes = list(GOOGLE_SCOPES)
        if self.google_keep_enabled:
            scopes.append(GOOGLE_KEEP_SCOPE)
        return scopes


@lru_cache
def get_settings() -> Settings:
    return Settings()


DEV_SESSION_SECRET = "dev-only-session-secret-not-for-production"  # noqa: S105

# Tunables shared across features
PASSAGE_MIN_TOKENS = 300
PASSAGE_MAX_TOKENS = 500
PASSAGE_OVERLAP_TOKENS = 50
DESCRIPTION_EXCERPT_CHARS = 2000
MAX_ANSWER_PASSAGES = 8
RRF_K = 60
UNDO_SECONDS = 5

