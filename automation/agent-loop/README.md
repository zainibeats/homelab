# Agent Loop

Claude Code supervises, pi does the work on a local model, and GitHub PRs gate every change. The supervisor container runs Claude Code (signed in with my subscription) under Remote Control so I can hand it tasks from my phone. Claude delegates edits to [pi](https://pi.dev) in a git worktree, and pi talks to Unsloth Studio on the host. The reasoning, decisions and open questions are in [PLAN.md](./PLAN.md). This README is the deploy order.

**Runs on:** the agent VM: a host with an NVIDIA GPU running Unsloth Studio natively (see the [ai-box README](../../terraform/proxmox/ai-box/README.md)).

## Two ways Claude delegates

Both call their task file a "brief", but they are separate paths.

| | Code work | Ops work |
|---|---|---|
| For | Changes to this repo | Host-side checks and changes, private-docs lookups, anything that isn't a PR to this repo |
| Worker | pi, through `pi_dispatch` | pi by default; Hermes (on standby) when the job needs host access that pi, in its container, lacks |
| Brief | `$WORKTREES_DIR/.briefs/<task>.md`, public (it goes in the PR) | `handoff/briefs/<ID>.md` in the agent-memory vault, private |
| Started by | Claude, from the supervisor | Me, by hand: "do `handoff/briefs/<ID>.md`". No crons |
| Result | A diff in a worktree; Claude checks it and opens a PR | A reply file, `handoff/replies/<ID>.md`; Claude records it |
| Procedure | [delegate-to-pi skill](../../.agents/skills/delegate-to-pi/SKILL.md) | [Briefs and replies](../../agent-context/agent-memory/README.md#briefs-and-replies) |

## Prerequisites

- Docker Engine with Compose and the NVIDIA Container Toolkit. Unsloth Studio must be installed for the admin user and have an API key (Studio: avatar → Settings → API).
- A contagent image the VM can pull or has built.
- A clone of this repo and of the agent-memory vault on the VM. The repo clone must be on a clean `main`.
- A GitHub machine account for the agent (PLAN.md, Phase 6).

## Setup

Run these on the VM as the admin user, from this folder unless noted. Each phase's "done when" check is in [PLAN.md](./PLAN.md).

**Phase 1: GPU and directories**

```bash
sudo docker run --rm --gpus all debian:trixie-slim nvidia-smi
sudo mkdir -p /srv/agent/{worktrees,home/bin}
sudo chown -R "$USER:$USER" /srv/agent
```

If you change `AGENT_HOME_DIR` or `WORKTREES_DIR` in `.env`, use those paths here and below.

**Phase 2: Studio as a service**

```bash
command -v unsloth   # the unit expects ~/.local/bin/unsloth
mkdir -p ~/.config/systemd/user ~/log
diff -u ~/.config/systemd/user/unsloth-studio.service systemd/unsloth-studio.service   # if one is installed already
install -m 644 systemd/unsloth-studio.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now unsloth-studio.service
sudo loginctl enable-linger "$USER"   # start at boot without a login
```

Containers can't reach Studio until the UFW rule in Phase 3 exists, because that rule needs the stack's network.

**Phase 3–4: Supervisor container and pi**

```bash
cp .env.example .env   # set CONTAGENT_IMAGE, REPO_DIR, VAULT_DIR, HOST_UID, HOST_GID
mkdir -p /srv/agent/home/.pi/agent
cp pi/models.example.json /srv/agent/home/.pi/agent/models.json
cp pi/settings.example.json /srv/agent/home/.pi/agent/settings.json
# in both, replace <studio-model-id> with the id /v1/models reports (check below), and set
# contextWindow to its max_context_length. The key stays in /srv/agent/home/.studio-key (mode 600).
docker compose up -d --build
# allow the stack's network to reach Studio (see Routing & Ports), then check from that network
sudo ufw allow from "$(docker network inspect agent-loop_default -f '{{(index .IPAM.Config 0).Subnet}}')" to any port 8888 proto tcp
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

**Phase 5: Remote Control**

```bash
install -m 755 rc-loop.sh /srv/agent/home/bin/rc-loop.sh
cp rc-settings.example.json /srv/agent/home/rc-settings.json
docker exec -it -u agent agent-supervisor bash -c 'cd "$REPO_DIR" && claude remote-control'
# answer y to both prompts, check the session appears in the app, then Ctrl+C
sudo install -m 644 systemd/agent-rc.service /etc/systemd/system/agent-rc.service
sudo systemctl daemon-reload && sudo systemctl enable --now agent-rc.service
```

Then turn on push notifications in `/config` and **Require trusted devices** on your account (PLAN.md, Phase 5).

**Phase 6: GitHub PR gate**

First create the bot account, its token and the ruleset on GitHub (PLAN.md, Phase 6). Then, with the bot's classic token saved in `/srv/agent/home/.gh-token` (mode 600):

```bash
docker exec -it -u agent agent-supervisor bash -c '
  git config --global user.name "<bot-account>"
  git config --global user.email "<bot-account-id>+<bot-account>@users.noreply.github.com"
  gh auth login --with-token < /home/agent/.gh-token && gh auth setup-git
  git config --global url."https://github.com/".insteadOf "git@github.com:"'
```

## Configuration

Variables are documented in [`.env.example`](./.env.example). Beyond those:

- **Live files outside the repo:** pi's config is at `$AGENT_HOME_DIR/.pi/agent/` and holds the Studio key. The loop and its settings are at `$AGENT_HOME_DIR/bin/rc-loop.sh` and `$AGENT_HOME_DIR/rc-settings.json`. A model swap is a PR to [`pi/models.example.json`](./pi/models.example.json) plus the same edit to the live file (PLAN.md, Phase 7).
- **pi version:** pinned by `PI_VERSION`. Bump it and rebuild with `docker compose up -d --build`.
- **No Anthropic env vars:** never add `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` to the container. Each one blocks Remote Control.
- **`docker exec` needs `-u agent`:** it skips contagent's entrypoint, so without the flag Claude runs as root and looks for its login in `/root`.
- **Repo `.mcp.json`:** it must not list the obsidian MCP servers. In the container, Claude reads the vault files directly.
- **Evals:** run `evals/run.sh` inside the container and paste the row it prints into [`evals/results.md`](./evals/results.md).

## Routing & Ports

No published ports. The container reaches Studio at `host.docker.internal:8888` through `host-gateway`, and Remote Control only makes outbound HTTPS requests.

That traffic arrives from the stack's bridge network, not the LAN, so the ai-box UFW rule for the LAN subnet doesn't cover it. After the first `docker compose up`, allow that subnet (Phase 3 runs this):

```bash
sudo ufw allow from "$(docker network inspect agent-loop_default -f '{{(index .IPAM.Config 0).Subnet}}')" to any port 8888 proto tcp
```

## Data & Backups

- `AGENT_HOME_DIR` (`/srv/agent/home`) holds the Claude login, pi config with the Studio key, the gh token and the loop files. Back it up, and treat it as secret.
- `WORKTREES_DIR` (`/srv/agent/worktrees`) holds task worktrees and briefs (`.briefs/`). It's disposable once the PRs are merged or closed.
- The repo and vault clones are backed up wherever they normally are.

## Troubleshooting

- **The Remote Control loop keeps restarting:** the login has probably expired. Run `docker exec -it -u agent agent-supervisor claude` and `/login`; the next pass recovers. Read the loop's output with `docker exec -it -u agent agent-supervisor tmux attach -t rc`.
- **Remote Control gone after `docker compose up`:** recreating the container ends the tmux session, and systemd doesn't notice. Run `sudo systemctl restart agent-rc`.
- **`Workspace not trusted`:** the first `claude remote-control` run in Phase 5 wasn't done by hand in `REPO_DIR`.
- **pi times out or can't connect:** check the UFW rule above and `systemctl --user status unsloth-studio`, then run the `/v1/models` curl from Phase 2.
- **`pi` or `claude`: command not found** in `docker exec … bash -lc`: a login shell runs `/etc/profile`, which resets `PATH` and drops `/opt/npm-global/bin`. Use `bash -c`.
- **Tool calls come back as plain text:** this is the model's chat template. Try another quant or model in Studio.
- **pi's replies are empty or cut off:** the model spent its output on thinking. Check that the model entry has `reasoning: true` with `thinkingFormat: "qwen-chat-template"` and that `defaultThinkingLevel` is `off` (PLAN.md, Phase 3).
