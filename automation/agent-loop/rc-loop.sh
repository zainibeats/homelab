#!/usr/bin/env bash
# Keep a Claude Code Remote Control server running in the supervisor container.
# Installed to /home/agent/bin/rc-loop.sh and started in tmux by agent-rc.service.
set -euo pipefail
IFS=$'\n\t'

# CONFIG
RC_NAME="${RC_NAME:-homelab-agent}"
RC_CAPACITY="${RC_CAPACITY:-2}"
RC_SETTINGS="${RC_SETTINGS:-/home/agent/rc-settings.json}"
RC_RETRY_SECONDS="${RC_RETRY_SECONDS:-30}"

cd "${REPO_DIR:?set REPO_DIR to the repo clone path}"
[[ -f "$RC_SETTINGS" ]] || { echo "rc-loop: missing $RC_SETTINGS" >&2; exit 1; }

while true; do
  # --settings must come after remote-control, or the server refuses to start.
  claude remote-control --name "$RC_NAME" --spawn worktree \
    --capacity "$RC_CAPACITY" --settings "$RC_SETTINGS" || true
  echo "rc-loop: server exited, restarting in ${RC_RETRY_SECONDS}s" >&2
  sleep "$RC_RETRY_SECONDS"
done
