"""Domain models used by the reminder bot."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Recurrence(StrEnum):
    """Allowed recurrence patterns for reminders."""

    NONE = "none"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class Priority(StrEnum):
    """Priority levels for reminders."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(slots=True)
class Reminder:
    """Represents a reminder entity stored in the database."""

    id: int
    user_id: int
    chat_id: int
    text: str
    remind_at: datetime
    recurrence: Recurrence
    priority: Priority
    attachment_path: str | None
    external_notify: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
