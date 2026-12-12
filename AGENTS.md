# AGENTS.md

## Rules to Follow
- **Conciseness:** Be brief and direct unless asked for detail.
- **Verification:** Verify every command's success before proceeding.
- **Context First:** Prioritize project files and the External Knowledge & Resources section over general knowledge.
- **Ambiguity:** Ask for clarification immediately if user intent is unclear.
- **Safety:** Do not perform destructive operations (deleting files, overwriting large configs) without confirming the current state first.
- **Incremental Changes:** Always make smaller, iterative changes instead of large sweeping edits, writes, or tool calls in one pass.
- **Standards:**
  - Follow [`docs/CONVENTIONS.md`](./docs/CONVENTIONS.md) for stack layout, naming, and documentation.
  - Never run git state-changing commands (`stash`, `checkout`, `reset`, etc.) on deployed clones; see [Deploying](./docs/DEPLOYING.md).
  - For root-owned live files, write `<file>.new`, show the diff, and let the user copy it in.
  - Follow [Commits](./docs/CONVENTIONS.md#commits).

## Workflow
1. **Analyze:** Read the necessary files and gather context before suggesting any changes.
2. **Plan:** Provide a high-level plan of the changes you intend to make. Wait for user approval if the change is significant.
3. **Execute:** Perform changes in small, logical increments.
4. **Verify:** After each major step, run a command (lint, test, or grep) to confirm the change worked as expected. Run `git diff` after modifying tracked files.

## Memory and Notes
- **Facts worth remembering:** write them to `agent-memory/`, following that vault's `AGENTS.md`. Read it first.
- **Tasks or short notes for the user** (e.g. "investigate the Jellyfin errors"): use TaskNotes (a separate system in the personal vault). If you have the TaskNotes MCP, create the task. Otherwise append a `task:` line to `agent-memory/`'s `handoff/cloud-to-local.md` for a local agent (e.g. pi) to file, following that vault's `AGENTS.md`.
- **Symlinked folders** (private docs, personal vault, and any others): local agents (e.g. pi) have full access. Cloud agents (e.g. Claude Code) can't reach them and use only this repo and `agent-memory/`.

## External Knowledge & Resources
*Symlinked instead of committed, so they stay private. Ignored by Git, and only on machines that have them: a containerized agent that mounts only this repo can't follow the links.*
- **Agent Memory:** Located at `agent-memory/`
  - Shared long-term memory for agents. Reach it through the `obsidian` MCP, or the symlink on the host. See [agent-context/agent-memory](./agent-context/agent-memory/README.md).

- **Personal Vault:** Located at `personal-vault/` (local agents only)
  - Cheyenne's personal Obsidian vault with TaskNotes. Follow its `AGENTS.md`. See [agent-context/tasknotes-obsidian](./agent-context/tasknotes-obsidian/README.md).

- **Private Documentation:** Located at `private-homelab-docs/`
  - Contains the "facts" and "part two" documentation for the homelab.
  - Key areas include:
    - `hardware/`: Detailed hardware specifications and inventory.
    - `network/`: Network topology and configuration details.
    - `operations/`: Operational procedures and guides.
    - `services/`: Documentation for various services (e.g., users, storage).
    - `context/`: Environment-specific details.
  - Use this as the primary source for established technical facts and operational details.
