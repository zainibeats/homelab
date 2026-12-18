# Vault Dashboard

A read-only web page for the agent-memory vault: active efforts with their open tasks, progress and dependencies, the backburner, recent notes, briefs and replies in flight, and the areas and topics. It runs [`vault-dashboard.py`](../../agent-context/agent-memory/scripts/vault-dashboard.py) (standard-library Python), which rebuilds the page from the vault clone on every request, so it's always current with the last sync. It never writes to the vault.

**Runs on:** a host with a clone of the agent-memory vault (the 15-minute sync keeps it current).

## Prerequisites

- Docker Engine with Compose.
- A vault clone kept current by [`agent-memory-sync.sh`](../../agent-context/agent-memory/README.md#scripts).

## Setup

To see it first without a vault, render the fictional [example vault](../../agent-context/agent-memory/example-vault/): `python3 ../../agent-context/agent-memory/scripts/vault-dashboard.py ../../agent-context/agent-memory/example-vault --out /tmp/demo.html`.

```bash
cp .env.example .env    # vault path, owner, LAN address
docker compose up -d
```

Then open `http://<lan-ip>:8090/`.

## Configuration

See [`.env.example`](./.env.example). There's no login: the vault is private, so keep the page on the LAN (`BIND_ADDR`) and never route it through Traefik to the internet or onto an overlay network.

## Routing & Ports

- `8090/tcp` (`PORT`) on `BIND_ADDR` only. Docker's published ports bypass UFW, so the bind address is the control.

## Data & Backups

None: the vault is mounted read-only and the page is built on each request.

## Troubleshooting

- The header says "last change" instead of "last vault commit": expected in the container, which has no git. It shows the newest file change instead.
- A 500 page shows the render error; the container keeps serving.
