# AGENTS.md

## Rules to Follow
- **Conciseness:** Be brief and direct unless asked for detail.
- **Verification:** Verify every command's success before proceeding.
- **Context First:** Prioritize project files and the External Knowledge & Resources section over general knowledge.
- **Ambiguity:** Ask for clarification immediately if user intent is unclear.
- **Safety:** Do not perform destructive operations (deleting files, overwriting large configs) without confirming the current state first.
- **Principles:** Weigh every change against [`docs/PRINCIPLES.md`](./docs/PRINCIPLES.md), in its order: control, privacy, remove before adding, common over custom, automate with care. Only Cheyenne edits it.
- **Incremental Changes:** Always make smaller, iterative changes instead of large sweeping edits, writes, or tool calls in one pass.
- **Standards:**
  - Follow [`docs/CONVENTIONS.md`](./docs/CONVENTIONS.md) for stack layout, naming, and documentation.
  - Never run git state-changing commands (`stash`, `checkout`, `reset`, etc.) on deployed clones; see [Deploying](./docs/DEPLOYING.md).
  - For root-owned live files, write `<file>.new`, show the diff, and let the user copy it in.
  - Follow [Commits](./docs/CONVENTIONS.md#commits).
  - **Skills are read-only:** Don't edit files under `.agents/skills/`, directly or through symlinks (e.g. `~/.hermes/skills/`), unless Cheyenne asks for that change. Local agents propose changes in their reply or a note.

## Workflow
1. **Analyze:** Read the necessary files and gather context before suggesting any changes.
2. **Plan:** Provide a high-level plan of the changes you intend to make. Say what could be removed or simplified instead, and why anything new is needed. Wait for user approval if the change is significant.
3. **Execute:** Perform changes in small, logical increments.
4. **Verify:** After each major step, run a command (lint, test, or grep) to confirm the change worked as expected. Run `git diff` after modifying tracked files.

## Memory and Notes
- **Local agents (pi, Hermes or any other local model):** you are a local worker. Do only the brief Cheyenne names, `agent-memory/handoff/briefs/<ID>.md`: it holds all the context you need. Don't read anything else in `agent-memory/`, and write nothing there except the reply file the brief names, in `handoff/outbox/`. Claude Code keeps the memory, tasks and notes. Outside a brief, if Cheyenne asks you to pass something on, create `handoff/outbox/note-<YYYYMMDD-HHMM>.md` (UTC) in that vault with "Cheyenne told me directly: …".
- **Cloud agents (Claude Code):** you keep `agent-memory/`, following that vault's `AGENTS.md`; read it first. Facts go there, and so do tasks and notes for the user (in `active/`). Agents never use TaskNotes. Work for a local agent goes in a brief, as that vault's `AGENTS.md` describes.
- **Symlinked folders** (private docs, personal vault, and any others): local agents (e.g. pi) have full access. Cloud agents (e.g. Claude Code) can't reach them and use only this repo and `agent-memory/`; they get what they need from them through briefs. Plain `find` and `grep -r` skip symlinked folders: use `find -L` or `grep -R`.

## External Knowledge & Resources
*Symlinked instead of committed, so they stay private. Ignored by Git, and only on machines that have them: a containerized agent that mounts only this repo can't follow the links.*
- **Agent Memory:** Located at `agent-memory/`
  - Shared long-term memory for agents. Reach it through the `obsidian` MCP, or the symlink on the host. See [agent-context/agent-memory](./agent-context/agent-memory/README.md).

- **Personal Vault:** Located at `personal-vault/` (local agents only)
  - Personal Obsidian vault with TaskNotes. Follow its `AGENTS.md`. See [agent-context/tasknotes-obsidian](./agent-context/tasknotes-obsidian/README.md).

- **Private Documentation:** Located at `private-homelab-docs/`
  - Contains the "facts" and "part two" documentation for the homelab.
  - Key areas include:
    - `hardware/`: Detailed hardware specifications and inventory.
    - `network/`: Network topology and configuration details.
    - `operations/`: Operational procedures and guides.
    - `services/`: Documentation for various services (e.g., users, storage).
    - `context/`: Environment-specific details.
  - Use this as the primary source for established technical facts and operational details.
