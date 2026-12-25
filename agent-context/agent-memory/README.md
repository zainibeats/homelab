# Agent Memory

`agent-memory` is shared long-term memory for my agents, both local (pi, Hermes) and cloud (Claude Code). It's plain markdown in a git repo, so any editor can read it; I view it in Obsidian. It's separate from my personal vault ([TaskNotes Obsidian](../tasknotes-obsidian/README.md)).

## Where it lives

- A private Forgejo repo, cloned on each machine that runs agents (the workstation and the agent VM) and symlinked into this repo as `agent-memory/` (gitignored). Never mirror it to GitHub.
- Each clone syncs with Forgejo every 15 minutes (see Scripts).

## Vault layout

The real vault is private. [`example-vault/`](./example-vault/) is a small fictional one with the same shape: start a new vault by copying it, and the scripts below accept it in place of the real one.

```
AGENTS.md          the contract: who edits what, where things go, format (read first)
profile.md         lasting facts about me
preferences.md     how agents should act
GLOSSARY.md        one canonical term per thing
areas/<name>.md    ongoing projects, one per file
topics/<name>.md   durable facts by domain
active/<name>.md   in-flight work, one per effort: the agents' only task system
handoff/briefs/    one job for a local agent each, written by Claude Code
handoff/outbox/    one answer per brief, written by the local agent
handoff/replies/   the same answers, scrubbed by the scrub door
handoff/runs/      requests to start the local worker on a brief (never synced)
handoff/jobs/      requests for a fixed check (never synced)
```

What the scripts rely on:

- Every file starts with frontmatter: `name` (the filename stem), `description` (one line; the vault has no index, so this is how a file is found), `aliases`, `updated` (UTC date).
- `active/` files add `status` (`active`, `blocked`, `parked`, `done`), `owner` and, while the effort mostly waits on another, `depends_on: [<stem>]`. The body has `## Tasks` (`- [ ] what (who)`, ticked when done, never deleted; a deferred idea is an open task starting "Parked") and then `## Notes` (append-only, `- YYYY-MM-DD [agent] note`). When every task is ticked, the lasting facts move to curated files and the file is deleted.
- Files link each other with `[[wikilinks]]` by stem. No secrets, addresses, hostnames or ports anywhere.

## How agents reach it

- **The symlink or a mounted clone:** on the host, or in a container that mounts the clone.
- **`obsidian` MCP:** where Obsidian runs, its Local REST API plugin plus an MCP plugin serve the vault to agents that can reach that host, containers included.

## Who can reach what

| | homelab repo | agent-memory | Everything symlinked (private docs, personal vault, others) |
|---|---|---|---|
| **Local agents** on the host (Hermes, or pi outside a container) | full | only the brief it's given, and its reply | full |
| **Claude Code** (in a container) | read/write | read/write | none |

A local agent could read the whole vault, but by contract it doesn't (see below).

## Briefs and replies

Claude Code keeps the memory. A local agent gets one self-contained brief per job and reports back, without reading the vault.

- `handoff/briefs/<ID>.md`: Claude Code writes one per job, with the goal, the context for that job, rules, exact steps and the reply format. Addresses and hostnames stay out: the brief points to the private docs or a quick check instead. The template is in the vault's `AGENTS.md`.
- `handoff/outbox/<ID>.md`: the local agent creates it once, when done or blocked, and writes nothing else in the vault. The [scrub door](../../automation/local-worker/README.md#the-scrub-door) moves it, scrubbed, to `handoff/replies/` under the same name (the local worker's end in `-local-worker.md`). Claude Code reads only `replies/`.
- IDs are `YYYYMMDD-N`, today's UTC date plus a counter, never reused.
- On the agent VM, Claude Code starts the [local worker](../../automation/local-worker/README.md) on a brief with a run request, `handoff/runs/<ID>`. I start the others by hand ("do `handoff/briefs/<ID>.md`"): Hermes, for jobs on the agent VM's host, and pi on the workstation. Claude Code then records the result and deletes the brief and the reply.

Nothing else starts a local agent on a brief: no crons or timers. Code changes to this repo take a different path: Claude Code makes them itself in a worktree and opens a PR, with no vault brief. See [Who does what](../../automation/agent-loop/README.md#who-does-what).

## Scripts

- [`agent-memory-sync.sh`](./scripts/agent-memory-sync.sh) with the [systemd units](./scripts/systemd/): commits any changes, then `pull --rebase` and push. On a rebase conflict it aborts, logs and exits non-zero; it never force-pushes. Overlapping runs are skipped. Install:

  ```bash
  cp scripts/agent-memory-sync.sh ~/.local/bin/
  cp scripts/systemd/agent-memory-sync.service scripts/systemd/agent-memory-sync.timer ~/.config/systemd/user/
  systemctl --user enable --now agent-memory-sync.timer
  ```

- [`oci-notes-sync.sh`](./scripts/oci-notes-sync.sh): one-way copy of the OCI host's notes (the private `oci-notes` GitHub repo) into the vault's `mirrors/oci/`, with frontmatter added. It runs before the sync on the one host that mirrors them, through a [drop-in](./scripts/systemd/agent-memory-sync.service.d/oci-notes.conf), so the vault sync commits the result; a failed copy never blocks the sync. The copy is read-only: if it changed since the last run, the script skips and writes one `handoff/outbox/sync-oci-<time>.md` warning, which reaches `replies/` through the scrub door. Deleting the state file (`~/.local/state/oci-notes-sync/sha256`) lets the next run overwrite the edits. Install, with a read-only deploy key on `oci-notes`:

  ```bash
  git clone -c core.sshCommand="ssh -i ~/.ssh/oci_notes_deploy -o IdentitiesOnly=yes" git@github.com:<owner>/oci-notes.git ~/repos/oci-notes
  install -m 755 scripts/oci-notes-sync.sh ~/.local/bin/
  install -D -m 644 scripts/systemd/agent-memory-sync.service.d/oci-notes.conf ~/.config/systemd/user/agent-memory-sync.service.d/oci-notes.conf
  systemctl --user daemon-reload
  ```

- [`watch-handoff-inotify.sh`](./scripts/watch-handoff-inotify.sh): wakes a Claude Code session when a reply lands. It watches `handoff/replies/` in a vault clone with `inotifywait` and prints one `CHANGED` line per burst of writes. Run it under Claude Code's `Monitor` tool; arguments are the clone (default: the `agent-memory` symlink) and the `handoff/` subfolder (default `replies`). `Monitor` stops it after 30 minutes; re-arm with the same command. Needs `inotify-tools`.
- [`scrub-reply.py`](./scripts/scrub-reply.py): redacts a local agent's reply before Claude Code reads it, run by the [scrub door](../../automation/local-worker/README.md#the-scrub-door): IP and MAC addresses, ports, private keys, secrets (bearer and Proxmox tokens, `NAME=value` where the name holds TOKEN, KEY, SECRET or PASSWORD), the domains in `SCRUB_DOMAINS` (also with backslash-escaped dots, as in a regex), usernames in `/home/<name>/` paths other than `agent`, and real host names mapped to aliases from `--aliases` (one `<real-name> <alias>` per line, kept only where the local agent runs). It writes the redacted copy to stdout and never changes the file. Prints the redaction counts and exits 0 when clean, 1 when it redacted something, 2 on an error. Regex only: a backstop, not a guarantee.

- [`vault-lint.py`](./scripts/vault-lint.py): report-only checks of a vault clone (`mirrors/` is skipped: copies of other repos): frontmatter, broken links, orphans, oversize files, fully ticked `active/` files, stale handoff files, and IPs or host names (`--hosts` or `VAULT_LINT_HOSTS`). One finding per line; exits 0 when clean, 1 with findings, 2 on an error. Never edits.
- [`vault-dashboard.py`](./scripts/vault-dashboard.py): serves the vault as a read-only web dashboard: active efforts (each with its own page of tasks and notes), parked tasks, and briefs paired with their replies. `--serve PORT` rebuilds each page on every request. Never writes to the vault. Preview: `python3 scripts/vault-dashboard.py example-vault --serve 8090 --bind 127.0.0.1`, then open `http://127.0.0.1:8090/`. Deployed by the [vault-dashboard stack](../../automation/vault-dashboard/README.md).

## Skills

- [`skills/reflect/`](./skills/reflect/SKILL.md): at the end of a session, when told to "reflect" or "update memory", proposes vault edits from the conversation, with a quoted source for each, and writes only what I approve. Symlinked into `.agents/skills/reflect`, so Claude Code and pi share it.
- [`skills/refresh/`](./skills/refresh/SKILL.md): when told to "refresh" or clean up memory, closes finished `active/` files, condenses long notes, keeps each meaning in one file, and sends a fact-check brief for claims only a local agent can verify. Changes to the rules go to me first. Symlinked into `.agents/skills/refresh`.

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it; the [example vault's `AGENTS.md`](./example-vault/AGENTS.md) is a trimmed version of it.
