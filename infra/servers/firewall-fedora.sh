#!/usr/bin/env bash
# Firewall of S3 (Kamel's Fedora PC), task M6.1: ports 8002 and 8012 (the two workers
# instances) only from S1 and S4; every other new connection into a container is dropped.
#
# Why two layers: Docker publishes ports with its own NAT rules, which pass BEFORE firewalld's
# zones, so a firewalld rule alone does not protect a container port. Docker leaves the chain
# DOCKER-USER for the admin: this script puts the SANAA rules there (and the same rules in
# firewalld, for anything that reaches the host itself).
#
#   sudo bash infra/servers/firewall-fedora.sh apply     # the rules, now
#   sudo bash infra/servers/firewall-fedora.sh install   # apply + again at every boot (systemd)
#   sudo bash infra/servers/firewall-fedora.sh status    # what is in place
#   sudo bash infra/servers/firewall-fedora.sh remove    # undo everything
#
# The addresses come from infra/env/servers.env (git-ignored), as for the other scripts.
set -euo pipefail

SCRIPT="$(readlink -f "$0")"
ROOT="$(dirname "$(dirname "$(dirname "$SCRIPT")")")"
ENV_FILE="${ENV_FILE:-$ROOT/infra/env/servers.env}"
CHAIN=SANAA
PORTS=(8002 8012)
UNIT=sanaa-firewall.service
UNIT_FILE=/etc/systemd/system/$UNIT

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo." >&2; exit 1; }

read_addresses() {
  [ -f "$ENV_FILE" ] || { echo "$ENV_FILE is missing: copy infra/env/servers.env.example." >&2; exit 1; }
  S1=$(sed -n 's/^S1_ADDRESS=\(.*\)$/\1/p' "$ENV_FILE" | tr -d '[:space:]')
  S4=$(sed -n 's/^S4_ADDRESS=\(.*\)$/\1/p' "$ENV_FILE" | tr -d '[:space:]')
  for value in "$S1" "$S4"; do
    [[ -n "$value" && "$value" != *x* ]] || { echo "S1_ADDRESS and S4_ADDRESS must be filled in $ENV_FILE." >&2; exit 1; }
  done
  ALLOWED=("$S1" "$S4")
}

tailscale_zone() {
  firewall-cmd --get-zone-of-interface=tailscale0 2>/dev/null || firewall-cmd --get-default-zone
}

apply() {
  read_addresses
  iptables -nL DOCKER-USER >/dev/null 2>&1 || {
    echo "The DOCKER-USER chain does not exist: start Docker first (sudo systemctl start docker)." >&2
    exit 1
  }
  # 1. The SANAA chain, called first from DOCKER-USER (traffic that goes to a container).
  iptables -N "$CHAIN" 2>/dev/null || iptables -F "$CHAIN"
  iptables -A "$CHAIN" -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN
  iptables -A "$CHAIN" -i docker0 -j RETURN # traffic that comes from the containers
  iptables -A "$CHAIN" -i br-+ -j RETURN
  for port in "${PORTS[@]}"; do
    for source in "${ALLOWED[@]}"; do
      # --ctorigdstport: the port the client asked for, before Docker's translation
      # (8012 is the second instance, translated to 8002 inside its container).
      iptables -A "$CHAIN" -p tcp -s "$source" -m conntrack --ctorigdstport "$port" --ctdir ORIGINAL -j RETURN
    done
  done
  iptables -A "$CHAIN" -m conntrack --ctstate NEW -j DROP # anything else, the database included
  iptables -C DOCKER-USER -j "$CHAIN" 2>/dev/null || iptables -I DOCKER-USER 1 -j "$CHAIN"

  # 2. The same rule in firewalld, for a connection that reaches the host itself.
  local zone
  zone=$(tailscale_zone)
  for port in "${PORTS[@]}"; do
    for source in "${ALLOWED[@]}"; do
      firewall-cmd --permanent --zone="$zone" \
        --add-rich-rule="rule family=ipv4 source address=$source port port=$port protocol=tcp accept" >/dev/null
    done
  done
  firewall-cmd --reload >/dev/null
  echo "Applied: ports ${PORTS[*]} open to S1 ($S1) and S4 ($S4) only; zone $zone."
}

remove() {
  read_addresses
  iptables -D DOCKER-USER -j "$CHAIN" 2>/dev/null || true
  iptables -F "$CHAIN" 2>/dev/null || true
  iptables -X "$CHAIN" 2>/dev/null || true
  local zone
  zone=$(tailscale_zone)
  for port in "${PORTS[@]}"; do
    for source in "${ALLOWED[@]}"; do
      firewall-cmd --permanent --zone="$zone" \
        --remove-rich-rule="rule family=ipv4 source address=$source port port=$port protocol=tcp accept" >/dev/null 2>&1 || true
    done
  done
  firewall-cmd --reload >/dev/null
  if [ -f "$UNIT_FILE" ]; then
    systemctl disable --now "$UNIT" >/dev/null 2>&1 || true
    rm -f "$UNIT_FILE"
    systemctl daemon-reload
  fi
  echo "Removed the SANAA rules."
}

install() {
  apply
  # The iptables rules are lost at reboot: a unit applies them again once Docker has started.
  cat >"$UNIT_FILE" <<EOF
[Unit]
Description=SANAA firewall rules for the Docker ports (task M6.1)
After=docker.service firewalld.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/bash $SCRIPT apply

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable "$UNIT" >/dev/null
  echo "Installed $UNIT: the rules come back after every reboot."
}

status() {
  echo "== DOCKER-USER"; iptables -nvL DOCKER-USER --line-numbers
  echo "== $CHAIN"; iptables -nvL "$CHAIN" --line-numbers 2>/dev/null || echo "(not applied)"
  echo "== firewalld zone $(tailscale_zone)"; firewall-cmd --zone="$(tailscale_zone)" --list-rich-rules
  echo "== $UNIT"; systemctl is-enabled "$UNIT" 2>/dev/null || echo "(not installed)"
}

case "${1:-}" in
  apply) apply ;;
  install) install ;;
  remove) remove ;;
  status) status ;;
  *) echo "usage: sudo bash $0 {apply|install|status|remove}" >&2; exit 2 ;;
esac
