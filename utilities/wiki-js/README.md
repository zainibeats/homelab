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

PostgreSQL:

- `POSTGRES_DB` - Database name.
- `POSTGRES_USER` - Database user.
- `POSTGRES_PASSWORD` - Database password.

Wiki.js (must match the PostgreSQL values):

- `DB_NAME` - Must equal `POSTGRES_DB`.
- `DB_USER` - Must equal `POSTGRES_USER`.
- `DB_PASS` - Must equal `POSTGRES_PASSWORD`.
- `TZ` - Timezone, e.g. `America/Los_Angeles`.

Traefik:

- `DOMAIN` - Base domain for the Traefik routes (`wiki.${DOMAIN}`).
- `SUBDOMAIN` - LAN subdomain for the second route (`wiki.${SUBDOMAIN}.${DOMAIN}`).

## Routing & Ports

- `wiki.${DOMAIN}` and `wiki.${SUBDOMAIN}.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver) on container port `3000`.
- `8839` → `3000` - Web UI on the host.
- Joins the external `traefik-proxy` network.

## Data & Backups

- `db-data` volume → `/var/lib/postgresql/data` - All wiki content lives in PostgreSQL. Dumped daily by [`scripts/wiki-db-backup.sh`](./scripts/wiki-db-backup.sh), below.

### Database backup

The script runs `pg_dump` inside `wiki-db` (the credentials stay in the container), checks the dump finished, gzips it into a folder on the NAS and keeps the newest 14. It refuses to write unless the folder is on an NFS mount. A [systemd timer](./scripts/systemd/) runs it daily at 07:10 Pacific, before a 07:15 snapshot of that dataset.

```bash
sudo install -m 755 scripts/wiki-db-backup.sh /usr/local/bin/
sudo install -m 644 scripts/systemd/wiki-db-backup.{service,timer} /etc/systemd/system/
sudo systemctl edit --full wiki-db-backup.service   # set User= and BACKUP_DIR=
sudo systemctl daemon-reload && sudo systemctl enable --now wiki-db-backup.timer
sudo systemctl start wiki-db-backup.service && journalctl -u wiki-db-backup -n 5
```

Restore into an empty database: `gunzip -c <dump>.sql.gz | docker exec -i wiki-db sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'`, with the `wiki` container stopped.

## Troubleshooting

- **Git storage over SSH to Forgejo times out.** Forgejo runs on the same host, and the repository URI uses its LAN name (`ssh://git@<lan-host>:<forgejo-ssh-port>/<user>/<repo>.git`). That name resolves to this host's own address, so ufw treats the container's connection as inbound traffic to the host and drops it. Allow the `traefik-proxy` subnet to reach the SSH port that Forgejo publishes on the host ([Forgejo ports](../../infrastructure/forgejo/README.md#routing--ports)):

  ```bash
  docker network inspect traefik-proxy --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}'
  sudo ufw allow from <traefik-proxy-subnet> to any port <forgejo-ssh-port> proto tcp
  ```
