#!/bin/sh
# Owner-approved, bounded root preparation. Never grants pamtest sudo rights.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
[ "$(id -u)" = 0 ] || { echo "Administrator/root execution required" >&2; exit 1; }

case "${1:-inspect}" in
  inspect)
    loginctl show-user pamtest -p Linger
    ufw status verbose
    nft list ruleset
    ss -ltnp '( sport = :443 )'
    ;;
  prepare)
    python3 -I - <<'PY'
import hashlib
import os
from pathlib import Path
import pwd
import stat
import subprocess
import tempfile

parent = '/home/pamtest/pam-wu040/runtime/caddy-2.11.7'
expected = '678ade3bfc088749c81a681adc603333ee0bb023b6a6cfe3c0f58bef8ff854e9'
directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    if (os.readlink(f'/proc/self/fd/{directory}') != parent
            or os.fstat(directory).st_uid != pwd.getpwnam('pamtest').pw_uid):
        raise SystemExit('Unexpected destination directory')
    source = os.open('caddy', os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
    with os.fdopen(source, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise SystemExit('Regular source binary required')
        binary = stream.read(128 * 1024 * 1024 + 1)
    if len(binary) > 128 * 1024 * 1024 or hashlib.sha256(binary).hexdigest() != expected:
        raise SystemExit('Pinned binary hash mismatch')
    temp_parent = Path('/var/tmp').stat()
    if temp_parent.st_uid != 0 or (temp_parent.st_mode & 0o022 and not temp_parent.st_mode & stat.S_ISVTX):
        raise SystemExit('Unsafe staging parent')
    with tempfile.TemporaryDirectory(prefix='pam-wu040-admin-', dir='/var/tmp') as stage:
        private = Path(stage) / 'caddy'
        with private.open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(binary)
            stream.flush()
            os.fsync(stream.fileno())
        if private.stat().st_dev != os.fstat(directory).st_dev:
            raise SystemExit('Atomic same-filesystem install required')
        private.chmod(0o755)
        subprocess.run(['/usr/sbin/setcap', 'cap_net_bind_service=+ep', str(private)], check=True)
        # No privileged path operation after this rename into the held directory.
        os.replace(private, 'caddy', dst_dir_fd=directory)
        os.fsync(directory)
finally:
    os.close(directory)
PY
    loginctl enable-linger pamtest
    if ufw status | head -1 | grep -qx 'Status: active'; then
      ufw allow 443/tcp comment 'PAM WU040 HTTPS and TLS-ALPN certificate validation'
    fi
    getcap /home/pamtest/pam-wu040/runtime/caddy-2.11.7/caddy
    loginctl show-user pamtest -p Linger
    ufw status verbose
    nft list ruleset
    ;;
  *) echo "usage: $0 {inspect|prepare}" >&2; exit 2 ;;
esac
