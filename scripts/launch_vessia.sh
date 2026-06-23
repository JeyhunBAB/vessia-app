#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

if [[ -s "$HOME/.nvm/nvm.sh" ]]; then
  set +u
  # Finder-launched apps do not load shell startup files, so load nvm explicitly.
  # shellcheck source=/dev/null
  . "$HOME/.nvm/nvm.sh" >/dev/null 2>&1 || true
  set -u
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${VESSIA_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
LOG_DIR="$ROOT/data/logs"
mkdir -p "$LOG_DIR"
STARTED_ANY=0

display_error() {
  local message="$1"
  printf 'Vessia launcher error: %s\n' "$message" >&2
  if command -v osascript >/dev/null 2>&1; then
    VESSIA_DIALOG_MESSAGE="$message" /usr/bin/osascript <<'APPLESCRIPT' >/dev/null 2>&1 || true
display dialog (system attribute "VESSIA_DIALOG_MESSAGE") with title "Vessia" buttons {"OK"} default button "OK" with icon caution
APPLESCRIPT
  fi
}

die() {
  display_error "$1"
  exit 1
}

is_arm_mac() {
  [[ "$(uname -m)" == "arm64" ]]
}

require_arm_compatible_binary() {
  local label="$1"
  local path="$2"
  local info

  [[ -n "$path" && -e "$path" ]] || return 0
  is_arm_mac || return 0

  info="$(file "$path" 2>/dev/null || true)"
  if [[ "$info" == *"Mach-O"* && "$info" == *"x86_64"* && "$info" != *"arm64"* && "$info" != *"arm64e"* ]]; then
    die "$label is Intel-only at $path. Install the native Apple Silicon version, then open Vessia again."
  fi
}

env_value() {
  local name="$1"
  [[ -f "$ROOT/.env" ]] || return 0
  awk -F= -v key="$name" '
    $1 == key {
      value = $0
      sub("^[^=]*=", "", value)
      gsub(/^[ \t]+|[ \t\r]+$/, "", value)
      gsub(/^["'\''"]|["'\''"]$/, "", value)
      print value
    }
  ' "$ROOT/.env" | tail -n 1
}

wait_for_url() {
  local url="$1"
  local attempts="${2:-45}"
  local i
  for ((i = 1; i <= attempts; i++)); do
    if /usr/bin/curl -fsS --max-time 2 "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

port_pid() {
  local port="$1"
  lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | head -n 1
}

write_listener_pid() {
  local port="$1"
  local pidfile="$2"
  local pid
  pid="$(port_pid "$port" || true)"
  if [[ -n "$pid" ]]; then
    echo "$pid" > "$pidfile"
  fi
}

require_runtime() {
  [[ -x "$ROOT/.venv/bin/python" ]] || die "Python environment is missing. Run this once in the repo: uv sync --extra dev"
  command -v npm >/dev/null 2>&1 || die "npm was not found. Install Node.js, then run this once in the repo: cd frontend && npm install"
  command -v node >/dev/null 2>&1 || die "node was not found. Install Node.js, then run this once in the repo: cd frontend && npm install"
  [[ -d "$ROOT/frontend/node_modules" ]] || die "Frontend dependencies are missing. Run this once in the repo: cd frontend && npm install"
  require_arm_compatible_binary "Python" "$ROOT/.venv/bin/python"
  require_arm_compatible_binary "Node.js" "$(command -v node)"
  if command -v ollama >/dev/null 2>&1; then
    require_arm_compatible_binary "Ollama" "$(command -v ollama)"
  fi
}

start_ollama_if_needed() {
  local configured_base
  configured_base="$(env_value OLLAMA_API_BASE)"
  local ollama_base="${configured_base:-${OLLAMA_API_BASE:-http://localhost:11434}}"
  ollama_base="${ollama_base%/}"

  if /usr/bin/curl -fsS --max-time 2 "$ollama_base/api/tags" >/dev/null 2>&1; then
    return 0
  fi

  if command -v ollama >/dev/null 2>&1; then
    printf '\n[%s] Starting Ollama\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >> "$LOG_DIR/ollama.log"
    nohup ollama serve >> "$LOG_DIR/ollama.log" 2>&1 &
    echo $! > "$LOG_DIR/ollama.pid"
    STARTED_ANY=1
  fi
}

start_backend() {
  local configured_port
  configured_port="$(env_value VESSIA_PORT)"
  local backend_port="${configured_port:-8000}"
  local health_url="http://127.0.0.1:${backend_port}/api/health"

  if wait_for_url "$health_url" 1; then
    return 0
  fi

  local existing_pid
  existing_pid="$(port_pid "$backend_port" || true)"
  if [[ -n "$existing_pid" ]]; then
    die "Port $backend_port is in use, but Vessia did not answer at $health_url. Stop that process or change VESSIA_PORT."
  fi

  printf '\n[%s] Starting backend\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >> "$LOG_DIR/backend.log"
  (
    cd "$ROOT"
    nohup "$ROOT/.venv/bin/python" main.py >> "$LOG_DIR/backend.log" 2>&1 &
    echo $! > "$LOG_DIR/backend.pid"
  )
  STARTED_ANY=1

  wait_for_url "$health_url" 60 || die "Backend did not become ready. Check $LOG_DIR/backend.log"
  write_listener_pid "$backend_port" "$LOG_DIR/backend-listener.pid"
}

start_frontend() {
  local frontend_port="${VESSIA_FRONTEND_PORT:-5173}"
  local frontend_url="http://127.0.0.1:${frontend_port}"

  if wait_for_url "$frontend_url" 1; then
    return 0
  fi

  local existing_pid
  existing_pid="$(port_pid "$frontend_port" || true)"
  if [[ -n "$existing_pid" ]]; then
    die "Port $frontend_port is in use, but the frontend did not answer at $frontend_url. Stop that process or change VESSIA_FRONTEND_PORT."
  fi

  printf '\n[%s] Starting frontend\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >> "$LOG_DIR/frontend.log"
  (
    cd "$ROOT/frontend"
    nohup npm run dev -- --host 127.0.0.1 --port "$frontend_port" --strictPort >> "$LOG_DIR/frontend.log" 2>&1 &
    echo $! > "$LOG_DIR/frontend.pid"
  )
  STARTED_ANY=1

  wait_for_url "$frontend_url" 60 || die "Frontend did not become ready. Check $LOG_DIR/frontend.log"
  write_listener_pid "$frontend_port" "$LOG_DIR/frontend-listener.pid"

  if [[ "${VESSIA_SKIP_OPEN:-0}" != "1" ]]; then
    open "$frontend_url"
  fi
}

require_runtime
start_ollama_if_needed
start_backend
start_frontend

if [[ "${VESSIA_KEEP_ALIVE:-0}" == "1" && "$STARTED_ANY" == "1" ]]; then
  echo $$ > "$LOG_DIR/launcher.pid"
  trap 'rm -f "$LOG_DIR/launcher.pid"; exit 0' INT TERM
  while true; do
    sleep 3600 &
    wait $!
  done
fi
