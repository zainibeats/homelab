# Forgejo

Forgejo is a self-hosted Git service with a web UI, SSH, a package registry and Actions. This stack runs the Forgejo LTS line with SQLite.

## Prerequisites

- The [Traefik](../../networking/traefik/README.md) stack running on the same host (it creates the external `traefik-proxy` network).
- `DATA_DIR` (repos, LFS, config) writable by `USER_UID`/`USER_GID`, on its own NAS dataset over NFS (not the app server's local disk). The dataset must not hand group write down to new files: a POSIX ACL dataset owned by the run-as user, mode 755, exported with mapall to that user.
- `DB_DIR` on the host's local disk, writable by the same IDs.

## Setup

```shell
cp .env.example .env
# set the values in .env, create DATA_DIR and DB_DIR owned by USER_UID:USER_GID, then:
docker compose up -d
```

Open the web UI and finish the installer. The database is pre-set to SQLite at `/db/forgejo.db`; create the admin account on that page. Then push the repo with its history:

```shell
git remote set-url origin ssh://git@<host>:2224/<user>/homelab.git
git push --mirror origin
```

## Configuration

Variables are documented in [`.env.example`](./.env.example). The compose file sets `ROOT_URL` to the Traefik address and `SSH_PORT` to `2224`, so links and clone URLs in the web UI use them; these environment values overwrite the same keys in `app.ini` at each start. SQLite stays on local disk because its file locking is unsafe over NFS; only the repositories and config go on the share.

## Routing & Ports

- `git.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver).
- `3332` → `3000` - Web UI.
- `2224` → `22` - SSH for Git operations.
- Network: the external `traefik-proxy`.

## Data & Backups

- `DATA_DIR` → `/data` - Repositories, LFS, attachments, `gitea/conf/app.ini` (with the instance secrets) and the SSH host keys. It sits on the NAS, so back it up with a TrueNAS periodic snapshot task on its dataset (daily at 07:15, kept 14 days).
- `DB_DIR` → `/db` - SQLite database, on local disk. Backed up daily by [`scripts/forgejo-db-backup.sh`](./scripts/forgejo-db-backup.sh), below.
- `/etc/timezone`, `/etc/localtime` (read-only) - Host timezone.

### Database backup

[`forgejo-db-backup.sh`](./scripts/forgejo-db-backup.sh) copies the database with SQLite's online backup, so Forgejo keeps running. It checks the copy with `PRAGMA integrity_check`, gzips it into a folder on the NAS, keeps the newest 14 and exits non-zero on any failure. It refuses to write unless the folder is on an NFS mount. A [systemd timer](./scripts/systemd/) runs it daily at 07:00 Pacific, pinned in the timer because a host clock may be UTC, before the 07:15 snapshot. Check that the NAS's snapshot schedule uses the same timezone. Forgejo's [backup docs](https://forgejo.org/docs/latest/admin/setup/backup/) recommend a file backup of the SQLite database over `forgejo dump`.

Install on the host running the stack:

```bash
sudo apt install sqlite3
sudo install -m 755 scripts/forgejo-db-backup.sh /usr/local/bin/
sudo install -m 644 scripts/forgejo-db-backup.env.example /etc/default/forgejo-db-backup
sudo install -m 644 scripts/systemd/forgejo-db-backup.* /etc/systemd/system/
# edit /etc/default/forgejo-db-backup, and User= in the service (USER_UID from .env)
sudo -u '#<USER_UID>' mkdir -p <BACKUP_DIR>
sudo systemctl daemon-reload
sudo systemctl start forgejo-db-backup.service   # one run now, then check:
systemctl status forgejo-db-backup.service
sudo systemctl enable --now forgejo-db-backup.timer
```

Restore: stop the stack, `gunzip -c <backup>.db.gz > <DB_DIR>/forgejo.db` (owned by `USER_UID:USER_GID`), restore `DATA_DIR` from the matching snapshot if needed, start the stack, then run `docker exec -u git forgejo forgejo doctor check --all`. If SSH logins fail afterwards, run the "update the SSH authorized keys" task under Site administration → Monitoring → Cron tasks.

## Leak check

`main` of the homelab repo is mirrored to public GitHub, so a secret has to be stopped before Forgejo accepts it. [`leak-check/pre-receive`](./leak-check/pre-receive) is a server-side Git hook that runs [gitleaks](https://github.com/gitleaks/gitleaks) on every commit that isn't in `main` yet, and refuses the push, web edit or merge on a finding or if the check itself fails. It covers one repo, and the pusher can't skip it.

Install on the host running the stack, as the user that owns `DATA_DIR`:

1. Download gitleaks' `linux_x64` release and check it against the release's checksums file.
2. Copy both files in (`DATA_DIR` as in `.env`; the owner and repo folder names are lowercase):

   ```bash
   mkdir -p <DATA_DIR>/leak-check
   install -m 755 gitleaks <DATA_DIR>/leak-check/gitleaks
   install -m 755 leak-check/pre-receive <DATA_DIR>/git/repositories/<owner>/<repo>.git/hooks/pre-receive.d/leak-check
   ```

3. Push a throwaway branch holding a made-up token that gitleaks recognizes, and check that it's refused with `leak-check: ... refused`. Then push a clean one and check that it's accepted.

No restart is needed. Forgejo silently skips a hook that is missing or not executable, so repeat step 3 after a Forgejo upgrade, a restore or a move of `DATA_DIR`.

If a push is refused, scan the branch locally to see why: `gitleaks git --redact --log-opts="origin/main..HEAD"`. Remove the secret from the commit that added it; a later commit that deletes it isn't enough. The local scan misses two things the hook catches: secrets in commit messages, and lines marked `gitleaks:allow`.

## Troubleshooting

- Permission errors on startup: `DATA_DIR` and `DB_DIR` must be owned by `USER_UID:USER_GID`. NFS with root squash ignores `chown` from the client, so set ownership on the NAS.
- SSH "Permission denied" for a registered key, and the container's sshd logs "bad ownership or modes": `DATA_DIR` is group-writable, often through an inherited NFS ACL. `chmod` won't hold because Forgejo rewrites `authorized_keys` and the ACL re-applies. Move `DATA_DIR` to a dataset without group-write inheritance, set the git home to 755 and `.ssh` to 700, then run `docker exec -u git forgejo forgejo admin regenerate keys`.
- SSH "publickey denied" with a username other than `git` (e.g. `ssh://<account>@<host>:2224/...`): Forgejo SSH always logs in as `git` and finds the account from the key. Use `git@<host>` in the URL, or an SSH config alias with `User git`.
- The web UI warns that the instance "is configured to be served on" another URL: `ROOT_URL` doesn't match the address in the browser. Open Forgejo at `git.${DOMAIN}`, or recreate the container (`docker compose up -d`) if `app.ini` still holds an old value.
- Container exits at startup, taking SSH and the web UI down, after a data move or path change: Forgejo checks the git user's `authorized_keys` against its database at startup and exits on any mismatch, such as a stale binary path. Back up the file, move it aside and start Forgejo, which rebuilds it (otherwise run `forgejo admin regenerate keys`). Compare old and new by key fingerprint. Collaborator grants made while it's down don't save.
- Major upgrades: don't let Watchtower bump the tag. Read the [upgrade guide](https://forgejo.org/docs/latest/admin/upgrade/) and change `FORGEJO_VERSION` by hand.
