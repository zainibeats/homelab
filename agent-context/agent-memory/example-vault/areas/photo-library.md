---
name: photo-library
description: The self-hosted photo app: where its data lives and how it's backed up
aliases: [photos, photo app]
updated: 2026-01-11
---

# Photo library

- Runs on the app host; originals on an NFS share from the NAS, database on local disk.
- Database dumps nightly to the NAS. Offsite copy: in progress, see [[photo-backup]].
