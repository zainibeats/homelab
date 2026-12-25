# Immich

Immich is a high-performance, self-hosted photo and video backup solution with Google Photos-like features. Media lives on the NAS over NFS; the database stays on local storage.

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

Variables are documented in [`.env.example`](./.env.example). Hardware acceleration is off; the compose file has commented `extends` blocks for it.

## Routing & Ports

- `immich.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver).
- `2283` - Web UI and API (`http://<host>:2283`).
- Networks: `immich-net` (internal) and the external `traefik-proxy` (server only).

## Data & Backups

- `/mnt/nfs/immich/library` - Media files (NFS share). Back them up with a TrueNAS periodic snapshot task on their dataset.
- `./postgres` - Database (local). Back it up regularly:

  ```bash
  docker exec immich_postgres pg_dump -U postgres immich > immich_backup_$(date +%Y%m%d).sql
  ```

- `./cache` - Server cache (local disk, as Immich v4 recommends); rebuilt if lost.
- `model-cache` volume - Machine learning models; re-downloaded if lost.

## Troubleshooting

Permission errors on the NFS share: check the mount is up and that the export's mapall/user list includes this host.

```bash
findmnt /mnt/nfs/immich
touch /mnt/nfs/immich/library/.uidtest && ls -ln /mnt/nfs/immich/library/.uidtest && rm /mnt/nfs/immich/library/.uidtest
```

`immich_server` restarts with `residual_quantization can be enabled only if distance type is L2`: the database image's VectorChord is older than the server needs. Back up the database, then move `database` to the image in this compose file and `up -d`. VectorChord can't be downgraded, so keep the dump until the server runs. Raise `IMMICH_VERSION` only after reading that version's migration notes.

See the [Immich documentation](https://immich.app/docs/) for more.
