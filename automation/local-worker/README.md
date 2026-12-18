# Local Worker

pi in a locked-down container that does the host-side jobs the [agent loop](../agent-loop/README.md)'s supervisor can't: it holds the read-only host keys and the private docs, so the supervisor never does. It runs one brief at a time from the agent-memory vault, on the local model in Unsloth Studio, and its reply is scrubbed before the supervisor can read it. Work in progress: this covers the image; the firewall, the run script and the keys come next.

**Runs on:** the agent VM, next to the supervisor container (see the [ai-box README](../../terraform/proxmox/ai-box/README.md)).

## Prerequisites

- Docker Engine with Compose, and Unsloth Studio running on the VM with an API key ([agent loop](../agent-loop/README.md#setup), steps 1 and 2).
- A host user for the worker that owns its folder, not the admin user:

  ```bash
  sudo groupadd --gid 1001 local-worker
  sudo useradd --uid 1001 --gid 1001 --no-create-home --home-dir /srv/local-worker --shell /usr/sbin/nologin local-worker
  sudo install -d -o local-worker -g local-worker -m 700 /srv/local-worker /srv/local-worker/{keys,pi,out,escalations,raw,state}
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

## Configuration

See [`.env.example`](./.env.example). The container gets only what the compose file mounts: the private docs and the briefs folder read-only, `keys/` and pi's config read-only, and `out/` writable. It has no Docker socket and no access to the repo or the rest of the vault, so pi can't write into the vault, and the 15-minute vault sync never commits a reply that hasn't been scrubbed.

## Routing & Ports

No published ports. It reaches Studio through `host.docker.internal`, which UFW blocks until the firewall rules for `WORKER_SUBNET` exist (next step). The worker must have no internet access: only the homelab hosts it reads and Studio.

## Data & Backups

`/srv/local-worker` holds keys and raw replies: don't back it up off the VM. pi's session files live in a tmpfs and vanish when the container exits.

## Troubleshooting

None yet.
