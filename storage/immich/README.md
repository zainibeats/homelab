# Immich

Immich is a high-performance, self-hosted photo and video backup solution with Google Photos-like features. Media lives on the NAS over NFS; the database stays on local storage.

**Runs on:** the app server

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).
- The NAS NFS share mounted at `/mnt/nfs/immich`. The export maps all client traffic to `photos:photos` (10002:20002), so no local chown is needed:

  ```bash
  sudo mkdir -p /mnt/nfs/immich
  # /etc/fstab (replace the server and export path):
  # 192.168.1.100:/mnt/media/immich /mnt/nfs/immich nfs defaults 0 0
  sudo mount -a
  sudo mkdir -p /mnt/nfs/immich/library
  ```

## Setup

```bash
cp .env.example .env
# set TZ and DB_PASSWORD, then:
docker compose up -d
```

Open the web UI, create the admin account, and start uploading.

## Configuration

- `DOMAIN` - Base domain for the Traefik routes (`immich.${DOMAIN}`).
- `SUBDOMAIN` - LAN subdomain for the second route (`immich.${SUBDOMAIN}.${DOMAIN}`).
- `UPLOAD_LOCATION` - Where media is stored: the NFS mount, `/mnt/nfs/immich/library`.
- `DB_DATA_LOCATION` - Postgres data directory, `./postgres`. Must be local storage; network shares aren't supported for the database.
- `TZ` - Timezone, e.g. `America/Los_Angeles`.
- `IMMICH_VERSION` - Image tag, `release` or a pinned version like `v1.71.0`.
- `DB_PASSWORD` - Postgres password. Use only `A-Za-z0-9`.
- `DB_USERNAME` - Postgres user (`postgres`); no need to change.
- `DB_DATABASE_NAME` - Postgres database (`immich`); no need to change.

See the [Immich environment variables](https://immich.app/docs/install/environment-variables) for more. Hardware acceleration is off; the compose file has commented `extends` blocks for it.

## Routing & Ports

- `immich.${DOMAIN}` and `immich.${SUBDOMAIN}.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver).
- `2283` - Web UI and API (`http://<host>:2283`).
- Networks: `immich-net` (internal) and the external `traefik-proxy` (server only).

## Data & Backups

- `/mnt/nfs/immich/library` - Media files (NFS share). Covered by the NAS backup.
- `./postgres` - Database (local). Back it up regularly:

  ```bash
  docker exec immich_postgres pg_dump -U postgres immich > immich_backup_$(date +%Y%m%d).sql
  ```

- `model-cache` volume - Machine learning models; re-downloaded if lost.

## Troubleshooting

Permission errors on the NFS share: check the mount is up and that the export's mapall/user list includes this host.

```bash
findmnt /mnt/nfs/immich
touch /mnt/nfs/immich/library/.uidtest && ls -ln /mnt/nfs/immich/library/.uidtest && rm /mnt/nfs/immich/library/.uidtest
```

See the [Immich documentation](https://immich.app/docs/) for more.
