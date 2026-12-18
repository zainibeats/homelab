---
name: reflect
description: Use when the user asks to reflect, learn from the session, or update memory, typically at the end of a session. Turns what the conversation established into proposed edits to the agent-memory vault.
---

# Reflect

Turn this session into proposed edits to the `agent-memory` vault, show them to the user, and write only what the user approves.

The vault's `AGENTS.md` is the contract: it decides what belongs in memory and where it goes. This skill adds only the procedure.

Local agents (e.g. pi) don't read or write the vault. Run steps 2, 3 and 5 from the conversation alone, then put the approved items in a note reply, `handoff/replies/note-<YYYYMMDD-HHMM>.md` (UTC), starting with "Cheyenne approved directly:", for Claude Code to file.

## Procedure

1. **Load the contract.** Read the vault's `AGENTS.md`, `profile.md` and `preferences.md`, and the `description` of each file in `areas/`, `topics/` and `active/`. Read it from the vault clone, or through the `obsidian` MCP where there is no clone.
2. **Collect candidates** from the conversation: what the user stated or corrected, decisions made, and status changes to ongoing work.
3. **Sort each candidate** into one of three:
   - **Save**: it belongs in a curated file under the contract's scope.
   - **Task**: a reminder, or a suggestion the user deferred. It goes as an unchecked task in the matching `active/` file (create one if none fits). Agents never use TaskNotes.
   - **Skip**: give the reason in a few words.
4. **Draft each save.** Read the target file first. Prefer, in order: editing an existing line, adding a line, creating a file (only if no file's `description` or `aliases` covers the subject). A new or changed line holds only what the session states. When you change a line, drop any detail of the old line the session doesn't confirm still holds.
5. **Show the proposal** in the format below, then stop and wait for the user's reply. Nothing is written before the reply.
6. **Write the approved items.** Set `updated` to today. Through the MCP, pass the version from your read (`ifMatch`); on a version conflict, re-read the file and re-apply once. If it conflicts again, report it and skip that item.
7. **Report** in one or two lines what was written.

## Proposal format

```
Memory updates (nothing written yet):
1. topics/networking.md, edit:
   "Reverse proxy: Traefik, on the Fedora box." → "Reverse proxy: Caddy (previously Traefik)."
   Source: "i'm done with traefik, let's switch to caddy"
2. topics/networking.md, add: "(Dec 2026) Switched from Traefik to Caddy: Traefik kept dropping Jellyfin websockets."
   Source: same message
Tasks:
3. active/domain-renewal.md, add task: "- [ ] Renew the homelab domain before 2027-01-05 (Cheyenne)"
   Source: "remind me to renew the homelab domain before jan 5"
Skipped: Cloudflare token (secret); subject-only commits (in docs/CONVENTIONS.md); port-80 clash (play-by-play).

Reply "ok", the numbers to keep, or changes.
```

Every numbered item has a file and action, the exact text, and a `Source:` quoting the user or naming what was done in the session.
