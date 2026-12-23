# Conventions

Rules for adding or changing anything in this repo. Stacks run straight from a clone on each host, so most rules exist to keep layout changes from breaking a running host. For deploying and moving things safely, see [DEPLOYING](./DEPLOYING.md).

## Layout

- **Compose stacks** live one level under a category folder named for their job: `<category>/<stack>/`. Categories: `automation`, `gaming`, `infrastructure`, `media`, `monitoring`, `networking`, `storage`, `utilities`.
- **Provisioning** lives in top-level folders by tool: `terraform/<provider>/<name>/` and `ansible/<project>/`. Category folders hold only compose stacks.
- **Variants of one service** are flat siblings with a suffix (`netbird-server`/`netbird-client`, `homepage-admin`/`homepage-public`, `monitoring-home`/`monitoring-oci`), not a parent folder with variant subfolders.
- **`agent-context/`** holds context for AI agents working on things outside this repo (e.g. the Obsidian vault). **`.agents/`** is this repo's own agent config.
- Every category folder has a `README.md` listing its stacks, one line each.

## Compose

- Name compose files `docker-compose.yml` (examples: `docker-compose.example.yml`), unless copied as-is from an upstream repo.
- Every compose file sets a top-level `name:`. For a new stack, use its folder name.
- Never change an existing `name:`, even if the folder moves or is renamed. It prefixes volume and network names, so a change makes named volumes look empty. Some names differ from their folder (e.g. `infrastructure/homepage-admin` is `name: admin-instance`).
- A gitignored live copy of a compose file (e.g. `monitoring/monitoring-home/docker-compose.yml`) must keep the same `name:` line as its example.
- To move a stack folder, follow [Moving a stack folder](./DEPLOYING.md#moving-a-stack-folder).

## Where information goes

Three stores, each with one job. Write a fact in one place only and link to it from the others. This repo may point to the private stores by name (e.g. "the address is in the private docs") but never copies from them.

| Store | Visibility | Holds |
| --- | --- | --- |
| This repo | Public | How things are built and run: stacks, playbooks, Terraform, READMEs, runbooks. Sanitized: placeholders instead of real addresses, hostnames and IDs. Written for a reader who knows nothing else about the homelab. |
| Private homelab docs | Private | Live facts: addresses, hostnames, hardware, inventory, network maps, environment-specific procedures. |
| Agent memory | Private | For agents: decisions and their reasons, history, in-flight work and status, how agents behave. It links to this repo instead of repeating it. |

A rule of thumb: if it would still be true and useful to a stranger cloning the repo, it goes here; if it's a live value, it goes in the private docs; if it's why, when or what's next, it goes in agent memory.

## Live files and examples

- Live config, secrets, and state are never tracked: `.env`, `*.env`, live inventories, vault files, `terraform.tfvars`, `*.tfstate`, `acme.json`, data folders. Each has a tracked example next to it.
- Example naming:
  - General: `<file>.example.<ext>` (e.g. `hosts.example.yml`, `config.example.yaml`).
  - Env files: `.env.example` and `<name>.env.example`, so ignore patterns like `*.env` never match an example.
  - Terraform: `terraform.tfvars.example`.
  - No extension: `<file>.example` (e.g. `Modelfile.example`).

## `.gitignore`

- Ignore live files by anchored path (`/networking/traefik/config/traefik.yml`), not by bare filename (`traefik.yml`). A bare name matches anywhere in the repo and can hide an unrelated file.
- After changing `.gitignore`, verify it as described in [Changing `.gitignore`](./DEPLOYING.md#changing-gitignore).

## Ansible

- Playbooks and inventories use `.yml`. Mounted app configs keep whatever name the app expects.
- Paths to repo files are relative to `{{ playbook_dir }}`, never absolute workstation paths, so any clone on any machine can run them.
- Each project folder keeps its own `ansible.cfg` and a gitignored inventory (see Live files and examples).

## Terraform

- State is local and gitignored, so run each configuration from one machine only, until it moves to a remote backend.
- The Terraform → Ansible handoff is manual: copy the output IP into the gitignored Ansible inventory.

## READMEs

Every stack README follows this template. A section with nothing to say gets one line (e.g. `None.`); it is not dropped.

```
# <Service>

<One-paragraph overview: what it is and why it's in the lab.>

**Runs on:** <placement requirement>   (optional, see below)

## Prerequisites
## Setup            (cp .env.example .env, other .example copies, first start)
## Configuration    (only what .env.example comments can't say: cross-stack values, gotchas)
## Routing & Ports  (Traefik hostnames, external networks, published ports)
## Data & Backups   (bind mounts and volumes, what to back up)
## Troubleshooting
```

- **Placement:** which machine runs each stack changes often, so it is tracked in private homelab documentation, not in this repo. Add a `**Runs on:**` line only when placement is a requirement or a stable role, worded as that role ("the OCI host (must share the `services` network with netbird-server)", "a host with an NVIDIA GPU", "every Docker host"), never as the machine it happens to run on today.
- **Links:** docs link to each other with relative links (README to README, index to the files it lists), not bare paths in backticks. Commands that `cd` assume the README's own folder as the starting point.
- **Lean docs:** write for a reader who knows the tools and can read upstream documentation. Each fact lives in one place; other docs link to it instead of repeating it. Cover only what is specific to this lab: its choices, its gotchas, how it connects to other stacks. Leave out general tutorials (e.g. how to generate WireGuard keys) and anything the compose file or upstream docs already say.
- **Variables** are documented as comments in `.env.example`, next to the variable, the way compose files comment their settings. The README's Configuration section links there and adds only what needs more room.
- The root README has no host map; its Infrastructure Overview describes what each device is for.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), subject line only (e.g. `docs(networking): standardize stack readmes`). No body and no trailers (`Co-Authored-By`, session links). The tracked [conventional-commits skill](../.agents/skills/conventional-commits/SKILL.md) applies this rule, and [`.githooks/commit-msg`](../.githooks/commit-msg) rejects any message longer than one line. Enable the repo's hooks once per clone with `git config core.hooksPath .githooks`.

An agent's PR description ends with a **Tested:** line (what was run, against what) and a **Not tested:** line (what only a deploy or the user can check), so the gap is visible before merging.

### Push checks

`main` is mirrored to public GitHub, so [`.githooks/pre-push`](../.githooks/pre-push) refuses a push whose new commits contain:

- **A secret** that [gitleaks](https://github.com/gitleaks/gitleaks) recognizes. Without gitleaks installed, every push is refused.
- **Anything on the private list**, `~/.config/homelab/private-list` on the machine that pushes: one real address, hostname or domain per line, matched as plain text in any case. Without the list, only secrets are checked. Never commit the list.
