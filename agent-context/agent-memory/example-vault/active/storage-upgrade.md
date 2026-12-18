---
name: storage-upgrade
description: Adding two disks to the NAS pool before the offsite sync starts
aliases: [nas disks, pool expansion]
updated: 2026-01-11
status: active
owner: cloud-agent
---

# Storage upgrade

Part of [[homelab]].

## Tasks
- [x] Check free bays and the pool layout (local agent, brief 20260109-1)
- [x] Order two disks (owner)
- [ ] Burn-in test the new disks (local agent)
- [ ] Add the mirror vdev to the pool (owner, with the agent reviewing the command)

## Notes
- 2026-01-09 [local-agent, via cloud-agent] Two free bays; pool is one mirror vdev at 81% used.
- 2026-01-10 [cloud-agent] Owner chose a second mirror vdev over replacing disks.
