#!/bin/sh
# Operates only approved user units. No scheduler, migration or backup startup.
set -eu

case "${1:-}" in
  start)
    web_was_active=false
    if systemctl --user is-active --quiet pam-web.service; then web_was_active=true; fi
    systemctl --user start pam-web.service
    if ! systemctl --user start pam-caddy.service; then
      if [ "$web_was_active" = false ]; then systemctl --user stop pam-web.service; fi
      echo "PAM HTTPS entry failed to start" >&2
      exit 1
    fi
    ;;
  stop)
    systemctl --user stop pam-caddy.service
    systemctl --user stop pam-web.service
    systemctl --user stop pam-scheduler.service 2>/dev/null || true
    ;;
  status)
    for unit in pam-web.service pam-caddy.service pam-scheduler.service; do
      state=$(systemctl --user is-active "$unit" 2>/dev/null || true)
      printf '%s %s\n' "$unit" "${state:-unknown}"
    done
    ;;
  health)
    : "${PAM_HTTPS_URL:?Set the approved HTTPS origin; no insecure TLS bypass is supported.}"
    curl --fail --silent --show-error --max-time 10 "${PAM_HTTPS_URL%/}/alive/"
    ;;
  *)
    echo "usage: $0 {start|stop|status|health}" >&2
    exit 2
    ;;
esac
