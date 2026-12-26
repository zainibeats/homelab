#!/usr/bin/env bash
# Back up the OCI host's stateful stacks with restic. Runs as root, stops nothing.
#   oci-backup.sh               stage, check, upload, apply retention, remove the staged copy
#   oci-backup.sh --stage-only  stage and check, keep the copy, upload nothing
# Settings: /etc/restic/oci-backup.env (restic repository, keys, password file, HOMELAB_DIR).
set -euo pipefail
umask 077

env_file="${RESTIC_ENV:-/etc/restic/oci-backup.env}"
if [ -r "$env_file" ]; then set -a; . "$env_file"; set +a; fi
repo="${HOMELAB_DIR:?set HOMELAB_DIR to the homelab clone in $env_file}"
stage="${STAGE_DIR:-/var/backups/oci-backup}/data"
volumes="${VOLUMES_DIR:-/var/lib/docker/volumes}"
minecraft=minecraft-server-01

mode="${1:-upload}"
case "$mode" in upload | --stage-only) ;; *) echo "usage: $0 [--stage-only]" >&2; exit 2 ;; esac

fail() { echo "oci-backup: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "run as root"
if [ "$mode" = upload ]; then
  command -v restic >/dev/null || fail "restic is not installed"
  restic unlock >/dev/null # removes only stale locks, e.g. after a reboot mid-run
  restic cat config >/dev/null || fail "cannot open the repository"
fi

mkdir -p "$(dirname "$stage")"
exec 9>"$(dirname "$stage")/lock"
flock -n 9 || fail "another run is in progress"

saving_paused=0
cleanup() {
  [ "$saving_paused" = 1 ] && { docker exec "$minecraft" rcon-cli save-on >/dev/null || echo "oci-backup: run save-on by hand" >&2; }
  [ "$mode" = upload ] && rm -rf -- "$stage"
  return 0
}
trap cleanup EXIT
rm -rf -- "$stage"

# copy <source dir> <destination under the stage> <paths relative to source...>
# tar fails if a file changes while it is read (a running game server saving), so
# try again until one pass is clean. Log folders change constantly and are left out.
copy() {
  local src="$1" dst="$stage/$2" try; shift 2
  mkdir -p "$dst"
  for try in 1 2 3 4 5; do
    tar -C "$src" -cf - --exclude=logs "$@" | tar -C "$dst" -xpf - && return 0
    [ "$try" = 5 ] || sleep 10
  done
  fail "could not get a clean copy of $src"
}

# Consistent copy of a live SQLite database, then an integrity check.
sqlite_copy() {
  mkdir -p "$(dirname "$2")"
  python3 -I - "$1" "$2" <<'PY'
import sqlite3, sys, urllib.parse
src = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(sys.argv[1]), uri=True, timeout=30)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
result = dst.execute("PRAGMA integrity_check").fetchone()[0]
dst.close()
if result != "ok":
    sys.exit("integrity check failed for %s: %s" % (sys.argv[1], result))
PY
}

# Matrix: database first, so the media it refers to is already there.
m="$repo/utilities/matrix"
mkdir -p "$stage/matrix"
docker exec synapse-postgres pg_dump -U synapse -Fc synapse >"$stage/matrix/synapse.dump"
docker exec -i synapse-postgres pg_restore -l <"$stage/matrix/synapse.dump" >/dev/null
copy "$m" matrix synapse .env element/config.json livekit/livekit.yaml

# NetBird: databases, certificates and config. Location databases are downloadable.
data="$volumes/netbird_netbird_data/_data"
[ -f "$data/store.db" ] || fail "NetBird store.db not found"
for db in "$data"/*.db; do
  case "${db##*/}" in geonames*) continue ;; esac
  sqlite_copy "$db" "$stage/netbird/databases/${db##*/}"
done
copy "$volumes/netbird_netbird_traefik_letsencrypt/_data" netbird/letsencrypt .
copy "$volumes/netbird_netbird_proxy_certs/_data" netbird/proxy-certs .
copy "$repo/networking/netbird-server" netbird/server \
  .env config.yaml dashboard.env proxy.env traefik-dynamic.yaml cloudflare-dns-token crowdsec
copy "$repo/networking/netbird-client" netbird/client .env netbird

sqlite_copy "$volumes/monitoring-oci_grafana-data/_data/grafana.db" "$stage/grafana/grafana.db"

# Live settings of the other stacks. They are gitignored, so they exist only on this host.
copy "$repo/utilities/neko-oci" settings/neko-oci .env
copy "$repo/networking/ddclient" settings/ddclient config
copy "$repo/infrastructure/homepage-oci" settings/homepage-oci .env
copy "$repo/monitoring/monitoring-oci" settings/monitoring-oci .env grafana-admin-password

# Games. Minecraft stops saving while its files are copied.
copy "$repo/gaming/palworld" palworld .env netbird data/Pal/Saved data/backups
copy "$repo/gaming/valheim" valheim .env netbird config
if [ "$(docker inspect -f '{{.State.Running}}' "$minecraft" 2>/dev/null || true)" = true ]; then
  saving_paused=1
  docker exec "$minecraft" rcon-cli save-off >/dev/null
  docker exec "$minecraft" rcon-cli save-all flush >/dev/null
fi
copy "$repo/gaming/minecraft" minecraft .env netbird config data
if [ "$saving_paused" = 1 ]; then
  docker exec "$minecraft" rcon-cli save-on >/dev/null
  saving_paused=0
fi

# Refuse to upload a set that is missing something irreplaceable.
compgen -G "$stage/matrix/synapse/*.signing.key" >/dev/null || fail "Matrix signing key missing"
[ -n "$(ls -A "$stage/valheim/config/worlds_local")" ] || fail "Valheim worlds missing"
[ -n "$(find "$stage/minecraft/data" -name level.dat -print -quit)" ] || fail "Minecraft world missing"
[ -n "$(find "$stage/palworld/data/Pal/Saved/SaveGames" -name '*.sav' -print -quit)" ] || fail "Palworld save missing"

du -sh "$stage"/*
if [ "$mode" = --stage-only ]; then
  echo "oci-backup: staged and checked in $stage, nothing uploaded"
  exit 0
fi
(cd "$stage" && restic backup --tag oci --host oci .)
echo "oci-backup: uploaded"

# Retention runs only after a successful upload, and only on this script's snapshots.
restic forget --tag oci --host oci --group-by host,tags \
  --keep-daily 7 --keep-weekly 4 --keep-monthly 3 --prune
restic check
