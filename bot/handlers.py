"""Telegram command and callback handlers for Smart Reminder Bot."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from .config import Settings
from .database import ReminderRepository
from .ics_export import build_ics_for_reminders
from .models import Priority, Recurrence

LOGGER = logging.getLogger(__name__)

ADD_TEXT, ADD_DATETIME, ADD_RECURRENCE, ADD_PRIORITY, ADD_OPTIONS = range(5)


def _main_keyboard() -> InlineKeyboardMarkup:
    """Build main action keyboard shown on /start for quick navigation."""

    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("➕ Add reminder", callback_data="menu:add")],
            [InlineKeyboardButton("📋 List reminders", callback_data="menu:list")],
            [InlineKeyboardButton("🗑 Delete reminder", callback_data="menu:delete")],
            [InlineKeyboardButton("📅 Export .ics", callback_data="menu:ics")],
        ]
    )


class BotHandlers:
    """Container class keeping dependencies and building telegram handlers."""

    def __init__(self, repository: ReminderRepository, settings: Settings) -> None:
        """Store service objects used by command callbacks."""

        self.repository = repository
        self.settings = settings

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Send welcome message and shortcut keyboard to the user."""

        text = (
            "Привет! Я умный бот-напоминатель.\n\n"
            "Команды:\n"
            "/add - добавить напоминание\n"
            "/list - список активных\n"
            "/delete - удалить напоминание\n"
            "/help - помощь\n\n"
            "Используй кнопки ниже для быстрого доступа."
        )
        await update.effective_message.reply_text(text, reply_markup=_main_keyboard())

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Display detailed user guide with expected date/time format."""

        await update.effective_message.reply_text(
            "Формат даты/времени для /add: YYYY-MM-DD HH:MM\n"
            "Повторения: none, daily, weekly, monthly\n"
            "Приоритет: low, medium, high\n"
            "Опционально можно включить external notify и вложение (следующим сообщением документ)."
        )

    async def add_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Begin add-reminder wizard by requesting reminder text from user."""

        context.user_data.clear()
        await update.effective_message.reply_text("Введите текст напоминания:")
        return ADD_TEXT

    async def add_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Persist entered reminder text and request datetime value."""

        context.user_data["text"] = update.effective_message.text.strip()
        await update.effective_message.reply_text(
            "Введите дату и время в формате YYYY-MM-DD HH:MM (часовой пояс сервера)."
        )
        return ADD_DATETIME

    async def add_datetime(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Parse datetime and show recurrence choices as inline buttons."""

        try:
            parsed = datetime.strptime(update.effective_message.text.strip(), "%Y-%m-%d %H:%M")
            context.user_data["remind_at"] = parsed.replace(tzinfo=self.settings.timezone)
        except ValueError:
            await update.effective_message.reply_text("Неверный формат, попробуйте снова: YYYY-MM-DD HH:MM")
            return ADD_DATETIME

        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Без повтора", callback_data="rec:none")],
                [InlineKeyboardButton("Каждый день", callback_data="rec:daily")],
                [InlineKeyboardButton("Каждую неделю", callback_data="rec:weekly")],
                [InlineKeyboardButton("Каждый месяц", callback_data="rec:monthly")],
            ]
        )
        await update.effective_message.reply_text("Выберите повторение:", reply_markup=keyboard)
        return ADD_RECURRENCE

    async def add_recurrence(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Store recurrence selection and request priority selection."""

        query = update.callback_query
        await query.answer()
        recurrence_value = query.data.split(":", maxsplit=1)[1]
        context.user_data["recurrence"] = Recurrence(recurrence_value)

        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("🟢 Low", callback_data="prio:low")],
                [InlineKeyboardButton("🟡 Medium", callback_data="prio:medium")],
                [InlineKeyboardButton("🔴 High", callback_data="prio:high")],
            ]
        )
        await query.edit_message_text("Выберите приоритет:", reply_markup=keyboard)
        return ADD_PRIORITY

    async def add_priority(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Store priority and ask if external channels should be used."""

        query = update.callback_query
        await query.answer()
        context.user_data["priority"] = Priority(query.data.split(":", maxsplit=1)[1])

        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Без внешних уведомлений", callback_data="ext:0")],
                [InlineKeyboardButton("Включить внешние уведомления", callback_data="ext:1")],
            ]
        )
        await query.edit_message_text(
            "Хотите отправлять дубли уведомлений в Pushover/Email (если настроено)?",
            reply_markup=keyboard,
        )
        return ADD_OPTIONS

    async def add_options(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Finalize reminder creation and persist it in SQLite storage."""

        query = update.callback_query
        await query.answer()
        external_notify = query.data.endswith("1")

        reminder_id = self.repository.add_reminder(
            user_id=update.effective_user.id,
            chat_id=update.effective_chat.id,
            text=context.user_data["text"],
            remind_at=context.user_data["remind_at"].astimezone(tz=UTC),
            recurrence=context.user_data["recurrence"],
            priority=context.user_data["priority"],
            attachment_path=None,
            external_notify=external_notify,
        )

        await query.edit_message_text(
            f"✅ Напоминание #{reminder_id} создано.\n"
            "Если хотите прикрепить вложение, отправьте документ ответом на это сообщение и используйте /attach <id>."
        )
        context.user_data.clear()
        return ConversationHandler.END

    async def cancel_add(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Cancel add reminder flow and clear temporary conversation state."""

        context.user_data.clear()
        await update.effective_message.reply_text("Создание напоминания отменено.")
        return ConversationHandler.END

    async def list_reminders(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Print all active reminders for the requesting user."""

        reminders = self.repository.list_active_reminders(update.effective_user.id)
        if not reminders:
            await update.effective_message.reply_text("Активных напоминаний нет.")
            return

        lines = ["Ваши активные напоминания:"]
        for reminder in reminders:
            local_dt = reminder.remind_at.astimezone(self.settings.timezone)
            lines.append(
                f"#{reminder.id} | {local_dt.strftime('%Y-%m-%d %H:%M')} | {reminder.recurrence} | {reminder.priority} | {reminder.text}"
            )
        await update.effective_message.reply_text("\n".join(lines))

    async def delete_prompt(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Render inline buttons for deleting one reminder by id."""

        reminders = self.repository.list_active_reminders(update.effective_user.id)
        if not reminders:
            await update.effective_message.reply_text("Нет активных напоминаний для удаления.")
            return

        keyboard = [
            [InlineKeyboardButton(f"❌ #{item.id} {item.text[:32]}", callback_data=f"del:{item.id}")]
            for item in reminders
        ]
        await update.effective_message.reply_text(
            "Выберите напоминание для удаления:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    async def delete_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle delete button callback and deactivate selected reminder."""

        query = update.callback_query
        await query.answer()
        reminder_id = int(query.data.split(":", maxsplit=1)[1])
        deleted = self.repository.delete_reminder(reminder_id, update.effective_user.id)
        if deleted:
            await query.edit_message_text(f"Напоминание #{reminder_id} удалено.")
        else:
            await query.edit_message_text("Не удалось удалить напоминание (возможно уже удалено).")

    async def export_ics(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Create and send .ics file containing all active user reminders."""

        reminders = self.repository.list_active_reminders(update.effective_user.id)
        if not reminders:
            await update.effective_message.reply_text("Нет активных напоминаний для экспорта.")
            return

        target = Path("exports") / f"user_{update.effective_user.id}.ics"
        file_path = build_ics_for_reminders(reminders, target, "Smart Reminder Bot")
        await update.effective_message.reply_document(
            document=InputFile(file_path),
            filename=file_path.name,
            caption="Импортируйте файл в iOS Calendar или Google Calendar.",
        )

    async def attach(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Explain attachment workflow placeholder for production extension."""

        await update.effective_message.reply_text(
            "Функция вложений требует хранилища файлов и привязки media-id к reminder-id. "
            "Шаблон включен в архитектуру, можно расширить при необходимости."
        )

    async def menu_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Route main menu button presses to existing command handlers."""

        query = update.callback_query
        await query.answer()
        action = query.data.split(":", maxsplit=1)[1]
        if action == "add":
            await query.message.reply_text("Запустите /add для пошагового создания.")
        elif action == "list":
            await self.list_reminders(update, context)
        elif action == "delete":
            await self.delete_prompt(update, context)
        elif action == "ics":
            await self.export_ics(update, context)

    async def error_handler(self, update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Log unexpected exceptions and alert admin chat when configured."""

        LOGGER.exception("Unhandled exception", exc_info=context.error)
        if self.settings.admin_chat_id:
            try:
                await context.bot.send_message(
                    chat_id=self.settings.admin_chat_id,
                    text=f"🚨 Bot error: {context.error!r}",
                )
            except Exception:
                LOGGER.exception("Failed to notify admin")

    def build_handlers(self) -> list:
        """Create all command and callback handlers consumed by Application."""

        add_conversation = ConversationHandler(
            entry_points=[CommandHandler("add", self.add_start)],
            states={
                ADD_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_text)],
                ADD_DATETIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_datetime)],
                ADD_RECURRENCE: [CallbackQueryHandler(self.add_recurrence, pattern=r"^rec:")],
                ADD_PRIORITY: [CallbackQueryHandler(self.add_priority, pattern=r"^prio:")],
                ADD_OPTIONS: [CallbackQueryHandler(self.add_options, pattern=r"^ext:")],
            },
            fallbacks=[CommandHandler("cancel", self.cancel_add)],
            name="add-reminder",
            persistent=False,
        )

        return [
            CommandHandler("start", self.start),
            CommandHandler("help", self.help_command),
            add_conversation,
            CommandHandler("list", self.list_reminders),
            CommandHandler("delete", self.delete_prompt),
            CommandHandler("ics", self.export_ics),
            CommandHandler("attach", self.attach),
            CallbackQueryHandler(self.delete_callback, pattern=r"^del:"),
            CallbackQueryHandler(self.menu_callback, pattern=r"^menu:"),
        ]
