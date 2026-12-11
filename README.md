# Homelab

Configuration and documentation for my homelab: Docker Compose stacks, infrastructure automation, and [hardware](./hardware/README.md).

> For my build processes, insights, stories, photos, and more, visit my [blog](https://czaini.net/blog).

## Infrastructure Overview

### On-Prem

| Device                     | Purpose                                       | OS |
| -------------------------- | --------------------------------------------- | --- |
| **NAS**                    | Centralized storage and backups               | TrueNAS Scale |
| **Application Server**     | Primary application hosting                   | Ubuntu Server |
| **Raspberry Pi**           | Network services, monitoring and automation   | Raspberry Pi OS Lite |
| **Kubernetes Nodes** x 2       | Learning/experimenting (Kubernetes)           | Debian |
| **GPU Compute Node**       | Virtual machines, remote desktop and testing  | Proxmox VE |

### Cloud Instances
| Provider                   | Purpose                                       | OS |
| -------------------------- | --------------------------------------------- | --- |
| Oracle                     | Game servers, Matrix, and NetBird server      | Ubuntu Server |
| Azure                      | Jump server                                   | Ubuntu Server |
| AWS                        | Testing                                       | Ubuntu Server |

## Project Organization

Compose stacks are grouped by job, one folder per stack. Provisioning code (run from a workstation or control node) lives in its own top-level folders.

**Compose stacks**
- **[Automation](./automation/README.md)** - Home automation and AI platforms
- **[Gaming](./gaming/README.md)** - Game server stacks and runtime documentation
- **[Infrastructure](./infrastructure/README.md)** - Dashboards, version control, and container management
- **[Media](./media/README.md)** - Media automation, management, and streaming services
- **[Monitoring](./monitoring/README.md)** - Metrics, logs, and uptime monitoring for home and OCI hosts
- **[Networking](./networking/README.md)** - Reverse proxy, dynamic DNS, and remote access (WireGuard, NetBird)
- **[Storage](./storage/README.md)** - Data storage, backup, and security services
- **[Utilities](./utilities/README.md)** - General-purpose tools and Matrix chat

**Provisioning**
- **[Terraform](./terraform/README.md)** - Terraform configurations for cloud and Proxmox hosts
- **[Ansible](./ansible/README.md)** - Playbooks for server administration, game hosts, and the Ollama AWS hybrid host

**[Docs](./docs/README.md)** - Conventions, deploying, and guides

## AI Agents

| Path | Applies to | Contents |
| ---- | ---------- | -------- |
| **[AGENTS.md](./AGENTS.md)** | This repo only | Rules and workflow for agents working here |
| **[.agents](./.agents)** | This repo, reusable anywhere | Skills used here (documentation audits, conventional commits, SearXNG web search, service removal). They're generic, so they can be copied to other repos |
| **[agent-context](./agent-context/README.md)** | Other projects, not this repo | Context bundles and skills for tools outside this repo, such as the Obsidian vault and the agent-memory vault |

## CI

- **[compose-validation](./.github/workflows/compose-validation.yml)** - Runs `docker compose config` on every tracked compose file, including `.example` ones, when a compose file or env example changes. Blank example variables are filled with placeholders first.
- **[gitleaks](./.github/workflows/gitleaks.yml)** - Scans pushed commits for committed secrets.

## Automatic Updates

- **Containers:** [Watchtower](./infrastructure/watchtower/README.md) updates Docker containers daily at 5:00 AM.
- **Host OS:** All Debian-based hosts except Proxmox use `unattended-upgrades` for automatic security updates. TrueNAS and Proxmox are updated manually.
