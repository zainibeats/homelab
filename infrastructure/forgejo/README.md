# Forgejo

Forgejo is a self-hosted Git service with a web UI, SSH, a package registry and Actions. This stack runs the Forgejo LTS line with SQLite.

**Runs on:** the app server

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

Variables are documented in [`.env.example`](./.env.example). SQLite stays on local disk because its file locking is unsafe over NFS; only the repositories and config go on the share.

## Routing & Ports

- `git.${SUBDOMAIN}.${DOMAIN}` - Web UI through Traefik (`websecure`, `cloudflare` resolver), LAN route only.
- `3332` → `3000` - Web UI.
- `2224` → `22` - SSH for Git operations.
- Network: the external `traefik-proxy`.

## Data & Backups

- `DATA_DIR` → `/data` - Repositories, LFS, attachments, `gitea/conf/app.ini`. Back this up.
- `DB_DIR` → `/db` - SQLite database. Back up with `forgejo dump` or while the stack is stopped.
- `/etc/timezone`, `/etc/localtime` (read-only) - Host timezone.

## Troubleshooting

- Permission errors on startup: `DATA_DIR` and `DB_DIR` must be owned by `USER_UID:USER_GID`. NFS with root squash ignores `chown` from the client, so set ownership on the NAS.
- SSH "Permission denied" for a registered key, and the container's sshd logs "bad ownership or modes": `DATA_DIR` is group-writable, often through an inherited NFS ACL. `chmod` won't hold because Forgejo rewrites `authorized_keys` and the ACL re-applies. Move `DATA_DIR` to a dataset without group-write inheritance, set the git home to 755 and `.ssh` to 700, then run `docker exec -u git forgejo forgejo admin regenerate keys`.
- SSH "publickey denied" with a username other than `git` (e.g. `ssh://<account>@<host>:2224/...`): Forgejo SSH always logs in as `git` and finds the account from the key. Use `git@<host>` in the URL, or an SSH config alias with `User git`.
- Container exits at startup, taking SSH and the web UI down, after a data move or path change: Forgejo checks the git user's `authorized_keys` against its database at startup and exits on any mismatch, such as a stale binary path. Back up the file, move it aside and start Forgejo, which rebuilds it (otherwise run `forgejo admin regenerate keys`). Compare old and new by key fingerprint. Collaborator grants made while it's down don't save.
- Major upgrades: don't let Watchtower bump the tag. Read the [upgrade guide](https://forgejo.org/docs/latest/admin/upgrade/) and change `FORGEJO_VERSION` by hand.
