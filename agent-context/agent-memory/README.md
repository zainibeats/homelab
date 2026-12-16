# Agent Memory

`agent-memory` is a dedicated Obsidian vault used as shared long-term memory for my agents, both local (e.g. pi) and cloud (e.g. Claude Code). It's separate from my personal vault ([TaskNotes Obsidian](../tasknotes-obsidian/README.md)).

Plain markdown is the source of truth. Obsidian is only a viewer, so no file depends on plugin syntax.

## Where it lives

- A git repo at `~/repos/agent-memory` on the workstation that syncs with a private Forgejo repo every 15 minutes (see Scripts). Never mirror it to GitHub.
- Symlinked into this repo as `agent-memory/` (gitignored).

## How agents reach it

- **`obsidian` MCP:** the vault runs the Obsidian Local REST API plus an MCP community plugin. Works from anywhere that can reach that host, containers included.
- **The symlink:** works on the host. In a container it's broken unless the vault is mounted.

## Who can reach what

| | homelab repo | agent-memory | Everything symlinked (private docs, personal vault, others) | TaskNotes |
|---|---|---|---|---|
| **Local agents** (e.g. pi) | full | only the brief it's given, and its reply | full | full |
| **Cloud agents** (e.g. Claude Code, container) | read/write | read/write (`obsidian` MCP) | none | none |

A local agent could read the whole vault, but by contract it doesn't (see below).

## Briefs and replies

Claude Code is the manager and keeps all the memory. A local agent is a technician: it gets one self-contained brief per job and reports back, without reading the vault. As the vault grew, pi increasingly ignored it, so the context it needs now comes inside the brief.

- `handoff/briefs/<ID>.md`: Claude Code writes one per job, with the goal, the homelab context for that job (sanitized), rules, exact steps and the reply format. For what it leaves out on purpose (addresses, hostnames), it points to the private docs or a quick check. The template is in the vault's `AGENTS.md`.
- `handoff/replies/<ID>.md`: the local agent creates it once, when done or blocked. It writes nothing else in the vault.
- IDs are `YYYYMMDD-N`, today's UTC date plus a counter, never reused.
- I start the local agent by hand with "do `handoff/briefs/<ID>.md`". pi is the default. Hermes is on standby for jobs that need host access, since it runs as the host user and pi is confined to the supervisor's container (Dec 16 2026; temporary). Claude Code then records the result, ticks tasks, files facts and deletes the brief and the reply.
- Until Dec 15 2026 this was one file per direction (`handoff/cloud-to-local.md`, `handoff/local-to-cloud.md`) with `ask#` lines. Separate files per job mean a local agent never edits a shared file.

## Human in the loop

For now I keep a human between Claude Code and the local agents, until I give them more trust and autonomy. A new reply can wake Claude Code automatically (see the scripts below). I run each local agent by hand on a brief. There are no crons, timers or file-triggered runs, for pi or Hermes.

Code changes to this repo take a different path: Claude Code dispatches pi straight into a worktree and opens a PR, with no vault brief. See [Two ways Claude delegates](../../automation/agent-loop/README.md#two-ways-claude-delegates).

## Scripts

- [`scripts/agent-memory-sync.sh`](./scripts/agent-memory-sync.sh) and [`scripts/systemd/`](./scripts/systemd/): a systemd user timer runs the sync script every 15 minutes; it commits any changes in the vault repo, then does `pull --rebase` and pushes. On a rebase conflict it aborts the rebase, logs, and exits non-zero — it never loops or force-pushes. An flock guard skips overlapping runs (the timer firing while a manual run is in flight used to race on FETCH_HEAD). Install by copying the script to `~/.local/bin/` and the units to `~/.config/systemd/user/`, then `systemctl --user enable --now agent-memory-sync.timer`.
- [`scripts/watch-local-to-cloud.sh`](./scripts/watch-local-to-cloud.sh): lets an open Claude Code session process pi's replies as they arrive. Claude Code gets a signed listener URL from the `obsidian` MCP (`events_get_listener_url`: emitter `metadataCache`, event `changed`, filter `{"glob": ["handoff/replies/*", {"var": "path"}]}`, `ttlSeconds` 1800; the event fires when a file is created and when it's modified) and runs the script under its `Monitor` tool. The script prints one line per burst of events under `handoff/replies/`, after 3 quiet seconds (`QUIET` env). The URL needs no API key. It expires, so re-arm with a new URL every 30 minutes. Start it by telling Claude Code "listen for pi's replies".
- [`scripts/watch-handoff-inotify.sh`](./scripts/watch-handoff-inotify.sh): the same wake-up for a Claude Code session on the local agent's host (ai-box), which mounts the vault clone instead of using the `obsidian` MCP. It runs `inotifywait` recursively on the clone's `handoff/` directory and prints the same `CHANGED` line for new or rewritten files under `handoff/replies/` after 3 quiet seconds, so it sees writes made straight to disk (by the local agent, `git pull` or an editor's rename) that the Obsidian event stream misses. Deletes don't wake it. No URL and no expiry; the `Monitor` tool still stops it after 30 minutes, so re-arm with the same command. Arguments: the vault clone (default: this repo's `agent-memory` symlink) and the folder under `handoff/` (default `replies`). Needs `inotify-tools` where it runs.

## Skills

- [`skills/reflect/`](./skills/reflect/SKILL.md): at the end of a session, when told to "reflect" or "update memory", proposes vault edits from the conversation, with a quoted source for each, and writes only what I approve. Symlinked into `.agents/skills/reflect`, so Claude Code and pi share it.

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it.
