#!/usr/bin/env bash
set -euo pipefail

# Run the full local dev stack:
# - platform DB migrations
# - platform API (:8000)
# - v2 analysis worker (separate process)
# - frontend (Next.js)
#
# Logs: .dev-logs/*.log
#
# Stop: Ctrl-C (kills all child processes)

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="${ROOT}/.dev-logs"
mkdir -p "$LOG_DIR"

ts() { date "+%Y-%m-%dT%H:%M:%S%z"; }

PIDS=()
cleanup() {
  echo "[$(ts)] stopping dev stack..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" >/dev/null 2>&1 || true
  done
  wait >/dev/null 2>&1 || true
}
trap cleanup INT TERM EXIT

echo "[$(ts)] applying platform DB migrations..."
(cd "${ROOT}/platform" && ./scripts/db-migrate.sh) \
  >"${LOG_DIR}/db-migrate.log" 2>&1 || {
  echo "DB migrate failed; see ${LOG_DIR}/db-migrate.log"
  exit 1
}

echo "[$(ts)] starting platform API (:8000, no reload — use API_NO_RELOAD=0 in run-api.sh for hot reload)..."
(API_NO_RELOAD=1 cd "${ROOT}/platform" && ./scripts/run-api.sh) \
  >"${LOG_DIR}/platform-api.log" 2>&1 &
PIDS+=("$!")

echo "[$(ts)] starting v2 analysis worker..."
(cd "${ROOT}/platform" && . .venv/bin/activate && PYTHONPATH=packages python -m chessapp.games.analysis_worker_v2) \
  >"${LOG_DIR}/analysis-worker-v2.log" 2>&1 &
PIDS+=("$!")

echo "[$(ts)] starting opening-trainer UI (:3000, webpack — Turbopack breaks externalDir)..."
(cd "${ROOT}/opening-trainer" && npm run dev) \
  >"${LOG_DIR}/opening-trainer.log" 2>&1 &
PIDS+=("$!")

echo "[$(ts)] dev stack running"
echo "  - logs: ${LOG_DIR}"
echo "  - platform API: http://127.0.0.1:8000"
echo "  - opening-trainer: http://localhost:3000"

wait

