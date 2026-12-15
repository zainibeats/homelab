#!/usr/bin/env bash
# Follow an Obsidian event stream and print one line when a local agent's reply
# lands in handoff/replies/. Meant for Claude Code's Monitor tool: each printed line
# wakes the agent, which then reads the reply through the obsidian MCP, records the
# result and deletes the brief and the reply (vault AGENTS.md, Briefs and replies).
#
# A burst of events is debounced: one CHANGED line is printed once the stream has
# been quiet for QUIET seconds (env, a positive number; default and fallback 3).
#
# Usage: watch-local-to-cloud.sh <signed-listener-url> [path]
#   path: vault path to watch, default handoff/replies/. A path ending in / matches
#   every event under it; any other path must equal the event's .path.
# Get the URL from the obsidian MCP: events_get_listener_url with emitter
# "metadataCache", event "changed" (it fires when a file is created and when it's
# modified), filter {"glob": ["handoff/replies/*", {"var": "path"}]}.
# The URL needs no API key. It expires (ttlSeconds), so re-arm with a fresh one.

set -uo pipefail

url="${1:?usage: watch-local-to-cloud.sh <signed-listener-url> [path]}"
want="${2:-handoff/replies/}"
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
        echo "CHANGED $pending at $(date +%H:%M:%S): read the reply, record it, then delete the brief and the reply"
        pending=""
      }
      handle() {
        case "$1" in
          data:*)
            path=$(jq -r '.path // empty' <<<"${1#data:}" 2>/dev/null)
            if [[ "$want" == */ ]]; then
              [[ -n "$path" && "$path" == "$want"* ]] && pending="$path"
            else
              [[ "$path" == "$want" ]] && pending="$path"
            fi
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
