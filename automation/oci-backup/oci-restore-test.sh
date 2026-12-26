#!/usr/bin/env bash
# Prove the latest restic snapshot can be restored. Runs as root and touches no live data.
#   oci-restore-test.sh          download the latest snapshot, check it, remove it
#   oci-restore-test.sh <dir>    check an already restored (or staged) copy, keep it
# Settings: /etc/restic/oci-backup.env.
set -euo pipefail
umask 077

env_file="${RESTIC_ENV:-/etc/restic/oci-backup.env}"
pg="restore-test-postgres-$$"
tmp=""

fail() { echo "oci-restore-test: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "run as root"

cleanup() {
  docker rm -fv "$pg" >/dev/null 2>&1 || true
  [ -n "$tmp" ] && rm -rf -- "$tmp"
  return 0
}
trap cleanup EXIT

if [ $# -gt 0 ]; then
  d="$1"
else
  command -v restic >/dev/null || fail "restic is not installed"
  set -a; . "$env_file"; set +a
  echo "Reading back everything stored in the repository..."
  restic check --read-data
  tmp="$(mktemp -d /var/tmp/oci-restore.XXXXXX)"
  restic restore latest --tag oci --target "$tmp"
  dump="$(find "$tmp" -type f -name synapse.dump -print -quit)"
  [ -n "$dump" ] || fail "the snapshot has no Matrix database"
  d="$(dirname "$(dirname "$dump")")"
fi
[ -d "$d/matrix" ] || fail "no restored copy found in $d"

echo "SQLite databases:"
while IFS= read -r db; do
  python3 -I - "$db" <<'PY'
import os, sqlite3, sys
result = sqlite3.connect(sys.argv[1]).execute("PRAGMA integrity_check").fetchone()[0]
print("  %s: %s" % (os.path.basename(sys.argv[1]), result))
sys.exit(result != "ok")
PY
done < <(find "$d/netbird/databases" "$d/grafana" -name '*.db')

echo "Matrix database, loaded into a throwaway Postgres:"
docker run -d --name "$pg" --network none -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16-alpine >/dev/null
ready=0
for _ in $(seq 60); do
  if docker exec "$pg" pg_isready -q -h 127.0.0.1 -U postgres; then ready=1; break; fi
  sleep 1
done
[ "$ready" = 1 ] || fail "throwaway Postgres did not start"
docker exec "$pg" createdb -U postgres -T template0 -E UTF8 --lc-collate=C --lc-ctype=C synapse
docker exec -i "$pg" pg_restore -U postgres -d synapse --no-owner --no-privileges --exit-on-error <"$d/matrix/synapse.dump"
for table in users rooms events; do
  n="$(docker exec "$pg" psql -U postgres -d synapse -Atc "SELECT count(*) FROM $table")"
  echo "  $table: $n"
  [ "$n" -gt 0 ] || fail "Matrix table $table is empty"
done

echo "Irreplaceable files:"
compgen -G "$d/matrix/synapse/*.signing.key" >/dev/null || fail "Matrix signing key missing"
echo "  Matrix signing key: present, media files: $(find "$d/matrix/synapse/media_store" -type f | wc -l)"
level="$(find "$d/minecraft/data" -name level.dat -print -quit)"
[ -n "$level" ] && gzip -t "$level" || fail "Minecraft world missing or damaged"
echo "  Minecraft world: level.dat reads"
[ -n "$(ls -A "$d/valheim/config/worlds_local")" ] || fail "Valheim worlds missing"
echo "  Valheim worlds: $(ls "$d/valheim/config/worlds_local" | wc -l) folders"
saves="$(find "$d/palworld/data/Pal/Saved/SaveGames" -name '*.sav' -size +0 | wc -l)"
[ "$saves" -gt 0 ] || fail "Palworld saves missing"
echo "  Palworld saves: $saves"

for f in netbird/server/cloudflare-dns-token settings/neko-oci/.env settings/ddclient/config/ddclient.conf \
  settings/homepage-oci/.env settings/monitoring-oci/.env settings/monitoring-oci/grafana-admin-password; do
  [ -s "$d/$f" ] || fail "$f is missing or empty"
done
echo "  Stack settings and DNS token: present"

echo "oci-restore-test: passed"
