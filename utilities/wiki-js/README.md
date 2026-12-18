# Wiki.js

Wiki.js is a self-hosted documentation and knowledge base platform. This stack runs Wiki.js 2 with PostgreSQL 15 and exposes the web interface through Traefik.

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).

## Setup

```bash
cp .env.example .env
# set real passwords in .env, then:
docker compose up -d
```

Open the web UI and complete the setup wizard (admin account and site URL).

## Configuration

Variables are documented in [`.env.example`](./.env.example).

## Routing & Ports

- `wiki.${DOMAIN}` and `wiki.${SUBDOMAIN}.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver) on container port `3000`.
- `8839` → `3000` - Web UI on the host.
- Joins the external `traefik-proxy` network.

## Data & Backups

- `db-data` volume → `/var/lib/postgresql/data` - All wiki content lives in PostgreSQL. Back up with `pg_dump` or configure Wiki.js Git storage.

## Troubleshooting

- **Git storage over SSH to Forgejo times out.** Forgejo runs on the same host, and the repository URI uses its LAN name (`ssh://git@<lan-host>:<forgejo-ssh-port>/<user>/<repo>.git`). That name resolves to this host's own address, so ufw treats the container's connection as inbound traffic to the host and drops it. Allow the `traefik-proxy` subnet to reach the SSH port that Forgejo publishes on the host ([Forgejo ports](../../infrastructure/forgejo/README.md#routing--ports)):

  ```bash
  docker network inspect traefik-proxy --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}'
  sudo ufw allow from <traefik-proxy-subnet> to any port <forgejo-ssh-port> proto tcp
  ```
