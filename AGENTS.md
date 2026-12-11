# AGENTS.md

## Rules to Follow
- **Conciseness:** Be brief and direct unless asked for detail.
- **Verification:** Verify every command's success before proceeding.
- **Context First:** Prioritize project files, the External Knowledge & Resources section, and `agentmemory` over general knowledge.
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

## External Knowledge & Resources
*Symlinked; only on machines that have it. Ignored by Git*
- **Obsidian Vault:** Located at `obsidian-vault/`
  - Contains personal notes, work-in-progress information, intended changes, and writing style preferences.
  - Key areas include:
    - `1-Projects`: Specific project goals and plans.
    - `2-Areas/Homelab`: Infrastructure plans, reports, and overview docs.
    - `TaskNotes`: Current tasks and to-do lists.
  - Use this for project history, deep technical plans, prompt styles, and tracking open tasks.

- **Private Documentation:** Located at `private-homelab-docs/`
  - Contains the "facts" and "part two" documentation for the homelab.
  - Key areas include:
    - `hardware/`: Detailed hardware specifications and inventory.
    - `network/`: Network topology and configuration details.
    - `operations/`: Operational procedures and guides.
    - `services/`: Documentation for various services (e.g., users, storage).
    - `context/`: Environment-specific details.
  - Use this as the primary source for established technical facts and operational details.
