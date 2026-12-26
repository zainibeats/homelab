# Ansible

Shared Ansible automation for homelab and cloud servers, one subdirectory per job:

- **`server-admin/`**: General server administration: package updates, agent access and stack deploys.
- **`gaming/`**: Deploys one game stack from `gaming/` onto the OCI game host.
- **`k3s/`**: Prepares the k3s nodes and installs the cluster, see [k3s](./k3s/README.md).
- **`ollama-aws-hybrid/`**: Prepares and deploys the [Ollama AWS Hybrid](../automation/ollama-aws-hybrid/README.md) stack on its EC2 host (frozen portfolio project, not deployed).

## Setup

Each subdirectory has its own `ansible.cfg`, so run commands from inside it. For server-admin, create the inventory from the example and replace the placeholder hostnames, ports, users, and SSH key path:

```bash
cp server-admin/inventory/hosts.example.yml server-admin/inventory/hosts.yml
```

Hosts are grouped as `debian_servers`, `homelab_servers`, and `cloud_servers`. The SSH user and key must be able to connect to each host. Each host has a dedicated `ansible` user with passwordless sudo, so playbooks run without `--ask-become-pass`.

## Playbooks

- **`server-admin/playbooks/update-packages.yml`**: Updates the package cache, dist-upgrades Debian-based hosts (it asserts this first), and reboots only when `/var/run/reboot-required` exists.
- **`server-admin/playbooks/agent-access.yml`**: Creates the restricted `agent` user for AI agents, its SSH keys and read-only sudo, and the shared `/srv/homelab` directory. See [Agent Access](../docs/agent-access.md).
- **`server-admin/playbooks/deploy-stack.yml`**: Deploys one Compose stack from a host's clone, with checks and a dry run. See [Deploying a stack](../docs/DEPLOYING.md#deploying-a-stack).

```bash
cd ansible/server-admin
ansible all -m ping
ansible-playbook playbooks/update-packages.yml
ansible-playbook playbooks/update-packages.yml --limit <host-or-group>
```
