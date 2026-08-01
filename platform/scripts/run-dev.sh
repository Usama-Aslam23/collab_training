#!/usr/bin/env bash
# Wrapper — real script lives at repo root: ../../scripts/run-dev.sh
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "${ROOT}/scripts/run-dev.sh" "$@"
