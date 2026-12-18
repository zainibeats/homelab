#!/usr/bin/env bash
# Dump wiki-js's Postgres database to the NAS while the stack runs.
# pg_dump takes a consistent snapshot while the database stays in use.
# The dump must end with pg_dump's completion line; then it's gzipped and rotated.
# Any failure exits non-zero, so a bad run shows in `systemctl --failed`.
# Settings: BACKUP_DIR (required), DB_CONTAINER and KEEP, set in the systemd service.
set -euo pipefail

container="${DB_CONTAINER:-wiki-db}"
dest="${BACKUP_DIR:?set BACKUP_DIR to the backup folder on the NAS}"
keep="${KEEP:-14}"

fail() { echo "wiki-db-backup: $*" >&2; exit 1; }

[ -d "$dest" ] && [ -w "$dest" ] || fail "$dest is missing or not writable"
# Refuse to write to local disk if the NFS share isn't mounted.
case "$(findmnt -T "$dest" -n -o FSTYPE)" in
  nfs*) ;;
  *) fail "$dest is not on an NFS mount" ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
name="wiki-$(date -u +%Y%m%dT%H%M%SZ).sql"

# The credentials stay inside the container: read from its own environment.
docker exec "$container" sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$tmp/$name"
tail -n 5 "$tmp/$name" | grep -q '^-- PostgreSQL database dump complete' || fail "dump is incomplete"
gzip "$tmp/$name"

# Copy under a temporary name, then rename, so a half-written file never looks complete.
cp "$tmp/$name.gz" "$dest/$name.gz.part"
mv "$dest/$name.gz.part" "$dest/$name.gz"

# Keep the newest $keep dumps.
find "$dest" -maxdepth 1 -name 'wiki-*.sql.gz' -printf '%f\n' | sort | head -n -"$keep" \
  | while read -r old; do rm -- "$dest/$old"; done

echo "wiki-db-backup: wrote $dest/$name.gz"
