#!/bin/bash
# Hourly Sendrater scrape. Logs the plan, each corridor, and the send result.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
LOG="$ROOT/out/cron.log"
LOCK="$ROOT/out/hourly.lock"

mkdir -p "$ROOT/out"
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "$(date -Is) skip: previous run still active" >> "$LOG"
  exit 0
fi

{
  echo "======== $(date -Is) ========"
  "$ROOT/.venv/bin/python" "$ROOT/hourly_job.py"
  status=$?
  echo "exit=$status"
  exit "$status"
} >> "$LOG" 2>&1
