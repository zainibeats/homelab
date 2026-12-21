#!/usr/bin/env bash
# Runs every pending brief run request from the agent-memory vault. A request is
# an empty file handoff/runs/<ID> (ID is YYYYMMDD-N) naming a brief in
# handoff/briefs/. The vault ignores handoff/runs/, so requests never sync and
# only this VM can make one. Started by local-worker-briefs.path, or by hand:
#   sudo local-worker-run-briefs
# Settings: /etc/default/local-worker (see local-worker.env.example)
set -uo pipefail
# shellcheck source=/dev/null
. "${LOCAL_WORKER_ENV:-/etc/default/local-worker}"
: "${VAULT_DIR:?set VAULT_DIR}"
[ "$(id -u)" -eq 0 ] || { echo "run-briefs: run as root (sudo)" >&2; exit 1; }

shopt -s nullglob
for req in "$VAULT_DIR"/handoff/runs/*; do
  id=$(basename "$req")
  # Consume the request first, so a bad one never runs twice.
  rm -f "$req"
  [[ $id =~ ^[0-9]{8}-[0-9]+$ ]] || { echo "run-briefs: skipped bad ID $id" >&2; continue; }
  # run-brief.sh refuses a brief that already ran and writes the reply itself.
  LOCK_WAIT=1 /usr/local/sbin/local-worker-run-brief "$id" || echo "run-briefs: $id exited $?" >&2
done
