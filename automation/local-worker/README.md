# Local Worker

pi in a locked-down container that does the host-side jobs the [agent loop](../agent-loop/README.md)'s supervisor can't: it holds the read-only host keys and the private docs, so the supervisor never does. It runs one brief at a time from the agent-memory vault, on the local model in Unsloth Studio, and its reply goes through the scrub door before the supervisor can read it ([diagram](https://assets.czaini.net/images/agent-supervisor-worker_host-work.svg)).

**Runs on:** the agent VM, next to the supervisor container (see the [ai-box README](../../terraform/proxmox/ai-box/README.md)).

## Prerequisites

- Docker Engine with Compose, and Unsloth Studio running on the VM with an API key ([agent loop](../agent-loop/README.md#setup), steps 1 and 2).
- A host user for the worker that owns its folder, not the admin user:

  ```bash
  sudo groupadd --gid 1001 local-worker
  sudo useradd --uid 1001 --gid 1001 --no-create-home --home-dir /srv/local-worker --shell /usr/sbin/nologin local-worker
  sudo install -d -o local-worker -g local-worker -m 700 /srv/local-worker /srv/local-worker/{keys,pi,out,raw,state}
  sudo install -o local-worker -g local-worker -m 600 /dev/null /srv/local-worker/aliases
  ```

- Clones of the private docs and the agent-memory vault on the VM.

## Setup

Run these on the VM as the admin user, from this folder.

```bash
cp .env.example .env     # fill in the paths and the subnet
sudo install -o local-worker -g local-worker -m 600 pi/models.example.json /srv/local-worker/pi/models.json
sudo install -o local-worker -g local-worker -m 600 pi/settings.example.json /srv/local-worker/pi/settings.json
sudoedit /srv/local-worker/pi/models.json /srv/local-worker/pi/settings.json   # set the Studio model id
docker compose build
docker compose run --rm local-worker --version
docker compose run --rm --entrypoint id local-worker   # uid=1001(worker) gid=1001(worker)
```

Put the Studio API key in `/srv/local-worker/keys/studio-key` (owner `local-worker`, mode 600).

Never run it with `up`: it's a one-shot container, started per brief.

### Running a brief

[`run-brief.sh`](./run-brief.sh) runs one brief and publishes only the scrubbed reply. Install it and its settings once:

```bash
sudo install -m 755 run-brief.sh /usr/local/sbin/local-worker-run-brief
sudo install -m 600 local-worker.env.example /etc/default/local-worker
sudoedit /etc/default/local-worker
```

Then, for each brief Claude Code writes to the vault:

```bash
sudo local-worker-run-brief 20261218-1
```

It refuses a brief that already ran or while another is running, runs pi with a timeout, writes the start and finish times itself, and hands the reply to [the scrub door](#the-scrub-door) as `handoff/outbox/<ID>-local-worker.md`. pi's original reply and its log stay in `/srv/local-worker/raw/`. The lock can't see Hermes, which shares the GPU: don't run both at once.

To run briefs without starting each one by hand, the supervisor writes an empty run request `handoff/runs/<ID>` next to the brief (dotfile first, then renamed). Like job requests, the vault ignores `handoff/runs/`, so requests never sync and only this VM can make one: a brief that arrives from another clone still waits for you. [`run-briefs.sh`](./run-briefs.sh) consumes each request and runs `local-worker-run-brief <ID>`, waiting for a running brief or job instead of failing. Install it and its path unit:

```bash
sudo install -m 755 run-brief.sh /usr/local/sbin/local-worker-run-brief   # again: it now waits on the lock when asked
sudo install -m 755 run-briefs.sh /usr/local/sbin/local-worker-run-briefs
mkdir -p ~/repos/agent-memory/handoff/runs
sed "s#/home/<admin-user>/repos/agent-memory#$HOME/repos/agent-memory#" systemd/local-worker-briefs.path | sudo tee /etc/systemd/system/local-worker-briefs.path
sudo install -m 644 systemd/local-worker-briefs.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now local-worker-briefs.path
```

Follow a run with `journalctl -u local-worker-briefs -f`. Each brief still has `TIMEOUT`. If a run hangs anyway, `docker rm -f` alone leaves the compose client waiting: also `sudo pkill -f 'name local-worker-<ID>'`.

### Jobs

A job is a fixed, read-only check in [`jobs/`](./jobs): a script with checked parameters that prints only `key: value` lines. No model runs, so it takes seconds, and the supervisor can request one without me: what it can do is fixed by the merged script. Investigations that need judgment stay briefs.

| Job | Parameters | Answers |
|---|---|---|
| `find-file` | `<host> <name>` | Files with exactly this name on the Pi 5 or the app server: path, size, date |
| `route-check` | `<service> ...` | The status of `<service>.<domain>` and of the old `<service>.home.<domain>` through the app server's Traefik |
| `container-survey` | none | Every container on the Pi 5 and the app server, with its status |

The supervisor writes a request as `handoff/jobs/<ID>` in the vault (ID is `YYYYMMDD-jN`), one line such as `find-file pi5 kuma.db`, writing a dotfile first and renaming it. The vault ignores `handoff/jobs/`, so requests never sync and only this VM can make one. [`run-job.sh`](./run-job.sh) consumes each request, rejects an unknown job or a parameter outside `[A-Za-z0-9._-]`, runs the script in the worker container with the same keys and firewall, keeps only its `key: value` lines and hands them to [the scrub door](#the-scrub-door) as `handoff/outbox/<ID>-job.md`. It shares the brief lock and waits for a running brief. The jobs folder is mounted from this clone, so a merged job runs once the clone is on `main`.

Install the runner and the path unit that starts it whenever a request waits:

```bash
sudo install -m 755 run-job.sh /usr/local/sbin/local-worker-run-job
sudoedit /etc/default/local-worker   # add JOB_DOMAIN (see local-worker.env.example)
sed "s#/home/<admin-user>/repos/agent-memory#$HOME/repos/agent-memory#" systemd/local-worker-jobs.path | sudo tee /etc/systemd/system/local-worker-jobs.path
sudo install -m 644 systemd/local-worker-jobs.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now local-worker-jobs.path
```

Use your vault clone's path in the `sed` if it isn't `~/repos/agent-memory`. Raw job output stays in `/srv/local-worker/raw/<ID>-job.log`, consumed requests in `state/jobs/`. To run pending requests by hand: `sudo local-worker-run-job`.

### The scrub door

Every local agent's reply goes through one door. The wrappers above, Hermes, the workstation pi and notes all write to `handoff/outbox/` in the vault, and only [`scrub-outbox.sh`](./scrub-outbox.sh) writes `handoff/replies/`. For each file it moves the original to `/srv/local-worker/raw/outbox/`, scrubs it with the alias table and `SCRUB_DOMAINS`, and publishes it in `handoff/replies/` under the same name. It rejects a name outside `[A-Za-z0-9._-]` ending in `.md`, or one that already has a reply. On a scrubber error it publishes nothing. Either way, the original stays in `raw/outbox/`. It skips dotfiles, so a writer that might be read halfway writes `.<name>` first and renames it.

Install it with the path unit that starts it whenever a file waits:

```bash
sudo install -m 755 scrub-outbox.sh /usr/local/sbin/local-worker-scrub-outbox
sudo install -m 755 run-brief.sh /usr/local/sbin/local-worker-run-brief   # again: both now write to the outbox
sudo install -m 755 run-job.sh /usr/local/sbin/local-worker-run-job
mkdir -p ~/repos/agent-memory/handoff/outbox
sed "s#/home/<admin-user>/repos/agent-memory#$HOME/repos/agent-memory#" systemd/local-worker-outbox.path | sudo tee /etc/systemd/system/local-worker-outbox.path
sudo install -m 644 systemd/local-worker-outbox.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now local-worker-outbox.path
```

Follow it with `journalctl -u local-worker-outbox -f`. A dotfile left behind keeps the folder non-empty, so the unit restarts until systemd's start limit stops it. Delete the dotfile and run `sudo systemctl reset-failed local-worker-outbox`.

A reply the workstation pi writes reaches this VM through the vault's git sync, so its original is in the vault's history. The vault is private, and Claude Code never reads `handoff/outbox/` or old reply versions in git.

## Configuration

See [`.env.example`](./.env.example) for the container and [`local-worker.env.example`](./local-worker.env.example) for the run script. The container gets only what the compose file mounts: the private docs and the briefs folder read-only, `keys/` and pi's config read-only, and `out/` writable. It has no Docker socket and no access to the repo or the rest of the vault, so pi can't write into the vault. Its reply reaches the vault only through the run script and the scrub door.

pi's model entry ([`pi/models.example.json`](./pi/models.example.json)): `reasoning: true` with `thinkingFormat: "qwen-chat-template"` makes pi send `enable_thinking: false` at thinking level `off`. Without it, Studio's default (thinking on) spends the whole output budget on reasoning. `maxTokensField: "max_tokens"` stops pi sending `max_completion_tokens`, which non-OpenAI servers may ignore. Set `contextWindow` to the `max_context_length` that Studio's `/v1/models` reports; pi assumes 128000 otherwise. A model swap is a PR to the example plus the same edit to the live file.

## Routing & Ports

No published ports. The worker must have no internet access: only Studio and the homelab hosts it reads.

- Studio: through `host.docker.internal`. That traffic goes to the host itself, so it passes UFW's `INPUT` rules, and needs one UFW rule from `WORKER_SUBNET` to the Studio port.
- Everything else leaves through Docker forwarding. [`firewall.sh`](./firewall.sh) puts it in a `LOCAL-WORKER` chain, jumped to from `DOCKER-USER` for `WORKER_SUBNET`: it allows each `<ip>:<port>` in `ALLOW` (SSH on the hosts, the Proxmox API, Prometheus) and drops the rest, the internet included. It touches only its own chain and jump, so other rules in `DOCKER-USER` (such as the agent-loop's) stay as they are. Don't declare `DOCKER-USER` in UFW's `after.rules`: `ufw reload` would then empty the whole chain.

```bash
sudo install -m 755 firewall.sh /usr/local/sbin/local-worker-firewall
printf 'WORKER_SUBNET=%s\nALLOW="%s"\n' '<worker-subnet-cidr>' '<ip>:<port> <ip>:<port>' | sudo tee /etc/default/local-worker-firewall
sudo install -m 644 systemd/local-worker-firewall.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now local-worker-firewall
sudo iptables -S DOCKER-USER && sudo iptables -S LOCAL-WORKER
```

Docker's own resolver answers DNS for the container from the host, so names still resolve; the worker uses addresses, and this chain blocks any connection to what it resolves.

## Data & Backups

`/srv/local-worker` holds keys and raw replies: don't back it up off the VM. pi's session files live in a tmpfs and vanish when the container exits.

## Troubleshooting

- After changing `ALLOW` or `WORKER_SUBNET`: `sudo systemctl restart local-worker-firewall`.
- pi times out or can't connect: check the UFW rule above and `systemctl --user status unsloth-studio` (its log: `journalctl --user -u unsloth-studio`).
- pi's replies are empty or cut off: the model spent its output on thinking. Check the model entry (see Configuration) and that `defaultThinkingLevel` is `off`.
- Tool calls come back as plain text: this is the model's chat template. Try another quant or model in Studio.
