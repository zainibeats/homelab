# Agent Context

Context for AI agents (`AGENTS.md` bundles, skills, MCP config) that work on things outside this repo, like my personal Obsidian vault and the agent-memory notes. The `agent-memory` repo is symlinked in as `agent-memory/` (gitignored), so an agent working on the homelab can read memory that isn't in the public repo. Nothing here is deployed by a Compose stack.

This is different from [`.agents/`](../.agents/), which holds the agent configuration for working on this repository itself.

- **[TaskNotes Obsidian](./tasknotes-obsidian/README.md)** - Context bundle for the Obsidian vault and its TaskNotes task management
- **[Agent Memory](./agent-memory/README.md)** - Shared long-term memory for agents, as plain markdown in git
