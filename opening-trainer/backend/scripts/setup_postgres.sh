#!/usr/bin/env bash
# Create opening_trainer database on local PostgreSQL (reuses chess_user from chessapp).
set -euo pipefail

DB_NAME="${TRAINER_DB_NAME:-opening_trainer}"
DB_USER="${TRAINER_DB_USER:-chess_user}"

if command -v psql >/dev/null 2>&1; then
  if psql -U postgres -lqt 2>/dev/null | cut -d \| -f 1 | grep -qw "$DB_NAME"; then
    echo "Database $DB_NAME already exists"
  else
    psql -U postgres -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;" 2>/dev/null \
      || psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;"
    echo "Created database $DB_NAME"
  fi
else
  echo "psql not found — create database manually: CREATE DATABASE $DB_NAME OWNER $DB_USER;"
fi
