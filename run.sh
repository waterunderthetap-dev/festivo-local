#!/usr/bin/env bash
# Локальный запуск Festivo без Docker: одна команда, дальше работает само.
#   ./run.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
[ -d .venv ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "→ Создал .env. Впиши BOT_TOKEN (и OWNER_IDS), потом запусти снова."
  exit 0
fi

if [ ! -d miniapp/dist ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "→ Собираю Mini App (один раз, ~1 минута)"
    (cd miniapp && npm ci --silent && npm run build)
  else
    echo "! Нет Node.js, а miniapp/dist не собран. Поставь Node или возьми dist из релиза."
    exit 1
  fi
fi

export PYTHONPATH="$PWD/backend:$PWD"
exec python -m app.run
