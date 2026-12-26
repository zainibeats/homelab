# OCI Backup

Daily [restic](https://restic.net/) backup of the OCI host's stateful stacks to Cloudflare R2, encrypted on the host before upload. Nothing is stopped; Minecraft pauses saving while its files are copied, and a copy is retried if a file changes during it.

**Runs on:** the OCI host

## Prerequisites

- `restic`, Docker and `python3` on the host.
- An R2 bucket and an API token with **Object Read & Write** on that bucket only.
- A restic password.
- In a password manager, because this host's copies are lost with it: the restic password, the R2 access key ID and secret access key, and the repository address (account ID and bucket name). Without them the backups can't be restored.
- For alerts: a Matrix bot account in a private, unencrypted room.

## Setup

Create `/etc/restic/` (mode 700) with these root-only files (mode 600):

| File | Contents |
| --- | --- |
| `oci-backup.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION=auto`, `RESTIC_REPOSITORY=s3:https://<account id>.r2.cloudflarestorage.com/<bucket>`, `RESTIC_PASSWORD_FILE=/etc/restic/password`, `HOMELAB_DIR=<path to this clone>` |
| `password` | The restic password |
| `matrix.env` | `MATRIX_URL=https://<matrix host>`, `MATRIX_ROOM=<internal room id>` |
| `matrix-header` | `Authorization: Bearer <bot access token>` |

Then, from this folder:

```bash
sudo install -m 700 oci-backup.sh oci-restore-test.sh oci-notify.sh /usr/local/sbin/
sudo install -m 644 systemd/* /etc/systemd/system/
sudo bash -c 'set -a; . /etc/restic/oci-backup.env; restic init'   # once
sudo systemctl daemon-reload
sudo systemctl start oci-backup.service                            # first run
sudo systemctl enable --now oci-backup.timer
```

## Configuration

- Retention is 7 daily, 4 weekly and 3 monthly snapshots. It runs only after a successful upload and only on snapshots tagged `oci`.
- A failed run posts "backup failed". A unit that should report success adds `OnSuccess=oci-notify@report-ready.service`.
- The alerts can't report that the host or Matrix is down.

## Routing & Ports

None. Outbound HTTPS only.

## Data & Backups

- Matrix (database dump, signing key, media, config), NetBird (databases, certificates, config), Grafana's database, the Minecraft, Palworld and Valheim data and config, and the live settings of the Neko, ddclient, homepage and monitoring stacks, including the Cloudflare DNS token.
- Left out: metrics, logs, CrowdSec's database, the Neko profile, downloadable location databases and folders named `logs`.
- Test a restore with `sudo oci-restore-test.sh`. Now and then, also restore from another machine using only the password manager.

## Troubleshooting

- `journalctl -u oci-backup.service` shows the last run.
- "could not get a clean copy": a file kept changing through five tries. Run it again when that service is quieter.
- A running game server could be mid-save when copied. Palworld's and Valheim's own backup copies are in the set as a fallback.
