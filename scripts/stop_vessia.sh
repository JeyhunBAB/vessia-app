#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${VESSIA_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
LOG_DIR="$ROOT/data/logs"

kill_pid() {
  local pid="$1"
  local expected="${2:-}"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 0
  local command_line
  command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  [[ -n "$command_line" ]] || return 0
  if [[ -n "$expected" && "$command_line" != *"$expected"* ]]; then
    return 0
  fi
  if kill -0 "$pid" >/dev/null 2>&1; then
    pkill -TERM -P "$pid" >/dev/null 2>&1 || true
    kill "$pid" >/dev/null 2>&1 || true
  fi
}

kill_pidfile() {
  local path="$1"
  local expected="${2:-}"
  [[ -f "$path" ]] || return 0
  local pid
  pid="$(tr -dc '0-9' < "$path")"
  kill_pid "$pid" "$expected"
  rm -f "$path"
}

kill_pidfile "$LOG_DIR/backend-listener.pid" "$ROOT"
kill_pidfile "$LOG_DIR/backend.pid" "$ROOT"
kill_pidfile "$LOG_DIR/frontend-listener.pid" "$ROOT/frontend"
kill_pidfile "$LOG_DIR/frontend.pid" "npm run dev"
kill_pidfile "$LOG_DIR/ollama.pid" "ollama serve"
kill_pidfile "$LOG_DIR/launcher.pid" "launch_vessia.sh"

if command -v osascript >/dev/null 2>&1; then
  /usr/bin/osascript <<'APPLESCRIPT' >/dev/null 2>&1 || true
display notification "Local services have been stopped." with title "Vessia"
APPLESCRIPT
fi
