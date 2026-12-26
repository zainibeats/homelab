# Home Backup

A nightly archive of each home host's settings and small databases to the NAS, encrypted with [age](https://github.com/FiloSottile/age). It covers what exists only on the host: the gitignored live files in the homelab clone (`.env` files, Traefik's `acme.json` and config, app configs), Grafana's database, Uptime Kuma's data and Pi-hole's settings. A host holds only the public key, so neither it nor the NAS can read the archives.

**Runs on:** each home host with data worth keeping, with the NAS share mounted

## Prerequisites

- `age`, `sqlite3` and `curl` on the host: `sudo apt install age sqlite3 curl`.
- On the NAS:
  - A dataset for these archives only, such as `host-backups`, with one folder per host.
  - An NFS share of it, limited to the backed-up hosts, with **Maproot User** and **Maproot Group** set to `root`.
  - A periodic snapshot task on it at 07:15, kept 1 month.
- The share mounted at `/mnt/nfs/host-backups`. In `/etc/fstab`:

  ```
  <nas-address>:/mnt/<pool>/host-backups /mnt/nfs/host-backups nfs4 defaults,_netdev,nofail 0 0
  ```

- An age key pair. Run `age-keygen`, save the whole output in a password manager and nowhere else, and use the `public key` line as `AGE_RECIPIENT`. Without the private key the archives can't be restored.
- Optional: an Uptime Kuma **Push** monitor per host, with a heartbeat interval of 90000 seconds (25 hours).

## Setup

From this folder:

```bash
sudo install -m 700 home-backup.sh /usr/local/sbin/
sudo install -m 600 home-backup.env.example /etc/default/home-backup
sudoedit /etc/default/home-backup
sudo home-backup.sh --list      # sizes and largest files; changes nothing
sudo install -m 644 systemd/home-backup.service systemd/home-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start home-backup.service      # first run
journalctl -u home-backup.service -n 30
sudo systemctl enable --now home-backup.timer # after a restore test
```

The script runs as root from `/usr/local/sbin`, so a `git pull` doesn't change it: install it again after an update.

## Configuration

See [`home-backup.env.example`](./home-backup.env.example). The whole clone is archived except `EXCLUDES`, so a new stack is covered without a change. Add an exclude when a stack brings large or live data, and check with `--list`.

## Routing & Ports

None. The host writes to the NFS share and calls the push monitor.

## Data & Backups

- Archives: `home-<name>-<UTC time>.tar.gz.age`, the newest `KEEP` per host, plus the NAS snapshots.
- Uptime Kuma is stopped while its data is copied.
- Not covered: Portainer's volume and other Docker volumes, anything under `EXCLUDES`, and files outside the clone that aren't listed.
- The only copies are on the host and the NAS.

### Test a restore

Do this after the first run and after changing what is archived. It puts the private key on the host for a moment, in memory only. The prompt hides the key and keeps it out of shell history.

```bash
sudo -i
umask 077
read -rsp 'Paste the secret key, then Enter: ' K; echo    # run this line on its own
printf '%s\n' "$K" > /dev/shm/age.key; unset K
mkdir /var/tmp/restore
age -d -i /dev/shm/age.key /mnt/nfs/host-backups/<name>/<archive> | tar -xzpf - -C /var/tmp/restore
rm /dev/shm/age.key
diff /var/tmp/restore/home/<admin-user>/homelab/<stack>/.env /home/<admin-user>/homelab/<stack>/.env
```

No output from `diff` means the file matches. SQLite copies are under `/var/tmp/restore/databases/`: `sqlite3 <file> 'PRAGMA integrity_check;'` prints `ok`. To check Uptime Kuma's copy, start a throwaway instance with no network, so it can't send notifications, and look for a clean database start:

```bash
docker run -d --name kuma-restore-test --network none -v /var/tmp/restore/uptime-kuma-data:/app/data louislam/uptime-kuma:2
docker logs -f kuma-restore-test             # Ctrl-C when it is listening
docker rm -f kuma-restore-test
```

Then delete `/var/tmp/restore`. Pi-hole's `.zip` is restored in its web UI under **Settings → Teleporter**.

## Troubleshooting

- `systemctl --failed` and `journalctl -u home-backup.service` show a failed run. The push monitor turns red on a failure or a missed day.
- "is not on an NFS mount": mount the share. The script won't write to local disk instead.
- "some files changed while being read": the archive was still written. If it is always the same live database, add it to `SQLITE_DBS`.
