#!/usr/bin/env bash
# Job: find-file <host> <name>
# Lists files with exactly this name on one host: path, size in bytes, date.
# Folders the agent user can't read are skipped.
set -euo pipefail

[ "$#" -eq 2 ] || { echo "error: usage find-file <host> <name>"; exit 2; }
host=$1 name=$2
[[ $host =~ ^(pi5|app-server)$ ]] || { echo "error: unknown host"; exit 2; }
[[ $name =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "error: bad file name"; exit 2; }

found=$(ssh -F /keys/config "$host" "find / -xdev -name '$name' -printf '%s %TY-%Tm-%Td %p\n' 2>/dev/null" || true)
count=0
while read -r size date path; do
  [ -n "$path" ] || continue
  path=$(sed -E 's#^/home/[^/]+#~#' <<<"$path")
  echo "file: $path size $size date $date"
  count=$((count + 1))
done <<<"$found"
echo "found: $count"
