#!/usr/bin/env bash
# The one scrub door: every local agent and wrapper writes its reply to the
# vault's handoff/outbox/, and only this script writes handoff/replies/. Each
# file is scrubbed with the alias table and published under the same name; the
# original is kept in the worker's raw/outbox/. Started by
# local-worker-outbox.path, or by hand: sudo local-worker-scrub-outbox
# Settings: /etc/default/local-worker (see local-worker.env.example)
set -euo pipefail
# shellcheck source=/dev/null
. "${LOCAL_WORKER_ENV:-/etc/default/local-worker}"

: "${VAULT_DIR:?set VAULT_DIR}" "${REPO_DIR:?set REPO_DIR}" "${VAULT_OWNER:?set VAULT_OWNER}"
WORKER_DIR=${WORKER_DIR:-/srv/local-worker}
export SCRUB_DOMAINS=${SCRUB_DOMAINS:-}
[ "$(id -u)" -eq 0 ] || { echo "scrub-outbox: run as root (sudo)" >&2; exit 1; }

outbox="$VAULT_DIR/handoff/outbox"
replies="$VAULT_DIR/handoff/replies"
raw="$WORKER_DIR/raw/outbox"
mkdir -p "$raw"
chmod 700 "$raw"

shopt -s nullglob
for f in "$outbox"/*; do
  name=$(basename "$f")
  [ -f "$f" ] && [ ! -L "$f" ] || { echo "scrub-outbox: skipped $name (not a plain file)" >&2; continue; }
  # The original leaves the vault first, so a bad file is never retried or published raw.
  kept="$raw/$(date -u +%Y%m%dT%H%M%SZ)-$name"
  mv -f "$f" "$kept"
  if ! [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.md$ ]]; then
    echo "scrub-outbox: rejected $name (bad name); kept in $kept" >&2; continue
  fi
  if [ -e "$replies/$name" ]; then
    echo "scrub-outbox: rejected $name (reply exists); kept in $kept" >&2; continue
  fi
  tmp=$(mktemp)
  rc=0
  python3 "$REPO_DIR/agent-context/agent-memory/scripts/scrub-reply.py" "$kept" \
    --aliases "$WORKER_DIR/aliases" >"$tmp" || rc=$?
  if [ $rc -eq 2 ]; then
    echo "scrub-outbox: scrubber error on $name: nothing published; kept in $kept" >&2
  else
    # git drops an empty replies/, so recreate it.
    [ -d "$replies" ] || install -d -o "$VAULT_OWNER" -g "$VAULT_OWNER" "$replies"
    install -o "$VAULT_OWNER" -g "$VAULT_OWNER" -m 644 "$tmp" "$replies/$name"
    echo "scrub-outbox: published $name"
  fi
  rm -f "$tmp"
done
