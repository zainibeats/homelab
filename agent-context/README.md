# Agent Context

Context for AI agents (`AGENTS.md` bundles, skills, MCP config) that work on things outside this repo, like my Obsidian vault. It lives here because that work is relevant to the homelab: the vault is symlinked in as `obsidian-vault/` (gitignored), so an agent working on the homelab can read plans and tasks that aren't in the public repo. Nothing here is deployed by a Compose stack.

This is different from [`.agents/`](../.agents/), which holds the agent configuration for working on this repository itself.

- **[TaskNotes Obsidian](./tasknotes-obsidian/README.md)** - Context bundle for the Obsidian vault and its TaskNotes task management
