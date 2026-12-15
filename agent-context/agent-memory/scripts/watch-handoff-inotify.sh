#!/usr/bin/env bash
# Watch the agent-memory vault clone on disk and print one line when a local
# agent's reply lands in handoff/replies/. For a Claude Code session that runs on
# the same host as the local agent (e.g. ai-box) and mounts the vault clone: no
# Obsidian, no signed URL, no expiry. Each printed line wakes the agent (Claude
# Code's Monitor tool), which then reads the reply, records the result and deletes
# the brief and the reply (vault AGENTS.md, Briefs and replies).
#
# It watches handoff/ recursively, not one file, because git and most editors
# replace a file by writing a temp file and renaming it, and because git removes
# replies/ when its last file goes and recreates it with the next one. Deletes
# don't wake it, so Claude Code's own cleanup stays quiet.
#
# A burst of events is debounced: one CHANGED line is printed once the
# directory has been quiet for QUIET seconds (env, a positive number; default
# and fallback 3).
#
# Usage: watch-handoff-inotify.sh [vault-dir] [subdir]
#   vault-dir: the vault clone; default: the repo's agent-memory symlink
#   subdir:    folder under handoff/ whose files count; default replies
# Needs inotifywait (Debian/Ubuntu package inotify-tools).

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
vault="${1:-$script_dir/../../../agent-memory}"
want="${2:-replies}"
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

# close_write: written in place; moved_to: renamed into place; create: also
# reports replies/ itself coming back (git pull), since a file written in the
# same instant can land before -r has added the new directory's watch.
inotifywait -m -r -q -e close_write,moved_to,create --format '%w%f' "$dir" 2>&1 \
  | {
      pending=""
      changed() {
        echo "CHANGED handoff/${pending#"$dir"/} at $(date +%H:%M:%S): read the reply, record it, then delete the brief and the reply"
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
          [[ "$line" == "$dir/$want" || "$line" == "$dir/$want/"* ]] && pending="$line"
          [[ -n "$pending" ]] && changed
          break
        fi
        # Reply paths have no spaces; inotifywait's own messages do.
        case "$line" in
          *" "*) echo "WATCH ERROR: $line" ;;
          "$dir/$want" | "$dir/$want/"*) pending="$line" ;;
        esac
      done
    }

echo "WATCH ENDED (inotifywait exit ${PIPESTATUS[0]}): re-arm the Monitor"
