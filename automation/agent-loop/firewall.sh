#!/bin/sh
# Lets the agent-loop network reach Forgejo (HTTPS) and the LAN DNS servers, and
# nothing else on the LAN. The internet stays reachable; UFW decides about the host itself.
# Usage: firewall.sh start|stop   (run as root; the systemd unit calls it)
# Settings: /etc/default/agent-loop-firewall
#   FORGEJO_HOST=<forgejo hostname>
#   DNS_SERVERS="<dns ip> [<dns ip> ...]"
#   AGENT_SUBNET=<the stack's subnet, as in its .env>
set -eu
. /etc/default/agent-loop-firewall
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
  iptables -I DOCKER-USER -s "$AGENT_SUBNET" -o "$lan_if" -j "$CHAIN"
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
