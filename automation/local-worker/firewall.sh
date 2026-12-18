#!/bin/sh
# Lets the local worker network reach only the listed destinations (SSH on the hosts,
# the Proxmox API, Prometheus) and drops everything else it forwards, the internet
# included. Studio on the host itself goes through INPUT and UFW, not this chain.
# Usage: firewall.sh start|stop   (run as root; the systemd unit calls it)
# Settings: /etc/default/local-worker-firewall
#   WORKER_SUBNET=<worker-subnet-cidr>   (the same value as in the stack's .env)
#   ALLOW="<ip>:<port> [<ip>:<port> ...]"
set -eu
. /etc/default/local-worker-firewall
CHAIN=LOCAL-WORKER

jump_exists() { iptables -S DOCKER-USER | grep -q -- "-j $CHAIN"; }

stop() {
  while jump_exists; do
    iptables -S DOCKER-USER | grep -- "-j $CHAIN" | head -n1 | sed 's/^-A /-D /' | xargs iptables
  done
  iptables -F "$CHAIN" 2>/dev/null || true
  iptables -X "$CHAIN" 2>/dev/null || true
}

start() {
  stop
  iptables -N "$CHAIN"
  for dest in $ALLOW; do
    iptables -A "$CHAIN" -d "${dest%:*}" -p tcp --dport "${dest##*:}" -j RETURN
  done
  iptables -A "$CHAIN" -j DROP
  iptables -I DOCKER-USER -s "$WORKER_SUBNET" -j "$CHAIN"
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
