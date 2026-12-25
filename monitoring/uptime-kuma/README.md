# Uptime Kuma

Uptime Kuma is a lightweight, self-hosted uptime monitor. It checks HTTP, TCP, DNS, and ping endpoints, and monitors Docker containers through the Docker socket.

## Prerequisites

- The [Homepage (Admin)](../../infrastructure/homepage-admin/README.md) stack on the same host (it creates the external `homepage` network).

## Setup

```bash
docker compose up -d
```

Open the web UI and create the admin account on first visit.

## Configuration

Monitors, notifications, and status pages are configured in the web UI.

## Routing & Ports

- `uptime.${DOMAIN}` - Web UI through the Application Server's Traefik (file-based route in [`pi5.example.yml`](../../networking/traefik/config/dynamic.example/pi5.example.yml)).
- `3001` - Web UI (`http://<host>:3001`).
- Joins the external `homepage` network, so Homepage (Admin) reaches it as `http://uptime-kuma:3001`.
- Push monitors and status badges use the `/api/push/...` and `/api/badge/...` endpoints; Prometheus metrics are at `/metrics`.

## Data & Backups

- `./data` → `/app/data` - Monitors, settings, and history, in SQLite or the embedded MariaDB (chosen at first setup). Back up the whole folder.
- `/var/run/docker.sock` (read-only) - Docker container monitoring.

## Troubleshooting

- Docker monitors fail: confirm the socket mount and that the container can read `/var/run/docker.sock`.
