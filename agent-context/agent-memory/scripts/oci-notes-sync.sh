#!/usr/bin/env bash
# One-way copy of the OCI host's notes (GitHub repo oci-notes, main) into the vault's
# mirrors/oci/. Runs before agent-memory-sync.sh (ExecStartPre), which commits the result.
# The vault copy is read-only: if it changed since the last copy, skip, and warn once
# with a file in handoff/outbox/ (the scrub door publishes it in replies/). To discard vault edits, delete the state file.
set -euo pipefail

src="$HOME/repos/oci-notes"   # clone using a read-only deploy key (core.sshCommand)
vault="$HOME/repos/agent-memory"
dst="$vault/mirrors/oci"
state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/oci-notes-sync"
sums="$state_dir/sha256"
warned="$state_dir/warned"
export GIT_TERMINAL_PROMPT=0

mkdir -p "$state_dir" "$dst"
git -C "$src" pull -q --ff-only

if [ -s "$sums" ] && ! (cd "$dst" && sha256sum --quiet -c "$sums" >/dev/null 2>&1); then
  if [ ! -e "$warned" ]; then
    mkdir -p "$vault/handoff/outbox"
    printf '# OCI notes sync skipped\n\nThe vault copy in `mirrors/oci/` changed since the last sync, so it was not overwritten. Edit the notes in oci-notes instead. To discard the vault edits, delete `%s` and the next run overwrites them.\n' "$sums" \
      >"$vault/handoff/outbox/sync-oci-$(date -u +%Y%m%d-%H%M).md"
    touch "$warned"
  fi
  exit 0
fi

copy() { # <source file> <note name> <description>
  local tmp
  tmp="$(mktemp)"
  printf -- '---\nname: %s\ndescription: "%s"\nsource: "oci-notes %s, read-only copy: edit it in oci-notes"\nupdated: %s\n---\n\n' \
    "$2" "$3" "$(git -C "$src" log -1 --format=%h -- "$1")" "$(git -C "$src" log -1 --format=%cs -- "$1")" >"$tmp"
  cat "$src/$1" >>"$tmp"
  chmod 644 "$tmp"
  if cmp -s "$tmp" "$dst/$2.md"; then rm "$tmp"; else mv "$tmp" "$dst/$2.md"; fi
}
copy HOST.md oci-host "Current state of the OCI host: stacks, addresses, pinned versions, rules for working there"
copy HISTORY.md oci-history "Dated incidents, upgrades and changes on the OCI host, oldest first"
copy TODO.md oci-todo "Open items for the OCI host"

(cd "$dst" && sha256sum oci-host.md oci-history.md oci-todo.md) >"$sums"
rm -f "$warned"
