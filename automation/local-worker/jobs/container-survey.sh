#!/usr/bin/env bash
# Job: container-survey
# Every container on the Pi 5 and the app server, with its status. No ports.
set -euo pipefail

[ "$#" -eq 0 ] || { echo "error: container-survey takes no parameters"; exit 2; }

for host in pi5 app-server; do
  if ! out=$(ssh -F /keys/config "$host" 'sudo /usr/local/sbin/agent-docker ps' 2>/dev/null); then
    echo "$host: unreachable"
    continue
  fi
  # Columns are separated by runs of 2+ spaces: name, image, status, ports.
  tail -n +2 <<<"$out" | awk -F '  +' -v h="$host" 'NF {print h ": " $1 " " $3}'
done
