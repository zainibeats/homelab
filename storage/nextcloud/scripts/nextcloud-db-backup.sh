#!/usr/bin/env bash
# Dump Nextcloud's MariaDB database to the NAS while the stack runs.
# --single-transaction gives a consistent InnoDB snapshot without locking tables.
# The dump must end with mysqldump's completion line; then it's gzipped and rotated.
# Any failure exits non-zero, so a bad run shows in `systemctl --failed`.
# Settings: BACKUP_DIR (required), DB_CONTAINER and KEEP, set in the systemd service.
set -euo pipefail

container="${DB_CONTAINER:-nextcloud-db}"
dest="${BACKUP_DIR:?set BACKUP_DIR to the backup folder on the NAS}"
keep="${KEEP:-14}"

fail() { echo "nextcloud-db-backup: $*" >&2; exit 1; }

[ -d "$dest" ] && [ -w "$dest" ] || fail "$dest is missing or not writable"
# Refuse to write to local disk if the NFS share isn't mounted.
case "$(findmnt -T "$dest" -n -o FSTYPE)" in
  nfs*) ;;
  *) fail "$dest is not on an NFS mount" ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
name="nextcloud-$(date -u +%Y%m%dT%H%M%SZ).sql"

# The root password stays inside the container: read from its own environment.
docker exec "$container" sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump --single-transaction --default-character-set=utf8mb4 -u root "$MYSQL_DATABASE"' > "$tmp/$name"
tail -n 5 "$tmp/$name" | grep -q '^-- Dump completed' || fail "dump is incomplete"
gzip "$tmp/$name"

# Copy under a temporary name, then rename, so a half-written file never looks complete.
cp "$tmp/$name.gz" "$dest/$name.gz.part"
mv "$dest/$name.gz.part" "$dest/$name.gz"

# Keep the newest $keep dumps.
find "$dest" -maxdepth 1 -name 'nextcloud-*.sql.gz' -printf '%f\n' | sort | head -n -"$keep" \
  | while read -r old; do rm -- "$dest/$old"; done

echo "nextcloud-db-backup: wrote $dest/$name.gz"
