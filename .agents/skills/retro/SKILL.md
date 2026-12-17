---
name: retro
description: Use when the user asks for a retro or retrospective on a session. Proposes changes to the agents' environment (checks, steering files, skills, briefs, access) so future sessions go better. For what was learned about the user or the homelab, use reflect instead.
disable-model-invocation: true
---

# Retro

Find what in the agents' environment made this session slower, costlier or more error-prone than it needed to be, and propose fixes, most severe first. Write nothing until the user approves.

Reflect and retro differ in their output: reflect saves facts and decisions to the agent-memory vault; retro changes how agents work (checks, steering files, skills, briefs, access).

## Procedure

1. **Gather the evidence.** Use the session the user names, or the current one. List every point where work stalled, was redone, needed a correction from the user, or cost many tool calls. Each item quotes or names what happened.
2. **Read what exists** before proposing anything new: the repo's `AGENTS.md` and `docs/CONVENTIONS.md`, the skill(s) the session used, and the vault's `AGENTS.md` and `GLOSSARY.md` if the session touched them. A rule or check that already exists but didn't work is itself a finding.
3. **Sort each item** into one category below. Skip an item that has no fix the environment could provide, and say why in a few words.
4. **Draft one fix per item**, preferring in this order: a mechanical check (test, script, CI job, hook), a change to a skill or brief template, a pointer or glossary term, and only last a new line in an always-loaded file. Delete a steering line that changed nothing rather than adding another.
5. **Show the proposal** in the format below, ranked by severity (wrong or unsafe result first, then wasted time, then cost), and stop until the user replies.
6. **Apply what's approved.** Repo changes go on a branch and through a PR, following the repo's usual workflow. Vault changes go straight to the vault. Changes on a host or machine become a task for the user in the matching vault `active/` file.

## Categories

- **Checks**: a mistake a test, linter, script or the reply scrubber could have caught. Check first whether such a check exists and is wired in.
- **Conventions**: a violation of `docs/CONVENTIONS.md`, a convention it lacks, or one that is unclear. Mechanical ones become checks.
- **Steering files**: `AGENTS.md` files and skills that are too long, repeat another file, or hold a line that changed nothing this session.
- **Delegation**: a pi dispatch or local-agent brief that needed follow-ups, left stray files, or reported something untrue. The fix goes in `delegate-to-pi` or the vault's brief template.
- **Navigation**: something that took long to find. Add a pointer where the agent looked first.
- **Vocabulary**: a term that caused confusion or two names for one thing. Fix it in the vault's `GLOSSARY.md`.
- **Tool economy**: a slow or costly tool call, or a tool used where a cheaper one would do.
- **Access**: information the agent needed but couldn't reach. Never propose giving Claude Code host access or the private docs; propose a brief, a local-worker job or a read-only wrapper instead.

## Proposal format

```
Retro (nothing changed yet):
1. [Checks] pi left an untracked helper script in two dispatches.
   Fix: delegate-to-pi step 4 fails the review if `git status` shows files the brief didn't name.
   Where: repo PR.
2. [Vocabulary] "pi" was read as the Raspberry Pi.
   Fix: GLOSSARY.md entry "the Pi" with _Avoid_: pi (for the host).
   Where: vault.
Skipped: slow model download (outside the environment).

Reply "ok", the numbers to keep, or changes.
```

Every item has a category, what happened, the fix, and where it goes.
