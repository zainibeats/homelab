# Homepage (Admin)

Homepage is an open-source, highly customizable dashboard that aggregates over 100 service APIs. This is the administrator instance, with links and widgets for internal hosts and services; the public instance is [Homepage (Public)](../homepage-public/README.md).

## Prerequisites

- For the `admin.${DOMAIN}` route: the Application Server's Traefik with the file-based route below.
- For the qBittorrent widget: a qBittorrent user for `HOMEPAGE_VAR_QBIT_USER` and `HOMEPAGE_VAR_QBIT_PWD`.

## Setup

```bash
cp .env.example .env
# fill in .env, then:
docker compose up -d
```

Dashboard content lives in `config/` (`services.yaml`, `widgets.yaml`, `bookmarks.yaml`, `settings.yaml`, etc.), which is tracked in git. `HOMEPAGE_VAR_*` values from `.env` are substituted into those files as `{{HOMEPAGE_VAR_...}}`.

## Configuration

Variables are documented in [`.env.example`](./.env.example).

`PUID`/`PGID` (`1000`) and `TZ` (`America/Los_Angeles`) are set in the compose file.

## Routing & Ports

- `admin.${DOMAIN}` - Dashboard through the Application Server's Traefik (file-based route in [`pi5.example.yml`](../../networking/traefik/config/dynamic.example/pi5.example.yml)).
- `3330` → `3000` - Dashboard (`http://<host>:3330`).
- Creates the `homepage` network. A stack on the same host that Homepage checks (e.g. Uptime Kuma) joins it as an external network, so checks use the container name and need no host firewall rule.

## Data & Backups

- `./config` → `/app/config` - All Homepage YAML, CSS, and JS configuration (tracked in git).
- `.env` - Holds credentials; back it up.

## Troubleshooting

- "Host validation failed": add the URL you're using (with port) to `HOMEPAGE_ALLOWED_HOSTS`.
- If remote monitoring reports a 'status not available' error, ensure that the necessary TCP ports are allowed through the firewall (UFW).
