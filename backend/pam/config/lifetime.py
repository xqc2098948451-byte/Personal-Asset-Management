"""Reject operator starts outside the approved seven-day test window."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys


def check_window(start, end, now):
    if any(value.utcoffset() is None for value in (start, end, now)):
        raise ValueError('Aware test lifetime required.')
    if not timedelta(0) < end - start <= timedelta(days=7):
        raise ValueError('Test lifetime exceeds the seven-day authorization.')
    if not start <= now < end:
        raise ValueError('Test lifetime is expired or has not started.')


def validate_lifetime(config_root, test_root, now=None):
    marker = Path(config_root) / 'STOP_REQUESTED'
    if marker.exists() or marker.is_symlink():
        raise ValueError('Test STOP requested.')
    path = Path(config_root) / 'test-lifetime.json'
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 4096:
        raise ValueError('Explicit private test lifetime file required.')
    if os.name == 'posix' and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise ValueError('Test lifetime owner/mode rejected.')
    from .trial_profile import strict_json
    record = strict_json(path.read_bytes())
    if type(record) is dict and type(record.get('schema_version')) is int and record['schema_version'] in (2, 3):
        from .trial_profile import load_trial_profile
        from .trial_lifecycle import validate_trial_lifetime
        profile = load_trial_profile(config_root, test_root, now=now)
        if (record['schema_version'] == 3) != (getattr(profile, 'schema_version', 1) == 2):
            raise ValueError('Explicit lifetime/profile version mismatch.')
        return validate_trial_lifetime(profile, record, now=now or datetime.now(timezone.utc))
    if (Path(config_root) / 'trial-start.json').exists():
        raise ValueError('Cannot replace an admitted trial with a seven-day window.')
    profile_path = Path(config_root) / 'trial-profile.json'
    if profile_path.exists() or profile_path.is_symlink():
        from .trial_profile import load_trial_profile
        profile = load_trial_profile(config_root, test_root, now=now)
        if profile.phase != 'validation':
            raise ValueError('Observation requires the immutable month start record.')
        if getattr(profile, 'schema_version', 1) == 2:
            if datetime.fromisoformat(record.get('expires_at', '')) != datetime(2026, 11, 4, 1, 10, 56, tzinfo=timezone.utc):
                raise ValueError('V2 cannot extend the original pre-start deadline.')
    if (type(record) is not dict or set(record) != {'test_root', 'starts_at', 'expires_at'}
            or any(type(value) is not str for value in record.values())
            or not Path(record['test_root']).is_absolute()
            or Path(record['test_root']).resolve() != Path(test_root).resolve()):
        raise ValueError('Test lifetime root binding rejected.')
    check_window(datetime.fromisoformat(record['starts_at']), datetime.fromisoformat(record['expires_at']),
                 now or datetime.now(timezone.utc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-root', required=True)
    parser.add_argument('--test-root', required=True)
    args = parser.parse_args()
    validate_lifetime(args.config_root, args.test_root)
    print('PAM test lifetime accepted')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'PAM test lifetime rejected: {exc}', file=sys.stderr)
        sys.exit(1)
