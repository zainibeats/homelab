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

Cloud agents hand tasks to a local agent as `task:` lines in the vault's inbox, and the local agent files them in TaskNotes.

## Scripts

- [`scripts/watch-pi-asks.sh`](./scripts/watch-pi-asks.sh): lets an open Claude Code session answer pi's questions in `inbox/pi.md` as they arrive. Claude Code gets a signed listener URL from the `obsidian` MCP (`events_get_listener_url`: emitter `vault`, event `modify`, filter `{"==": [{"var": "path"}, "inbox/pi.md"]}`, `ttlSeconds` 1800) and runs the script under its `Monitor` tool. The script prints one line each time `inbox/pi.md` changes. The URL needs no API key. It expires, so re-arm with a new URL every 30 minutes. Start it by telling Claude Code "listen for pi's asks".

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it.
