"""Independent admission for the existing public market collector policies."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from pam.core.values import require_utc, utc_now

from .collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, FX_JOB, JOB_LANES, ROLLING_ANNOUNCEMENT_JOBS
from .collection_scope import encoded
from pam.market import fund_portfolio_policy as portfolio


FILENAME = 'formal-market-collection.json'
SETTING_KEY = 'formal-market-collection-v1'
STOP_MARKER = 'FORMAL_MARKET_COLLECTION_STOP'
_ANNOUNCEMENT_SPLIT_JOBS = frozenset(ANNOUNCEMENT_GROUP_JOBS)
JOBS = frozenset(JOB_LANES) - {'valuation-risk-refresh', FX_JOB, portfolio.JOB} - _ANNOUNCEMENT_SPLIT_JOBS - ROLLING_ANNOUNCEMENT_JOBS.keys()
SUPPORTED_JOBS = JOBS | {FX_JOB, portfolio.JOB} | _ANNOUNCEMENT_SPLIT_JOBS | ROLLING_ANNOUNCEMENT_JOBS.keys()
FX_SETTING_KEY = 'formal-fx-rate-v1'
ANNOUNCEMENT_SPLIT_SETTING_KEY = 'formal-fund-announcement-split-v1'
ROLLING_ANNOUNCEMENT_SETTING_KEY = 'formal-rolling-announcement-split-v1'
_policy = ContextVar('formal_market_collection_policy', default=False)
_announcement_split = ContextVar('formal_fund_announcement_split', default=None)
_rolling_announcement = ContextVar('formal_rolling_announcement_split', default=None)


class CollectionStopped(ValueError):
    """The operator stopped market work independently of account valuation."""


def formal_policy_active():
    return _policy.get()


def announcement_split_activation():
    return _announcement_split.get()


def rolling_announcement_activation():
    return _rolling_announcement.get()


def _policy_modules():
    from pam.market import (calendar_scope, dividend_fee_scope, dividend_live_scope,
                            dividend_return_scope, fund_product_summary_scope,
                            fund_return_scope, gold_scope)
    from . import calendar_collection_policy, collection_scope, weekly_fund_policy

    return {
        calendar_scope.KEY: calendar_scope,
        dividend_fee_scope.KEY: dividend_fee_scope,
        dividend_live_scope.KEY: dividend_live_scope,
        dividend_return_scope.KEY: dividend_return_scope,
        fund_product_summary_scope.SETTING_KEY: fund_product_summary_scope,
        fund_return_scope.KEY: fund_return_scope,
        gold_scope.KEY: gold_scope,
        collection_scope.KEY: collection_scope,
        calendar_collection_policy.KEY: calendar_collection_policy,
        weekly_fund_policy.KEY: weekly_fund_policy,
    }


def _policy_bytes(root):
    from pam.market.fund_product_summary_scope import _config_bytes

    return {key: _config_bytes(root / f'{key}.json') for key in _policy_modules()}


def admission_manifest(origin, database, active_from, policy_root):
    require_utc(active_from)
    if active_from.second or active_from.microsecond:
        raise ValueError('FORMAL_COLLECTION_ACTIVATION_MINUTE')
    return {
        'kind': 'PAMFormalMarketCollectionV1',
        'binding': {'origin': origin, 'database': database},
        'active_from': active_from.isoformat(),
        'jobs': sorted(JOBS),
        'policy_sha256': {key: sha256(raw).hexdigest() for key, raw in _policy_bytes(policy_root).items()},
    }


def policy_settings(policy_root):
    from pam.config.trial_profile import strict_json
    from pam.market import calculation_closure_scope, fund_live_scope

    originals = {key: (1, strict_json(raw)) for key, raw in _policy_bytes(policy_root).items()}
    originals['fund-live-cny'] = (1, fund_live_scope.expected_manifest())
    originals[calculation_closure_scope.SETTING_KEY] = (
        calculation_closure_scope.SETTING_VERSION, calculation_closure_scope.expected_manifest())
    return originals


def verify_policy_bindings(policy_root):
    from pam.market import calculation_closure_scope, fund_live_scope
    from .models import SystemSetting

    originals = policy_settings(policy_root)
    actual = {key: (version, value) for key, version, value in
              SystemSetting.objects.filter(pk__in=originals).values_list('key', 'version', 'value')}
    if encoded(actual) != encoded(originals):
        raise ValueError('FORMAL_COLLECTION_SOURCE_POLICY_BINDINGS')
    for module in _policy_modules().values():
        module.load_from_config(policy_root)
    fund_live_scope.install_scope(originals['fund-live-cny'][1])
    calculation_closure_scope.install_scope(originals[calculation_closure_scope.SETTING_KEY][1])


@dataclass(frozen=True)
class FormalMarketProfile:
    active_from: datetime
    operations_root: Path
    fx_enabled: bool = False
    announcement_split_from: datetime | None = None
    rolling_announcement_from: datetime | None = None
    portfolio_binding: str | None = None
    portfolio_version: int = 1

    @property
    def job_keys(self):
        fx = {FX_JOB} if self.fx_enabled else set()
        announcements = _ANNOUNCEMENT_SPLIT_JOBS if self.announcement_split_from is not None else set()
        rolling = ROLLING_ANNOUNCEMENT_JOBS.keys() if self.rolling_announcement_from is not None else set()
        return JOBS | ({portfolio.JOB} if self.portfolio_binding else set()) | fx | announcements | rolling

    @property
    def data_root(self):
        return self.operations_root / 'collection-data'

    @property
    def policy_root(self):
        return self.operations_root / 'collection-policies'

    @contextmanager
    def policy_context(self):
        verify_policy_bindings(self.policy_root)
        token = _policy.set(True)
        portfolio_token = portfolio.binding.set(self.portfolio_binding)
        portfolio_version_token = portfolio.binding_version.set(self.portfolio_version)
        split = _announcement_split.set(self.announcement_split_from)
        rolling = _rolling_announcement.set(self.rolling_announcement_from)
        try:
            yield
        finally:
            _rolling_announcement.reset(rolling)
            _announcement_split.reset(split)
            portfolio.binding_version.reset(portfolio_version_token)
            portfolio.binding.reset(portfolio_token)
            _policy.reset(token)

    @staticmethod
    def owner_ids():
        from .formal_inputs import investors

        return tuple(investors().values_list('pk', flat=True))

    def check_job_scope(self, context, operation):
        from django.db import connection
        from pam.market.formal_collection_window import PAUSED_REASON, slot_allowed
        from .collection_context import current
        from .collection_schedule import eligible
        from .scheduler import _check_context, check_context_readonly

        if operation not in ('callback', 'wire', 'publication'):
            raise ValueError('FORMAL_COLLECTION_OPERATION')
        now = utc_now()
        if require_collection(now) != self or not formal_policy_active():
            raise ValueError('FORMAL_COLLECTION_SCOPE_CHANGED')
        run = _check_context(context) if connection.in_atomic_block else check_context_readonly(context)
        key = run.definition.job_key
        if not slot_allowed(self.operations_root, run.scheduled_slot, JOB_LANES.get(key)):
            raise ValueError(PAUSED_REASON)
        binding = current()
        start = self.active_from
        if self.announcement_split_from is not None and (key == ANNOUNCEMENT_JOB or key in ANNOUNCEMENT_GROUP_JOBS):
            start = self.announcement_split_from
        if self.rolling_announcement_from is not None and (key == ANNOUNCEMENT_JOB or key in ROLLING_ANNOUNCEMENT_JOBS):
            start = self.rolling_announcement_from
        if (key not in self.job_keys or binding is None or binding[:2] != (JOB_LANES[key], run.scheduled_slot)
                or run.scheduled_slot < start or not eligible(binding[0], run.scheduled_slot, now)
                or now >= binding[2]):
            raise ValueError('FORMAL_COLLECTION_CALLBACK_WINDOW')


def require_collection(at):
    from pam.api.formal_evidence import read_formal_evidence
    from pam.market.formal_reference_schedule import deployment_binding, storage_stop_requested
    from .models import SystemSetting

    require_utc(at)
    origin, database, operations = deployment_binding()
    if (storage_stop_requested(operations) or (operations / STOP_MARKER).exists()
            or (operations / STOP_MARKER).is_symlink()):
        raise CollectionStopped('FORMAL_COLLECTION_STOPPED')
    manifest = read_formal_evidence(operations, FILENAME)
    active_from = datetime.fromisoformat(manifest['active_from'])
    profile = FormalMarketProfile(active_from, operations)
    try:
        expected = admission_manifest(origin, database, active_from, profile.policy_root)
    except FileNotFoundError as exc:
        raise ValueError('FORMAL_COLLECTION_POLICY_FILE_MISSING') from exc
    if at < active_from or encoded(manifest) != encoded(expected):
        raise ValueError('FORMAL_COLLECTION_MANIFEST_MISMATCH')
    bound = SystemSetting.objects.filter(pk=SETTING_KEY, version=1).values_list('value', flat=True).first()
    if encoded(bound) != encoded(manifest):
        raise ValueError('FORMAL_COLLECTION_SETTING_MISMATCH')
    fx = SystemSetting.objects.filter(pk=FX_SETTING_KEY, version=1).values_list('value', flat=True).first()
    split = SystemSetting.objects.filter(pk=ANNOUNCEMENT_SPLIT_SETTING_KEY).first()
    split_from = announcement_split_admission(split.value, manifest, at=at) if split is not None else None
    rolling = SystemSetting.objects.filter(pk=ROLLING_ANNOUNCEMENT_SETTING_KEY).first()
    rolling_from = (announcement_split_admission(rolling.value, manifest, at=at, rolling=True)
                    if rolling is not None else None)
    if rolling_from is not None and (split_from is None or rolling_from < split_from):
        raise ValueError('FORMAL_ROLLING_ANNOUNCEMENT_REQUIRES_SPLIT')
    portfolio_binding = portfolio.admission(manifest)
    portfolio_row = (SystemSetting.objects.filter(pk=portfolio.KEY).values_list('version', flat=True).first()
                     if portfolio_binding else 1)
    return FormalMarketProfile(active_from, operations, fx_enabled=fx == fx_admission(manifest),
                               announcement_split_from=split_from, rolling_announcement_from=rolling_from,
                               portfolio_binding=portfolio_binding, portfolio_version=portfolio_row or 1)


def fx_admission(manifest):
    return {'market_admission_sha256': sha256(encoded(manifest)).hexdigest(), 'job': FX_JOB}


def announcement_split_setting(manifest, active_from, *, enabled, rolling=False):
    require_utc(active_from)
    return {'market_admission_sha256': sha256(encoded(manifest)).hexdigest(),
            'jobs': sorted(ROLLING_ANNOUNCEMENT_JOBS if rolling else ANNOUNCEMENT_GROUP_JOBS),
            'active_from': active_from.isoformat(),
            'enabled': enabled}


def announcement_split_admission(value, manifest, *, at, rolling=False):
    try:
        if type(value) is not dict or type(value.get('enabled')) is not bool:
            raise ValueError()
        start = datetime.fromisoformat(value['active_from'])
        if (start < datetime.fromisoformat(manifest['active_from']) or start > at
                or encoded(value) != encoded(announcement_split_setting(
                    manifest, start, enabled=value['enabled'], rolling=rolling))):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise ValueError('FORMAL_ANNOUNCEMENT_SPLIT_SETTING_MISMATCH') from None
    return start if value['enabled'] else None


def definition_fields(active_from, *, fx_enabled=False, announcement_split_from=None, rolling_announcement_from=None):
    from .collection_scope import expected_fields

    source = expected_fields()
    if not JOBS <= source.keys():
        raise ValueError('FORMAL_COLLECTION_DEFINITION_INCOMPLETE')
    admitted = {*_policy_modules(), 'fund-live-cny', 'calculation-closure-v1'}
    fields = {key: {**source[key], 'start_at': active_from,
                  'version_bindings': {**{name: version for name, version in source[key]['version_bindings'].items()
                                          if name in admitted}, SETTING_KEY: 1}}
            for key in sorted(JOBS)}
    for start, jobs in ((announcement_split_from, ANNOUNCEMENT_GROUP_JOBS),
                        (rolling_announcement_from, ROLLING_ANNOUNCEMENT_JOBS)):
        if start is not None:
            fields.update({key: {**fields[ANNOUNCEMENT_JOB], 'handler_key': key, 'config_version': 1,
                                 'config': {'group': group}, 'start_at': start}
                           for key, group in jobs.items()})
    if portfolio.enabled():
        fields[portfolio.JOB] = dict(handler_key=portfolio.JOB, enabled=True, config_version=1, config={},
            start_at=active_from, interval_seconds=1800, max_attempts=1, misfire_grace_seconds=1800,
            missed_policy='LATEST', version_bindings={SETTING_KEY: 1, portfolio.KEY: portfolio.setting_version()})
    if fx_enabled:
        fields[FX_JOB] = dict(handler_key=FX_JOB, enabled=True, config_version=1, config={},
            start_at=active_from, interval_seconds=86400, max_attempts=1, misfire_grace_seconds=900,
            missed_policy='LATEST', version_bindings={SETTING_KEY: 1, FX_SETTING_KEY: 1})
    return fields


def definition_matches(job, fields):
    # A prior deployment rollback may have advanced the version when disabling
    # an otherwise identical row. No source or cadence drift is accepted.
    return (job.config_version >= fields['config_version']
            and all(getattr(job, key) == value for key, value in fields.items()
                    if key not in ('config_version', 'enabled')))
