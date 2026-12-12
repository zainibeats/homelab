---
name: reflect
description: Use when the user asks to reflect, learn from the session, or update memory, typically at the end of a session. Turns what the conversation established into proposed edits to the agent-memory vault.
---

# Reflect

Turn this session into proposed edits to the `agent-memory` vault, show them to the user, and write only what the user approves.

The vault's `AGENTS.md` is the contract: it decides what belongs in memory and where it goes. This skill adds only the procedure.

## Procedure

1. **Load the contract.** Read the vault's `AGENTS.md`, `profile.md` and `preferences.md`, and the `description` of each file in `areas/` and `topics/`. Use `AGENTS.md`'s "Which side are you?" to know your side. Cloud agents reach the vault only through the `obsidian` MCP.
2. **Collect candidates** from the conversation: what the user stated or corrected, decisions made, and status changes to ongoing work.
3. **Sort each candidate** into one of three:
   - **Save**: it belongs in a curated file under the contract's scope.
   - **Task**: a reminder, or a suggestion the user deferred. A cloud agent writes it as a `task:` line in `handoff/cloud-to-local.md`. A local agent with TaskNotes creates the task itself.
   - **Skip**: give the reason in a few words.
4. **Draft each save.** Read the target file first. Prefer, in order: editing an existing line, adding a line, creating a file (only if no file's `description` or `aliases` covers the subject). A new or changed line holds only what the session states. When you change a line, drop any detail of the old line the session doesn't confirm still holds.
5. **Show the proposal** in the format below, then stop and wait for the user's reply. Nothing is written before the reply.
6. **Write the approved items.** Use the version from your read (`ifMatch`) and set `updated` to today. On a version conflict, re-read the file and re-apply once. If it conflicts again, report it and skip that item.
7. **Report** in one or two lines what was written.

## Proposal format

```
Memory updates (nothing written yet):
1. topics/networking.md, edit:
   "Reverse proxy: Traefik, on the Fedora box." → "Reverse proxy: Caddy (previously Traefik)."
   Source: "i'm done with traefik, let's switch to caddy"
2. topics/networking.md, add: "(Dec 2026) Switched from Traefik to Caddy: Traefik kept dropping Jellyfin websockets."
   Source: same message
Tasks (handoff/cloud-to-local.md):
3. task: Renew the homelab domain before 2027-01-05.
   Source: "remind me to renew the homelab domain before jan 5"
Skipped: Cloudflare token (secret); subject-only commits (in docs/CONVENTIONS.md); port-80 clash (play-by-play).

Reply "ok", the numbers to keep, or changes.
```

Every numbered item has a file and action, the exact text, and a `Source:` quoting the user or naming what was done in the session.
