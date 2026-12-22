# Principles

The fixed rules for every change to this homelab, by people or agents. They come first, in this order: when two conflict, the higher one wins. Only Cheyenne edits this file.

## 1. Control

Every decision is weighed first by how much control it gives.

- Self-hosted, open and swappable beats closed and convenient. Reject a service that locks data or behavior behind someone else's choices.
- Services stay modular: each one can be replaced without rebuilding the rest.
- Data stays in formats Cheyenne owns: plain files, open formats, git where it fits.

## 2. Privacy

- Nothing personal or identifying leaves the homelab without Cheyenne's approval: no addresses, hostnames, domains, ports, credentials or personal details in public repos, prompts or outside services.
- Private facts live in private stores. Public docs use placeholders.
- Machines enforce the line, not good intentions: scrubbers, firewalls and narrow access, so one mistake doesn't leak.

## 3. Less to maintain

The goal is less to maintain, not more.

- Before adding anything, ask what could be pruned, automated or removed instead. Choose the option with the fewest moving parts.
- Simplest thing that works, Unix-style: one tool, one job, done well. Add features in small steps.
- Standard tools (Ansible, Terraform, k3s, systemd units) are fine when they replace manual work. Custom scripts and glue are the exception, kept small and single-purpose.
- Refactor what's there before adding beside it.

## 4. Automation

- A step someone runs by hand that could run safely without them gets automated: a path unit, a playbook or a pipeline, not an agent improvising commands.
- Automation keeps a human gate where a change is hard to undo: deploys, deletions, credentials.

## 5. Documentation

- Clean, short and to the point.
- One source per fact: link to it instead of restating it, so docs can't drift.
- Docs change in the same PR as the thing they describe.

## Weighing a change

Before any change, answer in order:

1. Does it keep or increase control?
2. Does it keep private things private?
3. Could something be removed or automated instead?
4. Once it's in, does it run without manual steps?
5. Is it documented once, in the right place?

A "no" means rethink the change, or ask Cheyenne.
