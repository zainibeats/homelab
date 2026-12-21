#!/usr/bin/env bash
# Job: route-check <service> [service ...]
# For each service, the HTTP status of <service>.<domain> and of the old
# <service>.home.<domain> through the app server's Traefik (404 = no router).
# The domain comes from JOB_DOMAIN; it never appears in the output.
set -euo pipefail

: "${JOB_DOMAIN:?error: JOB_DOMAIN not set}"
[ "$#" -ge 1 ] || { echo "error: usage route-check <service> [service ...]"; exit 2; }
for s in "$@"; do
  [[ $s =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]] || { echo "error: bad service name"; exit 2; }
done

# One SSH session; the remote loop prints "<service> <new> <old>".
# shellcheck disable=SC2016  # $n and $h expand on the remote host
ssh -F /keys/config app-server "for n in $*; do
  printf '%s' \"\$n\"
  for h in \$n.$JOB_DOMAIN \$n.home.$JOB_DOMAIN; do
    printf ' %s' \"\$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 --resolve \$h:443:127.0.0.1 https://\$h/)\"
  done
  echo
done" | while read -r name new old; do
  echo "$name: new $new old $old"
done
