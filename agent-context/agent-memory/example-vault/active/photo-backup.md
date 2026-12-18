---
name: photo-backup
description: Offsite copy of the photo library, with a restore drill before it counts
aliases: [offsite photos, photo restore drill]
updated: 2026-01-12
status: active
owner: cloud-agent
depends_on: [storage-upgrade]
---

# Photo backup

Background: [[photo-library]], rules in [[backups]].

## Tasks
- [x] Inventory what the app stores and where (local agent, brief 20260111-1)
- [ ] Choose the offsite target (owner)
- [ ] Write the sync job, after [[storage-upgrade]] (cloud-agent, on a branch)
- [ ] Restore drill: restore one album and the latest database dump to a scratch folder (local agent, brief 20260112-1)
- [ ] Backburner (owner, Jan 2026): alert when a nightly dump is missing

## Notes
- 2026-01-11 [local-agent, via cloud-agent] Originals 410 GB, database 2 GB, thumbnails rebuildable (not backed up).
- 2026-01-12 [cloud-agent] Sync waits on the pool expansion: not enough free space for a local staging copy.
