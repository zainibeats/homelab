# Agent Memory

`agent-memory` is a dedicated Obsidian vault used as shared long-term memory for my agents: mainly Hermes Agent, sometimes pi, OpenCode or Claude Code on other devices. It's separate from my personal vault ([TaskNotes Obsidian](../tasknotes-obsidian/README.md)), which agents only read.

Plain markdown is the source of truth. Obsidian is only a viewer, so no file depends on plugin syntax.

## Where it lives

- Outside this repo, synced between devices by Syncthing.
- Symlinked into this repo as `agent-memory/` (gitignored).

## How agents reach it

- **`obsidian` MCP:** the vault runs the Obsidian Local REST API plus an MCP community plugin. Works from anywhere that can reach that host, containers included.
- **The symlink:** works on the host. In a container it's broken unless the vault is mounted.

## The contract

The vault's own `AGENTS.md` is the contract: what belongs there, where it goes, its format, and which agents may edit what. Read it before anything else in the vault. This README doesn't repeat it.
