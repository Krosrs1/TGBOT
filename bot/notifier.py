"""Optional external notification channels (Pushover / Email)."""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

import httpx

from .config import Settings
from .models import Reminder


class ExternalNotifier:
    """Sends reminder payloads to optional third-party channels when enabled."""

    def __init__(self, settings: Settings) -> None:
        """Capture runtime settings and determine which channels are configured."""

        self.settings = settings

    async def send(self, reminder: Reminder) -> None:
        """Dispatch reminder to all configured channels in parallel."""

        tasks = []
        if self.settings.pushover_user_key and self.settings.pushover_app_token:
            tasks.append(self._send_pushover(reminder))
        if self.settings.smtp_host and self.settings.smtp_from:
            tasks.append(self._send_email(reminder))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=False)

    async def _send_pushover(self, reminder: Reminder) -> None:
        """Send one push notification through Pushover REST API."""

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://api.pushover.net/1/messages.json",
                data={
                    "token": self.settings.pushover_app_token,
                    "user": self.settings.pushover_user_key,
                    "title": "Smart Reminder Bot",
                    "message": f"{reminder.text} ({reminder.priority})",
                },
            )
            response.raise_for_status()

    async def _send_email(self, reminder: Reminder) -> None:
        """Deliver reminder content via SMTP using asyncio thread offloading."""

        await asyncio.to_thread(self._send_email_sync, reminder)

    def _send_email_sync(self, reminder: Reminder) -> None:
        """Build and send a plain text email using configured SMTP credentials."""

        if not self.settings.smtp_host or not self.settings.smtp_from:
            return

        message = EmailMessage()
        message["Subject"] = f"[Reminder:{reminder.priority}] {reminder.text[:50]}"
        message["From"] = self.settings.smtp_from
        message["To"] = self.settings.smtp_user or self.settings.smtp_from
        message.set_content(
            f"Reminder text: {reminder.text}\nScheduled for: {reminder.remind_at.isoformat()}\n"
        )

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port or 25, timeout=10) as smtp:
            if self.settings.smtp_user and self.settings.smtp_password:
                smtp.starttls()
                smtp.login(self.settings.smtp_user, self.settings.smtp_password)
            smtp.send_message(message)
