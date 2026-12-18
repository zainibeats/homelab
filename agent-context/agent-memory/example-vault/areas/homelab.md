---
name: homelab
description: The lab's hosts by role and what runs where
aliases: [lab, hosts]
updated: 2026-01-10
---

# Homelab

- NAS: ZFS pool for photos and backups; snapshots daily. Facts on backups: [[backups]].
- App host: Docker, runs the photo app ([[photo-library]]).
- (Jan 2026) Chose ZFS snapshots plus an offsite copy over a second NAS.
