# NetBird Server

My self-hosted NetBird control plane: the combined server, the dashboard, the NetBird Proxy with CrowdSec, and Traefik. It started as the output of NetBird's [one-line installer](https://docs.netbird.io/selfhosted/selfhosted-quickstart), version 0.79.0 (answers: built-in Traefik, proxy on, CrowdSec on). The installer version it was last synced with is in the header of `docker-compose.yml`.

Changes from the installer output:

- This stack creates the `services` network (`SERVICES_SUBNET`), and Traefik joins it at `TRAEFIK_SERVICES_IP` (`10.110.2.20`). [netbird-client](../netbird-client/README.md) routes the network to peers. [Matrix](../../utilities/matrix/README.md) and the game servers sit on it.
- A second resolver, `letsencrypt-dns`, handles DNS-01 through Cloudflare. It covers NetBird-only hostnames, which resolve to private IPs. The token goes in `cloudflare-dns-token` (`Zone:DNS:Edit`, `chmod 600`).
- The NetBird images are pinned and excluded from Watchtower.
- Domain and ACME email come from `.env`. `name: netbird` keeps the installer's volume and network names (`netbird_netbird_data`, `netbird_netbird`). Traefik's `providers.docker.network` names `netbird_netbird` directly, not the installer's `${COMPOSE_PROJECT_NAME:-}_netbird`.
- CrowdSec AppSec for the dashboard (offered since 0.83.0) is off.
- The installer hard-codes Traefik's internal IP as `172.30.0.10`. It's also in `config.yaml`, `proxy.env` and Matrix's lk-jwt-service `extra_hosts`.

**Runs on:** the OCI host

## Prerequisites

- **ufw:** deny all incoming, allow `22/tcp` from anywhere. Docker's published ports bypass ufw, so the NetBird ports don't need ufw rules.
- **OCI security list** (see [free-tier-host](../../terraform/oci/free-tier-host/README.md#firewall)):
  - `22/tcp` from the control node or jump server only.
  - `80/tcp`, `443/tcp`, `3478/udp` and `51820/udp` from anywhere.
- **DNS** (Cloudflare, DNS only):
  - `NETBIRD_DOMAIN` → the public IP.
  - The Matrix hostnames → `10.110.2.20`.

## Setup

The order is: this stack → [netbird-client](../netbird-client/README.md) (`SERVICES_EXTERNAL=true`) → Matrix and game stacks.

1. Copy `.env.example`, `config.example.yaml` (`chmod 600`), `dashboard.env.example` and `proxy.env.example` to `.env`, `config.yaml`, `dashboard.env` and `proxy.env`. Replace `netbird.domain.tld` in all of them.
2. Fill in the `config.yaml` secrets:
   - `authSecret`: `openssl rand -base64 32 | sed 's/=//g'`
   - `sessionCookieEncryptionKey`: `openssl rand -base64 32`
   - `encryptionKey`: `openssl rand -base64 32`. It encrypts the store, so back it up.
3. Create `cloudflare-dns-token` and `mkdir crowdsec`.
4. `docker compose up -d traefik dashboard netbird-server crowdsec`
5. Fill in `proxy.env`:
   - `NB_PROXY_TOKEN`: the `Token:` line from `docker compose exec netbird-server /go/bin/netbird-server admin token create --name default-proxy --config /etc/netbird/config.yaml`
   - `NB_PROXY_CROWDSEC_API_KEY`: the output of `docker compose exec crowdsec cscli bouncers add netbird-proxy -o raw`
6. `docker compose up -d proxy`, then open `https://NETBIRD_DOMAIN` and create the owner account.

In the dashboard:

- **Setup key** for netbird-client ([docs](https://docs.netbird.io/manage/peers/register-machines-using-setup-keys)).
- **Network** with a resource for `SERVICES_SUBNET`, netbird-client as routing peer and masquerade on ([docs](https://docs.netbird.io/manage/networks)).
- **Access policy** from my user group to that resource ([docs](https://docs.netbird.io/manage/access-control)):

  | Protocol | Ports | For |
  |----------|-------|-----|
  | TCP | 443, 7881 | Matrix through Traefik, LiveKit TCP fallback |
  | UDP | 7882 | LiveKit media |
  | UDP | 52000 | Neko (OCI) media |
  | TCP | 25565 | Minecraft |
  | UDP | 8211, 27015 | Palworld |
  | UDP | 2456-2458 | Valheim |

### Upgrading

Follow the [official upgrade steps](https://docs.netbird.io/selfhosted/maintenance/upgrade): back up, read the release notes, and keep the proxy and management versions in sync. Some releases migrate the store (v0.80.0 split it by table), so rolling back means restoring the backup, not just reverting tags. Back up with the stack stopped, one tarball per volume from [Data & Backups](#data--backups), plus `config.yaml` and `./crowdsec`:

```sh
docker run --rm -v netbird_netbird_data:/data:ro -v /path/to/backups:/backup busybox tar czf /backup/netbird_data.tgz -C /data .
```

Because the tags here are pinned, also do the following:

1. Diff the installer between the synced version (compose header) and the new release, or read the file's [commit history](https://github.com/netbirdio/netbird/commits/main/infrastructure_files/getting-started.sh):
   ```sh
   base=https://raw.githubusercontent.com/netbirdio/netbird
   diff <(curl -fsSL $base/v0.83.2/infrastructure_files/getting-started.sh) \
        <(curl -fsSL $base/vX.Y.Z/infrastructure_files/getting-started.sh)
   ```
2. Carry over any changes to the compose, `config.yaml` or env templates.
3. Bump `netbird-server`, `reverse-proxy` and netbird-client's `netbird` together, plus the matching dashboard release.
4. Traefik and CrowdSec are pinned too. Check their releases and security advisories, and keep any hardening flags added to Traefik's command.
5. Update the synced version in the compose header and the `diff` above.

## Configuration

`.env` (compose interpolation):

- `NETBIRD_DOMAIN` - Public hostname of the NetBird server (A record → instance public IP, DNS only).
- `ACME_EMAIL` - Let's Encrypt account email for both Traefik resolvers.
- `SERVICES_SUBNET`, `SERVICES_GATEWAY` - The routed `services` network owned by this stack. Must be private and must not overlap any NetBird client's local or Docker networks.
- `SERVICES_IP_RANGE` - Pool for dynamic addresses on `services` (default `10.110.2.128/25`). Give static IPs from below it. `netbird` likewise keeps dynamic addresses in `172.30.0.128/25`, clear of Traefik's `172.30.0.10`.
- `TRAEFIK_SERVICES_IP` - Traefik's address on `services` (default `10.110.2.20`); NetBird-only hostnames point here.

`dashboard.env` (installer defaults; change only the domain):

- `NETBIRD_MGMT_API_ENDPOINT`, `NETBIRD_MGMT_GRPC_API_ENDPOINT`, `AUTH_AUTHORITY` - `https://NETBIRD_DOMAIN` (`AUTH_AUTHORITY` adds `/oauth2`, the embedded IdP).
- `AUTH_AUDIENCE`, `AUTH_CLIENT_ID`, `AUTH_CLIENT_SECRET`, `USE_AUTH0`, `AUTH_SUPPORTED_SCOPES`, `AUTH_REDIRECT_URI`, `AUTH_SILENT_REDIRECT_URI`, `NGINX_SSL_PORT`, `LETSENCRYPT_DOMAIN` - Leave as generated; Traefik handles TLS.

`proxy.env` (NetBird Proxy):

- `NB_PROXY_DOMAIN` - Public URL where the proxy is reachable.
- `NB_PROXY_TOKEN`, `NB_PROXY_CROWDSEC_API_KEY` - Proxy token and CrowdSec bouncer key (Setup step 5).
- `NB_PROXY_CROWDSEC_API_URL` - `http://crowdsec:8080`.
- `NB_PROXY_MANAGEMENT_ADDRESS`, `NB_PROXY_ALLOW_INSECURE` - Connect to management over the internal Docker network (avoids hairpin NAT).
- `NB_PROXY_TRUSTED_PROXIES`, `NB_PROXY_PROXY_PROTOCOL` - Trust Traefik (`172.30.0.10`) and preserve client IPs with PROXY protocol.
- `NB_PROXY_ADDRESS`, `NB_PROXY_CERTIFICATE_DIRECTORY`, `NB_PROXY_ACME_CERTIFICATES`, `NB_PROXY_ACME_CHALLENGE_TYPE`, `NB_PROXY_FORWARDED_PROTO`, `NB_PROXY_DEBUG_LOGS` - Installer defaults.

`config.yaml` holds the server settings and the secrets from Setup step 2.

## Routing & Ports

- `80/tcp`, `443/tcp` - Traefik (dashboard, management API, gRPC, relay).
- `3478/udp` - STUN (netbird-server).
- `51820/udp` - NetBird Proxy.
- `https://NETBIRD_DOMAIN` - Dashboard; `/api`, `/oauth2`, `/relay`, `/ws-proxy/` and the gRPC paths go to netbird-server.
- Networks: `netbird` (internal, Traefik at `172.30.0.10`) and `services` (created here, routed by netbird-client).

## Data & Backups

- `netbird_data` volume - The NetBird store. Back it up together with `config.yaml` (its `encryptionKey` decrypts the store).
- `netbird_traefik_letsencrypt` volume - Traefik certificates.
- `netbird_proxy_certs` volume - Proxy certificates.
- `./crowdsec`, `crowdsec_db` volume - CrowdSec configuration and data.
- Live files to back up (all gitignored): `.env`, `config.yaml`, `dashboard.env`, `proxy.env`, `cloudflare-dns-token`.

## Troubleshooting

- Peers can't reach `services`: confirm the network resource and access policy in the dashboard, and that netbird-client is the routing peer.
- Proxy fails to register: regenerate `NB_PROXY_TOKEN` (Setup step 5) and restart `proxy`.
- `peer login has expired` in the netbird-server logs: login expiry is on for user peers, so that device's user must log in again.
- A router 404s or fails TLS for a few seconds after a container restarts: Traefik ignores containers while their health check is `starting`.
- Compose stores a hash of each network's definition, so any change to `services` makes `up` try to recreate it, which fails while other stacks are attached. Dry-run first. To recreate it, stop and remove this stack's containers rather than running `down`, because other stacks' containers (Matrix, Grafana) stay on `netbird_netbird`.
