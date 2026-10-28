#!/bin/sh
# Owner-approved, bounded root preparation. Never grants pamtest sudo rights.
set -eu
[ "$(id -u)" = 0 ] || { echo "Administrator/root execution required" >&2; exit 1; }

case "${1:-inspect}" in
  inspect)
    loginctl show-user pamtest -p Linger
    ufw status verbose
    nft list ruleset
    ss -ltnp '( sport = :443 )'
    ;;
  prepare)
    binary=/home/pamtest/pam-wu040/runtime/caddy-2.11.7/caddy
    expected=678ade3bfc088749c81a681adc603333ee0bb023b6a6cfe3c0f58bef8ff854e9
    [ ! -L "$binary" ] && [ "$(readlink -f "$binary")" = "$binary" ] || exit 1
    printf '%s  %s\n' "$expected" "$binary" | sha256sum --check --status
    chown root:root "$binary"
    chmod 0755 "$binary"
    setcap cap_net_bind_service=+ep "$binary"
    loginctl enable-linger pamtest
    if ufw status | head -1 | grep -qx 'Status: active'; then
      ufw allow 443/tcp comment 'PAM WU040 HTTPS and TLS-ALPN certificate validation'
    fi
    getcap "$binary"
    loginctl show-user pamtest -p Linger
    ufw status verbose
    nft list ruleset
    ;;
  *) echo "usage: $0 {inspect|prepare}" >&2; exit 2 ;;
esac
