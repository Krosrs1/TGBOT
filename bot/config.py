"""Configuration helpers for the reminder bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(slots=True)
class Settings:
    """Container for runtime settings loaded from environment variables."""

    bot_token: str
    admin_chat_id: int | None
    timezone: ZoneInfo
    db_path: Path
    log_file: Path
    poll_interval_seconds: int
    pushover_user_key: str | None
    pushover_app_token: str | None
    smtp_host: str | None
    smtp_port: int | None
    smtp_user: str | None
    smtp_password: str | None
    smtp_from: str | None


def _optional_int(value: str | None) -> int | None:
    """Convert an environment string to int or return None when it is empty."""

    if not value:
        return None
    return int(value)


def load_settings() -> Settings:
    """Read all settings from environment variables and apply safe defaults."""

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("Environment variable BOT_TOKEN is required")

    timezone_name = os.getenv("BOT_TIMEZONE", "UTC")
    timezone = ZoneInfo(timezone_name)

    return Settings(
        bot_token=bot_token,
        admin_chat_id=_optional_int(os.getenv("ADMIN_CHAT_ID")),
        timezone=timezone,
        db_path=Path(os.getenv("DB_PATH", "./reminders.db")).expanduser().resolve(),
        log_file=Path(os.getenv("LOG_FILE", "./bot.log")).expanduser().resolve(),
        poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "20")),
        pushover_user_key=os.getenv("PUSHOVER_USER_KEY"),
        pushover_app_token=os.getenv("PUSHOVER_APP_TOKEN"),
        smtp_host=os.getenv("SMTP_HOST"),
        smtp_port=_optional_int(os.getenv("SMTP_PORT")),
        smtp_user=os.getenv("SMTP_USER"),
        smtp_password=os.getenv("SMTP_PASSWORD"),
        smtp_from=os.getenv("SMTP_FROM"),
    )
