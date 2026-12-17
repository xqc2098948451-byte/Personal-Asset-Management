"""Independent read-only sampling of the formal listener, services and host capacity."""

import argparse
from datetime import datetime, timedelta, timezone
from http.client import HTTPException, HTTPResponse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import stat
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
                                  check=False, timeout=5, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        fields = dict(line.split('=', 1) for line in response.stdout.splitlines() if '=' in line)
        if response.returncode == 0 and fields.get('LoadState') == 'loaded':
            return fields
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass
    return {}


def unit_state(name):
    state = unit_properties(name, 'ActiveState').get('ActiveState')
    return state if state in ('active', 'failed', 'inactive', 'activating', 'deactivating') else None


def storage_guard_state():
    return storage_guard_check()[0]


def storage_guard_check():
    timer = unit_state(STORAGE_GUARD)
    if timer != 'active':
        return timer, 'TIMER_INACTIVE' if timer else 'CHECK_PENDING'
    checked = unit_properties(STORAGE_GUARD_SERVICE, 'Result', 'ExecMainExitTimestampMonotonic')
    if not checked.get('Result'):
        return None, 'CHECK_PENDING'
    if checked.get('Result') != 'success':
        return 'failed', 'SERVICE_FAILED'
    completed = checked.get('ExecMainExitTimestampMonotonic', '')
    if isinstance(completed, str) and re.fullmatch('[0-9]{1,20}', completed) and int(completed):
        return 'active', None
    return None, 'CHECK_PENDING'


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
    guard, reason = storage_guard_check()
    stop = stop_state(receipt_root)
    if usage.free < 10 * 1024**3:
        reason = 'LOW_DISK_SPACE'
    elif stop:
        reason = 'STOP_REQUESTED'
    return dict(kind='FormalRuntimeObservationV1', origin=origin,
        sampled_at=datetime.now(timezone.utc).isoformat(), units=units, https_reachable=https,
        tls_not_after=expiry, memory_available_bytes=available, memory_total_bytes=total,
        disk_free_bytes=usage.free, disk_total_bytes=usage.total, storage_guard=guard,
        storage_guard_reason=reason, stop_requested=stop)


def require_private_root(root):
    if (not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir()
            or (os.name == 'posix' and (root.stat().st_uid != os.geteuid()
                or stat.S_IMODE(root.stat().st_mode) != 0o700))):
        raise ValueError('Use a private formal operations directory.')


def write_receipt(root, row):
    require_private_root(root)
    with NamedTemporaryFile(dir=root, prefix='.runtime-', mode='w', encoding='utf-8', delete=False) as output:
        pending = Path(output.name)
        try:
            json.dump(row, output, ensure_ascii=True)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            os.replace(pending, root / 'runtime.json')
        finally:
            pending.unlink(missing_ok=True)


HISTORY_LIMIT = 16 * 1024


def utc_stamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError('Expected aware timestamp.')
    return stamp.astimezone(timezone.utc)


def _private_file(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > HISTORY_LIMIT
            or (os.name == 'posix' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600))):
        raise ValueError('Expected private history file.')


def read_history(path):
    require_private_root(path.parent)
    try:
        _private_file(path.lstat())
    except FileNotFoundError:
        return []
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        _private_file(os.fstat(stream.fileno()))
        raw = stream.read(HISTORY_LIMIT + 1)
    if len(raw) > HISTORY_LIMIT:
        raise ValueError('History too large.')
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError('Expected history array.')
    return rows


def write_history(path, rows):
    require_private_root(path.parent)
    raw = json.dumps(rows, separators=(',', ':')).encode('ascii')
    while len(raw) > HISTORY_LIMIT and rows:
        rows = rows[1:]
        raw = json.dumps(rows, separators=(',', ':')).encode('ascii')
    with NamedTemporaryFile(dir=path.parent, prefix='.history-', delete=False) as output:
        pending = Path(output.name)
        try:
            if os.name == 'posix':
                os.fchmod(output.fileno(), 0o600)
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            try:
                _private_file(path.lstat())
            except FileNotFoundError:
                pass
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def _sample_fields(row):
    def state(value):
        return value if value in ('active', 'inactive', 'failed', 'activating', 'deactivating') else None

    units = row.get('units', {})
    expiry = row.get('tls_not_after')
    result = dict(sampled_at=utc_stamp(row['sampled_at']).isoformat(),
                  units={name: state(units.get(name)) for name in FORMAL_UNITS},
                  storage_guard=state(row.get('storage_guard')),
                  tls_not_after=utc_stamp(expiry).isoformat() if expiry else None)
    for key in ('https_reachable', 'stop_requested'):
        result[key] = row.get(key) if type(row.get(key)) is bool else None
    for key in ('memory_available_bytes', 'memory_total_bytes', 'disk_free_bytes', 'disk_total_bytes'):
        value = row.get(key)
        result[key] = value if type(value) is int and 0 <= value <= 10**18 else None
    return result


def write_history_shard(root, row):
    require_private_root(root)
    stamp = utc_stamp(row['sampled_at'])
    history = root / 'runtime-history'
    day = history / stamp.date().isoformat()
    for directory in (history, day):
        directory.mkdir(mode=0o700, exist_ok=True)
        require_private_root(directory)
    path = day / f'{stamp.hour:02}.json'
    samples = {}
    for item in [*read_history(path), row]:
        clean = _sample_fields(item)
        at = clean['sampled_at']
        if at[:13] == stamp.isoformat()[:13]:
            samples[at] = clean
    write_history(path, [samples[key] for key in sorted(samples, key=utc_stamp)])


def prune_history_shards(root, now, retention_days=8):
    require_private_root(root)
    history = root / 'runtime-history'
    if not history.exists():
        return
    require_private_root(history)
    if retention_days < 1 or now.utcoffset() is None:
        raise ValueError('Invalid retention window.')
    cutoff = now.astimezone(timezone.utc).date() - timedelta(days=retention_days - 1)
    for day in history.iterdir():
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', day.name):
            continue
        try:
            if datetime.fromisoformat(day.name).date() >= cutoff:
                continue
            require_private_root(day)
            for path in day.iterdir():
                if re.fullmatch(r'(?:[01][0-9]|2[0-3])[.]json', path.name):
                    _private_file(path.lstat())
                    path.unlink()
            day.rmdir()
        except (OSError, ValueError):
            continue


def record_history(root, row):
    try:
        write_history_shard(root, row)
        prune_history_shards(root, utc_stamp(row['sampled_at']))
    except Exception:
        # Optional projection must never invalidate a published receipt.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--receipt-root', type=Path, required=True)
    args = parser.parse_args()
    row = sample(args.origin, args.data_root, args.receipt_root)
    write_receipt(args.receipt_root, row)
    record_history(args.receipt_root, row)


if __name__ == '__main__':
    main()
