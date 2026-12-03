#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this helper as root.' >&2
    exit 1
fi

conf_dir=/etc/systemd/journald.conf.d
conf_file=$conf_dir/pam-retention.conf
mkdir -p -- "$conf_dir"

tmp=$(mktemp "$conf_dir/.pam-retention.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
printf '[Journal]\nMaxRetentionSec=30day\n' > "$tmp"
chmod 0644 "$tmp"
if [ -L "$conf_file" ] || ! cmp -s -- "$tmp" "$conf_file"; then
    mv -fT -- "$tmp" "$conf_file"
fi

# Retry the restart even when the drop-in already matches.
systemctl restart systemd-journald.service
