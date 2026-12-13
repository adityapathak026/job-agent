"""Runtime configuration. Secrets come from the environment only — never from a file
in the repo. On a Mac dev box `run.sh` resolves them from Keychain by name."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8",
                                      extra="ignore")

    # Storage
    data_dir: Path = Field(default=ROOT / "data")
    database_url: str = ""  # default derived from data_dir below

    # Auth / crypto
    secret_key: str = Field(default="dev-only-change-me", description="JWT signing key")
    encryption_key: str = Field(default="", description="Fernet key for OAuth tokens at rest")
    access_token_minutes: int = 60 * 24 * 7
    invite_code: str = ""  # when set, registration (after the first admin) requires it

    # LLM tiers
    openrouter_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    anthropic_enabled: bool = True  # auto-disabled if no credentials resolve
    llm_cache_hours: int = 6

    # Browser
    headless: bool = True
    browser_channel: str = "chromium"  # full Chromium build (not headless-shell); "chrome" = installed Chrome
    slow_mo_ms: int = 0

    # Agent defaults (overridable per user)
    default_daily_cap: int = 8
    default_score_threshold: int = 60
    cycle_hour_local: int = 9
    cycle_minute_local: int = 12
    run_timeout_minutes: int = 45

    # Gmail OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    base_url: str = "http://localhost:8000"

    # Telegram bot for approvals on the phone (one bot per instance; each user links their own chat)
    telegram_bot_token: str = ""

    # Outbound run reports (optional)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    report_from: str = ""

    def model_post_init(self, __context) -> None:
        self.data_dir = Path(os.path.expanduser(str(self.data_dir)))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.database_url:
            self.database_url = f"sqlite:///{self.data_dir / 'job-agent.db'}"

    def user_dir(self, user_id: int) -> Path:
        p = self.data_dir / "users" / str(user_id)
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
