"""SQLite data access layer for reminders."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .models import Priority, Recurrence, Reminder


class ReminderRepository:
    """Encapsulates all SQL operations for reminder persistence."""

    def __init__(self, db_path: Path) -> None:
        """Store DB path and ensure parent directory exists before usage."""

        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> sqlite3.Connection:
        """Open a database connection with Row factory and close it safely."""

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create reminders table and indexes if they are missing."""

        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    recurrence TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    attachment_path TEXT,
                    external_notify INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(is_active, remind_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reminders_user ON reminders(user_id, is_active)"
            )

    def add_reminder(
        self,
        user_id: int,
        chat_id: int,
        text: str,
        remind_at: datetime,
        recurrence: Recurrence,
        priority: Priority,
        attachment_path: str | None,
        external_notify: bool,
    ) -> int:
        """Insert one reminder and return its generated id."""

        now = datetime.utcnow().isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO reminders
                (user_id, chat_id, text, remind_at, recurrence, priority, attachment_path, external_notify, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    user_id,
                    chat_id,
                    text,
                    remind_at.isoformat(),
                    recurrence.value,
                    priority.value,
                    attachment_path,
                    int(external_notify),
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def list_active_reminders(self, user_id: int) -> list[Reminder]:
        """Return all active reminders for one user sorted by trigger time."""

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE user_id = ? AND is_active = 1 ORDER BY remind_at",
                (user_id,),
            ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def get_due_reminders(self, due_until: datetime) -> list[Reminder]:
        """Fetch reminders that should fire up to a specific UTC datetime."""

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE is_active = 1 AND remind_at <= ? ORDER BY remind_at",
                (due_until.isoformat(),),
            ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def delete_reminder(self, reminder_id: int, user_id: int) -> bool:
        """Soft-delete one reminder owned by a user; return True if updated."""

        now = datetime.utcnow().isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE reminders SET is_active = 0, updated_at = ? WHERE id = ? AND user_id = ? AND is_active = 1",
                (now, reminder_id, user_id),
            )
            return cursor.rowcount > 0

    def mark_completed(self, reminder_id: int) -> None:
        """Mark reminder inactive when it has no recurrence configured."""

        now = datetime.utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE reminders SET is_active = 0, updated_at = ? WHERE id = ?",
                (now, reminder_id),
            )

    def reschedule(self, reminder_id: int, next_dt: datetime) -> None:
        """Move recurring reminder to next datetime while keeping it active."""

        now = datetime.utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE reminders SET remind_at = ?, updated_at = ? WHERE id = ?",
                (next_dt.isoformat(), now, reminder_id),
            )

    def _row_to_model(self, row: sqlite3.Row) -> Reminder:
        """Convert a sqlite Row into a strongly-typed Reminder object."""

        return Reminder(
            id=row["id"],
            user_id=row["user_id"],
            chat_id=row["chat_id"],
            text=row["text"],
            remind_at=datetime.fromisoformat(row["remind_at"]),
            recurrence=Recurrence(row["recurrence"]),
            priority=Priority(row["priority"]),
            attachment_path=row["attachment_path"],
            external_notify=bool(row["external_notify"]),
            is_active=bool(row["is_active"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
