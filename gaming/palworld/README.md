# Palworld Server

Docker Compose stack for a Palworld dedicated server (`thijsvanloef/palworld-server-docker`), reachable privately over NetBird on the `services` network.

**Runs on:** the OCI host (must share the `services` network with netbird-server)

## Prerequisites

- [NetBird Client](../../networking/netbird-client/README.md) running on the host (it routes the `services` network).
- A NetBird policy allowing UDP `8211` and `27015` to the `services` resource.

## Setup

```bash
cp .env.example .env
# set PALWORLD_IP and the server settings, then:
docker compose up -d
```

The [gaming Ansible playbooks](../../ansible/gaming/README.md) can deploy this stack too.

## Configuration

Variables are documented in [`.env.example`](./.env.example).

## Routing & Ports

- No published ports. The container joins the external `services` network at `PALWORLD_IP`; players connect through NetBird to that address.
- `8211/udp` - Game port.
- `27015/udp` - Query port.
- See the [Gaming README](../README.md#remote-access) for shared remote access guidance.

## Data & Backups

- `./data` → `/palworld/` - Server files, saves, and the image's built-in backups. Back this up.

## Troubleshooting

- `docker compose up` fails with "set PALWORLD_IP in .env": copy `.env.example` and set the IP.
- Players can't connect: check the NetBird policy allows UDP 8211 and that netbird-client routes `services`.
