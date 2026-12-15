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
| **Local agents** (e.g. pi) | full | full | full | full |
| **Cloud agents** (e.g. Claude Code, container) | read/write | read/write (`obsidian` MCP) | none | none |

Cloud agents hand work to a local agent as `ask#` lines in the vault's `handoff/cloud-to-local.md`, and the local agent replies with the result.

## Handoff files

One file per direction, so each agent knows where to write. Lines carry the writer's name: `- YYYY-MM-DD [agent-name] ...`.

- `handoff/cloud-to-local.md`: cloud agents write work for local agents and replies to their questions; local agents read it.
- `handoff/local-to-cloud.md`: local agents write results and their own questions; cloud agents read it.
- Each piece of work or question is `ask#YYYYMMDD-N: ...` in the writer's own file (N starts at 1 each day). The result or answer is `re ask#YYYYMMDD-N: ...` in the other file.
- Claude Code is the manager and local agents are technicians: a local agent does the work exactly as written and reports it in one line. Claude Code does the rest, including ticking tasks, filing facts and deleting handled lines in both files.
- The vault `AGENTS.md` has a "Which side are you?" section so an agent can tell whether it's local or cloud before writing.

## Human in the loop

For now I keep a human between Claude Code and pi, until I give them more trust and autonomy. pi's lines in `handoff/local-to-cloud.md` can wake Claude Code automatically (see the script below). When Claude Code wants to reply to pi or hand it something, I run pi by hand. There are no file-triggered pi runs.

## Scripts

- [`scripts/agent-memory-sync.sh`](./scripts/agent-memory-sync.sh) and [`scripts/systemd/`](./scripts/systemd/): a systemd user timer runs the sync script every 15 minutes; it commits any changes in the vault repo, then does `pull --rebase` and pushes. On a rebase conflict it aborts the rebase, logs, and exits non-zero — it never loops or force-pushes. An flock guard skips overlapping runs (the timer firing while a manual run is in flight used to race on FETCH_HEAD). Install by copying the script to `~/.local/bin/` and the units to `~/.config/systemd/user/`, then `systemctl --user enable --now agent-memory-sync.timer`.
- [`scripts/watch-local-to-cloud.sh`](./scripts/watch-local-to-cloud.sh): lets an open Claude Code session answer pi's asks in `handoff/local-to-cloud.md` as they arrive. Claude Code gets a signed listener URL from the `obsidian` MCP (`events_get_listener_url`: emitter `vault`, event `modify`, filter `{"==": [{"var": "path"}, "handoff/local-to-cloud.md"]}`, `ttlSeconds` 1800) and runs the script under its `Monitor` tool. The script prints one line per burst of changes to `handoff/local-to-cloud.md`, after 3 quiet seconds (`QUIET` env). Claude Code's own deletes of answered asks also wake it; if nothing is open, it does nothing. The URL needs no API key. It expires, so re-arm with a new URL every 30 minutes. Start it by telling Claude Code "listen for pi's asks".
- [`scripts/watch-handoff-inotify.sh`](./scripts/watch-handoff-inotify.sh): the same wake-up for a Claude Code session on the local agent's host (ai-box), which mounts the vault clone instead of using the `obsidian` MCP. It runs `inotifywait` on the clone's `handoff/` directory and prints the same `CHANGED` line after 3 quiet seconds, so it sees writes made straight to disk (by the local agent, `git pull` or an editor's rename) that the Obsidian event stream misses. No URL and no expiry; the `Monitor` tool still stops it after 30 minutes, so re-arm with the same command. Arguments: the vault clone (default: this repo's `agent-memory` symlink) and the file under `handoff/` (default `local-to-cloud.md`). Needs `inotify-tools` where it runs.

## Skills

- [`skills/reflect/`](./skills/reflect/SKILL.md): at the end of a session, when told to "reflect" or "update memory", proposes vault edits from the conversation, with a quoted source for each, and writes only what I approve. Symlinked into `.agents/skills/reflect`, so Claude Code and pi share it.

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it.
