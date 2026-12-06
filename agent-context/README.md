# Agent Context

Context for AI agents (`AGENTS.md` bundles, skills, MCP config) that run on my machines and work on things outside this repo, like my Obsidian vault. On machines that have it, the vault is symlinked into this repo as `obsidian-vault/` (gitignored), so an agent working on the homelab can read plans and tasks that aren't in the public repo. This folder tracks the context agents need to work in the vault. Nothing here is deployed by a Compose stack.

This is different from [`.agents/`](../.agents/), which holds the agent configuration for working on this repository itself.

- **[TaskNotes Obsidian](./tasknotes-obsidian/README.md)** - Context bundle for the Obsidian vault and its TaskNotes task management
