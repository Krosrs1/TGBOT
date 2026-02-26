#!/usr/bin/env bash
set -euo pipefail

APP_NAME="smart-reminder-bot"
APP_USER="${SUDO_USER:-$USER}"
APP_GROUP="$(id -gn "$APP_USER")"
INSTALL_DIR="/opt/${APP_NAME}"
SERVICE_FILE="/etc/systemd/system/${APP_NAME}.service"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"

require_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    echo "[ERROR] Run as root: sudo bash scripts/install.sh"
    exit 1
  fi
}

prompt_required() {
  local var_name="$1"
  local prompt="$2"
  local value=""
  while [[ -z "$value" ]]; do
    read -r -p "$prompt: " value
    value="${value//[$'\t\r\n ']}"
    if [[ -z "$value" ]]; then
      echo "Value cannot be empty."
    fi
  done
  printf -v "$var_name" '%s' "$value"
}

prompt_optional() {
  local var_name="$1"
  local prompt="$2"
  local value=""
  read -r -p "$prompt (optional): " value
  value="${value//$'\r'/}"
  printf -v "$var_name" '%s' "$value"
}

install_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y python3.12 python3.12-venv python3-pip tzdata rsync
}

prepare_app() {
  mkdir -p "$INSTALL_DIR"
  rsync -a --delete \
    --exclude '.git' \
    --exclude '.venv' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    "$REPO_DIR/" "$INSTALL_DIR/"

  chown -R "$APP_USER:$APP_GROUP" "$INSTALL_DIR"
}

setup_venv() {
  sudo -u "$APP_USER" python3.12 -m venv "$INSTALL_DIR/.venv"
  sudo -u "$APP_USER" "$INSTALL_DIR/.venv/bin/pip" install --upgrade pip
  sudo -u "$APP_USER" "$INSTALL_DIR/.venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"
}

create_env_file() {
  local token admin timezone
  local poll_interval db_path log_file
  prompt_required token "Enter BOT_TOKEN"
  prompt_optional admin "Enter ADMIN_CHAT_ID"
  prompt_required timezone "Enter BOT_TIMEZONE (e.g. Europe/Moscow or UTC)"
  prompt_optional poll_interval "Enter POLL_INTERVAL_SECONDS [default 20]"
  poll_interval="${poll_interval:-20}"

  db_path="$INSTALL_DIR/reminders.db"
  log_file="$INSTALL_DIR/bot.log"

  cat > "$INSTALL_DIR/.env" <<ENV
BOT_TOKEN=$token
ADMIN_CHAT_ID=$admin
BOT_TIMEZONE=$timezone
DB_PATH=$db_path
LOG_FILE=$log_file
POLL_INTERVAL_SECONDS=$poll_interval

PUSHOVER_USER_KEY=
PUSHOVER_APP_TOKEN=
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
ENV

  chown "$APP_USER:$APP_GROUP" "$INSTALL_DIR/.env"
  chmod 600 "$INSTALL_DIR/.env"
}

install_service() {
  cat > "$SERVICE_FILE" <<UNIT
[Unit]
Description=Smart Reminder Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
Group=$APP_GROUP
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
ExecStart=$INSTALL_DIR/.venv/bin/python -m bot.main
Restart=always
RestartSec=5
TimeoutStopSec=30
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths=$INSTALL_DIR

[Install]
WantedBy=multi-user.target
UNIT

  systemctl daemon-reload
  systemctl enable --now "$APP_NAME"
}

print_done() {
  systemctl --no-pager --full status "$APP_NAME" || true
  echo
  echo "Installed successfully."
  echo "Logs: journalctl -u $APP_NAME -f"
}

main() {
  require_root
  install_packages
  prepare_app
  setup_venv
  create_env_file
  install_service
  print_done
}

main "$@"
