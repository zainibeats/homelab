# Vault Dashboard

A read-only web dashboard for the agent-memory vault. The main page lists the active efforts (status, owner, progress, dependencies), the backburner, and the briefs paired with their replies; each effort, brief and reply has its own page. It runs [`vault-dashboard.py`](../../agent-context/agent-memory/scripts/vault-dashboard.py) (standard-library Python), which rebuilds each page from the vault clone on every request, so it's always current with the last sync. It never writes to the vault.

**Runs on:** a host with a clone of the agent-memory vault (the 15-minute sync keeps it current).

## Prerequisites

- Docker Engine with Compose.
- A vault clone kept current by [`agent-memory-sync.sh`](../../agent-context/agent-memory/README.md#scripts).

## Setup

To see it first without a vault, render the fictional [example vault](../../agent-context/agent-memory/example-vault/): `python3 ../../agent-context/agent-memory/scripts/vault-dashboard.py ../../agent-context/agent-memory/example-vault --serve 8090 --bind 127.0.0.1`, then open `http://127.0.0.1:8090/`.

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

None: the vault is mounted read-only and each page is built on request.

## Troubleshooting

- The header says "last change" instead of "last vault commit": expected in the container, which has no git. It shows the newest file change instead.
- A 500 page shows the render error; the container keeps serving.
