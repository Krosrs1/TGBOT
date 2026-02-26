# Smart Reminder Telegram Bot (Python 3.12)

Production-ready Telegram bot with SQLite persistence, recurring reminders, ICS export, async architecture, and Ubuntu systemd deployment.

## One-command install on VPS (Ubuntu 24.04)
If you are inside the project directory:

```bash
sudo bash scripts/install.sh
```

If you are in another directory (for example `~`), run with absolute path:

```bash
sudo bash /path/to/TGBOT/scripts/install.sh
```

Installer now works from any current directory because it uses its own script location as source.

Installer will ask you for:
1. `BOT_TOKEN` (required) — token from BotFather.
2. `ADMIN_CHAT_ID` (optional) — chat ID for crash alerts.
3. `BOT_TIMEZONE` (required) — e.g. `Europe/Moscow` or `UTC`.
4. `POLL_INTERVAL_SECONDS` (optional, default `20`).

After install:
- service name: `smart-reminder-bot`
- app dir: `/opt/smart-reminder-bot`
- logs: `journalctl -u smart-reminder-bot -f`

## Features
- Async `python-telegram-bot` (v21+) handlers.
- Commands: `/start`, `/add`, `/list`, `/delete`, `/help`, `/ics`.
- Inline buttons for recurrence, priority, delete selection, and menu shortcuts.
- SQLite storage with restart persistence.
- Multi-user operation (data keyed by Telegram user/chat).
- Recurrence: daily / weekly / monthly.
- Telegram notifications delivered by background scheduler.
- `.ics` export for iOS Calendar and Google Calendar import.
- File logging to `bot.log`.
- Global error handler + admin alert (`ADMIN_CHAT_ID`).
- Optional external notification fan-out (Pushover / SMTP email).

## Manual start (without installer)
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
cp .env.example .env
# edit .env and set BOT_TOKEN
python -m bot.main
```

## Commands
- `/start` — welcome and quick action menu.
- `/add` — guided reminder creation.
- `/list` — active reminders.
- `/delete` — delete selected reminder.
- `/help` — usage and formats.
- `/ics` — export all active reminders to .ics.

## Date/time and timezone
- Input format: `YYYY-MM-DD HH:MM`.
- Input interpreted in `BOT_TIMEZONE`.
- Reminder timestamps persisted in UTC.

## Logs
- App logs: `bot.log` (path configurable by `LOG_FILE`).
- systemd logs: `journalctl -u smart-reminder-bot -f`.

## Attachment support note
Architecture already has `attachment_path` in DB and delivery logic in scheduler.
To enable full attachment binding, add a handler that stores Telegram files to local/object storage and updates reminder rows.
