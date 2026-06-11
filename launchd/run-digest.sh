#!/bin/bash
# Tool Radar digest runner.
#
# Invoked by launchd Mondays at 9:00am ET (see com.studioresonate.tool-radar-digest.plist).
# Can also be run manually from a terminal:
#   bash projects/tool-radar-agent/launchd/run-digest.sh
#
# Pipeline:
#   1. cd to the tool-radar-agent project
#   2. source .env
#   3. python run.py digest   -> read last 7 days of vendors + post Slack digest
#   4. Log to ~/Library/Logs/tool-radar-digest.log
#
# Exit codes:
#   0 -- digest sent (or "no findings" path taken cleanly)
#   1 -- env / config error
#   2 -- python digest crashed

set -uo pipefail

PROJECT_DIR="/Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent"
ENV_FILE="$PROJECT_DIR/.env"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/tool-radar-digest.log"

PYTHON_BIN="${PYTHON_BIN:-/Users/nickfletcher/.pyenv/versions/3.12.4/bin/python3}"

mkdir -p "$LOG_DIR"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

bail() {
    local code=$1
    shift
    log "FAIL ($code): $*"
    echo "FAIL ($code): $*" >&2
    exit "$code"
}

log "===== run-digest starting ====="

cd "$PROJECT_DIR" || bail 1 "Cannot cd to $PROJECT_DIR"

if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
    log "Sourced env from $ENV_FILE"
else
    bail 1 "$ENV_FILE not found"
fi

if [[ ! -x "$PYTHON_BIN" ]]; then
    bail 1 "Python not found at $PYTHON_BIN. Set PYTHON_BIN env var."
fi

log "Running: $PYTHON_BIN run.py digest"
"$PYTHON_BIN" run.py digest >> "$LOG_FILE" 2>&1
PYTHON_EXIT=$?

if [[ $PYTHON_EXIT -ne 0 ]]; then
    bail 2 "python run.py digest exited $PYTHON_EXIT"
fi

log "===== run-digest finished ====="
exit 0
