---
name: proxmox-readonly
description: Query the Proxmox API read-only for node, VM and storage status via scripts/pve.sh. Use when you need to check host or guest health without touching anything.
---

# Proxmox Read-Only Queries

`scripts/pve.sh` wraps the Proxmox REST API with GET requests only. On every
run it reads exactly three variables — `PROXMOX_API_URL`, `PROXMOX_API_TOKEN`
(full `user@realm!tokenid=secret` form) and `PROXMOX_CA_CERT` — from
`~/.hermes/.env` when that file exists; nothing else in the file is read or
exported. The file takes precedence over anything already exported in the
calling shell, so a stale export can't shadow a rotated secret. Variables not
in the file fall back to the environment. The token must be read-only (see
[agent-access](../../../docs/agent-access.md)) and is format-validated before
any request; an empty or malformed value fails closed. The Authorization
header is piped to curl rather than passed as a command-line argument, so it
never appears in `ps`.

## Commands

```bash
scripts/pve.sh nodes            # node status, CPU, memory, uptime
scripts/pve.sh vms              # all VMs and containers: status, CPU, memory
scripts/pve.sh storage          # storage usage per node
scripts/pve.sh tasks [limit]    # recent tasks, newest first (default 20)
```

Run from any directory; the script resolves its own env. Output is aligned
tables suitable for reading directly or piping to another tool.

## Rules

1. GET only — every call goes through `api()`, which defaults to and only
   accepts GET; there is no write path in the script and none should be added.
2. TLS is always verified with `--cacert "$PROXMOX_CA_CERT"`. Never fall back
   to `-k`/`--insecure`, even for a quick test: fix the CA file or the URL
   instead. A cert whose SAN does not cover the address you are connecting to
   means the URL is wrong, not the verification.
3. Never print `PROXMOX_API_TOKEN` — not in full, not masked, not hashed.
   Diagnostics may only reveal its length and whether it passed the format
   check. Do not run the script under `bash -x`: traces would leak the
   Authorization header value.
4. Host names, domains and IPs live in `.env`, never in this skill's files,
   commits or vault notes.

## Gotchas

- Per-node guest lists are at `/nodes/<name>/qemu` and `/nodes/<name>/lxc`;
  there is no `/vm` endpoint (501). `vms` makes one unfiltered
  `/cluster/resources` call and selects guests client-side. That endpoint's
  `type=` filter only accepts `vm`, `storage`, `node` and `sdn` — it rejects
  `lxc` with 400, and `type=vm` already includes containers.
- Task times are UTC; epoch seconds sort numerically, not lexicographically.
