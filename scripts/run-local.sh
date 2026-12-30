#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

LOG_DIR="$ROOT_DIR/logs"
PID_DIR="$ROOT_DIR/.local"
BACKEND_PID_FILE="$PID_DIR/backend.pid"
FRONTEND_PID_FILE="$PID_DIR/frontend.pid"
BACKEND_LOG="$LOG_DIR/backend.local.log"
FRONTEND_LOG="$LOG_DIR/frontend.local.log"

mkdir -p "$LOG_DIR" "$PID_DIR"

success=0

cleanup_on_failure() {
  if [[ "$success" -eq 1 ]]; then
    return
  fi

  if [[ -f "$FRONTEND_PID_FILE" ]]; then
    local fpid
    fpid="$(cat "$FRONTEND_PID_FILE" 2>/dev/null || true)"
    if [[ -n "${fpid:-}" ]] && kill -0 "$fpid" 2>/dev/null; then
      kill "$fpid" 2>/dev/null || true
    fi
    rm -f "$FRONTEND_PID_FILE"
  fi

  if [[ -f "$BACKEND_PID_FILE" ]]; then
    local bpid
    bpid="$(cat "$BACKEND_PID_FILE" 2>/dev/null || true)"
    if [[ -n "${bpid:-}" ]] && kill -0 "$bpid" 2>/dev/null; then
      kill "$bpid" 2>/dev/null || true
    fi
    rm -f "$BACKEND_PID_FILE"
  fi
}

trap cleanup_on_failure EXIT INT TERM

ensure_not_running() {
  local pid_file="$1"
  local service_name="$2"
  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "ERROR: $service_name already running (pid $pid)."
      echo "Run: npm run local:stop"
      exit 1
    fi
    rm -f "$pid_file"
  fi
}

ensure_not_running "$BACKEND_PID_FILE" "Backend"
ensure_not_running "$FRONTEND_PID_FILE" "Frontend"

if [[ ! -x "$ROOT_DIR/venv/bin/python" ]]; then
  echo "ERROR: Python venv not found at $ROOT_DIR/venv"
  echo "Create it first, e.g.: python3 -m venv venv"
  exit 1
fi

if [[ ! -d "$ROOT_DIR/node_modules" ]]; then
  echo "ERROR: node_modules not found."
  echo "Run: npm install"
  exit 1
fi

if [[ ! -f "$ROOT_DIR/backend/models/smollm-135m/model_int8.onnx" ]]; then
  echo "Note: detector language model not found, using style signals only."
  echo "To fetch it (136 MB): venv/bin/python -m backend.detection.fetch_model"
fi

echo "Starting backend on http://127.0.0.1:$BACKEND_PORT ..."
nohup bash -lc "cd \"$ROOT_DIR\" && source \"$ROOT_DIR/venv/bin/activate\" && exec uvicorn backend.main:app --port \"$BACKEND_PORT\"" \
  >"$BACKEND_LOG" 2>&1 < /dev/null &
echo $! >"$BACKEND_PID_FILE"

echo "Starting frontend on http://127.0.0.1:$FRONTEND_PORT ..."
nohup bash -lc "cd \"$ROOT_DIR\" && exec npm run dev -- --host 127.0.0.1 --port \"$FRONTEND_PORT\"" \
  >"$FRONTEND_LOG" 2>&1 < /dev/null &
echo $! >"$FRONTEND_PID_FILE"

sleep 2

check_running() {
  local pid_file="$1"
  local name="$2"
  local log_file="$3"
  local pid
  pid="$(cat "$pid_file")"
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "ERROR: $name failed to start."
    echo "Last logs from $log_file:"
    tail -n 40 "$log_file" || true
    exit 1
  fi
}

check_running "$BACKEND_PID_FILE" "Backend" "$BACKEND_LOG"
check_running "$FRONTEND_PID_FILE" "Frontend" "$FRONTEND_LOG"

success=1
trap - EXIT INT TERM

echo ""
echo "Local environment is up."
echo "Frontend: http://127.0.0.1:$FRONTEND_PORT"
echo "Backend:  http://127.0.0.1:$BACKEND_PORT/health"
echo ""
echo "Logs:"
echo "  $BACKEND_LOG"
echo "  $FRONTEND_LOG"
echo ""
echo "Stop with: npm run local:stop"
