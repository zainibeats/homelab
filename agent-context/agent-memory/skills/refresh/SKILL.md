---
name: refresh
description: Use when the user asks to refresh, clean up, prune or fact-check the agent-memory vault. Finds duplicated, stale and finished material, condenses it, and writes a fact-check brief for what only a local agent can verify.
---

# Refresh

Prune the `agent-memory` vault so every meaning lives in one place and every claim is still true. Claude Code runs this skill; local agents only answer its fact-check brief.

The vault's `AGENTS.md` is the contract: it decides what belongs where. `preferences.md` holds behaviour on top of it. This skill adds only the procedure.

## Procedure

1. **Baseline.** Run `vault-lint.py` (see this folder's parent README) and record each checked file's size. Read `AGENTS.md`, `preferences.md`, and the `description` of every file in `areas/`, `topics/` and `active/`.
2. **Close finished work.** For each `active/` file whose tasks are all ticked, move its lasting facts into the curated file its subject belongs to, repoint every `[[link]]` to that file, then delete the `active/` file.
3. **Condense long `active/` notes.** Move lasting facts into curated files first. Then compress the notes the work no longer needs into a short history line ending in the git hash of the last version that held them (`git log -1 --format=%h -- <file>`). Open tasks, decisions still in force and their reasons stay.
4. **Collapse duplicates.** For each meaning written in more than one file, keep it in its single source of truth (the contract for rules, `preferences.md` for behaviour, the curated file for facts) and replace the other copies with a `[[link]]` or delete them.
5. **List stale claims.** Mark each claim that a date, a closed task, a merged PR or a newer note contradicts. Fix the ones the vault or the repo can settle. The rest become fact-check claims.
6. **Write the fact-check brief** when step 5 left claims that need the private docs or a host. Use the vault's brief template. Each claim is a closed question with its expected answer and where to look, taken from the private docs map in the vault. The reply marks each claim **true**, **false** or **unknown**, with evidence. When the reply comes back, process it as the contract says and apply the corrections.
7. **Propose rule changes.** Changes to `AGENTS.md` or `preferences.md` go to the user as a numbered list with before and after text, and are written only once approved. Everything else from steps 2 to 5 is applied directly.
8. **Verify and report.** Run `vault-lint.py` again; it ends with no new findings. Report the files closed, condensed and changed, the before and after sizes, the brief ID if one went out, and the proposals waiting for approval.

## Done when

- Every `active/` file has at least one open task.
- Each meaning appears in one file; the others link to it.
- Every stale claim is fixed, in the fact-check brief, or listed in the report.
- `vault-lint.py` shows no new findings and every `[[link]]` resolves.
