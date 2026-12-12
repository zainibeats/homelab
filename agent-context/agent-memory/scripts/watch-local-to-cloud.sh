#!/usr/bin/env bash
# Follow an Obsidian event stream and print one line when handoff/local-to-cloud.md
# changes. Meant for Claude Code's Monitor tool: each printed line wakes the agent,
# which then reads the file through the obsidian MCP, answers open asks (as
# `re ask#YYYYMMDD-N` lines in handoff/cloud-to-local.md) and deletes the answered asks.
#
# A burst of events is debounced: one CHANGED line is printed once the stream has
# been quiet for QUIET seconds (env, a positive number; default and fallback 3).
# The agent's own deletes of answered asks also fire a wake. That's expected: if
# nothing is open, do nothing.
#
# Usage: watch-local-to-cloud.sh <signed-listener-url> [path]
#   path: vault path to watch, default handoff/local-to-cloud.md. Only events whose
#   .path equals it count.
# Get the URL from the obsidian MCP: events_get_listener_url with emitter "vault",
# event "modify", filter {"==": [{"var": "path"}, "handoff/local-to-cloud.md"]}.
# The URL needs no API key. It expires (ttlSeconds), so re-arm with a fresh one.

set -uo pipefail

url="${1:?usage: watch-local-to-cloud.sh <signed-listener-url> [path]}"
want="${2:-handoff/local-to-cloud.md}"
quiet="${QUIET:-3}"
# QUIET must be a positive number (integer or decimal); anything else means 3.
if ! [[ "$quiet" =~ ^([0-9]+\.?[0-9]*|\.[0-9]+)$ ]] || ! [[ "$quiet" =~ [1-9] ]]; then
  quiet=3
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "STREAM ERROR: jq not found"
  exit 1
fi

curl -sSN --fail "$url" 2>&1 \
  | {
      pending=""
      changed() {
        echo "CHANGED $pending at $(date +%H:%M:%S): read it, answer open asks, then delete answered asks"
        pending=""
      }
      handle() {
        case "$1" in
          data:*)
            path=$(jq -r '.path // empty' <<<"${1#data:}" 2>/dev/null)
            [[ "$path" == "$want" ]] && pending="$path"
            ;;
          curl:*)
            echo "STREAM ERROR: $1"
            ;;
        esac
      }
      while :; do
        line=""
        if [[ -n "$pending" ]]; then
          IFS= read -r -t "$quiet" line
        else
          IFS= read -r line
        fi
        rc=$?
        if (( rc > 128 )); then
          # Quiet for QUIET seconds after a matching event: emit one line.
          changed
          continue
        elif (( rc != 0 )); then
          # EOF: handle a partial final line, flush a pending change, leave.
          [[ -n "$line" ]] && handle "$line"
          [[ -n "$pending" ]] && changed
          break
        fi
        handle "$line"
      done
    }

echo "STREAM ENDED (curl exit ${PIPESTATUS[0]}): get a new listener URL and re-arm"
