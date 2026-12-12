#!/usr/bin/env bash
# Follow an Obsidian event stream and print one line each time inbox/pi.md changes.
# Meant for Claude Code's Monitor tool: each printed line wakes the agent, which then
# reads inbox/pi.md through the obsidian MCP and answers any open questions in it.
#
# Usage: watch-pi-asks.sh <signed-listener-url>
# Get the URL from the obsidian MCP: events_get_listener_url with emitter "vault",
# event "modify", filter {"==": [{"var": "path"}, "inbox/pi.md"]}.
# The URL needs no API key. It expires (ttlSeconds), so re-arm with a fresh one.

set -uo pipefail

url="${1:?usage: watch-pi-asks.sh <signed-listener-url>}"

curl -sSN --fail "$url" 2>&1 \
  | while IFS= read -r line; do
      case "$line" in
        data:*)
          path=$(jq -r '.path // "?"' <<<"${line#data:}" 2>/dev/null || echo "?")
          echo "CHANGED $path at $(date +%H:%M:%S): read it and answer any open questions"
          ;;
        curl:*)
          echo "STREAM ERROR: $line"
          ;;
      esac
    done

echo "STREAM ENDED (curl exit ${PIPESTATUS[0]}): get a new listener URL and re-arm"
