#!/bin/bash
# Deploy AIAAS to the production VM, in a fixed order, from a dev machine.
#
#   scripts/deploy.sh [--dry-run] [--tag <sha>] [--previous-tag <sha>]
#   scripts/deploy.sh --rollback          # redeploy the previous tag
#
# Fixed order (DEPLOY_PIPELINE_PLAN Phase 2, DEPLOYMENT.md sections 2-4):
#   step 0  python manage.py check_env on this dev machine (call only here;
#           the command lands via feature/dev-setup)
#   step 1  dump the DB with manage.py backup_db in the running backend and
#           print the backup id; stop here on failure, old app still running
#   step 2  pull the backend/frontend/sandbox images by immutable git-sha tag,
#           then write the compose override that pins those tags on the VM
#   step 3  run python manage.py check_env and python manage.py migrate as a
#           one-off container; stop here on failure, old app still running
#   step 4  start the new backend/frontend/sandbox containers
#   step 5  health-check /api/health/ with a timeout; on failure start the
#           previous tag again (rollback). On success record the deployed
#           tag in .deployed-tag on the VM (line 1: current, line 2: previous).
#
# Rollback is rerunning this script with the previous tag (or --rollback).
# Migrations are forward-only: a rollback never down-migrates. Undoing a
# migration means restoring the step-1 dump, and only that.
#
# Boot is unchanged on purpose: the image CMD still runs `manage.py boot`
# (migrate + one-time catalogue seed). Local compose and crash restarts rely
# on it, and a server must never start against an unexpected schema. For a
# scripted deploy, step 3 above is the source of truth; boot's migrate then
# finds nothing pending and its seed marks the new container once.
#
# Every remote command runs compose from the AIAAS directory on the VM with
# the AIAAS compose files named explicitly, and only ever names the backend,
# frontend and sandbox services. The other project sharing the VM and the
# shared edge proxy are never restarted by this script.
#
# --dry-run prints every command it would run and executes nothing (no ssh,
# no local check_env), so the plan is testable. Pure helpers (valid_tag,
# parse_tag_file, resolve_tags) can be exercised by sourcing this file; the
# main guard at the bottom keeps sourcing side-effect free.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

DRY_RUN=0
ROLLBACK=0
TARGET_TAG=""
EXPLICIT_PREVIOUS=""
RECORDED_CURRENT=""
RECORDED_PREVIOUS=""
PREVIOUS_TAG=""
COMPOSE_CMD=""

IMAGE_PREFIX="${DEPLOY_IMAGE_PREFIX:-kaushaljainai}"
DEPLOY_HOST="${DEPLOY_HOST:-kaushaljain7000@34.0.5.162}"
DEPLOY_SSH_KEY="${DEPLOY_SSH_KEY:-$HOME/.ssh/id_ed25519}"
REMOTE_DIR="${DEPLOY_REMOTE_DIR:-}"
# Literal $HOME/aiaas: the expansion must happen in the remote shell, not here.
if [ -z "$REMOTE_DIR" ]; then REMOTE_DIR='$HOME/aiaas'; fi
COMPOSE_BASE_FILE="${DEPLOY_COMPOSE_FILE:-docker-compose.yml}"
COMPOSE_OVERRIDE_FILE="docker-compose.deploy.yml"
TAG_FILE_NAME=".deployed-tag"
HEALTH_TIMEOUT_SECONDS="${DEPLOY_HEALTH_TIMEOUT_SECONDS:-180}"

# --- Pure logic (testable by sourcing; no side effects) --------------------

# A deploy tag is an immutable git sha (short or full). The floating tag and
# anything with a slash or a space is refused: rollback has to name exactly
# one past image, and a tag nobody can type twice is not immutable.
valid_tag() {
  local tag="${1:-}"
  [ -n "$tag" ] || return 1
  [ "${#tag}" -le 128 ] || return 1
  case "$(printf '%s' "$tag" | tr '[:upper:]' '[:lower:]')" in
    latest) return 1 ;;
  esac
  [[ "$tag" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]
}

# parse_tag_file <content>: line 1 = current deployed tag, line 2 = the one
# before it. Sets RECORDED_CURRENT / RECORDED_PREVIOUS (globals, so a caller
# under `set -e` does not need command substitution).
parse_tag_file() {
  local -a lines=()
  mapfile -t lines <<< "${1:-}"
  RECORDED_CURRENT="${lines[0]:-}"
  RECORDED_CURRENT="${RECORDED_CURRENT%$'\r'}"
  RECORDED_PREVIOUS="${lines[1]:-}"
  RECORDED_PREVIOUS="${RECORDED_PREVIOUS%$'\r'}"
}

# resolve_tags <requested-target> <explicit-previous> <recorded-current>
#              <recorded-previous> <rollback 0|1>
# Sets TARGET_TAG / PREVIOUS_TAG. Returns non-zero when a rollback has no
# previous tag to roll back to, or a tag is invalid. Pure: no I/O.
resolve_tags() {
  local requested="$1" explicit_prev="$2" recorded_cur="$3" recorded_prev="$4"
  local rollback="$5"
  TARGET_TAG=""
  PREVIOUS_TAG=""
  if [ "$rollback" = "1" ]; then
    TARGET_TAG="${explicit_prev:-$recorded_prev}"
    PREVIOUS_TAG="$recorded_cur"
  else
    TARGET_TAG="$requested"
    PREVIOUS_TAG="${explicit_prev:-$recorded_cur}"
  fi
  valid_tag "$TARGET_TAG" || return 1
  if [ -n "$PREVIOUS_TAG" ]; then
    valid_tag "$PREVIOUS_TAG" || return 1
    if [ "$PREVIOUS_TAG" = "$TARGET_TAG" ]; then
      PREVIOUS_TAG=""
    fi
  fi
  return 0
}

valid_image_prefix() {
  [[ "${1:-}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*(/[A-Za-z0-9][A-Za-z0-9_.-]*)*$ ]]
}

valid_compose_filename() {
  [[ "${1:-}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*\.yml$ ]]
}

# --- Remote plumbing --------------------------------------------------------

log() { printf '%s\n' "$*"; }
print_step() { printf '\n==> %s\n' "$*"; }
die() {
  printf 'deploy.sh: %s\n' "$*" >&2
  exit 1
}

remote_cd() {
  # REMOTE_DIR is operator config on their own machine (default: the same
  # value DEPLOYMENT.md uses). It is embedded double-quoted so a leading
  # $HOME expands in the remote shell.
  printf 'cd -- "%s"' "$REMOTE_DIR"
}

run_remote() {
  local snippet="$1"
  if [ "$DRY_RUN" = "1" ]; then
    printf '[dry-run] ssh -i %s %s %s\n' "$DEPLOY_SSH_KEY" "$DEPLOY_HOST" "$snippet"
    return 0
  fi
  ssh -i "$DEPLOY_SSH_KEY" "$DEPLOY_HOST" "$snippet"
}

run_remote_capture() {
  local snippet="$1"
  if [ "$DRY_RUN" = "1" ]; then
    printf '[dry-run] ssh -i %s %s %s\n' "$DEPLOY_SSH_KEY" "$DEPLOY_HOST" "$snippet" >&2
    return 0
  fi
  ssh -i "$DEPLOY_SSH_KEY" "$DEPLOY_HOST" "$snippet"
}

compose_cmd() {
  printf 'docker compose -f %s -f %s' "$COMPOSE_BASE_FILE" "$COMPOSE_OVERRIDE_FILE"
}

# Write the override on the VM that pins every AIAAS image to <tag>. The
# server compose file itself is never edited by this script, and the repo's
# prod compose file (which carries its own TLS service for a dedicated box)
# is never run on the shared VM.
write_override() {
  local tag="$1"
  local snippet
  snippet="$(remote_cd) && printf '%s\\n' 'services:' '  backend:' \"    image: $IMAGE_PREFIX/aiaas-backend:$tag\" '  frontend:' \"    image: $IMAGE_PREFIX/aiaas-frontend:$tag\" '  sandbox:' \"    image: $IMAGE_PREFIX/aiaas-sandbox:$tag\" > $COMPOSE_OVERRIDE_FILE.tmp && mv $COMPOSE_OVERRIDE_FILE.tmp $COMPOSE_OVERRIDE_FILE"
  run_remote "$snippet"
}

pull_tagged_images() {
  local tag="$1"
  local backend_image="$IMAGE_PREFIX/aiaas-backend:$tag"
  local frontend_image="$IMAGE_PREFIX/aiaas-frontend:$tag"
  local sandbox_image="$IMAGE_PREFIX/aiaas-sandbox:$tag"
  run_remote "docker pull $backend_image && docker pull $frontend_image && docker pull $sandbox_image"
}

wait_healthy() {
  local snippet
  snippet="$(remote_cd) && deadline=\$(( \$(date +%s) + $HEALTH_TIMEOUT_SECONDS )); while [ \"\$(date +%s)\" -lt \"\$deadline\" ]; do if $COMPOSE_CMD exec -T backend curl -sf http://localhost:8000/api/health/ >/dev/null 2>&1; then echo healthy; exit 0; fi; sleep 5; done; echo 'health check timed out' >&2; exit 1"
  run_remote "$snippet"
}

# --- Steps, in the fixed order above ----------------------------------------

step0_check_env() {
  print_step "Step 0/5: check_env (dev machine)"
  if [ "$DRY_RUN" = "1" ]; then
    log "[dry-run] (cd Backend && python manage.py check_env)"
    return 0
  fi
  # Call only: the command is owned by feature/dev-setup. Until that branch
  # lands this fails with "Unknown command" and the deploy stops here,
  # before anything on the VM is touched.
  (cd "$REPO_ROOT/Backend" && python manage.py check_env)
}

step1_backup() {
  print_step "Step 1/5: backup_db in the running backend (old app keeps serving)"
  local snippet
  snippet="$(remote_cd) && docker compose -f $COMPOSE_BASE_FILE exec -T backend python manage.py backup_db --dir /app/data/backups"
  if [ "$DRY_RUN" = "1" ]; then
    run_remote "$snippet"
    log "[dry-run] the backup id printed by backup_db (its 'Wrote ...' line) is shown here"
    return 0
  fi
  local output backup_id
  output="$(run_remote_capture "$snippet")" || die "backup_db failed; stopping before any change (old app still running)"
  log "$output"
  backup_id="$(printf '%s\n' "$output" | sed -n 's/^Wrote \([^ ]*\).*/\1/p' | head -n 1)"
  [ -n "$backup_id" ] || die "backup_db produced no backup id; stopping before any change"
  log "Backup id: $backup_id"
}

step2_pull() {
  print_step "Step 2/5: pull images tagged $TARGET_TAG (never the floating tag)"
  local backend_image="$IMAGE_PREFIX/aiaas-backend:$TARGET_TAG"
  local frontend_image="$IMAGE_PREFIX/aiaas-frontend:$TARGET_TAG"
  local sandbox_image="$IMAGE_PREFIX/aiaas-sandbox:$TARGET_TAG"
  log "Images: $backend_image, $frontend_image, $sandbox_image"
  run_remote "docker pull $backend_image && docker pull $frontend_image && docker pull $sandbox_image"
  write_override "$TARGET_TAG"
}

step3_migrate() {
  print_step "Step 3/5: check_env + migrate as one-off containers (stop on failure; old app still running)"
  # Migrations are forward-only: this never down-migrates. If a later step
  # rolls the code back, the schema stays; undo a migration only by
  # restoring the step-1 dump.
  run_remote "$(remote_cd) && $COMPOSE_CMD run --rm backend python manage.py check_env" \
    || die "check_env failed in the target image; stopping (old app still running)"
  run_remote "$(remote_cd) && $COMPOSE_CMD run --rm backend python manage.py migrate --noinput" \
    || die "migrate failed; stopping (old app still running, schema may be partly migrated - restore the step-1 dump to undo)"
}

step4_start() {
  print_step "Step 4/5: start the new app containers (backend frontend sandbox only)"
  run_remote "$(remote_cd) && $COMPOSE_CMD up -d backend frontend sandbox"
}

rollback_to_previous() {
  print_step "Health check failed: rolling back to previous tag $PREVIOUS_TAG"
  pull_tagged_images "$PREVIOUS_TAG"
  write_override "$PREVIOUS_TAG"
  run_remote "$(remote_cd) && $COMPOSE_CMD up -d backend frontend sandbox"
  if wait_healthy; then
    record_tag_file "$PREVIOUS_TAG" "$TARGET_TAG"
    log "Rolled back to $PREVIOUS_TAG. Code only: migrations are forward-only and were NOT undone."
    log "To undo a migration, restore the step-1 dump (DEPLOYMENT.md section 8)."
    return 0
  fi
  log "Rollback to $PREVIOUS_TAG also failed its health check. Read the backend logs and restore the step-1 dump by hand." >&2
  return 1
}

step5_health_and_record() {
  print_step "Step 5/5: health check GET /api/health/ (timeout ${HEALTH_TIMEOUT_SECONDS}s), then record the deployed tag"
  if [ "$DRY_RUN" = "1" ]; then
    wait_healthy
    record_tag_file "$TARGET_TAG" "$PREVIOUS_TAG"
    log "[dry-run] on health failure the previous tag ($PREVIOUS_TAG) would be started again instead"
    return 0
  fi
  if wait_healthy; then
    record_tag_file "$TARGET_TAG" "$PREVIOUS_TAG"
    log "Recorded deployed tag $TARGET_TAG in $TAG_FILE_NAME on the VM (previous: ${PREVIOUS_TAG:-none})."
    return 0
  fi
  if [ -n "$PREVIOUS_TAG" ]; then
    rollback_to_previous || die "deploy failed and rollback failed; see above"
    die "deploy of $TARGET_TAG failed its health check; rolled back to $PREVIOUS_TAG"
  fi
  die "deploy of $TARGET_TAG failed its health check and no previous tag is recorded; leaving the new container up for diagnosis (logs: docker compose logs backend on the VM)"
}

record_tag_file() {
  local current="$1" previous="$2"
  local snippet
  snippet="$(remote_cd) && printf '%s\\n%s\\n' '$current' '$previous' > .deployed-tag.tmp && mv .deployed-tag.tmp .deployed-tag"
  run_remote "$snippet"
}

usage() {
  cat <<'EOF'
Usage: scripts/deploy.sh [--dry-run] [--tag <sha>] [--previous-tag <sha>]
       scripts/deploy.sh --rollback

Deploys the git-sha-tagged images in a fixed order from this dev machine:
  step 0  python manage.py check_env (dev machine; lands via feature/dev-setup)
  step 1  manage.py backup_db in the running backend; print the backup id
  step 2  pull backend/frontend/sandbox tagged with the git sha
  step 3  check_env + migrate as one-off containers (stop on failure)
  step 4  start the new backend/frontend/sandbox containers
  step 5  health-check /api/health/ (timeout), roll back on failure, then
          record the deployed tag in .deployed-tag on the VM

--dry-run        print every command, execute nothing
--tag <sha>      tag to deploy (default: git rev-parse --short HEAD)
--previous-tag   tag to roll back to if the health check fails
                 (default: the deployed tag recorded on the VM)
--rollback       deploy the previous tag recorded on the VM instead of HEAD

Rollback = rerun with the previous tag. Migrations are forward-only: a
rollback never down-migrates; undo a migration only by restoring the dump.

Environment overrides: DEPLOY_HOST, DEPLOY_SSH_KEY, DEPLOY_REMOTE_DIR,
DEPLOY_COMPOSE_FILE, DEPLOY_IMAGE_PREFIX, DEPLOY_HEALTH_TIMEOUT_SECONDS,
DEPLOY_CURRENT_TAG / DEPLOY_PREVIOUS_TAG (dry-run only, for the recorded tags).
EOF
}

main() {
  local requested_tag=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --dry-run) DRY_RUN=1; shift ;;
      --rollback) ROLLBACK=1; shift ;;
      --tag)
        [ $# -ge 2 ] || die "--tag needs a value"
        requested_tag="$2"; shift 2 ;;
      --previous-tag)
        [ $# -ge 2 ] || die "--previous-tag needs a value"
        EXPLICIT_PREVIOUS="$2"; shift 2 ;;
      -h|--help) usage; return 0 ;;
      *) usage >&2; die "unknown argument: $1" ;;
    esac
  done
  if [ "$ROLLBACK" = "1" ] && [ -n "$requested_tag" ]; then
    die "--rollback and --tag together are ambiguous: rollback deploys the recorded previous tag"
  fi

  valid_image_prefix "$IMAGE_PREFIX" || die "DEPLOY_IMAGE_PREFIX is not a valid image prefix: $IMAGE_PREFIX"
  valid_compose_filename "$COMPOSE_BASE_FILE" || die "DEPLOY_COMPOSE_FILE must be a plain .yml filename: $COMPOSE_BASE_FILE"
  if [[ "$REMOTE_DIR" == *'"'* || "$REMOTE_DIR" == *$'\n'* ]]; then
    die "DEPLOY_REMOTE_DIR must not contain a double quote or a newline"
  fi
  [[ "$HEALTH_TIMEOUT_SECONDS" =~ ^[0-9]+$ ]] || die "DEPLOY_HEALTH_TIMEOUT_SECONDS must be a number of seconds"

  # The tag recorded on the VM before this deploy (previous for a rollback).
  if [ "$DRY_RUN" = "1" ]; then
    parse_tag_file "$(printf '%s\n%s\n' "${DEPLOY_CURRENT_TAG:-}" "${DEPLOY_PREVIOUS_TAG:-}")"
  else
    local recorded=""
    recorded="$(run_remote_capture "$(remote_cd) && cat -- $TAG_FILE_NAME 2>/dev/null")" || recorded=""
    parse_tag_file "$recorded"
  fi

  if [ "$ROLLBACK" != "1" ] && [ -z "$requested_tag" ]; then
    requested_tag="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null)" \
      || die "no --tag given and git cannot name HEAD; pass --tag <sha>"
  fi

  resolve_tags "$requested_tag" "$EXPLICIT_PREVIOUS" "$RECORDED_CURRENT" "$RECORDED_PREVIOUS" "$ROLLBACK" \
    || die "cannot resolve tags (target='${requested_tag:-}' previous='${EXPLICIT_PREVIOUS:-$RECORDED_PREVIOUS}'): tags must be git shas, never the floating tag, and a rollback needs a recorded previous tag"

  COMPOSE_CMD="$(compose_cmd)"

  log "Deploy target tag: $TARGET_TAG"
  log "Previous tag (rollback): ${PREVIOUS_TAG:-none recorded}"
  log "VM: $DEPLOY_HOST:$REMOTE_DIR (compose: $COMPOSE_CMD)"
  if [ "$DRY_RUN" = "1" ]; then
    log "[dry-run] nothing will be executed"
  fi

  step0_check_env
  step1_backup
  step2_pull
  step3_migrate
  step4_start
  step5_health_and_record

  log ""
  log "Deployed $TARGET_TAG."
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  main "$@"
fi
