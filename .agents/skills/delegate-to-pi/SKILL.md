---
name: delegate-to-pi
description: Hand a coding task to the local pi agent in its own git worktree, check and review its diff, then open a PR on Forgejo. Use in the agent-loop supervisor whenever a task should be done by pi rather than by Claude directly.
---

# Delegate to pi

The procedure for every task handed to pi in the [agent loop](../../../automation/agent-loop/README.md). Claude plans, writes the brief, checks and reviews. pi writes the change. A PR on the private Forgejo repo, which the owner approves, gates the merge; Forgejo then mirrors `main` to the public GitHub repo. Setup and background: the stack README.

## Public by default

The repo is public: every merged commit reaches GitHub through the mirror. Treat the brief, pi's report, commit messages, the PR title and the PR body as public too. Never put IPs, hostnames, domains, ports, MAC addresses or IDs (VM IDs, serials, account IDs, tokens) in any of them. Use placeholders (`<host>`, `<port>`) or describe the thing by role ("the inference endpoint"). If a task can't be described without them, stop and ask the owner.

## Procedure

Run one task at a time: the GPU serves one pi worker. `<task>` is a short kebab-case slug, for example `add-tz-to-agent-loop`. `$REPO_DIR` and `$WORKTREES_DIR` are set in the container.

1. **Worktree.** Start from an up-to-date `main`:

   ```bash
   git -C "$REPO_DIR" fetch forgejo main
   git -C "$REPO_DIR" worktree add "$WORKTREES_DIR/<task>" -b agent/<task> forgejo/main
   ```

   Never check out, reset or stash in `$REPO_DIR` itself. It is a deployed clone.

2. **Brief.** Write it to `$WORKTREES_DIR/.briefs/<task>.md` (run `mkdir -p` first), outside the worktree so it never gets committed. It contains:
   - **Goal:** one or two sentences.
   - **Files:** the exact repo-relative paths to read and to edit. pi gets no project context files, so name everything it needs.
   - **Steps:** numbered and concrete. Spell out new text when it matters.
   - **Check:** the command that proves the change works, which pi can run itself (a test command, a lint, a grep). pi runs it after each step; Claude runs it again in step 4.
   - **Done when:** an observable result, "change nothing else" and "create no other files".

   Follow the public rule above.

3. **Dispatch.** Call `pi_dispatch` with `task_file` set to the brief's absolute path and `cwd` set to `$WORKTREES_DIR/<task>`. Leave `provider` and `model` unset, so pi uses its local default.
   - Use `mode: "sync"`. Async completion notices come from a monitor that only runs in interactive CLI sessions, so a Remote Control session might never get one. For a long task, dispatch async and poll `pi_status`, then collect with `pi_result`.
   - Pass `tools: "read,write,edit,bash"` and `thinking: "off"`, and keep `no_context_files` at its default (true).
   - Pass the preamble below as `append_system_prompt`. It is only applied on a fresh dispatch, not on a resume.

   Why these settings: in a test on the local model (one code task scored by hidden checks), the plugin's defaults (no bash, thinking off) failed: pi couldn't run its tests, re-read its files and claimed they passed. With bash it passed every run. Thinking `low` added time and once used up the output limit. `medium` produced nothing. Loading the whole `AGENTS.md` made it worse. The short preamble was fastest.

   Preamble:

   ```text
   How to work:
   - Take the simplest approach that meets the brief.
   - Work in small increments: write a little, run the brief's check command, fix what fails, repeat.
   - Verify each step by running the check; never assume it passed.
   - Create no files the brief does not name.
   ```

4. **Check and review.** In the worktree, run the brief's check yourself and read `git -C "$WORKTREES_DIR/<task>" diff`. Compare the diff against the brief: right files, nothing extra, no secrets or identifiers.
   - If something is wrong, steer with a follow-up dispatch: write the fix to a new task file and pass `resume_session_id`. Say exactly what to fix. Do this at most twice.
   - pi has bash, so also check `git status` for stray files (helper scripts, runners) and skim `pi_transcript` for commands run outside the worktree.
   - Don't fix pi's work yourself. If it still fails after two follow-ups, stop at step 6.

5. **Commit and PR.** Commit in the worktree as the bot, following [Commits](../../../docs/CONVENTIONS.md#commits): Conventional Commits, subject line only, no trailers. The clone's own config carries the owner's identity and would win over the bot's global one, so pass the bot's identity on the command line:

   ```bash
   cd "$WORKTREES_DIR/<task>"
   git -c user.name="$(git config --global user.name)" -c user.email="$(git config --global user.email)" \
     commit -m "<conventional commit subject>"
   git log -1 --format='%an <%ae>'   # must show the bot account
   git push -u forgejo agent/<task>
   . ~/.config/forgejo.env
   jq -n --arg t "<conventional commit subject>" --rawfile b <body-file> \
     '{head: "agent/<task>", base: "main", title: $t, body: $b}' |
     curl -sf -X POST -H "Authorization: token $FORGEJO_TOKEN" -H 'Content-Type: application/json' \
       -d @- "$FORGEJO_URL/api/v1/repos/$FORGEJO_REPO/pulls" | jq -r .html_url
   ```

   Write the body file outside the worktree, for example `$WORKTREES_DIR/.briefs/<task>.pr.md`. It has three sections: **Brief** (the brief as sent), **pi's report** (its summary and the files it changed), and **Checks** (each command and its result, and the number of follow-up dispatches). Then send the owner the PR link. Never merge it yourself.

6. **On failure.** Don't push. Report to the owner what was asked, what pi changed, which check failed and its output. Leave the worktree for inspection.

7. **Cleanup.** After the PR is merged or closed, or the owner discards a failed task:

   ```bash
   git -C "$REPO_DIR" worktree remove "$WORKTREES_DIR/<task>"   # --force for a discarded task with uncommitted changes
   git -C "$REPO_DIR" branch -D agent/<task>
   git push forgejo --delete agent/<task>   # if it was pushed and Forgejo didn't delete it
   rm -f "$WORKTREES_DIR/.briefs/<task>".*
   ```

## Rules

- Never sign pi in to a cloud provider. pi only uses the `local` provider.
- Never put secrets or the identifiers listed above in a brief, commit or PR. See "Public by default".
- Never merge, and never push to `main`. The ruleset blocks it, and you must not try.
