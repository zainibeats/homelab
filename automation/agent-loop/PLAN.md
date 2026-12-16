# Claude + pi agent loop: phased build plan

Dec 14, 2026, revised Dec 15 to match what's built on ai-box · Cheyenne

## Overview

One agent VM (ai-box) runs the whole loop. Claude Code plans, supervises and reviews; pi does the work on a local model; GitHub PRs gate every change. You reach it from your phone through Claude Code Remote Control. Three tiers: you > Claude > pi.

| Layer | Component | Runs as |
| --- | --- | --- |
| Trigger | You, from the Claude app (phone or web) | Remote Control session |
| Supervisor | Claude Code CLI in contagent, signed in with your own subscription | `claude remote-control` under tmux, managed by systemd |
| Handoff | pi delegation bridge (Claude Code plugin or MCP server) | Started by Claude Code |
| Worker | pi coding agent in a git worktree | `pi --mode rpc`, started by the bridge |
| Inference | Unsloth Studio (llama.cpp) on the RTX 3070 Ti (8 GB), OpenAI-compatible API | Native on the VM, systemd unit |
| Gate | GitHub branch protection, PRs via `gh` from a bot account | Existing GitHub repo |

The loop:

1. You send a task in the Claude app to the Remote Control session.
2. Claude reads the repo and vault, plans, and writes a tight brief naming the exact files.
3. Claude dispatches the brief to pi, which edits a worktree.
4. pi reports back; Claude runs the checks in the worktree, reviews the diff and check output, then steers, retries or accepts.
5. Claude pushes a branch and opens a PR with `gh`.
6. You review and approve the PR from your phone (GitHub app or web), then merge.

Decisions:

- Agent VM = ai-box, the Debian 13 VM built by `terraform/proxmox/ai-box`, with the GPU passed through.
- pi, not Hermes, is the worker (Dec 15): the three-tier you > Claude > pi workflow fits pi best. The Hermes migration is paused. (Dec 16) Meanwhile Hermes is on standby: an alternative technician for vault briefs that need host access, which pi lacks while it shares the supervisor's container. You run it by hand; no crons. A fuller Hermes role returns only if a durable task queue is needed.
- Inference is the Unsloth Studio instance already running on ai-box, not a separate llama-server. It is llama.cpp with an OpenAI-compatible API, so pi talks to it like any local endpoint.
- The homelab repo stays on GitHub (Dec 13 decision). The PR gate is GitHub, not Forgejo.
- One pi task at a time: 8 GB of VRAM serves one worker.
- The worker model is config, not architecture. Swapping it means loading another model in Studio and updating pi's model id; nothing in Claude or the loop changes.
- pi never signs in to Claude. Only the unmodified `claude` binary uses your subscription.
- The repo is public, so PR titles and descriptions are public. Briefs and reports that go into a PR follow the same rule as the repo: no IPs, hostnames, domains, ports, MACs or IDs.

## Differences from the original plan

The first version (Dec 14) assumed a fresh VM. What exists instead, and how the plan changed:

| Original assumption | What we have | Effect on the plan |
| --- | --- | --- |
| Ubuntu 24.04 LTS | Debian 13, from the Debian cloud image | Debian commands; the ai-box README has the driver and toolkit steps |
| 48 GB RAM | 32 GB, 8 vCPU | Enough to start: Studio already serves the current MoE model with part of it offloaded to the CPU. The Proxmox host has 64 GB, so raise `memory_mb` later if a bigger model needs more |
| 150 GB disk, models under `/srv/agent/models` | 80 GB boot disk plus a separate models disk at `/var/lib/models` (Studio's Hugging Face cache) | No GGUF download step; Studio manages models |
| llama-server in Docker with MoE expert offload and a `worker` alias | Unsloth Studio, native, port 8888, Bearer API key | Phase 2 becomes "make Studio reachable and keep it running" |
| VM joined to NetBird | LAN only | Dropped. Remote Control needs only outbound HTTPS, and PR approval happens on GitHub |
| Homelab repo and PR gate on Forgejo (`agent-bot`, `tea`, Forgejo Actions) | Homelab repo on GitHub only | Phase 6 rewritten for GitHub: a bot account, `gh`, branch protection |
| Agent clone under `/srv/agent/repos` | An existing clone in the admin user's home | The supervisor uses that clone |
| Hermes out of v1 | Hermes installed and configured on ai-box | Hermes stays installed, on standby for vault briefs that need host access; the migration is paused, not undone |

## Phase 1: Agent VM and GPU

Goal: a container on the VM can see the 3070 Ti. Done when `docker run --gpus all … nvidia-smi` prints the card.

Status on ai-box:

| Step | Status |
| --- | --- |
| VM with the GPU passed through | Done (Terraform, `terraform/proxmox/ai-box`) |
| NVIDIA driver, `nvidia-smi` | Done (Studio runs on the GPU) |
| Docker Engine and Compose | Done |
| NVIDIA Container Toolkit | Done |
| Directories for worktrees and the supervisor's home | To do |

1. Check the toolkit (already working on ai-box; rerun after driver or Docker upgrades). If the command fails, install it with step 4 of the ai-box README (Docker + NVIDIA Container Toolkit), then run it again:

```bash
sudo docker run --rm --gpus all debian:trixie-slim nvidia-smi
```

2. Create the directories the later phases mount:

```bash
sudo mkdir -p /srv/agent/{worktrees,home/bin}
sudo chown -R "$USER:$USER" /srv/agent
```

## Phase 2: Unsloth Studio as the inference endpoint

Goal: the supervisor container reaches Studio's OpenAI-compatible API, and Studio survives reboots. Done when a tool-calling request from inside a container returns a well-formed tool call.

Studio already runs on ai-box (see the ai-box README): `unsloth studio -H 0.0.0.0 -p 8888`, API at `/v1`, keyed with a Bearer token made in Studio (avatar → Settings → API). Two gaps for the loop: it runs by hand, and containers must reach it.

1. Run Studio as a service so it comes back after a reboot. Done on ai-box: a user unit of the admin user, `~/.config/systemd/user/unsloth-studio.service`, enabled, with linger on so it starts at boot without a login. Tracked as [`systemd/unsloth-studio.service`](./systemd/unsloth-studio.service), matching the live unit:

```ini
[Unit]
Description=Unsloth Studio API server (OpenAI-compatible, port 8888)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=%h
ExecStart=%h/.local/bin/unsloth studio -H 0.0.0.0 -p 8888
Restart=on-failure
RestartSec=10
StandardOutput=append:%h/log/unsloth.log
StandardError=append:%h/log/unsloth.log

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload && systemctl --user enable --now unsloth-studio.service
sudo loginctl enable-linger "$USER"
```

Studio binds to `127.0.0.1` unless given `-H`. A system unit can't order itself after a user unit, so `agent-rc.service` doesn't wait for Studio; pi only needs Studio when a task runs. Keep port 8888 LAN-only with UFW (ai-box README, Firewall).

`--disable-tools` forces Studio's server-side tools (Python, terminal, web search) off on every endpoint, and the docs recommend it whenever Studio is exposed. The live unit runs without it, and client tool calls work that way (tested Dec 15). TODO: add the flag and rerun the tool-call test in step 3; keep it if `tool_calls` still come back.

2. Start with the model Studio already serves. Note the model id that `GET /v1/models` reports for the entry with `loaded: true`: pi uses that id. Tested Dec 15 with a Qwen MoE GGUF at a ~1-bit quant (8 GB GPU, `q4_0` KV cache): `/v1/models` reports `max_context_length` 131k+, tool calls come back well formed in under a second, ~100 tokens/s. Studio serves it with reasoning on: a plain request spends the whole output budget on `reasoning_content` and returns empty `content`. `chat_template_kwargs.enable_thinking: false` (or `reasoning_effort: "none"`) turns it off per request, so pi must send it (Phase 3).
3. Verify from a throwaway container. The supervisor reaches the host as `host.docker.internal`:

```bash
docker run --rm --add-host=host.docker.internal:host-gateway curlimages/curl -s \
  -H "Authorization: Bearer $STUDIO_API_KEY" http://host.docker.internal:8888/v1/models
```

Then send one chat request with a `tools` array and confirm the reply contains a `tool_calls` entry, not tool JSON pasted into plain text. If tool calls come back malformed, the model's chat template is the usual cause: try another quant or model in Studio.

## Phase 3: pi worker

Goal: pi completes a small edit in a scratch repo using only the local Studio model. Done when the file change lands and no cloud provider was used.

In v1, pi lives inside the supervisor container (Phase 4). The stack's [`Dockerfile`](./Dockerfile) installs a pinned pi on top of the contagent image, so step 1 is for reference. `~/.pi` lives in the agent's home, persisted at `/srv/agent/home`. The contagent image already has Node 24.

1. Install pi. The package moved from `@mariozechner/pi-coding-agent` to `@earendil-works/pi-coding-agent`:

```bash
npm install -g --ignore-scripts @earendil-works/pi-coding-agent
```

2. Add Studio as the local provider in `~/.pi/agent/models.json` ([pi models docs](https://docs.pi.dev/latest/models)). `id` is the model id from Phase 2; `apiKey` reads the Studio key from `/srv/agent/home/.studio-key` (mode 600, mounted as `/home/agent/.studio-key`), so neither the repo nor `models.json` holds it:

```json
{
  "$schema": "https://pi.dev/schemas/models.schema.json",
  "providers": {
    "local": {
      "baseUrl": "http://host.docker.internal:8888/v1",
      "api": "openai-completions",
      "apiKey": "!cat /home/agent/.studio-key",
      "models": [
        {
          "id": "<studio-model-id>",
          "contextWindow": 131072,
          "reasoning": true,
          "compat": { "thinkingFormat": "qwen-chat-template", "maxTokensField": "max_tokens" }
        }
      ]
    }
  }
}
```

Commit a copy with placeholders as [`pi/models.example.json`](./pi/models.example.json), so a model swap is a reviewed change to the example plus the live file.

3. Make it the default in `~/.pi/agent/settings.json`, so dispatches that set no model still go local:

```json
{ "defaultProvider": "local", "defaultModel": "<studio-model-id>", "defaultThinkingLevel": "off" }
```

4. Smoke test in a scratch repo:

```bash
mkdir -p /tmp/pi-test && cd /tmp/pi-test && git init -q
pi -p "Create hello.txt containing the word hi."
cat hello.txt
```

Rules for this phase:

- Never run pi's `/login` for Anthropic or any other cloud provider. pi has one provider, `local`.
- pi has no sandbox. In v1 it can touch whatever the supervisor container mounts, so Phase 4 mounts nothing that holds production credentials.
- No `/login` is needed: an `apiKey` in `models.json` is enough for pi to resolve credentials ([pi models docs](https://docs.pi.dev/latest/models)).
- Set `contextWindow` on the model to the `max_context_length` that `/v1/models` reports, rounded down (Studio's `-c` can be larger than what fits). pi assumes 128000 when it's missing. `maxTokens` (default 16384) caps output.
- Thinking: `reasoning: true` with `thinkingFormat: "qwen-chat-template"` makes pi send `chat_template_kwargs.enable_thinking`, false at level `off` and true at any other level. With `reasoning: false` pi sends nothing and Studio's default (thinking on) wins, which gives empty replies. `defaultThinkingLevel` is `medium` unless set, so the settings file sets `off`; `pi-delegate` also dispatches with thinking off. Checked Dec 15 against pi 1.10.0 with a mock server.
- `maxTokensField: "max_tokens"`: pi otherwise sends `max_completion_tokens` to non-OpenAI URLs, which the Studio test didn't cover.
- The compose file sets `PI_OFFLINE=1`: pi skips its startup calls to pi.dev (version check, model catalog), which it doesn't need with one local provider and which hang without internet.
- `apiKey` accepts a literal, `"$NAME"` (environment variable) or `"!command"`. `"!cat /home/agent/.studio-key"` runs when pi needs the key, and pi trims the trailing newline (checked against pi 1.10.0 with a mock server).

## Phase 4: Supervisor container and pi handoff

Goal: Claude Code, run locally in the container, delegates a task to pi and reviews the result. Done when Claude reports pi's diff from a worktree back to you.

1. The agent uses the existing homelab clone in the admin user's home on ai-box, which is separate from your workstation copy. Make sure it's on a clean, up-to-date `main`.
2. Commit [`compose.yaml`](./compose.yaml), built from the [`Dockerfile`](./Dockerfile) (contagent plus pi and `inotify-tools`). The repo, the vault clone and the worktree directory are mounted at their host paths, as on the workstation, so the repo's `agent-memory` symlink resolves inside the container and the clone's worktree records stay valid on the host (a worktree mounted at another path looks missing to the host's `git worktree prune` and `git gc`, which would delete its records). The home directory is mounted whole, so the login (`~/.claude`, `~/.claude.json`) and pi config survive rebuilds. Host paths come from `.env` ([`.env.example`](./.env.example)).

contagent's agent home is `/home/agent`, and its image includes tmux, `gh`, `jq` and Node (checked in the workstation image). Never set `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` in this container: each one blocks Remote Control.

The repo clone's `.mcp.json` (gitignored) must not list the `obsidian` MCP servers: here Claude reads and writes the vault files directly. For wake-ups when a local agent's reply lands in `handoff/replies/` (vault `AGENTS.md`, Briefs and replies), run `agent-context/agent-memory/scripts/watch-handoff-inotify.sh` under the Monitor tool. It watches the vault clone's `handoff/` directory with `inotifywait`, which the image includes, instead of the obsidian MCP event stream that `watch-local-to-cloud.sh` follows.

3. Sign in once, interactively:

```bash
cd automation/agent-loop && docker compose up -d --build
docker exec -it -u agent agent-supervisor claude   # -u agent: docker exec skips the entrypoint and would run as root
# inside: /login, choose your claude.ai account, accept workspace trust, then /exit
```

4. Install the pi bridge. I'd start with `pi-delegate`, a Claude Code plugin that drives `pi --mode rpc`. Its `pi_dispatch` tool takes the brief as a file (`task_file`, an absolute path) and pi's working directory (`cwd`) on every call, so each dispatch can target its own worktree. Its defaults were tuned for local models: thinking off, tools `read,write,edit` (no bash, so pi can't run the checks; Claude runs them), no context files ([repo](https://github.com/LarryStanley/pi-delegate)). Async dispatches announce completion through a monitor that runs only in interactive CLI sessions; in a Remote Control session use `mode: sync` or poll `pi_status`. In an interactive session:

```text
/plugin marketplace add LarryStanley/pi-delegate
/plugin install pi-delegate@pi-delegate
/pi-delegate:setup
```

Fallback: `pi-delegate-mcp`, which adds batches and mid-run steering ([repo](https://github.com/howznguyen/pi-delegate-mcp)). It is read-only by default (`read, grep, find, ls`), so allow the edit tools:

```bash
claude mcp add pi -e PI_DELEGATE_MODEL=local/<studio-model-id> -e PI_DELEGATE_ALLOW_TOOLS=write,edit -- npx -y pi-delegate-mcp@0.1.1
```

Both bridges are young, single-author projects (4 and 25 GitHub stars when checked). `pi-delegate-mcp` is pinned above. `pi-delegate` has no tags yet; TODO: pin it to a commit (`c725334` when checked) or a fork.

5. Add a [`delegate-to-pi`](../../.agents/skills/delegate-to-pi/SKILL.md) skill in `.agents/skills/` that fixes the procedure Claude follows for every task:
   1. Create a worktree: `git worktree add "$WORKTREES_DIR/<task>" -b agent/<task>`.
   2. Write the brief to `$WORKTREES_DIR/.briefs/<task>.md`, outside the worktree: goal, the exact files to read and edit, the check to run, and what "done" means. No IPs, hostnames, domains, ports, MACs or IDs: the brief ends up in a public PR.
   3. Dispatch to pi with the worktree as its working directory; one task at a time.
   4. Run the check in the worktree and review `git diff`; steer or re-dispatch at most twice.
   5. If it passes, commit and hand off to Phase 6. If not, report what failed instead of fixing it silently.
6. Test locally first: `docker exec -it -u agent agent-supervisor claude`, then ask for a trivial change ("add a comment to README via pi"). Confirm the worktree, the diff and pi's report.

## Phase 5: Remote Control for mobile access

Goal: the session shows up in the Claude app under Code, with a green dot, and comes back by itself after crashes and reboots. Done when you can send a task from your phone and get a push notification when it finishes.

Facts from the [Remote Control docs](https://code.claude.com/docs/en/remote-control) that shape this phase:

- It needs a full claude.ai login. API keys and `claude setup-token` tokens are refused.
- The machine only makes outbound HTTPS requests; no inbound port opens.
- The first run asks `Enable Remote Control? (y/n)` and, for a new directory, `Trust <dir>? [y/N]`. Without a terminal it exits with `Workspace not trusted`.
- In server mode it gives up after about 10 minutes without network, and the process exits.
- A crashed session in server mode comes back when you send it a message.

1. Do the first run by hand, inside the container, to answer both prompts once:

```bash
docker exec -it -u agent agent-supervisor bash -c 'cd "$REPO_DIR" && claude remote-control'
# answer y to both prompts, check the session appears in the app, then Ctrl+C
```

2. Add a restart loop at `/home/agent/bin/rc-loop.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# CONFIG
RC_NAME="${RC_NAME:-homelab-agent}"
RC_CAPACITY="${RC_CAPACITY:-2}"
RC_SETTINGS="${RC_SETTINGS:-/home/agent/rc-settings.json}"

cd "${REPO_DIR:?set REPO_DIR to the repo clone path}"
while true; do
  claude remote-control --name "$RC_NAME" --spawn worktree \
    --capacity "$RC_CAPACITY" --settings "$RC_SETTINGS" || true
  sleep 30
done
```

The compose file passes `REPO_DIR` into the container. The tracked copy is [`rc-loop.sh`](./rc-loop.sh); install it with `install -m 755 rc-loop.sh "$AGENT_HOME_DIR/bin/"` (the stack README's Setup).

3. Start it from the host with a systemd unit, `/etc/systemd/system/agent-rc.service`, tracked as [`systemd/agent-rc.service`](./systemd/agent-rc.service):

```ini
[Unit]
Description=Claude Code Remote Control in agent-supervisor
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
TimeoutStartSec=180
ExecStartPre=/bin/sh -c 'until /usr/bin/docker exec agent-supervisor true 2>/dev/null; do sleep 3; done'
ExecStart=/usr/bin/docker exec -u agent agent-supervisor sh -c 'tmux has-session -t rc 2>/dev/null || tmux new-session -d -s rc /home/agent/bin/rc-loop.sh'
ExecStop=-/usr/bin/docker exec -u agent agent-supervisor tmux kill-session -t rc

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now agent-rc.service
```

At boot, Docker restarts the container shortly after `docker.service` is up, so `ExecStartPre` waits until `docker exec` works. Starting is idempotent. The unit can't see the container being recreated: after `docker compose up` replaces it, run `sudo systemctl restart agent-rc`.

4. Turn on phone notifications: in the container run `claude`, then `/config`, and enable **Push when actions required** and **Push when Claude decides**. Sign in to the Claude app with the same account.
5. Harden access: on your Pro/Max account settings, turn on **Require trusted devices**. Viewing or steering a session then needs an enrolled device and a sign-in no older than 18 hours.
6. Leave the permission mode at the default for now, so risky actions become approval prompts on your phone. Before the first start, copy [`rc-settings.example.json`](./rc-settings.example.json) (an empty allow list) to `/home/agent/rc-settings.json`, because the loop passes it. Later, put a short allow list for routine commands (`git worktree`, `git diff`, `gh pr create`) in `rc-settings.json` once you know which prompts are noise.

Capacity 2 lets two Claude sessions exist at once; the `delegate-to-pi` skill still runs one pi task at a time. If the login expires, the loop keeps failing: run `docker exec -it -u agent agent-supervisor claude`, `/login`, and it recovers on the next pass.

## Phase 6: GitHub PR gate

Goal: the agent can push `agent/*` branches and open PRs, but only you can merge to `main`. Done when a PR opened from the phone-driven loop waits for your approval.

GitHub doesn't let you approve your own PR, so the agent needs its own account: PRs it opens are then yours to approve.

1. Create a machine user on GitHub for the agent (GitHub allows one machine account per person), and invite it to the homelab repo as a collaborator with **Write** access.
2. Create a token for the bot. GitHub still lists contributing to repos where the user is a collaborator as a fine-grained token limitation, so use a classic token. Give it the `repo` and `read:org` scopes: `public_repo` would cover a public repo, but `gh auth login --with-token` rejects tokens without `repo` and `read:org`. The bot is a collaborator on only this one repo, so that's the token's whole write reach. Store it on the VM only, in `/home/agent`.
3. Protect `main` with a ruleset: require a pull request with 1 approval, block force pushes and deletions. The bypass list takes roles, not users: add **Repository admin**, which on a personal repo is only you, so you can keep pushing to `main` directly while the bot (Write role) can't. Confirmed Dec 15 2026: the ruleset saves as Active on a Free personal repo.
4. Inside the supervisor container, give git and `gh` the bot's identity:

```bash
git config --global user.name "<bot-account>"
git config --global user.email "<bot-account-id>+<bot-account>@users.noreply.github.com"
gh auth login --with-token < /home/agent/.gh-token   # then: gh auth setup-git
git config --global url."https://github.com/".insteadOf "git@github.com:"
```

The VM's clone uses an SSH `origin`, and the container has the bot's HTTPS token but no SSH key. The `insteadOf` rule, in the agent user's git config only, sends GitHub SSH URLs over HTTPS with the token; the host clone keeps its SSH remote.

5. The last step of the `delegate-to-pi` skill, run from the task's worktree:

```bash
git push -u origin agent/<task>
gh pr create --head agent/<task> --base main \
  --title "<short summary>" \
  --body "<brief sent to pi, pi's report, checks run and results>"
```

6. Review, approve and merge from your phone in the GitHub app. Deploys stay manual for now, as they are today. GitHub Actions with a self-hosted runner is a later step, and it needs care on a public repo (never run workflows from fork PRs on it).
7. Clean up after a merge or rejection: `git worktree remove "$WORKTREES_DIR/<task>"` and delete the branch.

The PR is the audit record: what was asked, what pi did, what checked it, and who approved it. Agent commits carry the bot's identity, so the history shows which changes came from the loop. The token never leaves the VM; if it leaks, revoke it on GitHub and nothing else changes.

## Phase 7: Eval set and model swaps

Goal: every model change is decided by numbers from your own tasks. Done when the current model has a recorded baseline.

1. Write 5–10 tasks in [`evals/`](./evals/), each a folder with `brief.md` (exactly what Claude would send pi) and `check.sh` (exits 0 on pass). Draw them from real work: add a Compose service, fix a lint error, update a version pin, write a runbook section in the vault.
2. Add [`evals/run.sh`](./evals/run.sh), which, for each task, creates a fresh worktree, runs `pi -p "$(cat brief.md)"` in it, runs `check.sh`, and logs the result.
3. Record per run in [`evals/results.md`](./evals/results.md):

| Date | Studio model | Context / KV cache | Pass rate | Median time per task | Notes |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

4. To try a new model, load it in Studio, point pi at its id, and run the eval set. Open a PR that updates [`pi/models.example.json`](./pi/models.example.json) with the numbers in its description, and merge only if it beats the baseline.

pi and Claude never change during a swap: only the model Studio serves and pi's model id move.

The four numbers worth watching in daily use too: Claude usage per task, pi's first-try pass rate, wall time per task, and review rounds per PR.

## Later phases

1. **More RAM.** If a bigger model needs more of its experts in system RAM, raise the VM to 48 GB (the host has 64 GB). If Studio can't tune the offload well enough, llama-server with `--n-cpu-moe` is a drop-in replacement behind the same API.
2. **Scheduled runs.** A systemd timer runs `claude -p "<task>"` in the container, and a script posts the result to Matrix. `claude -p` draws from your subscription limits, so keep schedules few.
3. **pi in its own container.** Mount only the worktree directory, so pi can't read the main clone, the vault or the tokens.
4. **Matrix as an input.** Claude Code Channels push chat messages into a running session; Telegram and Discord plugins exist and you can build your own ([docs](https://code.claude.com/docs/en/remote-control)). A Matrix channel would be custom work.
5. **Hermes.** Already installed on ai-box and on standby for vault briefs that need host access while pi is confined to its container. A fuller role only if you need a durable queue with retries.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Login token expires | Remote Control loop fails until you re-login | `docker exec -it -u agent agent-supervisor claude`, `/login` |
| Network outage over \~10 min | Server mode exits | The restart loop brings it back |
| pi bridge abandoned or breaks | No delegation | Pin a version; the fallback bridge uses the same pi RPC |
| pi has no sandbox | It can touch anything the container mounts | No prod credentials in the container; later phase 3 |
| One 8 GB GPU | One pi task at a time; slow reads of long contexts | Tight briefs naming exact files; context files off |
| Studio stops or changes its API | pi gets no answers | systemd restarts it; the API is OpenAI-compatible, so llama-server is a drop-in fallback |
| Public repo | Briefs, reports and diffs in PRs are public | Sanitize briefs; the `delegate-to-pi` skill says so |
| Anthropic changes subscription rules | Automated use could be metered differently | Interactive Remote Control is the most clearly allowed use; keep `claude -p` modest |

## Not verified

Checked Dec 15 against the Studio, pi and GitHub docs and the bridges' source; corrections are in the phases above. Still open:

- Whether Studio's `--disable-tools` also strips client `tools` (Phase 2). The live unit runs without it.
- That Studio honours `max_tokens` and `chat_template_kwargs` from pi itself, not only from the test script (Phase 3 smoke test).
- How `pi-delegate` completion notices behave in a Remote Control session, and how to pin it to a commit (Phase 4).

## Sources

- [Claude Code Remote Control docs](https://code.claude.com/docs/en/remote-control)
- [Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
- [pi models docs](https://docs.pi.dev/latest/models)
- [LarryStanley/pi-delegate](https://github.com/LarryStanley/pi-delegate)
- [howznguyen/pi-delegate-mcp](https://github.com/howznguyen/pi-delegate-mcp)
- [Unsloth Studio install](https://unsloth.ai/docs/new/studio/install) and [API](https://unsloth.ai/docs/basics/api) docs
- [GitHub rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub personal access tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
