#!/bin/bash
# Runs one copy of my-logiz and logizlab per test slot in Docker, so several test sessions can
# run at the same time. Run `slot.sh help` for the commands.
set -euo pipefail

STACK_DIR="$(cd "$(dirname "$0")" && pwd)"
LAB_DIR="${TWC_LAB_DIR:-/Users/zack/my-logiz-lab}"
STATE_DIR="${TWC_STATE_DIR:-$LAB_DIR/.test-slots}"
MAX_SLOTS="${TWC_MAX_SLOTS:-3}"
BASE_PG_PORT=55440
PG_IMAGE=pgvector/pgvector:pg17
MYLOGIZ_SERVICES="core-api merchant-app"
LOGIZLAB_SERVICES="logizlab-api logizlab-web mock-carriers"

info() { printf '==> %s %s\n' "$(date +%T)" "$*" >&2; }
ok() { printf ' OK %s %s\n' "$(date +%T)" "$*" >&2; }
warn() { printf ' !! %s %s\n' "$(date +%T)" "$*" >&2; }
fail() {
  printf 'ERROR %s %s\n' "$(date +%T)" "$*" >&2
  exit 1
}

base() { BASE_PG_PORT=$BASE_PG_PORT docker compose -f "$STACK_DIR/compose.base.yml" "$@"; }
base_psql() { base exec -T -e PGOPTIONS='-c client_min_messages=warning' postgres psql -U postgres -v ON_ERROR_STOP=1 -Atq "$@"; }

slot_dir() { echo "$STATE_DIR/s$1"; }
lock_dir() { echo "$STATE_DIR/locks/s$1"; }
dc() {
  local n="$1"
  shift
  docker compose -p "twc-s$n" -f "$STACK_DIR/compose.slot.yml" --env-file "$(slot_dir "$n")/compose.env" "$@"
}

require_docker() {
  docker info >/dev/null 2>&1 || fail "Docker is not running. Open Docker Desktop and try again."
}

require_slot_number() {
  [[ "${1:-}" =~ ^[1-9][0-9]*$ ]] && [ "$1" -le "$MAX_SLOTS" ] || fail "Slot must be a number from 1 to $MAX_SLOTS."
}

require_claimed() {
  [ -d "$(lock_dir "$1")" ] || fail "Slot $1 is not claimed. Run 'slot.sh claim <label>' first."
}

port() {
  local n="$1" app="$2" offset
  case "$app" in
    merchant) offset=0 ;;
    core-api) offset=1 ;;
    logizlab-web) offset=5 ;;
    logizlab-api) offset=10 ;;
    mock) offset=1010 ;;
  esac
  echo $((3000 + 100 * n + offset))
}

start_base() {
  base up -d --wait postgres >/dev/null
}

template_exists() {
  [ "$(base_psql -c "select 1 from pg_database where datname = '$1'")" = 1 ]
}

running_slots() {
  docker ps --format '{{.Label "com.docker.compose.project"}}' | sed -n 's/^twc-s\([0-9]*\)$/\1/p' | sort -u
}

cmd_claim() {
  local label="${1:-}" n
  [ -n "$label" ] || fail "Usage: slot.sh claim <label, for example MLZ-4158>"
  mkdir -p "$STATE_DIR/locks"
  for n in $(seq 1 "$MAX_SLOTS"); do
    if mkdir "$(lock_dir "$n")" 2>/dev/null; then
      printf '%s\n%s\n' "$label" "$(date '+%Y-%m-%d %H:%M')" >"$(lock_dir "$n")/owner"
      ok "Claimed slot $n for $label"
      echo "$n"
      return 0
    fi
  done
  cmd_status >&2
  fail "All $MAX_SLOTS slots are taken. Release one with 'slot.sh down <n>' if its test is finished."
}

cmd_status() {
  local n running owner
  running=" $(running_slots | tr '\n' ' ') "
  for n in $(seq 1 "$MAX_SLOTS"); do
    if [ -d "$(lock_dir "$n")" ]; then
      owner="$(tr '\n' ' ' <"$(lock_dir "$n")/owner" 2>/dev/null || echo '?')"
      if [[ "$running" == *" $n "* ]]; then
        echo "slot $n: $owner(running)"
      else
        echo "slot $n: $owner(claimed, not running)"
      fi
    else
      echo "slot $n: free"
    fi
  done
}

cmd_urls() {
  local n="$1"
  require_slot_number "$n"
  cat <<EOF
merchant-app  http://localhost:$(port "$n" merchant)
core-api      http://localhost:$(port "$n" core-api)/swagger
logizlab-web  http://localhost:$(port "$n" logizlab-web)
logizlab-api  http://localhost:$(port "$n" logizlab-api)/api/swagger
mock-carriers http://localhost:$(port "$n" mock)
EOF
}

# NEXT_PUBLIC_* are baked in at build time and PORT belongs to the slot, so both are left out.
# Other localhost URLs point at services on the Mac (floci, medusa, jaeger), which a
# container reaches through host.docker.internal.
write_app_env() {
  local source="$1" target="$2"
  [ -f "$source" ] || fail "$source is missing. Copy the .env files from the main checkout into the worktree first."
  sed -E '/^[[:space:]]*(#|$)/d; /^(PORT|NEXT_PUBLIC_[A-Z0-9_]*)=/d; s#(://|@)(localhost|127\.0\.0\.1)([:/]|$)#\1host.docker.internal\3#g' \
    "$source" >"$target"
  chmod 600 "$target"
}

env_value() {
  grep -E "^$2=" "$1" 2>/dev/null | tail -1 | cut -d= -f2- | sed -E 's/[[:space:]]+#.*$//; s/^["'\'']|["'\'']$//g' || true
}

write_slot_env() {
  local n="$1" mylogiz_dir="$2" logizlab_dir="$3" dir
  dir="$(slot_dir "$n")"
  mkdir -p "$dir"
  chmod 700 "$dir"
  : >"$dir/core-api.env"
  : >"$dir/merchant-app.env"
  : >"$dir/logizlab-api.env"
  : >"$dir/logizlab-web.env"
  if [ -n "$mylogiz_dir" ]; then
    write_app_env "$mylogiz_dir/apps/core-api/.env" "$dir/core-api.env"
    write_app_env "$mylogiz_dir/apps/merchant-app/.env" "$dir/merchant-app.env"
  fi
  if [ -n "$logizlab_dir" ]; then
    write_app_env "$logizlab_dir/apps/api/.env" "$dir/logizlab-api.env"
    write_app_env "$logizlab_dir/apps/web/.env" "$dir/logizlab-web.env"
  fi
  local merchant_env="${mylogiz_dir:+$mylogiz_dir/apps/merchant-app/.env}"
  cat >"$dir/compose.env" <<EOF
SLOT_DIR=$dir
MYLOGIZ_DIR=$mylogiz_dir
LOGIZLAB_DIR=$logizlab_dir
MYLOGIZ_DB=mylogiz_s$n
LOGIZLAB_DB=logizlab_s$n
BASE_PG_PORT=$BASE_PG_PORT
MERCHANT_PORT=$(port "$n" merchant)
CORE_API_PORT=$(port "$n" core-api)
LOGIZLAB_WEB_PORT=$(port "$n" logizlab-web)
LOGIZLAB_API_PORT=$(port "$n" logizlab-api)
MOCK_PORT=$(port "$n" mock)
MERCHANT_APP__NEXT_PUBLIC_MASTRA_API_URL=$(env_value "$merchant_env" NEXT_PUBLIC_MASTRA_API_URL)
MERCHANT_APP__AWS_S3_ENDPOINT=$(env_value "$merchant_env" AWS_S3_ENDPOINT)
MERCHANT_APP__MEDUSA_AWS_S3_ENDPOINT=$(env_value "$merchant_env" MEDUSA_AWS_S3_ENDPOINT)
EOF
}

# Docker publishes on 127.0.0.1 only, so another server on *:PORT still gets the browser's
# localhost calls that resolve to ::1.
check_ports() {
  local n="$1" app p users busy=0
  for app in merchant core-api logizlab-web logizlab-api mock; do
    p="$(port "$n" "$app")"
    users="$(lsof -nP -iTCP:"$p" -sTCP:LISTEN -Fc 2>/dev/null | sed -n 's/^c//p' | grep -v '^com\.docke' | sort -u | tr '\n' ' ' || true)"
    if [ -n "$users" ]; then
      warn "Port $p is used by: $users"
      busy=1
    fi
  done
  [ "$busy" = 0 ] || fail "Stop the programs above, then try again."
}

copy_database() {
  local template="$1" target="$2"
  template_exists "$template" || fail "Template database $template is missing. Run 'slot.sh base-refresh' first."
  base_psql -c "drop database if exists $target with (force)"
  base_psql -c "create database $target template $template strategy file_copy"
  base_psql -c "alter database $target allow_connections true"
}

point_webhooks_at_slot() {
  local db="$1" core_api_url="$2"
  base_psql -d "$db" <<SQL
update api_keys
set webhook_url = regexp_replace(webhook_url, '^\s*https?://[^/]+', '$core_api_url'),
    webhook_pickup_url = regexp_replace(webhook_pickup_url, '^\s*https?://[^/]+', '$core_api_url')
where webhook_url is not null or webhook_pickup_url is not null;
update webhook_deliveries
set target_url = regexp_replace(target_url, '^\s*https?://[^/]+', '$core_api_url')
where target_url is not null;
SQL
}

# One slot builds at a time. Measured on a 48 GB Docker VM: one slot's images built together
# peak at about 19 GB, mostly core-api's tsc; three slots at once used up all memory and swap.
with_build_lock() {
  local lock="$STATE_DIR/build.lock" waited=0
  mkdir -p "$STATE_DIR"
  until mkdir "$lock" 2>/dev/null; do
    if ! kill -0 "$(cat "$lock/pid" 2>/dev/null || echo 0)" 2>/dev/null; then
      rm -rf "$lock"
      continue
    fi
    [ $((waited % 60)) = 0 ] && info "Waiting for another slot to finish building"
    sleep 5
    waited=$((waited + 5))
  done
  echo $$ >"$lock/pid"
  trap 'rm -rf "$STATE_DIR/build.lock"' EXIT
  "$@"
  rm -rf "$lock"
  trap - EXIT
}

build_services() {
  local n="$1"
  shift
  info "Building $* in parallel (several minutes for a new commit)"
  dc "$n" build "$@" || fail "Build failed. Exit code 137 means Docker ran out of memory."
  ok "Images built"
}

wait_for() {
  local name="$1" url="$2" seconds=0
  while ! curl -s -o /dev/null --max-time 2 "$url"; do
    seconds=$((seconds + 3))
    [ "$seconds" -lt 300 ] || {
      warn "$name does not answer at $url"
      return 1
    }
    sleep 3
  done
  ok "$name  $url"
}

wait_for_services() {
  local n="$1" service failed=0
  shift
  for service in "$@"; do
    case "$service" in
      core-api) wait_for core-api "http://localhost:$(port "$n" core-api)/swagger" || failed=1 ;;
      merchant-app) wait_for merchant-app "http://localhost:$(port "$n" merchant)" || failed=1 ;;
      logizlab-api) wait_for logizlab-api "http://localhost:$(port "$n" logizlab-api)/api/swagger" || failed=1 ;;
      logizlab-web) wait_for logizlab-web "http://localhost:$(port "$n" logizlab-web)" || failed=1 ;;
      mock-carriers) wait_for mock-carriers "http://localhost:$(port "$n" mock)" || failed=1 ;;
    esac
  done
  [ "$failed" = 0 ] || fail "Some apps did not start. Read 'slot.sh logs $n <service>'."
}

cmd_up() {
  local n="${1:-}" mylogiz_dir="" logizlab_dir="" services=() started=$SECONDS
  require_slot_number "$n"
  shift
  while [ $# -gt 0 ]; do
    case "$1" in
      --mylogiz) mylogiz_dir="$(cd "$2" && pwd)"; shift 2 ;;
      --logizlab) logizlab_dir="$(cd "$2" && pwd)"; shift 2 ;;
      -*) fail "Unknown option $1" ;;
      *) services+=("$1"); shift ;;
    esac
  done
  [ -n "$mylogiz_dir$logizlab_dir" ] || fail "Give --mylogiz <dir>, --logizlab <dir> or both."
  if [ ${#services[@]} = 0 ]; then
    [ -z "$mylogiz_dir" ] || services+=($MYLOGIZ_SERVICES)
    [ -z "$logizlab_dir" ] || services+=($LOGIZLAB_SERVICES)
  fi
  local service
  for service in "${services[@]}"; do
    case " $MYLOGIZ_SERVICES " in *" $service "*) [ -n "$mylogiz_dir" ] || fail "$service needs --mylogiz." ;; esac
    case " $LOGIZLAB_SERVICES " in *" $service "*) [ -n "$logizlab_dir" ] || fail "$service needs --logizlab." ;; esac
  done
  if [[ " ${services[*]} " == *" mock-carriers "* ]] && [ ! -d "$logizlab_dir/tools/mock-carriers" ]; then
    warn "This logizlab commit has no tools/mock-carriers, so it does not start. Carrier tracking calls fail."
    services=($(printf '%s\n' "${services[@]}" | grep -vx mock-carriers))
  fi

  require_docker
  require_claimed "$n"
  write_slot_env "$n" "$mylogiz_dir" "$logizlab_dir"
  dc "$n" down --remove-orphans >/dev/null 2>&1 || true
  check_ports "$n"
  start_base

  local migrations=()
  if [ -n "$mylogiz_dir" ]; then
    copy_database mylogiz "mylogiz_s$n"
    migrations+=(mylogiz-migrate)
  fi
  if [ -n "$logizlab_dir" ]; then
    copy_database logizlab "logizlab_s$n"
    point_webhooks_at_slot "logizlab_s$n" "http://localhost:$(port "$n" core-api)"
    migrations+=(logizlab-migrate)
  fi
  ok "Databases copied from the templates"

  with_build_lock build_services "$n" "${migrations[@]}" "${services[@]}"
  dc "$n" up -d net db-proxy redis
  for service in "${migrations[@]}"; do
    info "Running $service"
    dc "$n" run --rm --no-deps "$service" || fail "$service failed."
  done
  dc "$n" up -d --no-build "${services[@]}"
  wait_for_services "$n" "${services[@]}"
  ok "Slot $n is up after $(((SECONDS - started) / 60))m $(((SECONDS - started) % 60))s"
}

cmd_restart() {
  local n="${1:-}"
  require_slot_number "$n"
  shift || true
  [ $# -gt 0 ] || fail "Usage: slot.sh restart <n> <service ...>"
  require_claimed "$n"
  [ -f "$(slot_dir "$n")/compose.env" ] || fail "Slot $n has not been started. Run 'slot.sh up' first."
  info "Recreating $* in slot $n (re-reading env files)"
  dc "$n" up -d --no-build --force-recreate "$@"
  wait_for_services "$n" "$@"
}

cmd_down() {
  local n="${1:-}" db
  require_slot_number "$n"
  require_docker
  if [ -f "$(slot_dir "$n")/compose.env" ]; then
    dc "$n" down --volumes --remove-orphans
  fi
  if base ps --status running -q postgres 2>/dev/null | grep -q .; then
    for db in "mylogiz_s$n" "logizlab_s$n"; do base_psql -c "drop database if exists $db with (force)"; done
  fi
  rm -rf "$(slot_dir "$n")" "$(lock_dir "$n")"
  ok "Slot $n stopped and released"
}

# Images of a free slot are rebuilt from the build cache on its next `up`, so removing them
# costs only the image export there. Build cache unused for a week goes for every project.
cmd_prune() {
  require_docker
  local n running images
  running=" $(running_slots | tr '\n' ' ') "
  for n in $(seq 1 "$MAX_SLOTS"); do
    if [ -d "$(lock_dir "$n")" ] || [[ "$running" == *" $n "* ]]; then
      info "Slot $n is in use, keeping its images"
      continue
    fi
    images="$(docker images --format '{{.Repository}}:{{.Tag}}' | grep -E "^twc-s$n-" || true)"
    [ -z "$images" ] || docker image rm $images >/dev/null
    ok "Slot $n images removed"
  done
  docker builder prune -f --filter until=168h >/dev/null
  ok "Build cache older than 7 days removed"
  docker system df >&2
}

cmd_logs() {
  local n="${1:-}"
  require_slot_number "$n"
  shift
  dc "$n" logs --tail=200 "$@"
}

cmd_sql() {
  local n="${1:-}" db="${2:-}" query="${3:-}"
  require_slot_number "$n"
  case "$db" in mylogiz | logizlab) ;; *) fail "Usage: slot.sh sql <n> mylogiz|logizlab '<SELECT ...>'" ;; esac
  [ -n "$query" ] || fail "Give a query."
  base exec -T -e PGOPTIONS='-c default_transaction_read_only=on' postgres \
    psql -U postgres -d "${db}_s$n" -v ON_ERROR_STOP=1 -P pager=off -c "$query"
}

# The source URLs come from the main checkouts' .env files, which point at the local Postgres.
cmd_base_refresh() {
  require_docker
  local running
  running="$(running_slots | tr '\n' ' ')"
  [ -z "$running" ] || fail "Slots $running are running. Stop them with 'slot.sh down <n>' first."
  start_base
  refresh_template mylogiz "$LAB_DIR/my-logiz/apps/core-api/.env"
  refresh_template logizlab "$LAB_DIR/logizlab/apps/api/.env"
}

refresh_template() {
  local template="$1" env_file="$2" source_url
  source_url="$(env_value "$env_file" DATABASE_URL | sed -E 's#@(localhost|127\.0\.0\.1)([:/])#@host.docker.internal\2#')"
  [ -n "$source_url" ] || fail "No DATABASE_URL in $env_file"
  [[ "$source_url" == *@host.docker.internal[:/]* ]] || fail "DATABASE_URL in $env_file is not a local database. Refusing to copy it."
  info "$template: copying the local database (this can take several minutes)"
  base exec -T -e SOURCE_URL="$source_url" postgres sh -c "
    set -e
    pg_dump --format=custom --no-owner --no-privileges --file=/tmp/$template.dump \"\$SOURCE_URL\"
    dropdb -U postgres --if-exists --force ${template}_new
    createdb -U postgres ${template}_new
    pg_restore -U postgres --no-owner --no-privileges --jobs=4 --exit-on-error -d ${template}_new /tmp/$template.dump
    rm -f /tmp/$template.dump
  " || fail "$template: copy failed (see above)."
  base_psql -c "drop database if exists $template with (force)"
  base_psql -c "alter database ${template}_new rename to $template"
  base_psql -c "alter database $template allow_connections false"
  ok "$template refreshed"
}

usage() {
  cat <<'EOF'
Usage: slot.sh <command>

  base-refresh             Copy the local my-logiz and logizlab databases into the templates
  claim <label>            Take a free slot; prints its number
  up <n> [--mylogiz <dir>] [--logizlab <dir>] [service ...]
                           Copy the databases, build and start the slot. Services default to
                           every app of the repos given: core-api merchant-app logizlab-api
                           logizlab-web mock-carriers
  restart <n> <service ...>
                           Recreate the named service(s) with the slot's current env files
  urls <n>                 Print the slot's URLs
  logs <n> [service ...]   Print the last 200 log lines
  sql <n> mylogiz|logizlab '<query>'
                           Run a read-only query on the slot's database
  status                   Show which slots are taken
  prune                    Remove the images of free slots and build cache unused for 7 days
  down <n>                 Stop the slot, drop its databases and release it
EOF
}

main() {
  local command="${1:-help}"
  shift || true
  case "$command" in
    base-refresh) cmd_base_refresh ;;
    claim) cmd_claim "$@" ;;
    up) cmd_up "$@" ;;
    urls) cmd_urls "$@" ;;
    restart) cmd_restart "$@" ;;
    logs) cmd_logs "$@" ;;
    sql) cmd_sql "$@" ;;
    status) cmd_status ;;
    prune) cmd_prune ;;
    down) cmd_down "$@" ;;
    help | -h | --help) usage ;;
    *) usage; exit 1 ;;
  esac
}

main "$@"
