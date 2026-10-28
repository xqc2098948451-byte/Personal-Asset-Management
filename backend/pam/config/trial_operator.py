"""Fixed-scope operator entry. Inspection is read-only and never imports Django."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from .trial_profile import (APPROVED_ROOT, load_trial_profile, private_bytes, strict_json,
                            closed, digest, assert_trial_operation_allowed)
from .trial_lifecycle import (_acceptance_hash, atomic_private_bytes, atomic_private_json,
                              commit_trial_start, request_trial_stop)

UNIT_ROOT = Path('/home/pamtest/.config/systemd/user')
BUSINESS_UNITS = ('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service',
    'pam-storage-guard.timer', 'pam-trial-monitor.timer', 'pam-test-expiry.timer')
PRE_START_STOP = ('pam-scheduler.service', 'pam-storage-guard.timer', 'pam-storage-guard.service',
    'pam-trial-monitor.timer', 'pam-trial-monitor.service')
BOUND_UNITS = frozenset((*BUSINESS_UNITS, *PRE_START_STOP, 'pam-test-expiry.service',
    'pam-trial-backup-check.service', 'pam-trial.slice')) - {'pam-test-expiry.timer'}
BOUND_CONFIG = frozenset(('web.env', 'Caddyfile', 'logrotate.conf'))


def _systemctl(*args):
    return subprocess.run(['systemctl', '--user', *args], check=True, timeout=60,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def inspect_profile(profile):
    return dict(kind='PAMTrialInspection', phase=profile.phase, scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, status='CONFIGURATION_VERIFIED_ONLY',
        jobs=[j['key'] for j in profile.jobs], source01_code_count=len(profile.sources['source01_codes']),
        source_calendar='NOT_ADMITTED', data_freshness='NOT_CLAIMED',
        source05='DISABLED_BY_PROFILE' if not any(j['key']=='bond-quote-refresh' for j in profile.jobs) else 'REQUIRES_MATCHED_RECEIPT',
        source06='DISABLED_BY_PROFILE' if not any(j['key']=='bond-contract-refresh' for j in profile.jobs) else 'REQUIRES_LIVE_QUALIFICATION',
        monthly_snapshot='DISABLED_BY_PROFILE' if not any(j['key']=='monthly-snapshot' for j in profile.jobs) else 'REQUIRES_ELIGIBILITY',
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def _integration(profile):
    review = strict_json(private_bytes(profile.config_root / 'trial-integration.json'))
    closed(review, 'schema_version kind scope_sha256 rc_manifest_sha256 work_commit integrated_main_commit review_evidence_sha256 unit_files config_files result production_authorized')
    seal = strict_json(private_bytes(profile.release_root / 'rc-manifest.json', max_bytes=524288))
    raw = private_bytes(profile.config_root / 'trial-evidence/integration-review.json')
    evidence = strict_json(raw)
    for field in ('work_commit', 'integrated_main_commit'):
        import re
        if type(review[field]) is not str or not re.fullmatch('[0-9a-f]{40}', review[field]):
            raise ValueError('Integration commit rejected.')
    digest(review['review_evidence_sha256'])
    if (review['schema_version'] != 1 or review['kind'] != 'PAMTrialIntegration'
        or review['scope_sha256'] != profile.scope_sha256 or review['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or review['work_commit'] != seal['source_commit'] or review['result'] != 'PASS'
        or review['production_authorized'] is not False or sha256(raw).hexdigest() != review['review_evidence_sha256']
        or type(evidence) is not dict or evidence.get('result') != 'PASS'
        or any(evidence.get(k) != review[k] for k in ('scope_sha256','rc_manifest_sha256','work_commit','integrated_main_commit','unit_files','config_files'))):
        raise ValueError('Actual reviewed integration receipt required.')
    for key, names, directory in (('unit_files', BOUND_UNITS, UNIT_ROOT), ('config_files', BOUND_CONFIG, profile.config_root)):
        if type(review[key]) is not dict or set(review[key]) != names:
            raise ValueError('Complete fixed deployment binding required.')
        for name, expected in review[key].items():
            digest(expected)
            if sha256(private_bytes(directory / name)).hexdigest() != expected:
                raise ValueError('Reviewed deployment configuration drifted.')


def accept_trial(profile):
    assert_trial_operation_allowed(profile, operation='exercise')
    raw = private_bytes(profile.config_root / 'trial-acceptance-candidate.json')
    evidence = strict_json(raw)
    result = _acceptance_hash(profile, evidence)
    target = profile.config_root / 'trial-acceptance.json'
    if target.exists() and strict_json(private_bytes(target)) != evidence:
        raise ValueError('Cannot replace accepted trial evidence.')
    atomic_private_json(target, evidence)
    return dict(status='TRIAL_EVIDENCE_ACCEPTED_ONLY', acceptance_sha256=result,
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def start_trial(profile):
    # A test PASS alone cannot advance S. Ordinary integration and its independent
    # review must already have been published by the operator with exact bindings.
    _integration(profile)
    evidence = strict_json(private_bytes(profile.config_root / 'trial-acceptance.json'))
    _acceptance_hash(profile, evidence)
    for unit in (*BUSINESS_UNITS, 'pam-test-expiry.service'):
        path = UNIT_ROOT / unit
        if not path.is_file() or path.is_symlink():
            raise ValueError('All reviewed user units must already be installed.')
    assert_trial_operation_allowed(profile, operation='start')
    _systemctl('stop', *PRE_START_STOP)
    try:
        window = commit_trial_start(profile, evidence, clock=lambda: datetime.now(timezone.utc))
        current = strict_json(private_bytes(profile.config_root / 'trial-profile.json'))
        current['phase'] = 'observation'
        atomic_private_json(profile.config_root / 'trial-profile.json', current)
        load_trial_profile(profile.config_root, profile.test_root, require_observation=True)
        atomic_private_bytes(UNIT_ROOT / 'pam-test-expiry.timer',
            private_bytes(profile.config_root / 'pam-test-expiry.timer'))
        _systemctl('daemon-reload')
        _systemctl('enable', '--now', *BUSINESS_UNITS)
        for unit in BUSINESS_UNITS:
            _systemctl('is-active', '--quiet', unit)
    except Exception:
        # S remains immutable even after failed activation. The incident is real
        # downtime, never justification for starting a later fresh month.
        request_trial_stop(profile, reason='GUARD_FAILED', observed_at=datetime.now(timezone.utc))
        raise
    return dict(status='TRIAL_UNITS_ACTIVE', starts_at=window.starts_at.isoformat(),
        expires_at=window.expires_at.isoformat(), formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def _register(profile, activate):
    assert_trial_operation_allowed(profile, operation='start')
    expected = {'PAM_CONFIG_ROOT':str(profile.config_root), 'PAM_DB_PATH':str(profile.db_path),
        'PAM_RELEASE_ROOT':str(profile.release_root), 'PAM_DATA_ROOT':str(profile.data_root),
        'PAM_ENVIRONMENT':'isolated_linux_test', 'DJANGO_SETTINGS_MODULE':'pam.config.production'}
    if any(os.environ.get(k) != v for k, v in expected.items()):
        raise ValueError('Explicit limited-runtime environment required for registration.')
    argv = [sys.executable, str(profile.release_root / 'backend/manage.py'), 'prepare_trial_jobs',
        '--trial-profile', str(profile.config_root / 'trial-profile.json')]
    if activate:
        argv.append('--activate')
    subprocess.run(argv, cwd=profile.release_root / 'backend', check=True, timeout=60,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dict(status='JOBS_ACTIVATED' if activate else 'JOBS_PREPARED_DISABLED', production_authorized=False)


def report_trial(profile):
    from .trial_monitor import write_daily_report, write_final_report
    from .trial_lifecycle import _window, SHANGHAI
    now = datetime.now(timezone.utc)
    start = profile.config_root / 'trial-start.json'
    if not start.is_file():
        return dict(status='NOT_STARTED', production_authorized=False)
    window = _window(profile, strict_json(private_bytes(start)))
    if now >= window.expires_at:
        # systemctl is-active over a list reports whether ANY unit is active.
        state = subprocess.run(['systemctl','--user','is-active','--quiet',*BUSINESS_UNITS],
            check=False, timeout=10, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if state.returncode != 3:
            raise ValueError('Final report requires verified inactive business units.')
        receipt = write_final_report(profile, stopped_at=now)
        return dict(status='FINAL_REPORT_WRITTEN', sha256=receipt.sha256, production_authorized=False)
    day = now.astimezone(SHANGHAI).date().isoformat()
    def samples():
        for name in ('samples.jsonl.3','samples.jsonl.2','samples.jsonl.1','samples.jsonl'):
            path = Path(profile.monitor['report_root']) / name
            if path.is_file():
                for line in private_bytes(path, max_bytes=1048576).splitlines():
                    yield strict_json(line)
    receipt = write_daily_report(profile, samples(), local_day=day)
    return dict(status='PARTIAL_DAY_REPORT_WRITTEN', sha256=receipt.sha256, production_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--action', choices=('inspect','register','activate','accept','start','stop','report'), default='inspect')
    args = parser.parse_args(argv)
    try:
        path = Path(args.profile)
        if path != Path(APPROVED_ROOT) / 'config/trial-profile.json' or not path.is_absolute():
            raise ValueError('Exact approved profile path required.')
        readonly = args.action in ('inspect','report','stop')
        profile = load_trial_profile(path.parent, path.parent.parent, allow_expired=readonly)
        if args.action == 'inspect':
            result = inspect_profile(profile)
        elif args.action in ('register','activate'):
            result = _register(profile, args.action == 'activate')
        elif args.action == 'accept':
            result = accept_trial(profile)
        elif args.action == 'start':
            result = start_trial(profile)
        elif args.action == 'report':
            result = report_trial(profile)
        else:
            request_trial_stop(profile, reason='OPERATOR_STOP', observed_at=datetime.now(timezone.utc))
            result = {'status':'STOP_QUEUED','production_authorized':False}
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('{"status":"OPERATOR_REFUSED","production_authorized":false}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
