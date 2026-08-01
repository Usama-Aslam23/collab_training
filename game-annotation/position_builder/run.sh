#!/usr/bin/env bash
# Start the position builder. Uses a Python env that has python-chess installed.
set -euo pipefail
cd "$(dirname "$0")"

PY="../../platform/.venv/bin/python"
if [ ! -x "$PY" ]; then
  PY="python3"
fi

exec "$PY" app.py
