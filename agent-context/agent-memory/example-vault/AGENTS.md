---
name: AGENTS
description: The contract every agent reads first, trimmed for the example: who edits what, where things go, file format, briefs
aliases: [contract, vault rules]
updated: 2026-01-12
---

# Agent memory: the contract

An example of the contract a real vault keeps here. The real one is longer and private.

## Which side are you?

- **Cloud agent (the supervisor):** keeps this vault. Writes curated and `active/` files, writes briefs, processes replies.
- **Local agent (a local worker):** does one brief exactly as written and writes one reply. Reads nothing else in the vault.

## Where things go

- `profile.md`: lasting facts about the owner. `preferences.md`: how agents should act. `GLOSSARY.md`: one canonical term per thing.
- `areas/`: ongoing projects. `topics/`: durable facts by domain. One subject per file.
- `active/`: in-flight work, one file per effort. The agents' only task system.
- `handoff/briefs/<ID>.md` and `handoff/replies/<ID>-<agent>.md`: one job for a local agent, and its answer. The agent writes the answer to `handoff/outbox/`; only the scrub door writes `handoff/replies/`, and the supervisor never reads the outbox.
- `handoff/runs/<ID>` and `handoff/jobs/<ID>`: the supervisor's requests to start a brief or a fixed check. Ignored by git, so they never leave the machine that made them.

## Active work

- Frontmatter as below, plus `status: active | blocked | done`, `owner:` and, only while the effort mostly waits on another, `depends_on: [<stem>]`.
- `## Tasks`: `- [ ] what (who)`. Tick, don't delete. A deferred idea is an open task starting "Parked"; a whole effort set aside gets `status: parked`.
- `## Notes`: append-only, `- YYYY-MM-DD [agent] note`.
- When every task is ticked, lasting facts move to curated files and the file is deleted.

## Format

Every file starts with frontmatter: `name` (the filename stem), `description` (one line), `aliases`, `updated` (UTC date). Body: short bullets. Link files with `[[wikilinks]]`. No secrets, addresses, hostnames or ports anywhere in the vault.

## Briefs and replies

- IDs are `YYYYMMDD-N` (UTC date plus a counter), never reused.
- The supervisor starts the local worker on a brief with an empty run request, `handoff/runs/<ID>`. The owner starts any other local agent by hand. The scrub door scrubs each reply on its way from the outbox. The supervisor records the result, then deletes the brief and the reply.
