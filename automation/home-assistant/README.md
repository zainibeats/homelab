# Home Assistant

[Home Assistant](https://www.home-assistant.io/) is an open-source home automation platform that puts local control and privacy first. It tracks and controls the devices at home and automates them.

## Prerequisites

- A Zigbee coordinator or other radios reachable from the host (the container is privileged with host networking for device and mDNS discovery).

## Setup

```bash
cp .env.example .env   # optional: set HA_BACKUP_DIR
docker compose up -d
```

Open `http://<host>:8123` and complete onboarding.

## Configuration

`HA_BACKUP_DIR` is documented in [`.env.example`](./.env.example). `TZ` (`America/Los_Angeles`) is set in the compose file. Everything else is configured in the web UI or in YAML under `./config`.

## Routing & Ports

- `network_mode: host` - Home Assistant listens directly on the host at `8123`.
- The Application Server's Traefik routes it through a file-based route ([`application-server.example.yml`](../../networking/traefik/config/dynamic.example/application-server.example.yml)).

## Data & Backups

- `./config` → `/config` - All configuration, the database, and integrations (gitignored).
- `HA_BACKUP_DIR` → `/config/backups` - The built-in backups (Settings > System > Backups; turn on automatic backups there). Default `./config/backups`, on local disk; set it in `.env` to a folder on an NFS dataset with a snapshot task, then `docker compose up -d`.
- `/run/dbus` (read-only) - Bluetooth and host integrations.
- `/etc/localtime` (read-only) - Host timezone.

## Troubleshooting

- `400 Bad Request` through Traefik: Home Assistant refuses proxied requests from an address it doesn't trust. Under Settings > System > Network, add the subnet of Traefik's Docker network to the trusted proxies. (Newer releases keep this setting in the UI, not in `configuration.yaml`.)
- Traefik times out or can't reach Home Assistant (`502`/`504`): it runs on host networking, so the host firewall applies. Allow Traefik's Docker subnet to reach port `8123`: `sudo ufw allow from <traefik-subnet> to any port 8123 proto tcp`.
- Devices not discovered: the container needs `network_mode: host` and `privileged: true`; don't remove them.
- See the [Home Assistant documentation](https://www.home-assistant.io/docs/).
