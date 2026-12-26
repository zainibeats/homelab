#!/usr/bin/env bash
# Post one fixed, detail-free message to the alerts room. The room is unencrypted.
# Settings: /etc/restic/matrix.env (server URL, room ID) and matrix-header (bot token).
set -euo pipefail

dir="${NOTIFY_DIR:-/etc/restic}"
case "${1:-}" in
  backup-failed) text="backup failed" ;;
  report-ready) text="Monday report ready" ;;
  *) echo "usage: $0 backup-failed|report-ready" >&2; exit 2 ;;
esac
. "$dir/matrix.env"
curl -fsS -m 30 --retry 3 -H "@$dir/matrix-header" -X PUT \
  -d "{\"msgtype\":\"m.text\",\"body\":\"$text\"}" \
  "$MATRIX_URL/_matrix/client/v3/rooms/$MATRIX_ROOM/send/m.room.message/$(date +%s%N)" >/dev/null
