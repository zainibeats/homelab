#!/usr/bin/env bash
# Back up a home host's gitignored settings and small databases to the NAS, encrypted with age.
#   home-backup.sh          back up, rotate, ping the monitor
#   home-backup.sh --list   show what would be archived and its size; writes and stops nothing
# The host holds only the public key, so it can't decrypt what it wrote.
# Settings: /etc/default/home-backup (see home-backup.env.example). Runs as root.
set -euo pipefail
umask 077

fail() { echo "home-backup: $*" >&2; exit 1; }

mode="${1:-backup}"
case "$mode" in backup | --list) ;; *) echo "usage: $0 [--list]" >&2; exit 2 ;; esac

# Defaults; the settings file overrides them.
EXCLUDES=() EXTRA_PATHS=() SQLITE_DBS=()
KUMA_CONTAINER="" KUMA_DATA="" PIHOLE=0 PUSH_URL="" KEEP=14 NAME="$(hostname -s)"
# shellcheck disable=SC1090
. "${HOME_BACKUP_ENV:-/etc/default/home-backup}"

homelab="${HOMELAB_DIR:?set HOMELAB_DIR to the homelab clone}"
[ -d "$homelab" ] || fail "$homelab is not a directory"
for f in "${EXTRA_PATHS[@]}" "${SQLITE_DBS[@]}"; do
  [ -e "$f" ] || fail "$f does not exist"
done
if [ -n "$KUMA_CONTAINER" ]; then
  # Without db-config.json this is an empty or wrong folder, not Uptime Kuma 2's data.
  [ -f "$KUMA_DATA/db-config.json" ] || fail "no db-config.json in KUMA_DATA"
fi
[ -n "$(find "$homelab" -name .env -print -quit)" ] || fail "no .env file under $homelab"

# Paths are stored relative to /, so a restore shows where each file came from.
tar_args=(--anchored)
for e in .git "${EXCLUDES[@]}"; do tar_args+=("--exclude=${homelab#/}/$e"); done
# Databases are copied separately, so their live files stay out.
for db in "${SQLITE_DBS[@]}"; do
  tar_args+=("--exclude=${db#/}" "--exclude=${db#/}-wal" "--exclude=${db#/}-shm")
done
[ -z "$KUMA_DATA" ] || tar_args+=("--exclude=${KUMA_DATA#/}")
tar_args+=(-C / "${homelab#/}")
for f in "${EXTRA_PATHS[@]}"; do tar_args+=("${f#/}"); done

if [ "$mode" = --list ]; then
  echo "Largest files that would be archived (bytes, path):"
  tar -cf - "${tar_args[@]}" | tar -tvf - | sort -k3 -nr | awk 'NR <= 15 { print $3, $6 }'
  echo "Archive size, compressed, in bytes (without the databases below):"
  tar -czf - "${tar_args[@]}" | wc -c
  echo "Databases:"
  for f in "${SQLITE_DBS[@]}" ${KUMA_DATA:+"$KUMA_DATA"}; do du -sh "$f"; done
  exit 0
fi

command -v age >/dev/null || fail "age is not installed"
recipient="${AGE_RECIPIENT:?set AGE_RECIPIENT to the age public key}"
dest="${BACKUP_DIR:?set BACKUP_DIR to the folder for this host on the NAS}"
[ -d "$dest" ] && [ -w "$dest" ] || fail "$dest is missing or not writable"
# Refuse to write to local disk if the NFS share isn't mounted.
case "$(findmnt -T "$dest" -n -o FSTYPE)" in
  nfs*) ;;
  *) fail "$dest is not on an NFS mount" ;;
esac

stage="$(mktemp -d /var/tmp/home-backup.XXXXXX)"
out="$dest/home-$NAME-$(date -u +%Y%m%dT%H%M%SZ).tar.gz.age"
stopped=0 done_ok=0

ping_monitor() { # up|down
  [ -n "$PUSH_URL" ] || return 0
  # Retries cover Uptime Kuma still starting after its own copy.
  curl -fsS -g -m 20 --retry 10 --retry-delay 6 --retry-all-errors -o /dev/null \
    "${PUSH_URL%%\?*}?status=$1&msg=backup-$1" || echo "home-backup: could not reach the monitor" >&2
}

start_kuma() {
  [ "$stopped" = 1 ] || return 0
  docker start "$KUMA_CONTAINER" >/dev/null && stopped=0
}

cleanup() {
  start_kuma || echo "home-backup: start $KUMA_CONTAINER by hand" >&2
  rm -rf -- "${stage:?}" "${out:?}.part"
  [ "$done_ok" = 1 ] || ping_monitor down
}
trap cleanup EXIT

# SQLite's online backup gives a consistent copy while the service runs.
for db in "${SQLITE_DBS[@]}"; do
  copy="$stage/databases/${db#/}"
  mkdir -p "$(dirname "$copy")"
  sqlite3 "$db" ".timeout 30000" ".backup '$copy'"
  check="$(sqlite3 "$copy" 'PRAGMA integrity_check;')"
  [ "$check" = ok ] || fail "integrity check failed for $db: $check"
done

if [ "$PIHOLE" = 1 ]; then
  mkdir "$stage/pihole"
  (cd "$stage/pihole" && pihole-FTL --teleporter >/dev/null)
  [ -n "$(find "$stage/pihole" -name '*.zip' -size +0)" ] || fail "Pi-hole export is missing"
fi

# Uptime Kuma's embedded MariaDB can only be copied safely while it is stopped.
if [ -n "$KUMA_CONTAINER" ]; then
  running="$(docker inspect -f '{{.State.Running}}' "$KUMA_CONTAINER")"
  if [ "$running" = true ]; then
    stopped=1
    docker stop -t 60 "$KUMA_CONTAINER" >/dev/null
  fi
  cp -a -- "$KUMA_DATA" "$stage/uptime-kuma-data"
  start_kuma || fail "could not start $KUMA_CONTAINER"
fi

# tar exits 1 when a file changed while it was read: keep the archive, but say so.
set +e
tar -cf - "${tar_args[@]}" -C "$stage" . | gzip | age -r "$recipient" >"$out.part"
codes=("${PIPESTATUS[@]}")
set -e
[ "${codes[0]}" -le 1 ] || fail "tar failed (${codes[0]})"
[ "${codes[1]}" = 0 ] && [ "${codes[2]}" = 0 ] || fail "compression or encryption failed"
[ "${codes[0]}" = 0 ] || echo "home-backup: some files changed while being read" >&2
mv "$out.part" "$out"

# Keep the newest $KEEP archives.
find "$dest" -maxdepth 1 -name "home-$NAME-*.tar.gz.age" -printf '%f\n' | sort | head -n -"$KEEP" \
  | while read -r old; do rm -- "${dest:?}/${old:?}"; done

done_ok=1
echo "home-backup: wrote $out ($(stat -c %s "$out") bytes)"
ping_monitor up
