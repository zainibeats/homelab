#!/usr/bin/env bash
# Job: find-file <host> <name>
# Lists files with exactly this name on one host: path, size in bytes, date.
# Folders the agent user can't read are skipped and counted.
set -euo pipefail

[ "$#" -eq 2 ] || { echo "error: usage find-file <host> <name>"; exit 2; }
host=$1 name=$2
[[ $host =~ ^(pi5|app-server)$ ]] || { echo "error: unknown host"; exit 2; }
[[ $name =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "error: bad file name"; exit 2; }

# find exits non-zero when it meets folders it can't read; only ssh's 255 is a failure.
rc=0
found=$(ssh -F /keys/config "$host" "find / -xdev -name '$name' -printf 'F %s %TY-%Tm-%Td %p\n' 2>&1" ) || rc=$?
[ "$rc" -ne 255 ] || { echo "error: $host unreachable"; exit 1; }
count=0 skipped=0
while read -r tag size date path; do
  case $tag in
    F) path=$(sed -E 's#^/home/[^/]+#~#' <<<"$path")
       echo "file: $path size $size date $date"
       count=$((count + 1)) ;;
    find:) skipped=$((skipped + 1)) ;;
  esac
done <<<"$found"
echo "found: $count"
echo "unreadable-folders: $skipped"
