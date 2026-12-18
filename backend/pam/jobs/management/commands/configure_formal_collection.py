"""Install or withdraw an exact public collection admission on the formal host."""

from datetime import datetime
import json
import os
from pathlib import Path
import stat
import subprocess
from tempfile import NamedTemporaryFile

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import F

from pam.api.formal_evidence import read_formal_evidence
from pam.core.transactions import run_short_write
from pam.core.values import utc_now
from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, ROLLING_ANNOUNCEMENT_JOBS
from pam.jobs.formal_collection_runtime import verify_live_host
from pam.jobs.formal_collection_scope import (
    ANNOUNCEMENT_SPLIT_SETTING_KEY, FILENAME, FX_SETTING_KEY, JOBS, SETTING_KEY, STOP_MARKER, SUPPORTED_JOBS,
    ROLLING_ANNOUNCEMENT_SETTING_KEY, FormalMarketProfile, admission_manifest,
    announcement_split_admission, announcement_split_setting,
    fx_admission, policy_settings, require_collection, verify_policy_bindings,
)
from pam.jobs.models import JobDefinition, SystemSetting
from pam.market import fund_portfolio_policy as portfolio
from pam.market.evidence import BodyStore
from pam.market.formal_calendar_seed import MAX_BUNDLE_BYTES, import_calendar_seed
from pam.market.formal_reference_schedule import deployment_binding
from pam.market.models import MarketState, SourceRefreshPolicy, SourceRefreshState
from pam.market.retention import Policy, configure_policy as configure_retention
from pam.market.source_policy import configure_policy as configure_source


def _scheduler_inactive():
    state = subprocess.check_output(
        ['/usr/bin/systemctl', '--user', 'show', 'pam-formal-scheduler.service',
         '-p', 'ActiveState', '--value'], text=True, timeout=3).strip()
    if state != 'inactive':
        raise CommandError('Stop the formal scheduler before changing collection admission.')


def _read_seed(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= MAX_BUNDLE_BYTES):
            raise CommandError('The public calendar seed must be a bounded private file.')
        return stream.read(MAX_BUNDLE_BYTES + 1)


def _write_manifest(root, manifest):
    try:
        current = read_formal_evidence(root, FILENAME)
    except FileNotFoundError:
        with NamedTemporaryFile(mode='w', dir=root, delete=False, encoding='utf-8') as stream:
            temporary = Path(stream.name)
            try:
                json.dump(manifest, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(temporary, root / FILENAME)
            finally:
                temporary.unlink(missing_ok=True)
        return
    if current != manifest:
        raise CommandError('Formal admission file differs from its database binding.')


def _bind_settings(values):
    for key, (version, value) in values.items():
        row, _ = SystemSetting.objects.get_or_create(pk=key, defaults={'version': version, 'value': value})
        if row.version != version or row.value != value:
            raise CommandError(f'Existing collection policy differs for {key}.')


def _set_bond_refresh(enabled):
    policy = SourceRefreshPolicy.objects.get(pk='bond_refresh')
    cadence = {'min_interval_seconds': 3600, 'max_opportunities_per_day': 12}
    if policy.enabled and any(getattr(policy, key) != value for key, value in cadence.items()):
        raise CommandError('The active bond source cadence differs from the previous working policy.')
    if policy.enabled != enabled:
        configure_source('bond_refresh', expected_version=policy.version, enabled=enabled, **cadence)


def _bond_ready():
    return SourceRefreshState.objects.filter(pk='policy:bond_refresh', status='READY', pending_id=None).exists()


class Command(BaseCommand):
    help = 'Bind public market collection policies and seed verified calendar evidence on the formal host.'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['activate', 'withdraw', 'enable-fx',
                                               'enable-fund-portfolio', 'disable-fund-portfolio',
                                               'enable-announcement-split', 'disable-announcement-split',
                                               'enable-rolling-announcement-split', 'disable-rolling-announcement-split'])
        parser.add_argument('--database', required=True)
        parser.add_argument('--calendar-seed', type=Path)
        parser.add_argument('--calendar-sha256')

    def handle(self, *args, **options):
        origin, database, root = deployment_binding()
        if os.name != 'posix' or database != options['database']:
            raise CommandError('Formal collection database binding differs.')
        _scheduler_inactive()
        if options['action'] == 'withdraw':
            return self._withdraw(root)
        if options['action'] in ('enable-announcement-split', 'disable-announcement-split'):
            return self._configure_announcement_split(enabled=options['action'] == 'enable-announcement-split')
        if options['action'] in ('enable-rolling-announcement-split', 'disable-rolling-announcement-split'):
            return self._configure_announcement_split(
                enabled=options['action'] == 'enable-rolling-announcement-split', rolling=True)
        if options['action'] in ('enable-fund-portfolio', 'disable-fund-portfolio'):
            return self._configure_fund_portfolio(enabled=options['action'] == 'enable-fund-portfolio')
        if options['action'] == 'enable-fx':
            require_collection(utc_now())

            def enable_fx():
                manifest = SystemSetting.objects.get(pk=SETTING_KEY, version=1).value
                _bind_settings({FX_SETTING_KEY: (1, fx_admission(manifest))})

            run_short_write(enable_fx, idempotent=True, max_attempts=3)
            if not require_collection(utc_now()).fx_enabled:
                raise CommandError('Formal FX collection admission did not verify.')
            self.stdout.write('FORMAL_FX_COLLECTION_ADMITTED')
            return

        if options['calendar_seed'] is None or options['calendar_sha256'] is None:
            raise CommandError('A verified public calendar seed and its SHA-256 are required.')
        if (root / STOP_MARKER).exists() or (root / STOP_MARKER).is_symlink() or not _bond_ready():
            raise CommandError('Clear the verified formal stop or resolve native bond source state before activation.')
        now = utc_now()
        existing = SystemSetting.objects.filter(pk=SETTING_KEY).values_list('value', flat=True).first()
        active_from = (datetime.fromisoformat(existing['active_from']) if existing is not None
                       else now.replace(second=0, microsecond=0))
        profile = FormalMarketProfile(active_from, root)
        verify_live_host(profile)
        manifest = admission_manifest(origin, database, active_from, profile.policy_root)
        if existing is not None and existing != manifest:
            raise CommandError('The previously bound formal collection admission differs.')
        try:
            current = read_formal_evidence(root, FILENAME)
        except FileNotFoundError:
            current = None
        if current is not None and current != manifest:
            raise CommandError('Existing collection admission file differs.')
        values = {**policy_settings(profile.policy_root), SETTING_KEY: (1, manifest),
                  'formal-calendar-seed-v1': (1, {'sha256': options['calendar_sha256']})}
        for key, version, value in SystemSetting.objects.filter(pk__in=values).values_list('key', 'version', 'value'):
            if values[key] != (version, value):
                raise CommandError(f'Existing collection policy differs for {key}.')

        def guard():
            _scheduler_inactive()
            config = connection.settings_dict
            with connection.cursor() as cursor:
                cursor.execute('SELECT current_database(), host(inet_server_addr()), inet_server_port(), current_user')
                if cursor.fetchone() != (database, '127.0.0.1', int(config['PORT']), config['USER']):
                    raise CommandError('The calendar seed target differs from the formal binding.')

        seed = import_calendar_seed(_read_seed(options['calendar_seed']), BodyStore(profile.data_root / 'raw-bodies'),
                                    verified_sha256=options['calendar_sha256'], write_guard=guard,
                                    observed_at=now)
        active_policy = MarketState.objects.select_related('policy').get(pk=1).policy
        if active_policy is None:
            raise CommandError('The verified calendar import did not initialize a retention policy.')
        if active_policy.created_at <= datetime.fromisoformat(seed['snapshot_at']):
            policy = Policy(**{**active_policy.payload, 'version': 'FORMAL-PUBLIC-COLLECTION-V1'})
            configure_retention(policy)
        run_short_write(lambda: _bind_settings(values))
        verify_policy_bindings(profile.policy_root)
        _set_bond_refresh(True)
        _write_manifest(root, manifest)
        require_collection(utc_now())
        self.stdout.write(json.dumps({'admission': 'ACTIVE', 'jobs': len(JOBS),
                                      'active_from': manifest['active_from'], 'calendar': seed}))

    def _configure_announcement_split(self, *, enabled, rolling=False):
        now = utc_now()
        if enabled:
            profile = require_collection(now)
            if rolling and profile.announcement_split_from is None:
                raise CommandError('Enable the index announcement split first.')
        key = ROLLING_ANNOUNCEMENT_SETTING_KEY if rolling else ANNOUNCEMENT_SPLIT_SETTING_KEY
        group_jobs = ROLLING_ANNOUNCEMENT_JOBS if rolling else ANNOUNCEMENT_GROUP_JOBS

        def configure():
            if not enabled and not rolling and SystemSetting.objects.filter(
                    pk=ROLLING_ANNOUNCEMENT_SETTING_KEY, value__enabled=True).exists():
                raise CommandError('Disable the rolling announcement split first.')
            row = SystemSetting.objects.filter(pk=key).first()
            if row is None and not enabled:
                return False
            manifest = SystemSetting.objects.get(pk=SETTING_KEY, version=1).value
            start = now
            if row is not None:
                active = announcement_split_admission(row.value, manifest, at=now, rolling=rolling) is not None
                if active == enabled:
                    return False
                start = datetime.fromisoformat(row.value['active_from'])
            value = announcement_split_setting(manifest, start, enabled=enabled, rolling=rolling)
            if row is None:
                SystemSetting.objects.create(pk=key, value=value)
            else:
                row.value = value
                row.version += 1
                row.save(update_fields=['value', 'version', 'updated_at'])

            JobDefinition.objects.filter(job_key=ANNOUNCEMENT_JOB).update(next_slot=None)
            if not enabled:
                jobs = JobDefinition.objects.filter(job_key__in=group_jobs)
                jobs.filter(enabled=True).update(enabled=False, config_version=F('config_version') + 1)
                jobs.update(next_slot=None)
            return True

        changed = run_short_write(configure, idempotent=True, max_attempts=3)
        if enabled:
            profile = require_collection(now)
            if (profile.rolling_announcement_from if rolling else profile.announcement_split_from) is None:
                raise CommandError('Formal announcement split admission did not verify.')
        status = 'ADMITTED' if enabled else 'WITHDRAWN'
        if not changed:
            status = 'ALREADY_' + status
        self.stdout.write(('FORMAL_ROLLING_ANNOUNCEMENT_SPLIT_' if rolling else 'FORMAL_ANNOUNCEMENT_SPLIT_') + status)

    def _configure_fund_portfolio(self, *, enabled):
        now = utc_now()
        if enabled:
            require_collection(now)

        def configure():
            manifest = SystemSetting.objects.get(pk=SETTING_KEY, version=1).value
            row = SystemSetting.objects.filter(pk=portfolio.KEY).first()
            target_value = portfolio.expected_manifest(manifest) if enabled else portfolio.disabled_manifest(manifest)
            if not enabled:
                changed = False
                if row is not None and row.value != target_value:
                    if portfolio.admission(manifest) is not None:
                        SystemSetting.objects.filter(pk=portfolio.KEY, version=row.version).update(
                            value=target_value, version=row.version + 1, updated_at=now)
                        changed = True
                wake = SystemSetting.objects.filter(pk=portfolio.WAKE, value=True).first()
                if wake is not None:
                    SystemSetting.objects.filter(pk=portfolio.WAKE, version=wake.version).update(
                        value=False, version=wake.version + 1, updated_at=now)
                    changed = True
                jobs = JobDefinition.objects.filter(job_key=portfolio.JOB)
                if jobs.filter(enabled=True).update(enabled=False, config_version=F('config_version') + 1):
                    changed = True
                jobs.update(next_slot=None)
                return changed

            if row is None:
                SystemSetting.objects.create(pk=portfolio.KEY, version=1, value=target_value)
                version = 1
                changed = True
            elif row.value == target_value:
                version = row.version
                changed = False
            elif row.value == portfolio.disabled_manifest(manifest):
                version = row.version + 1
                SystemSetting.objects.filter(pk=portfolio.KEY, version=row.version).update(
                    value=target_value, version=version, updated_at=now)
                changed = True
            else:
                raise CommandError(f'Existing collection policy differs for {portfolio.KEY}.')

            job = JobDefinition.objects.filter(job_key=portfolio.JOB).first()
            if job is not None:
                bindings = {SETTING_KEY: 1, portfolio.KEY: version}
                if not job.enabled or job.version_bindings != bindings:
                    JobDefinition.objects.filter(pk=job.pk, config_version=job.config_version).update(
                        enabled=True, version_bindings=bindings, config_version=job.config_version + 1)
            return changed

        changed = run_short_write(configure, idempotent=True, max_attempts=3)
        if enabled:
            if not require_collection(utc_now()).portfolio_binding:
                raise CommandError('Formal fund portfolio collection admission did not verify.')
            self.stdout.write('FORMAL_FUND_PORTFOLIO_ADMITTED' if changed else 'FORMAL_FUND_PORTFOLIO_ALREADY_ADMITTED')
            return
        self.stdout.write('FORMAL_FUND_PORTFOLIO_WITHDRAWN' if changed else 'FORMAL_FUND_PORTFOLIO_ALREADY_WITHDRAWN')

    def _withdraw(self, root):
        try:
            read_formal_evidence(root, FILENAME)
        except FileNotFoundError:
            pass
        else:
            os.rename(root / FILENAME, root / f'{FILENAME}.withdrawn-{utc_now():%Y%m%dT%H%M%S%fZ}')

        def disable():
            for job in JobDefinition.objects.filter(job_key__in=SUPPORTED_JOBS, enabled=True):
                job.enabled = False
                job.config_version += 1
                job.save(update_fields=['enabled', 'config_version'])

        run_short_write(disable)
        if SystemSetting.objects.filter(pk=SETTING_KEY).exists() and _bond_ready():
            _set_bond_refresh(False)
        elif SystemSetting.objects.filter(pk=SETTING_KEY).exists():
            self.stderr.write('Native bond source state retained. Resolve it before another activation.')
        self.stdout.write('FORMAL_PUBLIC_COLLECTION_WITHDRAWN')
