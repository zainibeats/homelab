#!/usr/bin/env bash
# Auto-sync the agent-memory vault repo at ~/repos/agent-memory: commit any local
# changes, pull with rebase, push. Run by systemd (agent-memory-sync.timer, 15 min).
# Rules per active/agent-memory-git.md step 6: commit only if there are changes;
# subject-only message; on rebase conflict abort it, log, exit non-zero — never
# loop and never force-push.
set -euo pipefail

repo="$HOME/repos/agent-memory"
log="${XDG_STATE_HOME:-$HOME/.local/state}/agent-memory-sync.log"

logline() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" >>"$log"; }

# Guard against concurrent runs (timer firing while a manual run is in flight:
# two pulls raced on FETCH_HEAD and failed with "Cannot rebase onto multiple branches").
lockfile="${XDG_RUNTIME_DIR:-/tmp}/agent-memory-sync.lock"
exec 9>"$lockfile"
if ! flock -n 9; then
  logline "SKIP: another sync run already in progress"
  exit 0
fi

cd "$repo" || { logline "ERROR: cannot cd to $repo"; exit 1; }
export GIT_TERMINAL_PROMPT=0

git add -A
if git diff --cached --quiet; then
  : # nothing to commit
else
  stamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if ! git commit -q -m "chore(memory): auto-sync $stamp"; then
    logline "ERROR: commit failed"
    exit 1
  fi
fi

if ! git pull --rebase origin main >>"$log" 2>&1; then
  git rebase --abort 2>/dev/null || true
  logline "ERROR: pull --rebase failed; rebase aborted, manual intervention needed"
  exit 1
fi

if ! git push origin main >>"$log" 2>&1; then
  logline "ERROR: push failed"
  exit 1
fi