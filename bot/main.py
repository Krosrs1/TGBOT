"""Entrypoint module wiring all services of Smart Reminder Bot."""

from __future__ import annotations

import asyncio
import logging
import signal

from telegram.ext import ApplicationBuilder

from .config import load_settings
from .database import ReminderRepository
from .handlers import BotHandlers
from .notifier import ExternalNotifier
from .scheduler import ReminderScheduler


def configure_logging(log_file: str) -> None:
    """Configure file + console logging with timestamps and source module names."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


async def run_bot() -> None:
    """Initialize dependencies, start telegram polling and scheduler workers."""

    settings = load_settings()
    configure_logging(str(settings.log_file))

    repository = ReminderRepository(settings.db_path)
    repository.initialize()

    app = ApplicationBuilder().token(settings.bot_token).build()
    handlers = BotHandlers(repository=repository, settings=settings)
    for handler in handlers.build_handlers():
        app.add_handler(handler)
    app.add_error_handler(handlers.error_handler)

    notifier = ExternalNotifier(settings)
    scheduler = ReminderScheduler(app.bot, repository, notifier, settings)

    stop_event = asyncio.Event()

    def _signal_handler(*_: object) -> None:
        """Stop event callback used for SIGTERM/SIGINT graceful shutdown."""

        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    await app.initialize()
    await app.start()
    await app.updater.start_polling(allowed_updates=None)
    scheduler.start()

    logging.getLogger(__name__).info("Bot started")
    await stop_event.wait()

    await scheduler.stop()
    await app.updater.stop()
    await app.stop()
    await app.shutdown()


if __name__ == "__main__":
    asyncio.run(run_bot())
