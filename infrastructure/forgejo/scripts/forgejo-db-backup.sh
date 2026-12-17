#!/usr/bin/env bash
# Back up Forgejo's SQLite database to the NAS while Forgejo runs.
# SQLite's online backup makes a consistent copy without stopping the stack.
# The copy is integrity-checked, gzipped and rotated. Any failure exits non-zero,
# so a bad run shows in `systemctl --failed`.
# Settings come from /etc/default/forgejo-db-backup (see forgejo-db-backup.env.example).
set -euo pipefail

db="${FORGEJO_DB:?set FORGEJO_DB to the path of forgejo.db}"
dest="${BACKUP_DIR:?set BACKUP_DIR to the backup folder on the NAS}"
keep="${KEEP:-14}"

fail() { echo "forgejo-db-backup: $*" >&2; exit 1; }

command -v sqlite3 >/dev/null || fail "sqlite3 is not installed"
[ -r "$db" ] || fail "cannot read $db"
[ -d "$dest" ] && [ -w "$dest" ] || fail "$dest is missing or not writable"
# Refuse to write to local disk if the NFS share isn't mounted.
case "$(findmnt -T "$dest" -n -o FSTYPE)" in
  nfs*) ;;
  *) fail "$dest is not on an NFS mount" ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
name="forgejo-$(date -u +%Y%m%dT%H%M%SZ).db"

sqlite3 "$db" ".backup '$tmp/$name'"
check="$(sqlite3 "$tmp/$name" 'PRAGMA integrity_check;')"
[ "$check" = "ok" ] || fail "integrity check failed: $check"
gzip "$tmp/$name"

# Copy under a temporary name, then rename, so a half-written file never looks complete.
cp "$tmp/$name.gz" "$dest/$name.gz.part"
mv "$dest/$name.gz.part" "$dest/$name.gz"

# Keep the newest $keep backups.
find "$dest" -maxdepth 1 -name 'forgejo-*.db.gz' -printf '%f\n' | sort | head -n -"$keep" \
  | while read -r old; do rm -- "$dest/$old"; done

echo "forgejo-db-backup: wrote $dest/$name.gz"
