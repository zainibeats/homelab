#!/usr/bin/env bash
# Watch the agent-memory vault clone on disk and print one line when
# handoff/local-to-cloud.md changes. For a Claude Code session that runs on the
# same host as the local agent (e.g. Hermes on ai-box) and mounts the vault
# clone: no Obsidian, no signed URL, no expiry. Each printed line wakes the agent
# (Claude Code's Monitor tool), which then reads the file, answers open asks (as
# `re ask#YYYYMMDD-N` lines in handoff/cloud-to-local.md) and deletes the
# answered asks.
#
# It watches the handoff/ directory, not the file, because git and most editors
# replace a file by writing a temp file and renaming it, which a watch on the
# file itself would lose. Writes from any source count: the local agent, the
# sync timer's `git pull`, or this agent's own deletes (a self-wake with
# nothing open means do nothing).
#
# A burst of events is debounced: one CHANGED line is printed once the
# directory has been quiet for QUIET seconds (env, a positive number; default
# and fallback 3).
#
# Usage: watch-handoff-inotify.sh [vault-dir] [file]
#   vault-dir: the vault clone; default: the repo's agent-memory symlink
#   file:      file name under handoff/ to watch; default local-to-cloud.md
# Needs inotifywait (Debian/Ubuntu package inotify-tools).

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
vault="${1:-$script_dir/../../../agent-memory}"
want="${2:-local-to-cloud.md}"
quiet="${QUIET:-3}"
# QUIET must be a positive number (integer or decimal); anything else means 3.
if ! [[ "$quiet" =~ ^([0-9]+\.?[0-9]*|\.[0-9]+)$ ]] || ! [[ "$quiet" =~ [1-9] ]]; then
  quiet=3
fi

if ! command -v inotifywait >/dev/null 2>&1; then
  echo "WATCH ERROR: inotifywait not found (install inotify-tools)"
  exit 1
fi
dir="$(realpath -e "$vault/handoff" 2>/dev/null)" || {
  echo "WATCH ERROR: no handoff/ directory under $vault (is the vault clone mounted?)"
  exit 1
}

# close_write: written in place; moved_to: renamed into place; delete: removed
# (a later create and close_write report the new copy).
inotifywait -m -q -e close_write,moved_to,delete --format '%f' "$dir" 2>&1 \
  | {
      pending=""
      changed() {
        echo "CHANGED handoff/$want at $(date +%H:%M:%S): read it, answer open asks, then delete answered asks"
        pending=""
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
          # EOF: inotifywait exited. Flush a pending change, then leave.
          [[ "$line" == "$want" ]] && pending=1
          [[ -n "$pending" ]] && changed
          break
        fi
        # Handoff file names have no spaces; inotifywait's own messages do.
        case "$line" in
          "$want") pending=1 ;;
          *" "*) echo "WATCH ERROR: $line" ;;
        esac
      done
    }

echo "WATCH ENDED (inotifywait exit ${PIPESTATUS[0]}): re-arm the Monitor"
