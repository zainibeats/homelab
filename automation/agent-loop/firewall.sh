#!/bin/sh
# Lets the agent-loop network reach Forgejo (HTTPS) and the LAN DNS servers, and
# nothing else on the LAN. The internet and the host itself (Studio) stay reachable.
# Usage: firewall.sh start|stop   (run as root; the systemd unit calls it)
# Settings: /etc/default/agent-loop-firewall
#   FORGEJO_HOST=<forgejo hostname>
#   DNS_SERVERS="<dns ip> [<dns ip> ...]"
#   NETWORK=agent-loop_default   (optional)
set -eu
. /etc/default/agent-loop-firewall
NETWORK=${NETWORK:-agent-loop_default}
CHAIN=AGENT-LOOP

jump_exists() { iptables -S DOCKER-USER | grep -q -- "-j $CHAIN"; }

stop() {
  while jump_exists; do
    iptables -S DOCKER-USER | grep -- "-j $CHAIN" | head -n1 | sed 's/^-A /-D /' | xargs iptables
  done
  iptables -F "$CHAIN" 2>/dev/null || true
  iptables -X "$CHAIN" 2>/dev/null || true
}

start() {
  # At boot the network appears when Docker restarts the container: wait for it.
  i=0; subnet=""
  while [ -z "$subnet" ] && [ $i -lt 60 ]; do
    subnet=$(docker network inspect "$NETWORK" -f '{{(index .IPAM.Config 0).Subnet}}' 2>/dev/null || true)
    [ -n "$subnet" ] || { i=$((i + 1)); sleep 3; }
  done
  [ -n "$subnet" ] || { echo "network $NETWORK not found" >&2; exit 1; }
  lan_if=$(ip route get 1.1.1.1 | awk '{for (i = 1; i <= NF; i++) if ($i == "dev") print $(i + 1)}')
  forgejo=$(getent ahostsv4 "$FORGEJO_HOST" | awk 'NR == 1 {print $1}')
  [ -n "$forgejo" ] || { echo "can't resolve $FORGEJO_HOST" >&2; exit 1; }

  stop
  iptables -N "$CHAIN"
  iptables -A "$CHAIN" -d "$forgejo" -p tcp --dport 443 -j RETURN
  for dns in $DNS_SERVERS; do
    iptables -A "$CHAIN" -d "$dns" -p udp --dport 53 -j RETURN
    iptables -A "$CHAIN" -d "$dns" -p tcp --dport 53 -j RETURN
  done
  iptables -A "$CHAIN" -d 10.0.0.0/8,172.16.0.0/12,192.168.0.0/16 -j DROP
  iptables -I DOCKER-USER -s "$subnet" -o "$lan_if" -j "$CHAIN"
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
