# Deploying

Procedures and hazards for changing a running host. For naming and layout rules, see [CONVENTIONS](./CONVENTIONS.md).

## Deployed clones

Hosts run each stack straight from their clone, and the stacks bind-mount gitignored live files from it. In a deployed clone:

- Never `git stash`, `checkout`, `reset`, `switch` or `clean`. Git treats ignored files as expendable and overwrites any that share a path with a file tracked in the target commit. A running container keeps the old file until it restarts, so the breakage shows up days later.
- Before `git pull`, check that no untracked or ignored path you rely on is tracked upstream: `git cat-file -e origin/main:<path>` must fail.
- Untracking a live file (`git rm --cached`) deletes it on every host at its next pull, so back it up on each host first.
- Shell variables override `.env`. Some shells export `HOSTNAME` and `TZ`, which netbird-client, the game servers and wiki-js read, so run compose as `env -u HOSTNAME -u TZ docker compose ...` there.
- Dry-run before `up` (`docker compose --dry-run up -d`) to see which containers and networks it will recreate.

## Moving a stack folder

Migrate every host that runs it:

1. `docker compose down`
2. `git pull`
3. Move the gitignored live files to the new folder.
4. `docker compose up -d`
5. Confirm the project name with `docker compose ls`.

Never change the compose `name:` while doing this (see [Compose](./CONVENTIONS.md#compose)).

## Changing `.gitignore`

After changing `.gitignore`, check with `git check-ignore -v <path>` that live files are still ignored and examples are not.
