"""Read-only capacity and recovery evidence for release preparation."""
from datetime import datetime, timezone
from pathlib import Path


def current_pair(current, proof, status, now):
    if status['daily_status'] != 'CURRENT' or status['restore_status'] != 'VERIFIED':
        return False
    try:
        snapshot_at = datetime.fromisoformat(current['snapshot_at'])
        checked = datetime.fromisoformat(proof['checked_at'])
        return (snapshot_at <= checked <= now
                and proof['checked_at'] == status['last_encrypted_restore_at']
                and current['backup_id'] == proof['market_backup_id']
                and all(current[k] == proof[k] for k in ('personal_backup_id', 'snapshot_id',
                           'source_snapshot_sha256', 'personal_hash', 'market_hash'))
                and current['personal_cipher']['cipher_sha256'] == proof['personal_cipher_sha256']
                and current['cipher']['cipher_sha256'] == proof['market_cipher_sha256'])
    except (KeyError, TypeError, ValueError):
        return False


def observe(binding, *, migration, reserve_bytes, not_before=None):
    import fcntl
    from inventory import CONFIG, ROOT, check_binding, read, require
    import native

    lock_path = CONFIG / 'ui-static-release.lock'
    read(lock_path)
    with lock_path.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        root, _, _ = check_binding(binding)
        native.environment()
        runtime = native.module('_readiness_backup_runtime', root / 'runtime.py')
        runtime.install(binding['sha256'])

        from pam.config.storage_guard import measure_capacity
        from pam.config.trial_profile import load_trial_profile, private_bytes, strict_json
        from pam.config.trial_resource_policy import (
            expected_manifest, install_policy, install_postgresql_storage_policy, storage_limits,
        )

        now = datetime.now(timezone.utc)
        profile = load_trial_profile(CONFIG, ROOT, require_observation=True)
        install_policy(expected_manifest())
        install_postgresql_storage_policy(CONFIG)
        limits = storage_limits(profile)
        measured = measure_capacity(ROOT)
        capacity = capacity_result(measured, limits, reserve_bytes)
        result = {'checked_at': now.isoformat(), 'capacity': capacity, 'ready': capacity['ready']}
        if migration:
            from pam.config.trial_v2 import backup_paths, hash_json
            from pam.config.trial_backup_status import read_backup_status
            from model import digest

            path = Path(profile.monitor['report_root']) / 'trial-backup-v2.json'
            try:
                raw = private_bytes(path, max_bytes=4 * 1024**2)
                report = strict_json(raw)
            except (OSError, ValueError):
                raw, report = None, {}
            status = read_backup_status(profile, now=now)
            result['recovery'] = recovery = {'daily_status': status['daily_status'],
                                             'restore_status': status['restore_status'],
                                             'current_pair_verified': False}
            recovery.update({key: status[key] for key in ('error_category', 'phase') if status.get(key)})
            # Confirm the reader observed the same publication that supplies
            # the returned point and hashes.
            if raw is not None:
                require(raw == private_bytes(path, max_bytes=4 * 1024**2), 'BACKUP_REPORT_CHANGED')
            require(isinstance(report, dict), 'BACKUP_REPORT_SHAPE')
            current, proof = report.get('current'), report.get('last_encrypted_check')
            verified = report.get('database_backend') == 'postgresql' and current_pair(current, proof, status, now)
            if verified:
                packages, _ = backup_paths(profile, postgresql=True)
                pointer = strict_json(private_bytes(packages / '.market-current/current.json'))
                require(pointer == {'revision_sha256': current['revision_sha256']}, 'BACKUP_REPORT_CHANGED')
            recovery['current_pair_verified'] = verified
            if not_before:
                recovery['minimum_snapshot_at'] = not_before
                recovery['snapshot_meets_minimum'] = verified and (
                    datetime.fromisoformat(current['snapshot_at']) >= datetime.fromisoformat(not_before))
            if verified:
                recovery.update(snapshot_at=current['snapshot_at'], checked_at=proof['checked_at'],
                                current_revision_sha256=current['revision_sha256'],
                                encrypted_check_sha256=hash_json(proof), report_sha256=digest(raw))
            result['ready'] = result['ready'] and verified and recovery.get('snapshot_meets_minimum', True)
        return result


def capacity_result(measured, limits, reserve_bytes):
    code_headroom = limits['code_bytes'] - measured['code_bytes']
    private_headroom = limits['private_bytes'] - measured['private_bytes']
    disk_headroom = measured['free_bytes'] - limits['minimum_free_bytes']
    return dict(ready=code_headroom > 0 and private_headroom > 0
                and private_headroom >= reserve_bytes and disk_headroom >= reserve_bytes,
                code_headroom_bytes=code_headroom,
                private_headroom_bytes=private_headroom, disk_headroom_bytes=disk_headroom,
                requested_reserve_bytes=reserve_bytes)
