#!/bin/bash
# Starts the Playwright MCP with a browser profile that no other session is using. Chromium
# locks a profile to one process, so sessions that share one profile cannot open a browser.
# Each profile keeps its own sign-ins between runs.
set -euo pipefail

LAB_DIR="${TWC_LAB_DIR:-${CLAUDE_PROJECT_DIR:-$PWD}}"
MAX_PROFILES="${TWC_MAX_PROFILES:-8}"
OUTPUT_DIR="${TWC_OUTPUT_DIR:-$LAB_DIR/test-evidence/_playwright}"

profile_path() {
  if [ "$1" = 1 ]; then echo "$LAB_DIR/.playwright-profile"; else echo "$LAB_DIR/.playwright-profile-$1"; fi
}

pid_alive() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }

chromium_holds() {
  local target
  target="$(readlink "$1/SingletonLock" 2>/dev/null || true)"
  pid_alive "${target##*-}"
}

claim() {
  local profile="$1" claim_link="$1.claim"
  if ! ln -s "$$" "$claim_link" 2>/dev/null; then
    pid_alive "$(readlink "$claim_link" 2>/dev/null || true)" && return 1
    rm -f "$claim_link"
    ln -s "$$" "$claim_link" 2>/dev/null || return 1
  fi
  if chromium_holds "$profile"; then
    rm -f "$claim_link"
    return 1
  fi
}

playwright_mcp() {
  exec npx @playwright/mcp@0.0.82 --caps=devtools --viewport-size 1600x900 \
    --output-dir "$OUTPUT_DIR" "$@"
}

# Extra servers for parallel lanes use --isolated: no profile claim, so every session
# gets its own browser context without taking a profile from the shared pool.
if [ "${1:-}" = "--isolated" ]; then
  shift
  playwright_mcp --isolated "$@"
fi

for n in $(seq 1 "$MAX_PROFILES"); do
  profile="$(profile_path "$n")"
  if claim "$profile"; then
    mkdir -p "$profile"
    playwright_mcp --user-data-dir "$profile" "$@"
  fi
done

# Every session starts this MCP, so all profiles can be taken. A temporary profile still
# gives a working browser; only its sign-ins are lost when the session ends.
playwright_mcp --isolated "$@"
