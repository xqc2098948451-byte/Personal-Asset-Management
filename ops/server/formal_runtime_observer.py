"""Independent read-only sampling of the formal listener, services and host capacity."""

import argparse
from datetime import datetime, timezone
from http.client import HTTPException, HTTPResponse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


FORMAL_UNITS = ('pam-formal-db.service', 'pam-formal-https.service',
                'pam-formal-scheduler.service', 'pam-formal-web.service')
STORAGE_GUARD = 'pam-formal-storage-guard.timer'
STORAGE_GUARD_SERVICE = 'pam-formal-storage-guard.service'
STOP_MARKERS = ('STOP_REQUESTED', 'FORMAL_MARKET_COLLECTION_STOP', 'FORMAL_REFERENCE_STOP')


def unit_properties(name, *properties):
    try:
        response = subprocess.run(['systemctl', '--user', 'show', name, '--no-pager',
                                   '--property=' + ','.join(('LoadState', *properties))],
                                  check=False, timeout=5, capture_output=True, text=True)
        fields = dict(line.split('=', 1) for line in response.stdout.splitlines() if '=' in line)
        if response.returncode == 0 and fields.get('LoadState') == 'loaded':
            return fields
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass
    return {}


def unit_state(name):
    return unit_properties(name, 'ActiveState').get('ActiveState')


def storage_guard_state():
    timer = unit_state(STORAGE_GUARD)
    if timer != 'active':
        return timer
    checked = unit_properties(STORAGE_GUARD_SERVICE, 'Result', 'ExecMainExitTimestampMonotonic')
    if not checked:
        return None
    if checked.get('Result') != 'success':
        return 'failed'
    completed = checked.get('ExecMainExitTimestampMonotonic', '')
    return 'active' if completed.isdecimal() and int(completed) > 0 else None


def stop_state(root):
    try:
        for marker in STOP_MARKERS:
            try:
                (root / marker).lstat()
            except FileNotFoundError:
                continue
            return True
    except OSError:
        return None
    return False


def host_memory():
    try:
        data = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text(encoding='ascii').splitlines())
        return tuple(int(data[key].split()[0]) * 1024 for key in ('MemAvailable', 'MemTotal'))
    except (OSError, KeyError, ValueError, IndexError):
        return None, None


def probe_loopback_https(origin):
    address = urlsplit(origin)
    if (not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?', origin)
            or not address.hostname or address.port == 0):
        raise ValueError('The formal HTTPS origin is required.')
    expiry = None
    try:
        with socket.create_connection(('127.0.0.1', address.port or 443), timeout=5) as connection:
            with ssl.create_default_context().wrap_socket(connection, server_hostname=address.hostname) as tls:
                expires = ssl.cert_time_to_seconds(tls.getpeercert()['notAfter'])
                expiry = datetime.fromtimestamp(expires, tz=timezone.utc).isoformat()
                tls.sendall(('GET /alive/ HTTP/1.1\r\nHost: ' + address.netloc
                             + '\r\nConnection: close\r\n\r\n').encode('ascii'))
                response = HTTPResponse(tls)
                response.begin()
                return response.status == 200 and json.loads(response.read(129)) == {'status': 'alive'}, expiry
    except (OSError, ValueError, KeyError, OverflowError, HTTPException):
        return False, expiry


def sample(origin, data_root, receipt_root):
    available, total = host_memory()
    https, expiry = probe_loopback_https(origin)
    units = {name: unit_state(name) for name in FORMAL_UNITS}
    usage = shutil.disk_usage(data_root)
    return dict(kind='FormalRuntimeObservationV1', origin=origin,
        sampled_at=datetime.now(timezone.utc).isoformat(), units=units, https_reachable=https,
        tls_not_after=expiry, memory_available_bytes=available, memory_total_bytes=total,
        disk_free_bytes=usage.free, disk_total_bytes=usage.total, storage_guard=storage_guard_state(),
        stop_requested=stop_state(receipt_root))


def require_private_root(root):
    if (not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir()
            or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077):
        raise ValueError('Use a private formal operations directory.')


def write_receipt(root, row):
    require_private_root(root)
    with NamedTemporaryFile(dir=root, prefix='.runtime-', mode='w', encoding='utf-8', delete=False) as output:
        pending = Path(output.name)
        try:
            json.dump(row, output, ensure_ascii=True)
            output.flush()
            os.fsync(output.fileno())
            os.replace(pending, root / 'runtime.json')
        finally:
            pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--receipt-root', type=Path, required=True)
    args = parser.parse_args()
    write_receipt(args.receipt_root, sample(args.origin, args.data_root, args.receipt_root))


if __name__ == '__main__':
    main()
