# Agent Loop

Claude Code supervises, pi does the work on a local model, and PRs on a private Forgejo repo gate every change. Forgejo mirrors `main` to the public GitHub repo. The supervisor container, built on [contagent](https://github.com/zainibeats/contagent) (my container image for running a coding agent as an unprivileged user, with Claude Code, tmux, gh, git, jq and Node), runs Claude Code (signed in with my subscription) under Remote Control so I can hand it tasks from my phone. Claude delegates edits to [pi](https://pi.dev) in a git worktree, and pi talks to Unsloth Studio on the host.

**Runs on:** the agent VM: a host with an NVIDIA GPU running Unsloth Studio natively (see the [ai-box README](../../terraform/proxmox/ai-box/README.md)).

## How it works

| Layer | Component |
| --- | --- |
| Trigger | Me, from the Claude app (phone or web), through [Remote Control](https://code.claude.com/docs/en/remote-control) |
| Supervisor | Claude Code in a [contagent](https://github.com/zainibeats/contagent) container, signed in with my subscription, run by `rc-loop.sh` under tmux and a systemd unit |
| Bridge | [`pi-delegate`](https://github.com/LarryStanley/pi-delegate), a Claude Code plugin that drives `pi --mode rpc` |
| Worker | pi in a git worktree, inside the same container |
| Inference | [Unsloth Studio](https://unsloth.ai) on the host GPU, OpenAI-compatible API |
| Gate | Forgejo branch protection; the agent opens PRs from a bot account. A push mirror publishes `main` to GitHub |

1. I send a task to the Remote Control session.
2. Claude plans and writes a brief naming the exact files, then dispatches it to pi in a fresh worktree.
3. Claude runs the checks, reviews pi's diff, and steers or retries.
4. Claude pushes an `agent/*` branch to Forgejo and opens a PR there. I approve and merge, and the mirror updates GitHub's `main`.

Design rules:

- One pi task at a time: an 8 GB GPU serves one worker.
- pi has one provider, the local Studio model. It never signs in to Claude or any cloud provider; only the `claude` binary uses the subscription.
- pi has no sandbox and can touch whatever the container mounts, so the container holds no production credentials.
- The repo is public (every merged commit reaches GitHub), so briefs, pi's reports and PR text never contain IPs, hostnames, domains, ports, MACs or IDs.
- The worker model is configuration: swapping it means loading another model in Studio and changing pi's model id.

## Two ways Claude delegates

Both call their task file a "brief", but they are separate paths.

| | Code work | Ops work |
|---|---|---|
| For | Changes to this repo | Host-side checks and changes, private-docs lookups, anything that isn't a PR to this repo |
| Worker | pi, through `pi_dispatch` | pi by default; [Hermes Agent](https://hermes-agent.nousresearch.com) (on standby) when the job needs host access that pi, in its container, lacks |
| Brief | `$WORKTREES_DIR/.briefs/<task>.md`, public (it goes in the PR) | `handoff/briefs/<ID>.md` in the agent-memory vault, private |
| Started by | Claude, from the supervisor | Me, by hand: "do `handoff/briefs/<ID>.md`". No crons |
| Result | A diff in a worktree; Claude checks it and opens a PR | A reply file, `handoff/replies/<ID>.md`; Claude records it |
| Procedure | [delegate-to-pi skill](../../.agents/skills/delegate-to-pi/SKILL.md) | [Briefs and replies](../../agent-context/agent-memory/README.md#briefs-and-replies) |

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

Containers can't reach Studio until the UFW rule in step 3 exists, because that rule needs the stack's network.

**3. Supervisor container and pi**

```bash
cp .env.example .env   # set CONTAGENT_IMAGE, REPO_DIR, VAULT_DIR, AGENT_SUBNET, HOST_UID, HOST_GID
mkdir -p /srv/agent/home/.pi/agent
cp pi/models.example.json /srv/agent/home/.pi/agent/models.json
cp pi/settings.example.json /srv/agent/home/.pi/agent/settings.json
# in both, replace <studio-model-id> with the id /v1/models reports (check below), and set
# contextWindow to its max_context_length. The key stays in /srv/agent/home/.studio-key (mode 600).
docker compose up -d --build
# allow the stack's network to reach Studio (see Routing & Ports), then check from that network
sudo ufw allow from <AGENT_SUBNET> to any port 8888 proto tcp
read -rs STUDIO_API_KEY && export STUDIO_API_KEY
docker run --rm --network agent-loop_default --add-host=host.docker.internal:host-gateway curlimages/curl -s \
  -H "Authorization: Bearer $STUDIO_API_KEY" http://host.docker.internal:8888/v1/models   # note the id with loaded: true
unset STUDIO_API_KEY
docker exec -it -u agent agent-supervisor claude
# inside: /login with your claude.ai account, accept workspace trust, then install the bridge:
#   /plugin marketplace add LarryStanley/pi-delegate
#   /plugin install pi-delegate@pi-delegate
#   /pi-delegate:setup
#   /exit
```

Smoke test pi in the container:

```bash
docker exec -it -u agent agent-supervisor bash -c \
  'mkdir -p /tmp/pi-test && cd /tmp/pi-test && git init -q && pi -p "Create hello.txt containing the word hi." && cat hello.txt'
```

Then, in `docker exec -it -u agent agent-supervisor claude`, ask for a trivial change through the [`delegate-to-pi`](../../.agents/skills/delegate-to-pi/SKILL.md) skill. Confirm the worktree, the diff and pi's report.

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

Last, a [gitleaks](https://github.com/gitleaks/gitleaks) pre-push hook, so no push from the container carries a secret gitleaks recognizes. Download the `linux_x64` release, check it against the release's checksums file, and put the binary in the container's `~/bin`. Then:

```bash
docker exec -it -u agent agent-supervisor bash -c '
  install -D -m 755 "$REPO_DIR/automation/agent-loop/pre-push" ~/.config/git/hooks/pre-push
  git config --global core.hooksPath ~/.config/git/hooks'
```

The hook scans only the commits being pushed and refuses the push on a finding. `core.hooksPath` is in the container's git config only, so it doesn't change hooks for other users of the clone. Forgejo has no CI runner (a dedicated runner VM wasn't worth its upkeep here), so turn Actions off on the Forgejo repo.

The host clone's `origin` stays GitHub, which is where deployed clones pull from. Worktrees start from `forgejo/main` and push to `forgejo`. Commits keep the bot's GitHub no-reply identity, because commit metadata becomes public through the mirror. PRs go through the Forgejo API, since `gh` only talks to GitHub (see [delegate-to-pi](../../.agents/skills/delegate-to-pi/SKILL.md)).

## Configuration

Variables are documented in [`.env.example`](./.env.example). Beyond those:

- **Live files outside the repo:** pi's config is at `$AGENT_HOME_DIR/.pi/agent/` and holds the Studio key. The loop and its settings are at `$AGENT_HOME_DIR/bin/rc-loop.sh` and `$AGENT_HOME_DIR/rc-settings.json`. A model swap is a PR to [`pi/models.example.json`](./pi/models.example.json) plus the same edit to the live file.
- **pi version:** pinned by `PI_VERSION`. Bump it and rebuild with `docker compose up -d --build`.
- **No Anthropic env vars:** never add `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` to the container. Each one blocks Remote Control.
- **`docker exec` needs `-u agent`:** it skips contagent's entrypoint, so without the flag Claude runs as root and looks for its login in `/root`.
- **Repo `.mcp.json`:** it must not list the obsidian MCP servers. In the container, Claude reads the vault files directly.
- **pi model entry:** `reasoning: true` with `thinkingFormat: "qwen-chat-template"` makes pi send `enable_thinking: false` at thinking level `off`. Without it, Studio's default (thinking on) spends the whole output budget on reasoning. `maxTokensField: "max_tokens"` stops pi sending `max_completion_tokens`, which non-OpenAI servers may ignore. Set `contextWindow` to the `max_context_length` that `/v1/models` reports; pi assumes 128000 otherwise.
- **Bridge:** `pi_dispatch` takes the brief as a file (`task_file`) and a `cwd` per call. Its defaults are thinking off and tools `read,write,edit`, but [delegate-to-pi](../../.agents/skills/delegate-to-pi/SKILL.md) adds `bash` and a short preamble: tested on the local model, pi without bash can't run its own checks and fails or claims they pass. Async completion notices only arrive in interactive CLI sessions, so in Remote Control use `mode: sync` or poll `pi_status`. `pi-delegate` has no release tags. Fallback bridge: [`pi-delegate-mcp`](https://github.com/howznguyen/pi-delegate-mcp), which is read-only unless `PI_DELEGATE_ALLOW_TOOLS=write,edit` is set.
- **Permissions:** the loop runs in the default permission mode, so risky actions become approval prompts on your phone. `rc-settings.json` starts with an empty allow list; add routine commands (`git worktree`, `git diff`, `git push forgejo`) once you know which prompts are noise.

## Routing & Ports

No published ports. The container reaches Studio at `host.docker.internal:8888` through `host-gateway`, and Remote Control only makes outbound HTTPS requests.

That traffic arrives from the stack's bridge network (`AGENT_SUBNET`), not the LAN, so the ai-box UFW rule for the LAN subnet doesn't cover it. Allow that subnet (step 3 runs this):

```bash
sudo ufw allow from <AGENT_SUBNET> to any port 8888 proto tcp
```

The container may reach the internet (Claude, GitHub) and the host itself (Studio), but on the LAN only Forgejo's HTTPS and the DNS servers. [`firewall.sh`](./firewall.sh) puts those limits in an `AGENT-LOOP` chain that `DOCKER-USER` jumps to for the stack's subnet, and [`systemd/agent-loop-firewall.service`](./systemd/agent-loop-firewall.service) applies them at boot, after Docker:

```bash
sudo install -m 755 firewall.sh /usr/local/sbin/agent-loop-firewall
printf 'FORGEJO_HOST=%s\nDNS_SERVERS="%s"\nAGENT_SUBNET=%s\n' '<forgejo-host>' '<lan-dns-ip>' '<AGENT_SUBNET>' | sudo tee /etc/default/agent-loop-firewall
sudo install -m 644 systemd/agent-loop-firewall.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now agent-loop-firewall
sudo iptables -S DOCKER-USER && sudo iptables -S AGENT-LOOP
```

If you added rules to `DOCKER-USER` by hand before, delete them first (`sudo iptables -L DOCKER-USER --line-numbers`, then `sudo iptables -D DOCKER-USER <n>`). Check from the container: Forgejo answers, and any other LAN address times out.

## Data & Backups

- `AGENT_HOME_DIR` (`/srv/agent/home`) holds the Claude login, pi config with the Studio key, the Forgejo token (`.config/forgejo.env`) and the loop files. Back it up, and treat it as secret.
- `WORKTREES_DIR` (`/srv/agent/worktrees`) holds task worktrees and briefs (`.briefs/`). It's disposable once the PRs are merged or closed.
- The repo and vault clones are backed up wherever they normally are.

## Troubleshooting

- **The Remote Control loop keeps restarting:** the login has probably expired. Run `docker exec -it -u agent agent-supervisor claude` and `/login`; the next pass recovers. Read the loop's output with `docker exec -it -u agent agent-supervisor tmux attach -t rc`.
- **Remote Control refuses to start:** it needs a full claude.ai login; API keys and `claude setup-token` tokens are refused ([docs](https://code.claude.com/docs/en/remote-control)). After about 10 minutes without network it exits, and the loop restarts it.
- **Remote Control gone after `docker compose up`:** recreating the container ends the tmux session, and systemd doesn't notice. Run `sudo systemctl restart agent-rc`.
- **`Workspace not trusted`:** the first `claude remote-control` run in step 4 wasn't done by hand in `REPO_DIR`.
- **pi times out or can't connect:** check the UFW rule above and `systemctl --user status unsloth-studio` (its log: `journalctl --user -u unsloth-studio`), then run the `/v1/models` curl from step 2.
- **`pi` or `claude`: command not found** in `docker exec … bash -lc`: a login shell runs `/etc/profile`, which resets `PATH` and drops `/opt/npm-global/bin`. Use `bash -c`.
- **Tool calls come back as plain text:** this is the model's chat template. Try another quant or model in Studio.
- **pi's replies are empty or cut off:** the model spent its output on thinking. Check that the model entry has `reasoning: true` with `thinkingFormat: "qwen-chat-template"` and that `defaultThinkingLevel` is `off` (see Configuration).
