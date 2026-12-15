# ntfy

Self-hosted push notifications. Grafana alerts and Uptime Kuma send to ntfy topics, and the ntfy iPhone app shows them. It's reachable only on the LAN or over the UniFi VPN: connect the VPN and open the app to pull the backlog.

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).
- A DNS record for `ntfy.${SUBDOMAIN}.${DOMAIN}` that resolves on the LAN and over the VPN.

## Setup

```bash
cp .env.example .env
docker compose up -d
```

In the iPhone app, add a server with exactly `https://ntfy.${SUBDOMAIN}.${DOMAIN}` and subscribe to the topics the senders use.

## Configuration

Variables are documented in [`.env.example`](./.env.example).

- **Backlog, not live alerts:** messages wait on the server for `NTFY_CACHE_DURATION`. With the VPN off, the app can't fetch them until you reconnect.
- **iOS wake-ups:** `NTFY_UPSTREAM_BASE_URL` makes ntfy send a content-free ping through ntfy.sh so iOS can wake the app; the message itself is fetched from this server. Without the VPN the fetch fails, so expect at most a generic notification.
- **No auth:** anyone on the LAN or VPN can read and publish to any topic.

## Routing & Ports

- `ntfy.${SUBDOMAIN}.${DOMAIN}` - Web UI and API through Traefik (`websecure`, `cloudflare` resolver). LAN only, with no public route.
- No published ports. Joins the external `traefik-proxy` network.

## Data & Backups

- `./cache` → `/var/cache/ntfy` - Message cache (SQLite). Optional to back up; it holds only recent messages.

## Troubleshooting

- The iPhone app gets no notifications at all: the server URL in the app must match `NTFY_BASE_URL` exactly, or upstream pings won't match the subscription.
