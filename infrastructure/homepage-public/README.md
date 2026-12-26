# Homepage (Public)

Homepage is an open-source, highly customizable dashboard that aggregates over 100 service APIs. This is the everyday instance for everyone on the LAN or VPN: "public" means it holds no admin links or credentials, not that the internet can reach it. The admin instance is [Homepage (Admin)](../homepage-admin/README.md).

<img src="https://assets.czaini.net/images/homepage-clip.jpg" height="75%" width="75%" />

## Prerequisites

- An [OpenWeatherMap](https://openweathermap.org/api) API key for the weather widget. A [Finnhub](https://finnhub.io/) key for the stock widget.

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

- `homepage.${DOMAIN}` - Dashboard through the Application Server's Traefik (file-based route in [`pi5.example.yml`](../../networking/traefik/config/dynamic.example/pi5.example.yml)).
- `${DOMAIN}` - The same dashboard on the root domain, through a second router in that file. Needs its own `HOMEPAGE_ALLOWED_HOSTS` entry.
- `7575` → `3000` - Dashboard (`http://<host>:7575`).

## Data & Backups

- `./config` → `/app/config` - All Homepage YAML, CSS, and JS configuration (tracked in git).
- `.env` - Holds the API keys; back it up.

## Troubleshooting

- "Host validation failed": add the URL you're using (with port) to `HOMEPAGE_ALLOWED_HOSTS`.
- If remote monitoring reports a 'status not available' error, ensure that the necessary TCP ports are allowed through the firewall (UFW).
