# Agent Access

How local AI agents (pi, Hermes) get their own restricted identity on homelab hosts, instead of the `ansible` SSH key.

## Goals

- Agents can inspect hosts (files, logs, container state) but can't change running services.
- Agents deploy only with explicit permission, and the deploy runs as `ansible` or as the admin, never with rights the agent holds.
- Each agent has its own key, so it can be audited and revoked alone.

## Host side: `agent-access.yml`

[`ansible/server-admin/playbooks/agent-access.yml`](../ansible/server-admin/playbooks/agent-access.yml) runs against `homelab_servers` and sets up:

| Piece | Detail |
| --- | --- |
| `agent` user | No password, login by key only. Groups: `systemd-journal` only (read `journalctl`). Not in `docker`, `sudo` or `homelab`; the play fails if it is. |
| SSH keys | One line per agent from `agent_ssh_keys`, with `restrict,pty` (no forwarding) and an optional `from=` pinning the key to the agent VM's IP. `authorized_keys`, `.ssh` and the home directory are root-owned, so an agent can't add keys (it also has no writable home; it works in `/tmp` or its VM). |
| sudo | Only `/usr/local/sbin/agent-docker` ([wrapper](../ansible/server-admin/files/agent-docker)): `ps`, `compose-ls`, `stats`, `logs <container> [lines]`. Nothing that starts, stops, execs or inspects. |
| `homelab` group | Members from `homelab_group_members` (e.g. `ansible`, admin user). Existing users only. |
| `/srv/homelab` | `root:homelab`, mode `2775` (setgid). Group can write; `agent` can only read. |

Why no `docker` group: membership is root-equivalent, so it would turn "deploy only with permission" into a promise instead of a control.

Deliberately left out of the wrapper:
- `docker inspect` and `docker compose config`: they print resolved environment variables, which include secrets.
- `docker exec`: a shell in a container is often root on its volumes.

`docker logs` can still contain secrets an app chooses to log. Accept that, or drop `logs` from the wrapper.

Run it (after filling the vars in `hosts.yml`, see [hosts.example.yml](../ansible/server-admin/inventory/hosts.example.yml)):

```bash
cd ansible/server-admin
ansible-playbook playbooks/agent-access.yml --limit <host> --check --diff --ask-become-pass
ansible-playbook playbooks/agent-access.yml --limit <host> --ask-become-pass
```

Revoke an agent: remove its entry from `agent_ssh_keys` and re-run.

Check sshd on each host first: an `AllowUsers` or `AllowGroups` line in `sshd_config` blocks `agent` until it's added there.

## Shared checkout at `/srv/homelab`

The playbook only creates the empty directory. Moving deployed stacks into it is a separate, per-host migration:

1. Clone main into `/srv/homelab` as a `homelab` member, with `git config core.sharedRepository group` so new git objects stay group-writable. Other users need `git config --global --add safe.directory /srv/homelab`.
2. Move each stack with [Moving a stack folder](./DEPLOYING.md#moving-a-stack-folder). Compose `name:` stays the same, so volumes are kept.
3. Set live secret files (`.env`, `*.env`, `acme.json`, …) to `0640` (or `0600`) with group `homelab`, so `agent` can't read them through the world-readable directory.
4. The shared checkout only ever runs `git pull` of main ([Deploying](./DEPLOYING.md) rules apply). Agents work in their own clones on their VM.

## Agent VMs (manual, not in Ansible)

- Agents belong on the agent VM (ai-box): Hermes natively, pi inside the agent-loop supervisor container. **An agent running under a user that holds admin or `ansible` keys isn't limited by `agent`**, for example one installed on the admin's workstation: it has that user's keys and docker access.
- Each VM holds only its own agent key. No `ansible` key, no admin keys.
- Proxmox firewall on each agent VM: to homelab hosts, allow only `22/tcp`. Allow whatever else the agent needs (Forgejo, LLM endpoint, internet) explicitly.

## Proxmox API (read-only token)

Agents read Proxmox through the API with a privilege-separated token that has only `PVEAuditor`, used by the [`proxmox-readonly`](../.agents/skills/proxmox-readonly/SKILL.md) skill. As root on the Proxmox host (`!` needs single quotes):

```bash
pveum user add agent@pve --comment "AI agents, read-only"
pveum acl modify / --users agent@pve --roles PVEAuditor
pveum user token add agent@pve <agent> --privsep 1 --comment "<agent> read-only"   # prints the secret once
pveum acl modify / --tokens 'agent@pve!<agent>' --roles PVEAuditor
```

A privilege-separated token gets only what both its own ACL and its user's allow. Put the secret in the agent's own env file on its VM, never in a repo or vault. Test from the agent VM, verifying TLS with the host's CA (`/etc/pve/pve-root-ca.pem`), never `-k`:

```bash
curl -s --cacert pve-root-ca.pem -H 'Authorization: PVEAPIToken=agent@pve!<agent>=<secret>' https://<proxmox-host>:8006/api2/json/nodes
```

It returns the node list, and any write returns 403. Only the `PVEAPIToken=<user>!<token>=<secret>` header form works. If TLS fails on an IP after the host's address changed, the node certificate still lists the old IP: run `pvecm updatecerts --force` and restart `pveproxy` (same root CA). Revoke with `pveum user token remove agent@pve <agent>`.

## Git server (Forgejo)

- One Forgejo account per agent, with write access to branches only.
- Branch protection on main: no direct pushes, merges need the admin's approval. This enforces "no deploy without permission" on the git side, since hosts deploy from main.

## Deploy flow

1. Agent works in its own clone, pushes a branch, opens a PR.
2. Admin reviews and merges.
3. Admin (or an `ansible` run the admin starts) pulls main in `/srv/homelab` and runs compose.

## Decisions

- Hosts: `homelab_servers` only. Cloud hosts are excluded, so they get no agent user and agents get no `docker logs` there.
- Sources: hosts pull the homelab repo from GitHub; private homelab docs and agent memory come from Forgejo.
- `docker logs`: allowed for agents on local hosts.
- `/srv/homelab` stays world-readable (`2775`) so agents can inspect configs. Live secret files must be `0640` with group `homelab` (see the shared checkout steps).
