"""Preview or apply one reviewed batch of archived gold report repairs in the trial."""

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
from urllib.parse import urlsplit


ROOT = Path('/home/pamtest/pam-wu040')
CONFIG = ROOT / 'config'
MARKERS = ('STOP_REQUESTED', 'PG_COLLECTION_PAUSED', 'TRIAL_STORAGE_HOLD', 'TRIAL_SCHEDULER_HOLD')
MAX_CODES = 11
MAX_PREVIEW_AGE = timedelta(minutes=30)
MAX_FILE_BYTES = 2 * 1024**2


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def packed(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def checked(path, seal=None):
    require(path.resolve(strict=True) == path, 'GOLD_REPAIR_FILE_PATH')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and not info.st_mode & 0o022 and 0 < info.st_size <= MAX_FILE_BYTES, 'GOLD_REPAIR_FILE_TYPE')
        data = stream.read(MAX_FILE_BYTES + 1)
    require(len(data) == info.st_size and (seal is None or sha256(data).hexdigest() == seal), 'GOLD_REPAIR_FILE_SEAL')
    return data


def scheduler_binding():
    command = subprocess.check_output(['systemctl', '--user', 'show', 'pam-scheduler.service',
                                       '-p', 'ExecStart', '--value'], text=True, timeout=5)
    root = re.escape(str(ROOT))
    binding = re.search(rf'argv\[\]=({root}/runtime/venv(?:-quality-[0-9a-f]{{20}})?/bin/python)'
                        rf' -I -B ({root}/releases/[a-z0-9_-]+/runtime.py) scheduler ([0-9a-f]{{64}})\s*;', command)
    require(binding is not None and Path(binding[1]) == Path(sys.executable), 'GOLD_REPAIR_SCHEDULER_BINDING')
    return dict(python=binding[1], entry=binding[2], manifest_sha256=binding[3])


def bootstrap(binding):
    runtime = Path(binding['entry'])
    seal = binding['manifest_sha256']
    manifest = json.loads(checked(runtime.with_name('manifest.json'), seal))
    base = Path(manifest['base_release'])
    require(base.parent == ROOT / 'releases' and base.resolve(strict=True) == base, 'GOLD_REPAIR_BASE_BINDING')
    profile = json.loads(checked(CONFIG / 'trial-profile.json', manifest['profile_sha256']))
    origin = profile['binding']['https_origin']
    url = urlsplit(origin)
    require(url.scheme == 'https' and url.hostname and url.port in (None, 443)
            and not any((url.username, url.password, url.query, url.fragment, url.path)), 'GOLD_REPAIR_ORIGIN')
    os.chdir(base / 'backend')
    os.environ.update(DJANGO_SETTINGS_MODULE='pam.config.production', PAM_ENVIRONMENT='isolated_linux_test',
                      PAM_TRANSPORT_MODE='https', PAM_RELEASE_ROOT=str(base), PAM_DATA_ROOT=str(ROOT / 'data'),
                      PAM_CONFIG_ROOT=str(CONFIG), PAM_DB_PATH=str(ROOT / 'data/sqlite/pam-test.sqlite3'),
                      PAM_TEST_ORIGIN=origin, PAM_SECRET_KEY=secrets.token_urlsafe(48),
                      PAM_DATABASE_BACKEND='postgresql', PAM_PG_LOCAL_SOCKET='1', PAM_PG_SESSION_NAME='pam-runtime')
    raw = checked(runtime, manifest['files']['runtime.py']['sha256'])
    spec = importlib.util.spec_from_file_location('_pam_gold_repair_scheduler', runtime)
    graph = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = graph
    exec(compile(raw, str(runtime), 'exec'), graph.__dict__)
    graph.install(seal)
    require(scheduler_binding() == binding, 'GOLD_REPAIR_SCHEDULER_DRIFT')
    return manifest['month_sha256']


def check_trial(month_seal):
    lifetime = json.loads(checked(CONFIG / 'test-lifetime.json', month_seal))
    start, end = (datetime.fromisoformat(lifetime[key]) for key in ('starts_at', 'expires_at'))
    require(start <= datetime.now(timezone.utc) < end, 'GOLD_REPAIR_OUTSIDE_TRIAL')
    require(not any(os.path.lexists(CONFIG / name) for name in MARKERS), 'GOLD_REPAIR_PROTECTION_ACTIVE')


def verify_result(result, period, codes):
    require(result['period'] == period and sorted(row['code'] for row in result['shares']) == list(codes)
            and all(row['state'] in ('VERIFIED', 'PENDING', 'ALREADY_AVAILABLE') for row in result['shares'])
            and type(result['published']) is int, 'GOLD_REPAIR_RESULT_SCOPE')


def preview(period, codes, store, observed_at):
    from django.db import connection
    from pam.core.transactions import read_transaction
    from pam.market.gold_report_repair import repair_archived_reports
    from pam.market.gold_scope import require_live_setting

    with read_transaction():
        with connection.cursor() as cursor:
            cursor.execute('SHOW transaction_read_only')
            require(cursor.fetchone() == ('on',), 'GOLD_REPAIR_PREVIEW_READ_ONLY')
        require_live_setting()
        result = repair_archived_reports(period, codes, store=store, observed_at=observed_at)
        verify_result(result, period, codes)
        require(result['published'] == 0, 'GOLD_REPAIR_PREVIEW_PUBLISHED')
        return result


def apply(plan, *, period, codes, store, binding, month_seal):
    from pam.backup.models import BackupLease, RestoreTestRecord
    from pam.market.gold_report_repair import repair_archived_reports
    from pam.market.gold_scope import require_live_setting

    require(set(plan) == {'schema', 'runtime', 'period', 'codes', 'observed_at', 'result'}
            and plan['schema'] == 1 and plan['runtime'] == binding
            and plan['period'] == period and plan['codes'] == list(codes), 'GOLD_REPAIR_APPROVAL_SCOPE')
    observed_at = datetime.fromisoformat(plan['observed_at'])

    def write_guard():
        check_trial(month_seal)
        require(timedelta(0) <= datetime.now(timezone.utc) - observed_at <= MAX_PREVIEW_AGE,
                'GOLD_REPAIR_APPROVAL_EXPIRED')
        require(not (BackupLease.objects.filter(active=True).exists() or
                     RestoreTestRecord.objects.filter(status='RUNNING').exists()), 'GOLD_REPAIR_BACKUP_ACTIVE')
        require_live_setting()

    lock_path = CONFIG / 'ui-static-release.lock'
    with os.fdopen(os.open(lock_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as lock:
        info = os.fstat(lock.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1, 'GOLD_REPAIR_LOCK_FILE')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        write_guard()
        require(scheduler_binding() == binding, 'GOLD_REPAIR_SCHEDULER_DRIFT')
        require(preview(period, codes, store, datetime.now(timezone.utc)) == plan['result'], 'GOLD_REPAIR_PREVIEW_DRIFT')
        result = repair_archived_reports(period, codes, store=store, observed_at=datetime.now(timezone.utc),
                                         write_guard=write_guard, expected_preview=plan['result'])
    verify_result(result, period, codes)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--period', required=True)
    parser.add_argument('--codes', required=True, help='Comma-separated share codes, up to 11.')
    parser.add_argument('--preview-file', type=Path, help='Apply the reviewed preview file only when its digest matches.')
    parser.add_argument('--preview-sha256')
    args = parser.parse_args()
    codes = tuple(sorted(args.codes.split(',')))
    require(os.getuid() == 1006 and 'PAM_COLLECTION_RUN' not in os.environ, 'GOLD_REPAIR_OPERATOR')
    require(re.fullmatch(r'20[0-9]{2}(?:Q[1-4]|Y)', args.period) and 1 <= len(codes) <= MAX_CODES
            and len(codes) == len(set(codes)) and all(re.fullmatch(r'[0-9]{6}', code) for code in codes), 'GOLD_REPAIR_SCOPE')
    require((args.preview_file is None) == (args.preview_sha256 is None)
            and (args.preview_sha256 is None or re.fullmatch(r'[0-9a-f]{64}', args.preview_sha256)), 'GOLD_REPAIR_APPROVAL')
    binding = scheduler_binding()
    month_seal = bootstrap(binding)
    check_trial(month_seal)

    from django.db import connection
    from pam.config.postgresql_preflight import verify_limited_database
    from pam.market.evidence import BodyStore
    from pam.market import gold_report_repair

    require(connection.vendor == 'postgresql' and verify_limited_database(component='web') > 0, 'GOLD_REPAIR_DATABASE')
    require(Path(gold_report_repair.__file__) == Path(binding['entry']).parent / 'market/gold_report_repair.py',
            'GOLD_REPAIR_MODULE_ORIGIN')
    store = BodyStore(ROOT / 'data/raw-bodies')
    if args.preview_file is None:
        now = datetime.now(timezone.utc)
        result = preview(args.period, codes, store, now)
        output = dict(schema=1, runtime=binding, period=args.period, codes=list(codes), observed_at=now.isoformat(), result=result)
    else:
        raw = checked(args.preview_file.absolute(), args.preview_sha256)
        plan = json.loads(raw)
        require(raw == packed(plan), 'GOLD_REPAIR_APPROVAL_ENCODING')
        result = apply(plan, period=args.period, codes=codes, store=store, binding=binding, month_seal=month_seal)
        output = dict(preview_sha256=args.preview_sha256, runtime=binding, result=result)
    sys.stdout.buffer.write(packed(output))


if __name__ == '__main__':
    main()
