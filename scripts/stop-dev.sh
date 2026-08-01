#!/usr/bin/env bash
set -euo pipefail

# Stop local dev processes (platform API, worker, frontend, stray Stockfish).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "Stopping chessapp dev processes..."

# Free port 8000 (uvicorn + reloader children)
if command -v lsof >/dev/null 2>&1; then
  PIDS="$(lsof -tiTCP:8000 -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${PIDS}" ]]; then
    echo "  killing port 8000: ${PIDS}"
    kill -9 ${PIDS} 2>/dev/null || true
  fi
fi

# Platform API / worker patterns
pkill -9 -f "uvicorn chessapp.api.main:app" 2>/dev/null || true
pkill -9 -f "chessapp.games.analysis_worker_v2" 2>/dev/null || true
pkill -9 -f "python -m chessapp.games.analysis_worker_v2" 2>/dev/null || true

# Frontend (Next.js)
pkill -9 -f "next dev" 2>/dev/null || true
pkill -9 -f "node.*next" 2>/dev/null || true

# Orphaned Stockfish from crashed workers / benchmark scripts wedge the shared pool.
pkill -9 stockfish 2>/dev/null || true

sleep 0.5
echo "Done."
