# Agent Memory

`agent-memory` is a dedicated Obsidian vault used as shared long-term memory for my agents, both local (e.g. pi) and cloud (e.g. Claude Code). It's separate from my personal vault ([TaskNotes Obsidian](../tasknotes-obsidian/README.md)).

Plain markdown is the source of truth. Obsidian is only a viewer, so no file depends on plugin syntax.

## Where it lives

- Outside this repo, synced between devices by Syncthing.
- Symlinked into this repo as `agent-memory/` (gitignored).

## How agents reach it

- **`obsidian` MCP:** the vault runs the Obsidian Local REST API plus an MCP community plugin. Works from anywhere that can reach that host, containers included.
- **The symlink:** works on the host. In a container it's broken unless the vault is mounted.

## Who can reach what

| | homelab repo | agent-memory | Everything symlinked (private docs, personal vault, others) | TaskNotes |
|---|---|---|---|---|
| **Local agents** (e.g. pi) | full | full | full | full |
| **Cloud agents** (e.g. Claude Code, container) | read/write | read/write (`obsidian` MCP) | none | none |

Cloud agents hand tasks to a local agent as `task:` lines in the vault's `handoff/cloud-to-local.md`, and the local agent files them in TaskNotes.

## Handoff files

One file per direction, so each agent knows where to write. Lines carry the writer's name: `- YYYY-MM-DD [agent-name] ...`.

- `handoff/cloud-to-local.md`: cloud agents write; local agents read and process.
- `handoff/local-to-cloud.md`: local agents write asks and replies only (they edit curated files and TaskNotes themselves); cloud agents read.
- Either side may ask: `ask#YYYYMMDD-N: question` in its own file (N starts at 1 each day). The answer is `re ask#YYYYMMDD-N: answer` in the other file.
- The reader of a file deletes each line once it has handled it.
- The vault `AGENTS.md` has a "Which side are you?" section so an agent can tell whether it's local or cloud before writing.

## Human in the loop

For now I keep a human between Claude Code and pi, until I give them more trust and autonomy. pi's lines in `handoff/local-to-cloud.md` can wake Claude Code automatically (see the script below). When Claude Code wants to reply to pi or hand it something, I run pi by hand. There are no file-triggered pi runs.

## Scripts

- [`scripts/watch-local-to-cloud.sh`](./scripts/watch-local-to-cloud.sh): lets an open Claude Code session answer pi's asks in `handoff/local-to-cloud.md` as they arrive. Claude Code gets a signed listener URL from the `obsidian` MCP (`events_get_listener_url`: emitter `vault`, event `modify`, filter `{"==": [{"var": "path"}, "handoff/local-to-cloud.md"]}`, `ttlSeconds` 1800) and runs the script under its `Monitor` tool. The script prints one line per burst of changes to `handoff/local-to-cloud.md`, after 3 quiet seconds (`QUIET` env). Claude Code's own deletes of answered asks also wake it; if nothing is open, it does nothing. The URL needs no API key. It expires, so re-arm with a new URL every 30 minutes. Start it by telling Claude Code "listen for pi's asks".

## Skills

- [`skills/reflect/`](./skills/reflect/SKILL.md): at the end of a session, when told to "reflect" or "update memory", proposes vault edits from the conversation, with a quoted source for each, and writes only what I approve. Symlinked into `.agents/skills/reflect`, so Claude Code and pi share it.

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it.
