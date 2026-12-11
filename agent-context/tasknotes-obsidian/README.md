# TaskNotes / Obsidian Context

This directory is an AI agent context bundle for working with a separate personal Obsidian vault (PARA-organized) that uses the [TaskNotes](https://tasknotes.dev/) plugin for task management. The vault itself lives outside this repo (synced via Syncthing). Agents don't keep memory here; that goes in the separate [agent-memory vault](../agent-memory/README.md).

It isn't deployed by Compose. See [Deployment layout](#deployment-layout) for where each file needs to live.

## Who uses this

Two kinds of agent touch the vault, and this bundle is for only one of them. In this repo, `obsidian-vault/` is a gitignored symlink to the vault.

![Agent context and the Obsidian vault](https://assets.czaini.net/images/tasknotes-obsidian.drawio.svg)

| | Works in | Reads this bundle? | Writes to the vault? |
|---|---|---|---|
| **Agent A** (repo agent) | `homelab/` | No | No. It reads notes through the `obsidian-vault/` symlink and may at most drop a new capture into `0-Inbox/`. |
| **Agent B** (vault agent) | the vault | Yes: `AGENTS.md`, `.mcp.example.json`, and every skill below | Yes, through the skills, asking first where the rules say so |

The inbox is the handoff: Agent A leaves a capture in `0-Inbox/`, and Agent B later turns it into tasks and notes with the `inbox-processing` skill.

### Why symlinks

`obsidian-vault/` and `private-homelab-docs/` are symlinked into the repo instead of committed. A containerized agent that mounts only the homelab repo (e.g. Claude Code in Docker) can't follow the links, so the vault and private docs stay private. An agent on the host follows them for extra context.

## Contents

- **`AGENTS.md`** — vault-specific design notes: the PARA folder structure, TaskNotes' role within it, and the tagging strategy used to drive Obsidian's Graph View.
- **`skills/`** — agent skills, one folder per skill so each is discovered on its own.
  - **[`skills/tasknotes/`](skills/tasknotes/SKILL.md)** — creates, queries, and updates tasks. Vendored, see [Vendored skill](#vendored-skill).
  - **[`skills/vault-tagging/`](skills/vault-tagging/SKILL.md)** — adds and audits topic tags so notes cluster in Graph View.
  - **[`skills/vault-task-cleanup/`](skills/vault-task-cleanup/SKILL.md)** — audits tasks (missing statuses, empty tasks, done tasks not yet archived, tasks with no tags or project links) and proposes Update Status / Archive / Delete / Ignore for each issue.
  - **[`skills/inbox-processing/`](skills/inbox-processing/SKILL.md)** — turns quick captures in the vault's `0-Inbox/` into tasks and notes. It looks for an existing task or note to append to first, and never writes without confirmation.
- **`.mcp.example.json`** — template for the TaskNotes MCP server (`http://localhost:8080/mcp`). Deploy it as `.mcp.json` and enable the MCP Server toggle (Settings → TaskNotes → Integrations). It assumes the agent and Obsidian run on the same machine. If you turn on API authentication in the plugin, add an `Authorization: Bearer <token>` header (token under Settings → TaskNotes → Advanced → HTTP API). Setup and troubleshooting: `skills/tasknotes/references/tasknotes-help.md`.

## Deployment layout

This directory is the source copy kept for version control, so it isn't read in place. To actually take effect, its contents are placed into the Obsidian vault (the project root, e.g. `~/obsidian-vault`) matching each agent tool's own layout convention:

| Source (here) | Deployed to (vault root) |
|---|---|
| `AGENTS.md` | `AGENTS.md` |
| `.mcp.example.json` | `.mcp.json` (renamed) |
| `skills/*` | your agent's skills directory, one folder per skill (e.g. `.claude/skills/` or `.agents/skills/`) |

`AGENTS.md` is read from the project root by most agent tools (Pi, Cursor, Codex, OpenCode, and Claude Code when there is no `CLAUDE.md`). Gemini CLI needs `AGENTS.md` added to `context.fileName` in its settings. Skills need a tool-specific directory, and `.agents/skills/` is the documented project location for Pi.

`.mcp.json` is a narrower case. The example is set up for Pi, which has no built-in MCP support, so it uses the community `pi-mcp-adapter` package. The adapter reads a project-root `.mcp.json`, and `lifecycle` and `directTools` are its options. For another agent, find its docs on configuring MCP servers. For example, Claude Code needs `"type": "http"` added to the server entry, since it treats a `url` without a `type` as a configuration error.

Copy each folder under `skills/` as a sibling, since tools only discover `<skills-dir>/<name>/SKILL.md` one level deep.

The `.agents/` folder in the vault is the vault agent's own config. It is separate from this repo's `.agents/`, which configures the agent working on the homelab.

### Installing and updating

This repo is the source of truth. Make changes here and redeploy; edits made only to the deployed copy in the vault are overwritten the next time you copy.

Copy (re-run after any change here):

```bash
VAULT=~/obsidian-vault
cd ~/repos/homelab/agent-context/tasknotes-obsidian
cp AGENTS.md "$VAULT"/
cp -n .mcp.example.json "$VAULT"/.mcp.json   # -n keeps an existing .mcp.json
mkdir -p "$VAULT/.agents/skills"
rsync -a --delete skills/ "$VAULT/.agents/skills/"
```

`--delete` removes skills from the vault that no longer exist here, so don't keep other skills in `$VAULT/.agents/skills/`. Drop it if you do.

Or symlink the skills so updates here apply immediately:

```bash
mkdir -p "$VAULT/.agents/skills"
ln -sfn ~/repos/homelab/agent-context/tasknotes-obsidian/skills/* "$VAULT/.agents/skills/"
```

Syncthing syncs the symlinks, not their targets, and they point at a path that exists only on this machine. On other synced devices the skills will be broken, so use the copy method unless this is the only device that runs an agent on the vault.

### Vendored skill

`skills/tasknotes/` is a vendored copy of [vanillaflava/tasknotes-skill](https://github.com/vanillaflava/tasknotes-skill) (MIT, license included), unmodified. It is currently at upstream v5.0 (commit `f603ed9`, 2026-11-26) and targets TaskNotes plugin 5.0.x. To update, copy upstream's `tasknotes/` folder over it, and update the version and commit above. The other three skills are authored here.
