#!/bin/sh
# Operates only approved user units. No scheduler, migration or backup startup.
set -eu

health() {
  : "${PAM_HTTPS_URL:?Set the approved HTTPS origin; no insecure TLS bypass is supported.}"
  if [ -n "${PAM_HTTPS_RESOLVE:-}" ]; then
    body=$(curl --fail --silent --show-error --max-time 10 --resolve "$PAM_HTTPS_RESOLVE" "${PAM_HTTPS_URL%/}/alive/") || return 1
  else
    body=$(curl --fail --silent --show-error --max-time 10 "${PAM_HTTPS_URL%/}/alive/") || return 1
  fi
  [ "$body" = '{"status":"alive"}' ]
}

case "${1:-}" in
  start)
    : "${PAM_HTTPS_URL:?Set the approved HTTPS origin.}"
    web_was_active=false
    caddy_was_active=false
    if systemctl --user is-active --quiet pam-web.service; then web_was_active=true; fi
    if systemctl --user is-active --quiet pam-caddy.service; then caddy_was_active=true; fi
    systemctl --user start pam-web.service
    ready=false
    if systemctl --user start pam-caddy.service; then
      attempt=0
      while [ "$attempt" -lt 30 ]; do
        if systemctl --user is-active --quiet pam-web.service && systemctl --user is-active --quiet pam-caddy.service && health; then
          ready=true
          break
        fi
        if systemctl --user is-failed --quiet pam-web.service || systemctl --user is-failed --quiet pam-caddy.service; then break; fi
        attempt=$((attempt + 1))
        sleep 2
      done
    fi
    if [ "$ready" = false ]; then
      if [ "$caddy_was_active" = false ]; then systemctl --user stop pam-caddy.service; fi
      if [ "$web_was_active" = false ]; then systemctl --user stop pam-web.service; fi
      echo "PAM HTTPS/API readiness check failed" >&2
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
    health
    ;;
  *)
    echo "usage: $0 {start|stop|status|health}" >&2
    exit 2
    ;;
esac
