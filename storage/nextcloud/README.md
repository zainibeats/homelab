# Nextcloud

Nextcloud is a self-hosted file hosting suite, similar to Dropbox or Google Drive, with optional office integration (Collabora Online, OnlyOffice). This stack runs `nextcloud:latest` with MariaDB 10.6; user files live on the NAS over NFS.

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).
- The NFS share mounted at `/mnt/nfs/apps/nextcloud`, owned by `1005:1005`:

  ```bash
  sudo mkdir -p /mnt/nfs/apps/nextcloud
  # /etc/fstab (replace the server and export path):
  # 192.168.1.100:/mnt/pool/nextcloud /mnt/nfs/apps/nextcloud nfs defaults 0 0
  sudo mount -a
  sudo chown -R 1005:1005 /mnt/nfs/apps/nextcloud
  ```

## Setup

```bash
cp .env.example .env
# set the passwords and PUID/PGID, then:
docker compose up -d
```

Open `http://<host>:8080` and finish the setup wizard with database host `db`, database `nextcloud`, user `nextcloud`, and the `MYSQL_PASSWORD` from `.env` (the database name and user are fixed in the compose file).

Add each hostname you use to the trusted domains:

```bash
docker exec --user www-data nextcloud php occ config:system:set trusted_domains 3 --value=nextcloud.domain.tld
```

## Configuration

- `MYSQL_ROOT_PASSWORD` - MariaDB root password.
- `MYSQL_PASSWORD` - Password for the `nextcloud` database user (used by both containers).
- `PUID` - User ID passed to the app container. Set it to the NFS share owner (`1005` in my setup; the example has `1000`).
- `PGID` - Group ID passed to the app container (`1005` in my setup).
- `DOMAIN` - Base domain for the Traefik routes (`nextcloud.${DOMAIN}`).
- `SUBDOMAIN` - LAN subdomain for the second route (`nextcloud.${SUBDOMAIN}.${DOMAIN}`).

## Routing & Ports

- `nextcloud.${DOMAIN}` and `nextcloud.${SUBDOMAIN}.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver).
- `8080` → `80` - Web UI on the host.
- Networks: `nextcloud-net` (internal, with MariaDB) and the external `traefik-proxy`.

## Data & Backups

- `/mnt/nfs/apps/nextcloud` → `/var/www/html/data` - User files (NFS). Back them up with a TrueNAS periodic snapshot task on their dataset.
- `nextcloud` volume → `/var/www/html` - Nextcloud code, apps, and `config/config.php`. Back up `config.php`: it holds the instance's secrets.
- `db` volume - MariaDB data. Dumped daily by [`scripts/nextcloud-db-backup.sh`](./scripts/nextcloud-db-backup.sh), below.

### Database backup

The script runs `mysqldump --single-transaction` inside `nextcloud-db` (the root password stays in the container), checks the dump finished, gzips it into a folder on the NAS and keeps the newest 14. It refuses to write unless the folder is on an NFS mount. A [systemd timer](./scripts/systemd/) runs it daily at 07:05 Pacific, before a 07:15 snapshot of that dataset.

```bash
sudo install -m 755 scripts/nextcloud-db-backup.sh /usr/local/bin/
sudo install -m 644 scripts/systemd/nextcloud-db-backup.{service,timer} /etc/systemd/system/
sudo systemctl edit --full nextcloud-db-backup.service   # set User= and BACKUP_DIR=
sudo systemctl daemon-reload && sudo systemctl enable --now nextcloud-db-backup.timer
sudo systemctl start nextcloud-db-backup.service && journalctl -u nextcloud-db-backup -n 5
```

Restore: `gunzip -c <dump>.sql.gz | docker exec -i nextcloud-db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -u root "$MYSQL_DATABASE"'`, with Nextcloud in maintenance mode (`docker exec -u www-data nextcloud php occ maintenance:mode --on`).

## Troubleshooting

- "Access through untrusted domain": add the hostname with the `occ` command in Setup.
- Permission errors in the data directory: the official image runs PHP as `www-data`, so the NFS share must let that user write (check the share's owner and mapping on the NAS).
