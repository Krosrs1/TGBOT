"""Background scheduler responsible for delivering due reminders."""

from __future__ import annotations

import asyncio
import calendar
import logging
from datetime import UTC, datetime, timedelta

from telegram import Bot

from .config import Settings
from .database import ReminderRepository
from .models import Recurrence, Reminder
from .notifier import ExternalNotifier

LOGGER = logging.getLogger(__name__)


class ReminderScheduler:
    """Periodically queries DB for due reminders and sends notifications."""

    def __init__(
        self,
        bot: Bot,
        repository: ReminderRepository,
        notifier: ExternalNotifier,
        settings: Settings,
    ) -> None:
        """Capture dependencies used by the async worker loop."""

        self.bot = bot
        self.repository = repository
        self.notifier = notifier
        self.settings = settings
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        """Start scheduler loop as long-running background asyncio task."""

        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run(), name="reminder-scheduler")

    async def stop(self) -> None:
        """Signal loop to stop and await graceful shutdown of the task."""

        self._stop_event.set()
        if self._task:
            await self._task

    async def _run(self) -> None:
        """Main polling cycle that fetches due reminders and processes them."""

        LOGGER.info("Scheduler started")
        while not self._stop_event.is_set():
            try:
                await self._tick()
            except Exception:
                LOGGER.exception("Scheduler tick failed")
            await asyncio.sleep(self.settings.poll_interval_seconds)
        LOGGER.info("Scheduler stopped")

    async def _tick(self) -> None:
        """Read due reminders from storage and process each one sequentially."""

        now_utc = datetime.now(tz=UTC)
        due_reminders = self.repository.get_due_reminders(now_utc)
        for reminder in due_reminders:
            await self._dispatch(reminder)

    async def _dispatch(self, reminder: Reminder) -> None:
        """Send reminder to Telegram and manage completion/rescheduling state."""

        priority_emoji = {"low": "🟢", "medium": "🟡", "high": "🔴"}[reminder.priority.value]
        text = (
            "⏰ Напоминание\n"
            f"{priority_emoji} Приоритет: {reminder.priority.value}\n"
            f"📝 {reminder.text}\n"
            f"🕒 {reminder.remind_at.astimezone(self.settings.timezone).strftime('%Y-%m-%d %H:%M')}"
        )
        await self.bot.send_message(chat_id=reminder.chat_id, text=text)

        if reminder.attachment_path:
            with open(reminder.attachment_path, "rb") as file_obj:
                await self.bot.send_document(reminder.chat_id, document=file_obj)

        if reminder.external_notify:
            await self.notifier.send(reminder)

        if reminder.recurrence == Recurrence.NONE:
            self.repository.mark_completed(reminder.id)
        else:
            self.repository.reschedule(reminder.id, self._next_occurrence(reminder))

    def _next_occurrence(self, reminder: Reminder) -> datetime:
        """Calculate next due datetime for recurring reminder patterns."""

        dt = reminder.remind_at
        if reminder.recurrence == Recurrence.DAILY:
            return dt + timedelta(days=1)
        if reminder.recurrence == Recurrence.WEEKLY:
            return dt + timedelta(weeks=1)
        if reminder.recurrence == Recurrence.MONTHLY:
            year = dt.year + (dt.month // 12)
            month = (dt.month % 12) + 1
            last_day = calendar.monthrange(year, month)[1]
            day = min(dt.day, last_day)
            return dt.replace(year=year, month=month, day=day)
        return dt

