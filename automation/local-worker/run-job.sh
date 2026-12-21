#!/usr/bin/env bash
# Runs every pending job request from the agent-memory vault, no model involved.
# A request is handoff/jobs/<ID> (ID is YYYYMMDD-jN) holding one line:
# "<job> [param ...]". The job must be jobs/<job>.sh in this stack; it runs in
# the worker container and its output is filtered and scrubbed into
# handoff/replies/<ID>-job.md. Started by local-worker-jobs.path, or by hand:
#   sudo local-worker-run-job
# Settings: /etc/default/local-worker (see local-worker.env.example)
set -euo pipefail
# shellcheck source=/dev/null
. "${LOCAL_WORKER_ENV:-/etc/default/local-worker}"

: "${STACK_DIR:?set STACK_DIR}" "${VAULT_DIR:?set VAULT_DIR}" "${REPO_DIR:?set REPO_DIR}" "${VAULT_OWNER:?set VAULT_OWNER}"
WORKER_DIR=${WORKER_DIR:-/srv/local-worker}
JOB_TIMEOUT=${JOB_TIMEOUT:-5m}
export SCRUB_DOMAINS=${SCRUB_DOMAINS:-}

fail() { echo "run-job: $*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || fail "run as root (sudo)"

jobs_dir="$VAULT_DIR/handoff/jobs"
done_dir="$WORKER_DIR/state/jobs"
mkdir -p "$done_dir"

# Writes the reply for one request: status line, then the job's filtered output.
reply() { # <id> <request> <status> <body file or empty>
  local id=$1 request=$2 status=$3 body=${4:-} tmp
  tmp=$(mktemp)
  {
    printf -- '---\njob: %s\nrequest: %s\nstatus: %s\nfinished: %s\n---\n\n' \
      "$id" "$request" "$status" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    if [ -n "$body" ]; then cat "$body"; fi
  } >"$tmp"
  # Scrub; on a scrubber error publish nothing.
  if python3 "$REPO_DIR/agent-context/agent-memory/scripts/scrub-reply.py" "$tmp" \
      --aliases "$WORKER_DIR/aliases" >"$tmp.scrubbed"; then
    install -o "$VAULT_OWNER" -g "$VAULT_OWNER" -m 644 "$tmp.scrubbed" \
      "$VAULT_DIR/handoff/replies/$id-job.md"
  else
    echo "run-job: scrubber error on $id: nothing published" >&2
  fi
  rm -f "$tmp" "$tmp.scrubbed"
}

# One run at a time, shared with run-brief.sh. Wait for a running brief rather
# than fail: a failed start would make the path unit retry until systemd stops it.
exec 9>/run/local-worker.lock
flock -n 9 || { echo "run-job: waiting for the running brief" >&2; flock 9; }

shopt -s nullglob
for req in "$jobs_dir"/*; do
  id=$(basename "$req")
  request=$(head -n 1 "$req" | tr -cd 'A-Za-z0-9._ -' | head -c 400)
  # Consume the request first, so a bad one never runs twice.
  mv -f "$req" "$done_dir/$id"

  [[ $id =~ ^[0-9]{8}-j[0-9]+$ ]] || { echo "run-job: skipped bad ID $id" >&2; continue; }
  [ ! -e "$VAULT_DIR/handoff/replies/$id-job.md" ] || { echo "run-job: $id already has a reply" >&2; continue; }

  read -r -a words <<<"$request"
  job=${words[0]:-}
  params=("${words[@]:1}")
  if ! [[ $job =~ ^[a-z][a-z0-9-]{0,31}$ ]] || [ ! -f "$STACK_DIR/jobs/$job.sh" ]; then
    reply "$id" "$request" rejected; continue
  fi
  ok=1
  [ "${#params[@]}" -le 40 ] || ok=0
  for p in "${params[@]}"; do [[ $p =~ ^[A-Za-z0-9._-]{1,64}$ ]] || ok=0; done
  [ $ok -eq 1 ] || { reply "$id" "$request" rejected; continue; }

  raw="$WORKER_DIR/raw/$id-job.log"
  set +e
  timeout "$JOB_TIMEOUT" docker compose --project-directory "$STACK_DIR" run --rm -T \
    --name "local-worker-$id" -e JOB_DOMAIN="${JOB_DOMAIN:-}" \
    --entrypoint "/jobs/$job.sh" local-worker "${params[@]}" </dev/null >"$raw" 2>&1
  rc=$?
  set -e
  [ $rc -ne 124 ] || docker rm -f "local-worker-$id" >/dev/null 2>&1 || true

  # Only "key: value" lines leave the worker, each cut to 200 characters.
  out=$(mktemp)
  grep -E '^[a-z][a-z0-9-]{0,31}: ' "$raw" | cut -c1-200 >"$out" || true
  case $rc in
    0) status=done ;;
    124) status=failed; echo "error: timed out after $JOB_TIMEOUT" >>"$out" ;;
    *) status=failed; echo "error: exit $rc" >>"$out" ;;
  esac
  reply "$id" "$request" "$status" "$out"
  rm -f "$out"
done
