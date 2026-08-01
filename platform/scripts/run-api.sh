#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p "${ROOT}/data"

# Free port 8000 if something is still listening (reloader + worker children).
if command -v lsof >/dev/null 2>&1; then
  PIDS="$(lsof -tiTCP:8000 -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${PIDS}" ]]; then
    kill -9 ${PIDS} 2>/dev/null || true
    sleep 1
  fi
else
  pkill -9 -f "uvicorn chessapp.api.main:app" 2>/dev/null || true
  sleep 1
fi
export PYTHONPATH="${ROOT}/packages"
# IMPORTANT:
# Do not default DATABASE_URL here.
# - `chessapp.shared.config` loads `.env` (platform root) and `Settings` reads env_file too.
# - If we set DATABASE_URL here, it overrides `.env` and forces SQLite unintentionally.
#
# However: a previous shell session may still have DATABASE_URL exported (often SQLite).
# If it's pointing at the platform sqlite file, clear it so `.env` can take effect.
if [[ "${DATABASE_URL:-}" == "sqlite:///${ROOT}/data/platform.db" || "${DATABASE_URL:-}" == "sqlite:///./data/platform.db" ]]; then
  unset DATABASE_URL
fi
UVICORN=( "${ROOT}/.venv/bin/uvicorn" chessapp.api.main:app --host 127.0.0.1 --port "${API_PORT:-8000}" )
if [[ "${API_NO_RELOAD:-}" != "1" ]]; then
  UVICORN+=( --reload )
fi
exec "${UVICORN[@]}"
