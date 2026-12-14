#!/usr/bin/env bash
# pve.sh — read-only queries against the Proxmox API for agents.
#
# Configuration comes from ~/.hermes/.env when it exists, but only the three
# PROXMOX_* variables below are ever read from it; variables not in the file
# fall back to what the caller exported:
#   PROXMOX_API_URL    e.g. https://<host>:8006/api2/json
#   PROXMOX_API_TOKEN  full user@realm!tokenid=secret form (read-only role)
#   PROXMOX_CA_CERT    path to the Proxmox host's CA certificate
# The token format is validated before any request; nothing about its value
# is ever printed — not even masked or hashed.
#
# Every request is a GET over TLS with --cacert. There is no write path in
# this script, it never falls back to -k/--insecure, and it never prints the
# token value. Do not run it under `bash -x`: command traces would leak the
# Authorization header.

set -euo pipefail

usage() {
  cat <<'EOF'
Usage: pve.sh <command> [args]

Commands:
  nodes               Node status, CPU, memory and uptime for every node
  vms                 All VMs and containers across all nodes: status, CPU, memory
  storage             Storage usage per node
  tasks [limit]       Recent tasks with status, newest first (default 20)
EOF
}

# Load configuration from ~/.hermes/.env when it exists, reading only the
# three PROXMOX_* variables below: loop over lines, match names exactly, split
# on the FIRST "=" (the token value itself contains "="), strip one layer of
# surrounding quotes and export. The file always wins over anything already
# exported in the caller's shell — a stale export can never shadow the current
# value there; variables absent from the file fall back to the environment.
# Nothing else in the file is read, parsed or exported into this process.
load_env_file() {
  local f="${HOME}/.hermes/.env" line name value first last
  [[ -f "$f" ]] || return 0
  while IFS= read -r line; do
    name="${line%%=*}"
    case "$name" in
      PROXMOX_API_URL | PROXMOX_API_TOKEN | PROXMOX_CA_CERT) ;;
      *) continue ;;
    esac
    value="${line#*=}"
    if [[ ${#value} -ge 2 ]]; then
      first="${value:0:1}"
      last="${value:(-1)}"
      if [[ ( "$first" == '"' && "$last" == '"' ) || \
            ( "$first" == "'" && "$last" == "'" ) ]]; then
        value="${value:1:${#value}-2}"
      fi
    fi
    export "$name=$value"
  done < "$f"
}

require_vars() {
  local missing=() var
  for var in PROXMOX_API_URL PROXMOX_API_TOKEN PROXMOX_CA_CERT; do
    [[ -n "${!var:-}" ]] || missing+=("$var")
  done
  if ((${#missing[@]})); then
    echo "pve.sh: missing required variable(s): ${missing[*]}" >&2
    echo "Set them in the environment or add them to ~/.hermes/.env." >&2
    exit 1
  fi
}

# Fail closed before any network call: the token must be non-empty and in the
# full user@realm!tokenid=secret form. Nothing about its value is ever echoed.
validate_token() {
  if [[ -z "${PROXMOX_API_TOKEN:-}" ]] \
    || ! [[ "$PROXMOX_API_TOKEN" =~ ^[^@]+@[^!]+![^=]+=.+$ ]]; then
    echo "pve.sh: PROXMOX_API_TOKEN is empty or malformed (expected user@realm!tokenid=secret); refusing to call the API." >&2
    exit 1
  fi
}

# Issue one GET request and echo its JSON body. $1 is a path appended to
# PROXMOX_API_URL, e.g. /nodes/<node>/storage. The only method this can
# produce is GET: it is hardcoded here and no caller can influence it.
api() {
  local path="${1:?}" method="${2:-GET}" url out rc body code msg
  if [[ "$method" != GET ]]; then
    echo "pve.sh: refusing non-GET request (method: $method)" >&2
    exit 1
  fi
  url="${PROXMOX_API_URL}${path}"
  # Build every curl argument in a quoted bash array so an empty or unquoted
  # expansion can never shift the arguments. The Authorization header is fed
  # to curl through a pipe (--header @<(...)) appended at invocation time,
  # not stored in the array: process substitution fds inside an array
  # assignment are not reliably open by the time curl runs. The token is
  # never part of any command's argv (the printf builtin writes it into the
  # pipe), so ps cannot see it. The method is passed explicitly and only GET
  # is accepted (guard above): no caller can make this issue any other verb.
  # The auth scheme is kept in its own variable so the format string never
  # contains "<scheme>=": agent tools that redact secrets in written files
  # can mistake that literal for a token and mangle it.
  local scheme=PVEAPIToken
  local -a args=(--silent --show-error --max-time 60
                 --fail-with-body
                 --request "${method:-GET}"
                 --cacert "$PROXMOX_CA_CERT"
                 --write-out '\n%{http_code}')
  rc=0
  out="$(curl "${args[@]}" \
    --header @<(printf 'Authorization: %s=%s\n' "$scheme" "$PROXMOX_API_TOKEN") \
    "$url")" || rc=$?
  if [[ "$out" == *$'\n'* ]]; then
    body="${out%$'\n'*}"
    code="${out##*$'\n'}"
  else
    body="$out"
    code="?"
  fi
  if (( rc != 0 )) || [[ ! "$code" =~ ^2[0-9][0-9]$ ]]; then
    msg="$(jq -r '.message // empty' <<<"$body" 2>/dev/null || true)"
    echo "pve.sh: HTTP ${code:-?} (curl rc=$rc) on $path: ${msg:-unparseable response}" >&2
    exit 1
  fi
  # A body without .data is an API-level error even on a 2xx.
  if ! jq -e '.data != null' <<<"$body" >/dev/null 2>&1; then
    msg="$(jq -r '.message // "unparseable response"' <<<"$body")"
    echo "pve.sh: API error on $path: $msg" >&2
    exit 1
  fi
  printf '%s\n' "$body"
}

all_nodes() { api /nodes | jq -r '.data[].node' | sort; }

# Format seconds as a compact uptime, e.g. "3d 4h".
hum_uptime() {
  awk -v s="$1" 'BEGIN {
    d = int(s / 86400); h = int((s % 86400) / 3600); m = int((s % 3600) / 60)
    if (d > 0) printf "%dd %dh", d, h
    else if (h > 0) printf "%dh %dm", h, m
    else printf "%dm", m
  }'
}

# Format a byte count as GiB with one decimal, e.g. "37.5".
gib() { awk -v b="$1" 'BEGIN { printf "%.1f", b / 1073741824 }'; }

main() {
  # Never let a caller's trace mode leak the Authorization header value.
  set +x
  load_env_file
  require_vars
  validate_token

  local cmd="${1:-}"
  shift || true
  case "$cmd" in
    nodes)   cmd_nodes ;;
    vms)     cmd_vms ;;
    storage) cmd_storage ;;
    tasks)   cmd_tasks "${1:-20}" ;;
    -h | --help | help) usage; exit 0 ;;
    *) echo "pve.sh: unknown command '${cmd}'" >&2; usage; exit 2 ;;
  esac
}

# The /nodes listing carries everything needed: status, CPU fraction,
# mem/maxmem and uptime. No per-node calls required.
cmd_nodes() {
  local json count node line status cpu mem total up
  json="$(api /nodes)"
  count="$(jq -r '.data | length' <<< "$json")"
  if [[ "$count" == "0" ]]; then
    echo "pve.sh: no nodes found." >&2
    exit 1
  fi
  printf '%-16s %-9s %8s %-16s %s\n' NODE STATUS CPU USED/MEM UPTIME
  while IFS= read -r node; do
    [[ -z "$node" ]] && continue
    line="$(jq -r --arg node "$node" '.data[] | select(.node == $node) |
      [.status // "?", (.cpu // 0), (.mem // 0), (.maxmem // 0), (.uptime // 0)] | @tsv' <<< "$json")"
    status="$(cut -f1 <<< "$line")"
    cpu="$(cut -f2 <<< "$line")"
    mem="$(cut -f3 <<< "$line")"
    total="$(cut -f4 <<< "$line")"
    up="$(cut -f5 <<< "$line")"
    printf '%-16s %-9s %7.1f%% %-16s %s\n' \
      "$node" "$status" "$(awk -v c="$cpu" 'BEGIN { printf "%.1f", c * 100 }')" \
      "$(gib "$mem")G/$(gib "$total")G" "$(hum_uptime "$up")"
  done < <(jq -r '.data[].node' <<< "$json" | sort)
}

# One cross-node call for all guests: /cluster/resources unfiltered, then
# select qemu (VMs) and lxc (containers) client-side. Per-node guest lists
# live at /nodes/<name>/qemu and /nodes/<name>/lxc — there is no /vm endpoint
# (it returns 501). The resources type filter only accepts vm, storage, node
# and sdn; it rejects lxc with 400, and its vm list already includes
# containers.
cmd_vms() {
  local node vmid name type status cpu mem total
  printf '%-12s %-6s %-24s %-6s %-9s %8s %-16s\n' NODE VMID NAME TYPE STATUS CPU MEM
  api /cluster/resources \
    | jq -r '.data[] | select(.type == "qemu" or .type == "lxc") |
        [.node, (.vmid | tostring), (.name // "?"), .type, (.status // "?"),
         (.cpu // 0), (.mem // 0), (.maxmem // 0)] | @tsv' \
    | while IFS=$'\t' read -r node vmid name type status cpu mem total; do
        printf '%-12s %-6s %-24s %-6s %-9s %7.1f%% %-16s\n' \
          "$node" "$vmid" "$name" "$type" "$status" "$(awk -v c="$cpu" 'BEGIN { printf "%.1f", c * 100 }')" \
          "$(gib "$mem")G/$(gib "$total")G"
      done
}

cmd_storage() {
  local json node storage type used total pct
  printf '%-12s %-14s %-9s %-19s %7s\n' NODE STORAGE TYPE USED/TOTAL PCT
  while IFS= read -r node; do
    [[ -z "$node" ]] && continue
    json="$(api "/nodes/$node/storage")"
    jq -r '.data[] | [.storage, (.type // "?"), (.used // 0), (.total // 0)] | @tsv' <<< "$json" \
      | while IFS=$'\t' read -r storage type used total; do
          pct="$(awk -v u="$used" -v t="$total" 'BEGIN { if (t > 0) printf "%.1f", u * 100 / t; else print "0.0" }')"
          printf '%-12s %-14s %-9s %-19s %6s%%\n' \
            "$node" "$storage" "$type" "$(gib "$used")G/$(gib "$total")G" "$pct"
        done
  done < <(all_nodes)
}

# Newest first across all nodes; limit is applied after merging. Times are
# UTC, epoch seconds sorted numerically (not lexicographically).
cmd_tasks() {
  local limit="${1:-20}" node json start status type user
  if ! [[ "$limit" =~ ^[0-9]+$ ]] || (( limit < 1 )); then
    echo "pve.sh: limit must be a positive integer" >&2
    exit 2
  fi
  printf '%-16s %-8s %-16s %-12s %s\n' TIME STATUS TYPE NODE USER
  while IFS= read -r node; do
    [[ -z "$node" ]] && continue
    json="$(api "/nodes/$node/tasks?limit=$limit")"
    jq -r '.data[] | [(.starttime // 0), (.status // "?"), (.type // "?"), .node, (.user // "?")] | @tsv' <<< "$json"
  done < <(all_nodes) \
    | sort -t $'\t' -k1,1nr | head -n "$limit" \
    | while IFS=$'\t' read -r start status type node user; do
        printf '%-16s %-8s %-16s %-12s %s\n' \
          "$(date -u -d "@$start" +%F_%H:%M)" "$status" "$type" "$node" "$user"
      done
}

main "$@"
