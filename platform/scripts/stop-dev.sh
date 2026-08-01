#!/usr/bin/env bash
# Wrapper — real script lives at repo root: ../../scripts/stop-dev.sh
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "${ROOT}/scripts/stop-dev.sh" "$@"
