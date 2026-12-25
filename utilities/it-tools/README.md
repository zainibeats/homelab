# IT Tools

A collection of handy online tools for developers and IT professionals: encoders/decoders, formatters, converters, generators, and more. Everything runs in the browser, so no data leaves your network.

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).

## Setup

```bash
cp .env.example .env
docker compose up -d
```

All tools are available immediately, with no login.

## Configuration

Variables are documented in [`.env.example`](./.env.example).

## Routing & Ports

- `it-tools.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver).
- `8881` → `80` - Web UI (`http://<host>:8881`).
- Joins the external `traefik-proxy` network.

## Data & Backups

None. The app is stateless.

## Troubleshooting

None.
