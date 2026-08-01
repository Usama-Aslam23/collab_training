#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="${ROOT}/packages"

# Let platform/.env supply DATABASE_URL (do not force sqlite).
if [[ "${DATABASE_URL:-}" == sqlite:///${ROOT}/data/platform.db || "${DATABASE_URL:-}" == "sqlite:///./data/platform.db" ]]; then
  unset DATABASE_URL
fi

"${ROOT}/.venv/bin/alembic" upgrade head
echo "Alembic migrations applied."
