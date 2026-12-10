#!/usr/bin/env bash
# One command to a working local AIAAS world (macOS/Linux).
#
#   ./scripts/dev.sh up
#   ./scripts/dev.sh up --no-docker
#   ./scripts/dev.sh up --fresh
#   ./scripts/dev.sh up --mock         # frontend only (Phase 4 deferred; API calls will fail)
#   ./scripts/dev.sh up --dry-run       # print the plan, change nothing
#   ./scripts/dev.sh down
#
# `up` mirrors dev.ps1: venv if missing, install if needed, generate local
# keys into Backend/.env.local if blank, check_env (lenient), migrate,
# seed_world, start backend + frontend, wait for both, print URLs + where
# the demo logins are. Pids/logs live in .devsetup/ so `down` stops exactly
# what `up` started.
set -euo pipefail

ACTION="${1:-help}"
NO_DOCKER=0; FRESH=0; MOCK=0; DRY_RUN=0
for arg in "${@:2}"; do
  case "$arg" in
    --no-docker|-NoDocker) NO_DOCKER=1 ;;
    --fresh|-Fresh) FRESH=1 ;;
    --mock|-Mock) MOCK=1 ;;
    --dry-run|-DryRun) DRY_RUN=1 ;;
    *) echo "unknown switch: $arg" >&2; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/Backend"
FRONTEND_DIR="$ROOT/better-n8n-frontend"
STATE_DIR="$ROOT/.devsetup"
ENV_LOCAL="$BACKEND_DIR/.env.local"
BACKEND_URL="http://127.0.0.1:8000"
FRONTEND_URL="http://localhost:5173"

step() { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARN: %s\n' "$*" >&2; }

env_value() {
  local name="$1"
  [ -f "$ENV_LOCAL" ] || { printf ''; return; }
  local line
  line="$(grep -E "^[[:space:]]*${name}[[:space:]]*=" "$ENV_LOCAL" | head -n1 || true)"
  printf '%s' "${line#*=}" | sed -E 's/[[:space:]]+#.*$//; s/^[[:space:]]+//; s/[[:space:]]+$//' | tr -d '\r'
}

set_env_value() {
  local name="$1" value="$2" tmp
  tmp="$(mktemp)"
  if grep -Eq "^[[:space:]]*${name}[[:space:]]*=" "$ENV_LOCAL"; then
    sed -E "s|^[[:space:]]*${name}[[:space:]]*=.*|${name}=${value}|" "$ENV_LOCAL" > "$tmp"
  else
    cat "$ENV_LOCAL" > "$tmp"; printf '%s=%s\n' "$name" "$value" >> "$tmp"
  fi
  mv "$tmp" "$ENV_LOCAL"
}

wait_http() {
  local url="$1" tries="${2:-30}" i=0
  while [ "$i" -lt "$tries" ]; do
    if python3 -c "import urllib.request,sys; urllib.request.urlopen(sys.argv[1], timeout=5)" "$url" 2>/dev/null; then
      return 0
    fi
    i=$((i+1)); sleep 2
  done
  return 1
}

stop_pid_file() {
  local name="$1" pid_file="$STATE_DIR/$1.pid"
  [ -f "$pid_file" ] || return 0
  local pid job_pgid
  pid="$(tr -d '[:space:]' < "$pid_file")"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    step "Stopping $name (pid $pid)"
    # Negative pid kills the process group we started it in (npm -> vite).
    job_pgid="$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d '[:space:]' || true)"
    if [ -n "$job_pgid" ] && [ "$job_pgid" != "$$" ]; then
      kill -TERM "-$job_pgid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    else
      kill -TERM "$pid" 2>/dev/null || true
    fi
  fi
  rm -f "$pid_file"
}

do_down() {
  step 'dev down'
  if [ -d "$STATE_DIR" ]; then
    stop_pid_file frontend
    stop_pid_file backend
    if [ -f "$STATE_DIR/redis-started.txt" ]; then
      step 'Removing dev Redis container started by dev up'
      docker rm -f aiaas-devsetup-redis >/dev/null 2>&1 || true
      rm -f "$STATE_DIR/redis-started.txt"
    fi
  else
    echo 'Nothing to stop (no .devsetup state).'
  fi
  echo 'dev down: done.'
}

do_up() {
  local python_bin venv_py=""
  if command -v python3 >/dev/null 2>&1; then python_bin="python3";
  elif command -v python >/dev/null 2>&1; then python_bin="python";
  else echo 'No python found. Install Python 3.11+ and re-run.' >&2; exit 1; fi
  if [ -x "$BACKEND_DIR/venv/bin/python" ]; then venv_py="$BACKEND_DIR/venv/bin/python"; fi

  if [ "$DRY_RUN" = 1 ]; then
    step 'DryRun plan: check/create venv, ensure .env.local keys, check_env --lenient,'
    step 'migrate, seed_world, start backend+frontend, wait, print URLs.'
    echo "  python: $python_bin  venv: ${venv_py:-$BACKEND_DIR/venv (would create)}"
    echo "  no-docker: $NO_DOCKER  fresh: $FRESH  mock: $MOCK"
    return 0
  fi

  if [ "$FRESH" = 1 ]; then
    case "$(env_value DATABASE_URL)" in
      *postgres*) echo '-Fresh refuses a Postgres DATABASE_URL. Unset it for local SQLite.' >&2; exit 1 ;;
    esac
    step 'Fresh: removing local SQLite databases'
    rm -f "$BACKEND_DIR/db.sqlite3"* "$BACKEND_DIR/checkpoints.sqlite3"*
  fi

  if [ -z "$venv_py" ]; then
    step 'Creating Backend/venv'
    "$python_bin" -m venv "$BACKEND_DIR/venv"
    venv_py="$BACKEND_DIR/venv/bin/python"
  fi
  if ! "$venv_py" -c 'import django' 2>/dev/null; then
    step 'Installing backend requirements (first run)'
    # requirements-linux.txt is the POSIX set; fall back to requirements.txt.
    if [ -f "$BACKEND_DIR/requirements-linux.txt" ]; then
      "$venv_py" -m pip install -r "$BACKEND_DIR/requirements-linux.txt"
    else
      "$venv_py" -m pip install -r "$BACKEND_DIR/requirements.txt"
    fi
  fi

  if [ ! -f "$ENV_LOCAL" ]; then
    step 'Creating Backend/.env.local from .env.example'
    cp "$BACKEND_DIR/.env.example" "$ENV_LOCAL"
  fi
  if [ -z "$(env_value SECRET_KEY)" ]; then
    step 'Generating SECRET_KEY into .env.local'
    set_env_value SECRET_KEY "$("$venv_py" -c 'import secrets; print(secrets.token_urlsafe(50))')"
  fi
  if [ -z "$(env_value CREDENTIAL_ENCRYPTION_KEY)" ]; then
    step 'Generating CREDENTIAL_ENCRYPTION_KEY into .env.local'
    local_key="$("$venv_py" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
    set_env_value CREDENTIAL_ENCRYPTION_KEY "$local_key"
  fi

  local use_redis=0
  if [ "$NO_DOCKER" = 0 ] && [ "$MOCK" = 0 ]; then
    if command -v docker >/dev/null 2>&1; then
      step 'Starting dev Redis container (aiaas-devsetup-redis)'
      if docker run -d --name aiaas-devsetup-redis -p 6379:6379 redis:7-alpine >/dev/null 2>&1; then
        use_redis=1
        mkdir -p "$STATE_DIR"
        printf 'docker run aiaas-devsetup-redis\n' > "$STATE_DIR/redis-started.txt"
      else
        warn 'Docker present but Redis container did not start; continuing without Redis.'
      fi
    else
      warn 'Docker not found; continuing without Redis (in-memory channels). Pass --no-docker to silence this.'
    fi
  fi

  mkdir -p "$STATE_DIR"
  (
    cd "$BACKEND_DIR"
    step 'check_env (lenient for dev; strict form is what deploy uses)'
    "$venv_py" manage.py check_env --lenient || warn 'check_env --lenient failed; continuing anyway.'
    if [ "$MOCK" = 0 ]; then
      step 'Migrating'; "$venv_py" manage.py migrate --noinput
      step 'Seeding demo world'; "$venv_py" manage.py seed_world
    fi
  )

  if [ "$MOCK" = 0 ]; then
    step 'Starting backend'
    if [ "$use_redis" = 1 ]; then
      USE_REDIS_CHANNEL_LAYER=True REDIS_URL='redis://127.0.0.1:6379/0' \
        nohup "$venv_py" manage.py runserver 127.0.0.1:8000 --noreload \
        >"$STATE_DIR/backend.log" 2>"$STATE_DIR/backend.err.log" &
    else
      USE_REDIS_CHANNEL_LAYER=False \
        nohup "$venv_py" manage.py runserver 127.0.0.1:8000 --noreload \
        >"$STATE_DIR/backend.log" 2>"$STATE_DIR/backend.err.log" &
    fi
    printf '%s\n' "$!" > "$STATE_DIR/backend.pid"
    if ! wait_http "$BACKEND_URL/api/health/"; then
      echo "Backend did not answer at $BACKEND_URL/api/health/. Log: $STATE_DIR/backend.err.log" >&2; exit 1
    fi
  else
    warn '-Mock: Phase 4 (recorded mock mode) is deferred; API calls will fail without a backend.'
  fi

  if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    step 'Installing frontend dependencies (first run)'
    (cd "$FRONTEND_DIR" && npm install)
  fi
  step 'Starting frontend'
  # npm spawns vite as a child; record the npm pid, `down` kills its group.
  nohup npm --prefix "$FRONTEND_DIR" run dev -- --host 127.0.0.1 \
    >"$STATE_DIR/frontend.log" 2>"$STATE_DIR/frontend.err.log" &
  printf '%s\n' "$!" > "$STATE_DIR/frontend.pid"
  if ! wait_http "$FRONTEND_URL"; then
    warn "Frontend did not answer at $FRONTEND_URL within 60s. Log: $STATE_DIR/frontend.err.log"
  fi

  printf '\nAIAAS is up:\n'
  [ "$MOCK" = 0 ] && printf '  Backend:  %s/api/health/\n' "$BACKEND_URL"
  printf '  Frontend: %s\n' "$FRONTEND_URL"
  if [ -f "$BACKEND_DIR/DEMO_LOGINS.md" ]; then
    printf '  Demo logins: %s/DEMO_LOGINS.md\n' "$BACKEND_DIR"
    grep -E '^\| .*@aiaas\.local' "$BACKEND_DIR/DEMO_LOGINS.md" || true
  fi
  printf '  Stop with: ./scripts/dev.sh down\n'
  printf '  Logs: %s/backend.log, %s/frontend.log\n' "$STATE_DIR" "$STATE_DIR"
}

case "$ACTION" in
  up) do_up ;;
  down) do_down ;;
  help|-h|--help|"")
    sed -n '1,25p' "${BASH_SOURCE[0]}"
    ;;
  *) echo "unknown action: $ACTION (expected up|down)" >&2; exit 2 ;;
esac
