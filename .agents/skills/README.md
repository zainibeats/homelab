# Skills

This directory contains custom skills for the coding agent.

## Available Skills

| Skill Name | Description |
| ----------- | ----------- |
| [`conventional-commits`](./conventional-commits/SKILL.md) | Write git commit messages following the Conventional Commits specification. |
| [`delegate-to-pi`](./delegate-to-pi/SKILL.md) | Hands a task to the local pi agent in a git worktree, checks and reviews the diff, then opens a Forgejo PR (agent loop). |
| [`docs-health-check`](./docs-health-check/SKILL.md) | Audit and repair project documentation to accurately reflect the current codebase. |
| [`proxmox-readonly`](./proxmox-readonly/SKILL.md) | Read-only queries against the Proxmox VE API — node status, guests, storage usage and recent tasks — via a GET-only wrapper. |
| [`reflect`](./reflect/SKILL.md) | Proposes agent-memory vault updates from the session and writes only what's approved. Symlink to [`agent-context/agent-memory/skills/reflect`](../../agent-context/agent-memory/skills/reflect/SKILL.md). |
| [`refresh`](./refresh/SKILL.md) | Prunes the agent-memory vault: closes finished work, condenses notes, collapses duplicates and writes a fact-check brief for stale claims. Symlink to [`agent-context/agent-memory/skills/refresh`](../../agent-context/agent-memory/skills/refresh/SKILL.md). |
| [`retro`](./retro/SKILL.md) | Proposes changes to the agents' environment after a session (checks, steering files, skills, briefs, access), most severe first; applies only what's approved. |
| [`searxng-search`](./searxng-search/SKILL.example.md) | Search the web via the local SearXNG instance with curl. |
| [`service-removal`](./service-removal/SKILL.md) | Guides the agent through the complete decommissioning of a service or feature from the homelab environment. |
| [`tasknotes`](./tasknotes/SKILL.md) | Creates, queries, and updates tasks in the TaskNotes vault. Symlink to [`agent-context/tasknotes-obsidian/skills/tasknotes`](../../agent-context/tasknotes-obsidian/skills/tasknotes/SKILL.md). |

`searxng-search` ships as `SKILL.example.md`. Copy it to `SKILL.md` (gitignored) and change the port to match your SearXNG instance.
