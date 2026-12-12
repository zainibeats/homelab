#!/usr/bin/env bash
# Follow an Obsidian event stream and print one line when handoff/local-to-cloud.md
# changes. Meant for Claude Code's Monitor tool: each printed line wakes the agent,
# which then reads the file through the obsidian MCP, answers open asks (as
# `re ask#N` lines in handoff/cloud-to-local.md) and deletes the answered asks.
#
# A burst of events is debounced: one CHANGED line is printed once the stream has
# been quiet for QUIET seconds (env, default 3). The agent's own deletes of answered
# asks also fire a wake. That's expected: if nothing is open, do nothing.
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

curl -sSN --fail "$url" 2>&1 \
  | {
      pending=""
      while :; do
        if [[ -n "$pending" ]]; then
          IFS= read -r -t "$quiet" line
        else
          IFS= read -r line
        fi
        rc=$?
        if (( rc > 128 )); then
          # Quiet for QUIET seconds after a matching event: emit one line.
          echo "CHANGED $pending at $(date +%H:%M:%S): read it, answer open asks, then delete answered asks"
          pending=""
          continue
        elif (( rc != 0 )); then
          # EOF: flush a pending change before leaving.
          if [[ -n "$pending" ]]; then
            echo "CHANGED $pending at $(date +%H:%M:%S): read it, answer open asks, then delete answered asks"
          fi
          break
        fi
        case "$line" in
          data:*)
            path=$(jq -r '.path // empty' <<<"${line#data:}" 2>/dev/null)
            [[ "$path" == "$want" ]] && pending="$path"
            ;;
          curl:*)
            echo "STREAM ERROR: $line"
            ;;
        esac
      done
    }

echo "STREAM ENDED (curl exit ${PIPESTATUS[0]}): get a new listener URL and re-arm"
