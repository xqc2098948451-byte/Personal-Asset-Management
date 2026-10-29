#!/bin/sh
# Unique 16MiB emergency actor. No Python, database, or caller-selected units.
umask 077
marker=/home/pamtest/pam-wu040/config/STOP_REQUESTED
# A full filesystem must never prevent the stop operation. Failure is visible.
if ! printf '%s\n' 'SYSTEMD_STOP_REQUESTED' > "$marker"; then
    printf '%s\n' 'PAM stop marker unavailable; stopping all business units' >&2
fi
exec /usr/bin/systemctl --user stop pam-scheduler.service pam-trial-backup-check.timer pam-trial-backup-check.service pam-trial-restore-check.service pam-trial-monitor.timer pam-trial-monitor.service pam-storage-guard.timer pam-storage-guard.service pam-test-expiry.timer pam-caddy.service pam-web.service
