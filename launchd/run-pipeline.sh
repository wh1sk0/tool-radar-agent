#!/bin/bash
# Tool Radar pipeline runner.
#
# Invoked by launchd daily at 7:00am ET (see com.studioresonate.tool-radar-pipeline.plist).
# Can also be run manually from a terminal to test:
#   bash projects/tool-radar-agent/launchd/run-pipeline.sh
#
# Pipeline:
#   1. cd to the tool-radar-agent project
#   2. source .env (Anthropic / Supabase / Slack / Sheet creds)
#   3. python run.py pipeline   -> scrape + enrich + insert into Supabase
#   4. Log every step to ~/Library/Logs/tool-radar-pipeline.log
#
# Exit codes:
#   0 -- pipeline completed (may have inserted 0 items)
#   1 -- env / config error
#   2 -- python pipeline crashed

set -uo pipefail

PROJECT_DIR="/Users/nickfletcher/Documents/ea-claude/projects/tool-radar-agent"
ENV_FILE="$PROJECT_DIR/.env"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/tool-radar-pipeline.log"

# launchd has no shell PATH; use absolute paths for everything.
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

log "===== run-pipeline starting ====="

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

log "Running: $PYTHON_BIN run.py pipeline"
"$PYTHON_BIN" run.py pipeline >> "$LOG_FILE" 2>&1
PYTHON_EXIT=$?

if [[ $PYTHON_EXIT -ne 0 ]]; then
    bail 2 "python run.py pipeline exited $PYTHON_EXIT"
fi

log "===== run-pipeline finished ====="
exit 0
