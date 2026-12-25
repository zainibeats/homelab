# Agent Access

How local AI agents get their own restricted identity on homelab hosts, instead of the `ansible` SSH key. Today only the [local worker](../automation/local-worker/README.md) has one: Hermes has no key to any host. Agents can inspect hosts (files, logs, container state) but can't change running services; changes reach hosts only through merged PRs that the admin deploys. Each agent has its own key, so it can be audited and revoked alone.

Scope: `homelab_servers` only. Cloud hosts get no `agent` user. The Proxmox host gets a read-only API token instead (see below).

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

The playbook creates `/srv/homelab` (`root:homelab`, `2775`) but leaves it empty; deployed stacks haven't moved into it. Live secret files placed there must be `0640` (or `0600`) with group `homelab`, so `agent` can't read them through the world-readable directory.

## Agent VMs (manual, not in Ansible)

- Agents belong on the agent VM (ai-box): the [local worker](../automation/local-worker/README.md) (pi in its own container, started by a run request from the supervisor) and Hermes natively, started by hand. **An agent running under a user that holds admin or `ansible` keys isn't limited by `agent`**, for example one installed on the admin's workstation: it has that user's keys and docker access.
- Each VM holds only its own agent key. No `ansible` key, no admin keys.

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

- One Forgejo account per agent.
- The private docs repo protects `main`: no direct pushes, and merges need the admin's approval. The agent-memory repo is unprotected, because its sync script pushes to `main` from every clone.
- This repo's source of truth is a private Forgejo repo; a push mirror publishes `main` (only) to GitHub. Agents change it only through PRs on Forgejo (see [Agent Loop](../automation/agent-loop/README.md)).
