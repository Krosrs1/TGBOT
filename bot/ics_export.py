"""ICS export helpers for calendar synchronization."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from .models import Recurrence, Reminder


def _format_dt(dt: datetime) -> str:
    """Format datetime according to iCalendar UTC timestamp format."""

    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def recurrence_to_rrule(recurrence: Recurrence) -> str | None:
    """Map recurrence enum to RFC5545 RRULE clause."""

    mapping = {
        Recurrence.DAILY: "FREQ=DAILY",
        Recurrence.WEEKLY: "FREQ=WEEKLY",
        Recurrence.MONTHLY: "FREQ=MONTHLY",
    }
    return mapping.get(recurrence)


def build_ics_for_reminders(reminders: list[Reminder], output_path: Path, calendar_name: str) -> Path:
    """Generate a standards-compatible .ics file from reminder records."""

    now = _format_dt(datetime.now(tz=UTC))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SmartReminderBot//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{calendar_name}",
    ]

    for reminder in reminders:
        start = _format_dt(reminder.remind_at)
        end = _format_dt(reminder.remind_at)
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:reminder-{reminder.id}@smart-reminder-bot",
                f"DTSTAMP:{now}",
                f"DTSTART:{start}",
                f"DTEND:{end}",
                f"SUMMARY:[{reminder.priority.upper()}] {reminder.text}",
                "DESCRIPTION:Created by Smart Reminder Bot",
            ]
        )
        rrule = recurrence_to_rrule(reminder.recurrence)
        if rrule:
            lines.append(f"RRULE:{rrule}")
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
