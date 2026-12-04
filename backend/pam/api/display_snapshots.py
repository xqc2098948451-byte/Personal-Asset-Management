"""Persisted display projections. Reads never build, write, or fetch a source."""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import json
from uuid import uuid4

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection
from django.db.models import F, Max
from django.utils import timezone

from pam.core.models import DisplayEpoch, DisplaySnapshot, SystemState
from pam.core.transactions import run_short_write

from .display_snapshot_registry import BOND_TRIAL_CONTEXT_PATH

SCHEMA = 1
MAX_BYTES = 8 * 1024 * 1024


def enabled():
    return getattr(settings, 'PAM_DISPLAY_SNAPSHOTS_ENABLED', False) is True


def canonical(value):
    return json.dumps(value, cls=DjangoJSONEncoder, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def mark_scopes(*scopes):
    if not enabled():
        return
    if not set(scopes) <= {'PUBLIC', 'ACCOUNT', 'SYSTEM'}:
        raise ValueError('DISPLAY_SCOPE_INVALID')
    def update():
        DisplayEpoch.objects.filter(scope__in=scopes).update(revision=F('revision') + 1)
    return update() if connection.in_atomic_block else run_short_write(update)


def latest_timestamp(rows, field):
    value = rows.aggregate(latest=Max(field))['latest']
    # The JSON encoder truncates datetimes to milliseconds.
    return value.isoformat() if value is not None else None


def source_token(spec, owner_id):
    from pam.market.models import MarketState
    from pam.calculation.models import CurrentAssessment
    epochs = dict(DisplayEpoch.objects.values_list('scope', 'revision'))
    parts = [SCHEMA, spec.scope, epochs.get(spec.scope, 0)]
    if spec.scope == 'PUBLIC':
        from pam.jobs.models import JobRun
        from pam.market.fund_product_summary_models import FundProductSummaryResult
        from pam.market.models import BondQuoteRefreshState
        parts += [MarketState.objects.filter(pk=1).values_list('data_generation', flat=True).first(),
            latest_timestamp(JobRun.objects.filter(status='SUCCEEDED'), 'finished_at'),
            latest_timestamp(BondQuoteRefreshState.objects.all(), 'attempted_at'),
            latest_timestamp(FundProductSummaryResult.objects.filter(status='SUCCEEDED'), 'completed_at')]
    if spec.scope == 'ACCOUNT':
        from pam.history.models import DailyAssetSnapshot
        parts += [owner_id, SystemState.objects.values_list('data_generation', flat=True).first(),
                  str(CurrentAssessment.objects.filter(owner_id=owner_id).values_list('assessment_id', flat=True).first()),
                  latest_timestamp(DailyAssetSnapshot.objects.filter(owner_id=owner_id), 'updated_at')]
        if spec.path == BOND_TRIAL_CONTEXT_PATH:
            from .bond_trial import market_context_stamp
            parts += [epochs.get('PUBLIC', 0), market_context_stamp()]
        if spec.path == '/_display/account-health/':
            from .system_health import account_health
            parts += [account_health(owner_id)]
    if spec.scope == 'SYSTEM':
        from pam.jobs.models import JobRun, JobDefinition, SystemSetting
        # Bulk recovery updates bypass model signals. Heartbeats deliberately
        # stay out: they are rechecked cheaply on every health response.
        from django.db.models import Count
        parts += [list(JobRun.objects.values('definition_id', 'status').annotate(
            count=Count('id'), finished=Max('finished_at'), started=Max('started_at')).order_by('definition_id', 'status')),
            list(JobDefinition.objects.order_by('pk').values_list('id', 'enabled', 'config_version', 'next_slot')),
            list(SystemSetting.objects.order_by('pk').values_list('key', 'version'))]
        import os
        from pathlib import Path
        from pam.config.trial_profile import private_bytes
        root = os.environ.get('PAM_CONFIG_ROOT')
        try:
            profile_hash = sha256(private_bytes(Path(root) / 'trial-profile.json', max_bytes=65536)).hexdigest() if root else None
        except (OSError, ValueError):
            profile_hash = 'UNAVAILABLE'
        parts += [root, os.environ.get('PAM_DATA_ROOT'), profile_hash]
    return digest(parts)


def identity(spec, owner_id, query):
    normalized = spec.normalize(query)
    if normalized is None:
        raise ValueError('DISPLAY_QUERY_UNSUPPORTED')
    owner_id = owner_id if spec.scope == 'ACCOUNT' else None
    if spec.scope == 'ACCOUNT' and (type(owner_id) is not int or owner_id <= 0):
        raise ValueError('DISPLAY_OWNER_REQUIRED')
    parts = [SCHEMA, spec.path, spec.scope, owner_id, normalized]
    if connection.vendor == 'postgresql':
        # Imported SQLite projections retain their old keys. Each PostgreSQL
        # projection is built from the authorities in its current database.
        parts += [connection.vendor, connection.settings_dict['NAME']]
    return digest(parts), owner_id, normalized


@dataclass(frozen=True)
class CachedDisplay:
    payload: dict
    metadata: dict


def read_snapshot(spec, owner_id, query, *, at=None, _round_token=None):
    if not enabled():
        return None
    key, owner, normalized = identity(spec, owner_id, query)
    row = DisplaySnapshot.objects.filter(pk=key, scope=spec.scope, owner_id=owner, schema=SCHEMA,
                                         resource=spec.path, query=normalized).first()
    if row is None or row.payload is None or row.generated_at is None or digest(row.payload) != row.content_hash:
        return None
    # Display expiry never changes a source's own collection outcome.
    at = at or timezone.now()
    expires = row.generated_at + timedelta(seconds=spec.max_age)
    from zoneinfo import ZoneInfo
    zones = {'Asia/Shanghai'}
    if spec.path == '/api/v1/calendars/':
        zones.update(calendar['timezone'] for group in row.payload.get('data', row.payload).get('groups', [])
            for calendar in group.get('calendars', []))
    for zone in zones:
        local = row.generated_at.astimezone(ZoneInfo(zone))
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        expires = min(expires, midnight)
    if spec.scope == 'SYSTEM':
        from datetime import datetime
        for lane in row.payload.get('data', {}).get('collectors', {}).get('lanes', []):
            for name in ('window_start', 'window_end', 'next_start'):
                raw = lane.get('today', {}).get(name)
                if isinstance(raw, str):
                    boundary = datetime.fromisoformat(raw.replace('Z', '+00:00'))
                    if boundary.tzinfo and boundary > row.generated_at:
                        expires = min(expires, boundary)
    fresh = at < expires and row.source_token == (_round_token or source_token(spec, owner))
    reason = row.error_code
    if spec.scope == 'ACCOUNT':
        from pam.authentication import managed_accounts
        if managed_accounts.enabled():
            from pam.jobs.formal_runtime import RESULT_KEY
            from pam.jobs.models import SystemSetting
            last_result = SystemSetting.objects.filter(pk=f'{RESULT_KEY}{owner}').values_list('value', flat=True).first()
            if last_result == {'valuation': 'FAILED'}:
                reason = 'ACCOUNT_VALUATION_FAILED'
    state = 'ERROR' if reason else 'CURRENT' if fresh else 'STALE'
    return CachedDisplay(row.payload, dict(schema_version=SCHEMA, scope=spec.scope,
        generated_at=row.generated_at.isoformat(), valid_until=expires.isoformat(),
        version=row.content_hash, state=state,
        reason=reason or (None if fresh else 'DISPLAY_REFRESH_PENDING')))


def refresh_one(spec, owner_id, query, *, builder=None, at=None, force=False, _round_token=None):
    """A worker reserves a bounded lease, builds outside writes, then publishes CAS."""
    if not enabled():
        return 'DISABLED'
    key, owner, normalized = identity(spec, owner_id, query)
    at = at or timezone.now()
    token = _round_token or source_token(spec, owner)
    old = read_snapshot(spec, owner, normalized, at=at, _round_token=token)
    from datetime import datetime
    remaining = (datetime.fromisoformat(old.metadata['valid_until']) - at).total_seconds() if old else 0
    if not force and old is not None and old.metadata['state'] == 'CURRENT' and remaining > min(15, spec.max_age / 2):
        return 'UNCHANGED'
    verified_hash = old.metadata['version'] if old is not None else None
    del old
    ticket = uuid4()
    def reserve():
        row, _ = DisplaySnapshot.objects.only('building_until', 'retry_after').get_or_create(pk=key, defaults=dict(scope=spec.scope,
            owner_id=owner, resource=spec.path, query=normalized))
        if row.building_until is not None and row.building_until > at:
            return False
        if not force and row.retry_after is not None and row.retry_after > at:
            return False
        row.build_token, row.building_until = ticket, at + timedelta(seconds=120)
        row.save(update_fields=['build_token', 'building_until'])
        return True
    if not run_short_write(reserve, operation="display_reserve"):
        return 'BUSY'
    error = ''
    try:
        if builder is None:
            from .display_snapshot_worker import build
            payload = build(spec, owner, normalized)
        else:
            payload = builder()
        encoded = canonical(payload)
        if type(payload) is not dict or len(encoded.encode()) > MAX_BYTES:
            raise ValueError('DISPLAY_PAYLOAD_REJECTED')
        if spec.scope == 'SYSTEM' and any(key in payload.get('data', {}) for key in
                ('account_confirmations', 'snapshot', 'backup_restore')):
            raise ValueError('DISPLAY_PRIVATE_FIELDS_REJECTED')
        payload = json.loads(encoded)
        del encoded
        payload.pop('request_id', None)
        content_hash = digest(payload)
    except Exception:
        # Raw source exceptions and personal values are never persisted in errors.
        payload, error = None, 'DISPLAY_BUILD_FAILED'
    def publish():
        row = DisplaySnapshot.objects.only('build_token', 'content_hash').get(pk=key)
        if row.build_token != ticket:
            return 'OBSOLETE'
        row.build_token = row.building_until = None
        fields = ['build_token', 'building_until']
        if source_token(spec, owner) != token:
            row.save(update_fields=fields)
            return 'OBSOLETE'
        if error:
            row.error_code = error
            row.retry_after = timezone.now() + timedelta(seconds=30)
            row.save(update_fields=fields + ['error_code', 'retry_after'])
            return 'FAILED'
        # Reuse only content that passed hash verification and still matches the row.
        if content_hash != verified_hash or row.content_hash != content_hash:
            row.payload, row.content_hash = payload, content_hash
            fields += ['payload', 'content_hash']
        row.source_token = token
        row.generated_at, row.error_code = at, ''
        row.retry_after = None
        row.save(update_fields=fields + ['source_token', 'generated_at', 'error_code', 'retry_after'])
        return 'PUBLISHED'
    return run_short_write(publish, operation="display_publish")


def connect_invalidation():
    from django.db.models.signals import post_save, post_delete
    def changed(sender, **kwargs):
        if not enabled():
            return
        app, model = sender._meta.app_label, sender.__name__
        # Raw bodies, pins, per-member and per-side rows are not publications.
        # Their surrounding accepted pointer/result is the invalidation boundary.
        if app == 'market' and (model.endswith(('Result', 'Publication', 'Current', 'RefreshState')) or model in {
                'MarketState', 'Observation', 'FundMetadataRevision', 'BondInstrumentRevision',
                'PurchaseConstraintObservation', 'CalendarRevision', 'DividendDataRevision', 'GoldFundDataRevision',
                'SourceValidationRecord'}):
            mark_scopes('PUBLIC', 'SYSTEM')
        elif app in {'accounts', 'strategy', 'calculation'}:
            mark_scopes('ACCOUNT', 'SYSTEM')
        elif app == 'backup' or app == 'jobs' and sender.__name__ in {'JobRun', 'JobDefinition', 'MaintenanceRecord'}:
            mark_scopes('SYSTEM')
    post_save.connect(changed, weak=False, dispatch_uid='display_projection_save')
    post_delete.connect(changed, weak=False, dispatch_uid='display_projection_delete')
