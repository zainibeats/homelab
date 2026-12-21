#!/usr/bin/env bash
# Runs one agent-memory brief through the local worker container, then scrubs
# pi's reply before anything reaches the vault.
# Usage: sudo local-worker-run-brief <ID>     (ID is YYYYMMDD-N)
# Settings: /etc/default/local-worker (see local-worker.env.example)
set -euo pipefail
# shellcheck source=/dev/null
. "${LOCAL_WORKER_ENV:-/etc/default/local-worker}"

: "${STACK_DIR:?set STACK_DIR}" "${VAULT_DIR:?set VAULT_DIR}" "${REPO_DIR:?set REPO_DIR}" "${VAULT_OWNER:?set VAULT_OWNER}"
WORKER_DIR=${WORKER_DIR:-/srv/local-worker}
TIMEOUT=${TIMEOUT:-30m}
export SCRUB_DOMAINS=${SCRUB_DOMAINS:-}

fail() { echo "run-brief: $*" >&2; exit 1; }

id=${1:-}
[[ $id =~ ^[0-9]{8}-[0-9]+$ ]] || fail "usage: $0 <YYYYMMDD-N>"
[ "$(id -u)" -eq 0 ] || fail "run as root (sudo)"
brief="$VAULT_DIR/handoff/briefs/$id.md"
reply="$VAULT_DIR/handoff/replies/$id-local-worker.md"
out="$WORKER_DIR/out/$id.md"
[ -f "$brief" ] || fail "no brief $brief"
[ ! -e "$WORKER_DIR/state/$id" ] || fail "brief $id already ran (remove $WORKER_DIR/state/$id to rerun)"
[ ! -e "$reply" ] || fail "reply $reply already exists"

# One brief at a time. Hermes shares the GPU too, and this lock can't see it.
exec 9>/run/local-worker.lock
# LOCK_WAIT=1 (set by run-briefs.sh) waits for the running brief or job instead.
if ! flock -n 9; then
  [ "${LOCK_WAIT:-0}" = 1 ] || fail "another brief is running"
  flock 9
fi

rm -f "$out"
started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
prompt="Do /briefs/$id.md. The vault isn't mounted: write your reply to /out/$id.md, not to the path the brief names. Use the reply sections Findings, Not done and Escalated, and no frontmatter."
# pi reads stdin when it is not a terminal: close it, or a run started from a shell waits forever.
set +e
timeout "$TIMEOUT" docker compose --project-directory "$STACK_DIR" run --rm -T --name "local-worker-$id" \
  local-worker -p "$prompt" </dev/null >"$WORKER_DIR/raw/$id.log" 2>&1
rc=$?
set -e
# timeout stops the compose client, not the container.
[ $rc -ne 124 ] || docker rm -f "local-worker-$id" >/dev/null 2>&1 || true
finished=$(date -u +%Y-%m-%dT%H:%M:%SZ)
touch "$WORKER_DIR/state/$id"

case $rc in
  0) status=done ;;
  124) status=failed; note="timed out after $TIMEOUT" ;;
  *) status=failed; note="pi exited with $rc" ;;
esac
[ -s "$out" ] || { status=failed; note="${note:-pi wrote no reply}"; }

# Wrapper-written frontmatter (pi has invented run times before), then pi's
# reply minus any frontmatter of its own.
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
{
  printf -- '---\nbrief: %s\nagent: local-worker\nstatus: %s\nstarted: %s\nfinished: %s\n---\n' \
    "$id" "$status" "$started" "$finished"
  if [ -n "${note:-}" ]; then
    printf '\n_Wrapper: %s. Details in the raw log on the worker._\n' "$note"
  fi
  if [ -s "$out" ]; then
    awk 'NR == 1 && /^---$/ {fm = 1; next} fm && /^---$/ {fm = 0; next} !fm' "$out"
  fi
} >"$tmp"
if [ -s "$out" ]; then mv "$out" "$WORKER_DIR/raw/$id.md"; fi

# Scrub; on a scrubber error publish nothing.
set +e
python3 "$REPO_DIR/agent-context/agent-memory/scripts/scrub-reply.py" "$tmp" \
  --aliases "$WORKER_DIR/aliases" >"$tmp.scrubbed"
src=$?
set -e
if [ $src -eq 2 ]; then
  rm -f "$tmp.scrubbed"
  fail "scrubber error: nothing published; raw reply kept in $WORKER_DIR/raw"
fi
install -o "$VAULT_OWNER" -g "$VAULT_OWNER" -m 644 "$tmp.scrubbed" "$reply"
rm -f "$tmp.scrubbed"
echo "run-brief: $id $status ($started to $finished), reply in handoff/replies/$id-local-worker.md"
