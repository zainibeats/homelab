# Agent Loop

Claude Code plans and writes changes to this repo, hands host work to the [local worker](../local-worker/README.md), and PRs on a private Forgejo repo gate every change. Forgejo mirrors `main` to the public GitHub repo. The supervisor container, built on [contagent](https://github.com/zainibeats/contagent) (my container image for running a coding agent as an unprivileged user, with Claude Code, tmux, gh, git, jq and Node), runs Claude Code (signed in with my subscription) under Remote Control so I can hand it tasks from my phone.

**Runs on:** the agent VM: a host with an NVIDIA GPU running Unsloth Studio natively (see the [ai-box README](../../terraform/proxmox/ai-box/README.md)).

## How it works

![Overview of the agent setup](https://assets.czaini.net/images/agent-supervisor-worker_overview.svg)

| Layer | Component |
| --- | --- |
| Trigger | Me, from the Claude app (phone or web), through [Remote Control](https://code.claude.com/docs/en/remote-control) |
| Supervisor | Claude Code in a [contagent](https://github.com/zainibeats/contagent) container, signed in with my subscription, run by `rc-loop.sh` under tmux and a systemd unit |
| Host work | pi in the [local worker](../local-worker/README.md) container, on a local model served by [Unsloth Studio](https://unsloth.ai) on the host GPU |
| Gate | Forgejo branch protection; the agent opens PRs from a bot account. A push mirror publishes `main` to GitHub |

1. I send a task to the Remote Control session.
2. Claude makes the change in a fresh git worktree, runs the checks and reviews its own diff.
3. Claude pushes an `agent/*` branch to Forgejo and opens a PR there. I approve and merge, and the mirror updates GitHub's `main`.

Design rules:

- The container holds no host keys, no private docs and no production credentials. Work that needs them goes to the local worker, whose replies are scrubbed.
- The repo is public (every merged commit reaches GitHub), so commits and PR text never contain IPs, hostnames, domains, ports, MACs or IDs.

## Who does what

| Work | Done by | Started by | Result |
|---|---|---|---|
| Changes to this repo | Claude, in a worktree | Me, by asking | A Forgejo PR ([Changing the repo](#changing-the-repo)) |
| Fixed read-only checks on the hosts | A [job](../local-worker/README.md#jobs): a reviewed script, no model | Claude, with a job request | `handoff/replies/<ID>-job.md` in the agent-memory vault |
| Investigations on the hosts, private-docs lookups | pi in the [local worker](../local-worker/README.md) container, on a brief | Claude, with a [run request](../local-worker/README.md#running-a-brief) that a systemd path unit picks up | `handoff/replies/<ID>-local-worker.md` |
| Work on the agent VM's host, which the local worker can't reach | [Hermes Agent](https://hermes-agent.nousresearch.com), on a brief | Me, by hand ("do `handoff/briefs/<ID>.md`") | `handoff/replies/<ID>.md` |

![Host work: briefs, jobs and replies](https://assets.czaini.net/images/agent-supervisor-worker_host-work.svg)

No brief starts on a cron. Briefs are private files in the vault: see [Briefs and replies](../../agent-context/agent-memory/README.md#briefs-and-replies).

### Changing the repo

![Repo changes, from task to deploy](https://assets.czaini.net/images/agent-supervisor-worker_repo-changes.svg)

`$REPO_DIR` is a deployed clone: never check out, reset or stash in it. `<task>` is a short kebab-case slug.

```bash
git -C "$REPO_DIR" fetch forgejo main
git -C "$REPO_DIR" worktree add "$WORKTREES_DIR/<task>" -b agent/<task> forgejo/main
cd "$WORKTREES_DIR/<task>"
# edit, run the checks, read the diff, then commit (docs/CONVENTIONS.md, Commits)
git push -u forgejo agent/<task>
. ~/.config/forgejo.env
jq -n --arg t "<commit subject>" --rawfile b <body-file> '{head: "agent/<task>", base: "main", title: $t, body: $b}' |
  curl -sf -X POST -H "Authorization: token $FORGEJO_TOKEN" -H 'Content-Type: application/json' \
    -d @- "$FORGEJO_URL/api/v1/repos/$FORGEJO_REPO/pulls" | jq -r .html_url
```

After the merge, remove the worktree (`git worktree remove`) and delete the branch. Claude never merges and never pushes to `main`.

## Prerequisites

- Docker Engine with Compose and the NVIDIA Container Toolkit. Unsloth Studio must be installed for the admin user and have an API key (Studio: avatar → Settings → API).
- A [contagent](https://github.com/zainibeats/contagent) image the VM can pull or has built.
- A clone of this repo and of the agent-memory vault on the VM. The repo clone must be on a clean `main`.
- The repo on a Forgejo server, mirrored to GitHub, and a Forgejo account for the agent (Setup, step 5).

## Setup

Run these on the VM as the admin user, from this folder unless noted.

**1. GPU and directories**

```bash
sudo docker run --rm --gpus all debian:trixie-slim nvidia-smi
sudo mkdir -p /srv/agent/{worktrees,home/bin}
sudo chown -R "$USER:$USER" /srv/agent
```

If you change `AGENT_HOME_DIR` or `WORKTREES_DIR` in `.env`, use those paths here and below.

**2. Studio as a service**

```bash
command -v unsloth   # the unit expects ~/.local/bin/unsloth
mkdir -p ~/.config/systemd/user
diff -u ~/.config/systemd/user/unsloth-studio.service systemd/unsloth-studio.service   # if one is installed already
install -m 644 systemd/unsloth-studio.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now unsloth-studio.service
sudo loginctl enable-linger "$USER"   # start at boot without a login
```

The supervisor doesn't use Studio. The local worker does, and needs its own UFW rule to reach it ([Routing & Ports](../local-worker/README.md#routing--ports)).

**3. Supervisor container**

```bash
cp .env.example .env   # set CONTAGENT_IMAGE, REPO_DIR, VAULT_DIR, AGENT_SUBNET, HOST_UID, HOST_GID
docker compose up -d --build
docker exec -it -u agent agent-supervisor claude
# inside: /login with your claude.ai account, accept workspace trust, then /exit
```

**4. Remote Control**

```bash
install -m 755 rc-loop.sh /srv/agent/home/bin/rc-loop.sh
cp rc-settings.example.json /srv/agent/home/rc-settings.json
docker exec -it -u agent agent-supervisor bash -c 'cd "$REPO_DIR" && claude remote-control'
# answer y to both prompts, check the session appears in the app, then Ctrl+C
sudo install -m 644 systemd/agent-rc.service /etc/systemd/system/agent-rc.service
sudo systemctl daemon-reload && sudo systemctl enable --now agent-rc.service
```

The same unit keeps Remote Control running for Claude Code in another container, on another host. Put the overrides in `/etc/default/agent-rc`:

```sh
RC_CONTAINER=<container>          # default agent-supervisor
RC_USER=agent                     # run as the container's non-root user, never root
REPO_DIR=<absolute working dir>   # if the container doesn't set it
RC_NAME=<name shown in the app>
RC_SPAWN=same-dir                 # if REPO_DIR isn't a git repo
```

The user's home must hold `bin/rc-loop.sh` and `rc-settings.json`, and its `~/.claude/.credentials.json` must be readable by that user. The unit starts the container if its restart policy didn't.

Then, in the container's `claude`, open `/config` and turn on **Push when actions required** and **Push when Claude decides**, and sign in to the Claude app with the same account. On the claude.ai account, turn on **Require trusted devices**: viewing or steering a session then needs an enrolled device and a sign-in under 18 hours old.

**5. Forgejo PR gate**

The repo's source of truth is a private repo on Forgejo. Its push mirror publishes `main` to GitHub, and only `main`: agent branches and PRs stay private.

1. On Forgejo, create the repo by migrating it from GitHub with full history, so both `main` branches match commit for commit. Protect `main`: only you push, and merging needs your approval.
2. Create a Forgejo account for the agent and add it to the repo as a collaborator with **Write**. Signed in as that account, create a token with repository read and write, scoped to this repo.
3. Write the token where the container can read it, as `/srv/agent/home/.config/forgejo.env` (mode 600): `FORGEJO_URL=<forgejo-url>`, `FORGEJO_REPO=<owner>/<repo>`, `FORGEJO_TOKEN=<token>`, and `FORGEJO_USER=<agent-account>` if it isn't `claude-code`. Claude reads it as `~/.config/forgejo.env` and never prints the token.
4. Push mirror: on GitHub, create a fine-grained token for this repo only with **Contents** and **Workflows** read and write. On the Forgejo repo, add a push mirror to the GitHub repo with that token, **Branch filter** `main` (empty would publish every branch) and sync on push. Check: push a throwaway branch to Forgejo; it must not appear on GitHub.
5. Lock GitHub: its `main` ruleset keeps **Repository admin** on the bypass list (the mirror's token acts as you), and the agent has no write access there.

Then give git in the container a Forgejo remote and the token:

```bash
docker exec -it -u agent agent-supervisor bash -c '
  cd "$REPO_DIR"
  git remote add forgejo <forgejo-url>/<owner>/<repo>.git
  install -D -m 700 automation/agent-loop/git-credential-forgejo ~/bin/git-credential-forgejo
  git config --global credential.<forgejo-url>.helper "$HOME/bin/git-credential-forgejo"
  git config --global url.<forgejo-url>/.insteadOf ssh://<forgejo-host>:<ssh-port>/'
```

The `insteadOf` line matters when the host uses an SSH remote for the shared clone: the container may only reach Forgejo's HTTPS, so it rewrites SSH URLs to HTTPS in its own git config and leaves the clone's remote alone.

Pushes are checked for secrets on the server, by Forgejo's [leak check](../../infrastructure/forgejo/README.md#leak-check), so the container needs no hook of its own. Forgejo has no CI runner (a dedicated runner VM wasn't worth its upkeep here), so turn Actions off on the Forgejo repo.

The host clone's `origin` stays GitHub, which is where deployed clones pull from. Worktrees start from `forgejo/main` and push to `forgejo`. Commits are authored as the repo's owner, and their metadata becomes public through the mirror. PRs go through the Forgejo API, since `gh` only talks to GitHub ([Changing the repo](#changing-the-repo)).

## Configuration

Variables are documented in [`.env.example`](./.env.example). Beyond those:

- **Live files outside the repo:** the loop and its settings are at `$AGENT_HOME_DIR/bin/rc-loop.sh` and `$AGENT_HOME_DIR/rc-settings.json`.
- **No Anthropic env vars:** never add `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` to the container. Each one blocks Remote Control.
- **`docker exec` needs `-u agent`:** it skips contagent's entrypoint, so without the flag Claude runs as root and looks for its login in `/root`.
- **Repo `.mcp.json`:** it must not list the obsidian MCP servers. In the container, Claude reads the vault files directly.
- **Permissions:** the loop runs in the default permission mode, so risky actions become approval prompts on your phone. `rc-settings.json` starts with an empty allow list; add routine commands (`git worktree`, `git diff`, `git push forgejo`) once you know which prompts are noise.

## Routing & Ports

No published ports. Remote Control only makes outbound HTTPS requests.

The container may reach the internet (Claude, GitHub), but on the LAN only Forgejo's HTTPS and the DNS servers. [`firewall.sh`](./firewall.sh) puts those limits in an `AGENT-LOOP` chain that `DOCKER-USER` jumps to for the stack's subnet, and [`systemd/agent-loop-firewall.service`](./systemd/agent-loop-firewall.service) applies them at boot, after Docker:

```bash
sudo install -m 755 firewall.sh /usr/local/sbin/agent-loop-firewall
printf 'FORGEJO_HOST=%s\nDNS_SERVERS="%s"\nAGENT_SUBNET=%s\n' '<forgejo-host>' '<lan-dns-ip>' '<AGENT_SUBNET>' | sudo tee /etc/default/agent-loop-firewall
sudo install -m 644 systemd/agent-loop-firewall.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now agent-loop-firewall
sudo iptables -S DOCKER-USER && sudo iptables -S AGENT-LOOP
```

If you added rules to `DOCKER-USER` by hand before, delete them first (`sudo iptables -L DOCKER-USER --line-numbers`, then `sudo iptables -D DOCKER-USER <n>`). Check from the container: Forgejo answers, and any other LAN address times out. Traffic to the VM itself goes through UFW instead, which needs no rule for this stack.

## Data & Backups

- `AGENT_HOME_DIR` (`/srv/agent/home`) holds the Claude login, the Forgejo token (`.config/forgejo.env`) and the loop files. Back it up, and treat it as secret.
- `WORKTREES_DIR` (`/srv/agent/worktrees`) holds task worktrees. It's disposable once the PRs are merged or closed.
- The repo and vault clones are backed up wherever they normally are.

## Troubleshooting

- **The Remote Control loop keeps restarting:** the login has probably expired. Run `docker exec -it -u agent agent-supervisor claude` and `/login`; the next pass recovers. Read the loop's output with `docker exec -it -u agent agent-supervisor tmux attach -t rc`.
- **Remote Control refuses to start:** it needs a full claude.ai login; API keys and `claude setup-token` tokens are refused ([docs](https://code.claude.com/docs/en/remote-control)). After about 10 minutes without network it exits, and the loop restarts it.
- **Remote Control gone after `docker compose up`:** recreating the container ends the tmux session, and systemd doesn't notice. Run `sudo systemctl restart agent-rc`.
- **`Workspace not trusted`:** the first `claude remote-control` run in step 4 wasn't done by hand in `REPO_DIR`.
- **`claude`: command not found** in `docker exec … bash -lc`: a login shell runs `/etc/profile`, which resets `PATH` and drops `/opt/npm-global/bin`. Use `bash -c`.
