"""Explicit forward runtime scope for Owner-approved UDR-015 calculations."""
from hashlib import sha256
import json

from .fund_live_scope import BASE_PROFILE, BASE_RC, MONTH

_sealed = None
SETTING_KEY = 'calculation-closure-v1'
SETTING_VERSION = 2
OWNER_REQUEST = sha256(('后端需要展示的内容与前端的页面对齐。个人现金资料、个人参数先按为未设置进行，'
    '后面我设置之后再进行校对。现在是否可以进行实施？').encode()).hexdigest()


def expected_manifest():
    from .weighted_yield import CURVE_WEIGHTS, TENOR_WEIGHTS, VERSION as yield_version, CONFIGURABLE_VERSION
    from .trading_calendars import VERSION as calendar_version
    return dict(schema_version=1, setting_version=SETTING_VERSION, kind='PAMCalculationClosureScopeV1', owner_request_sha256=OWNER_REQUEST,
        profile_sha256=BASE_PROFILE, rc_manifest_sha256=BASE_RC, month_sha256=MONTH,
        calendar_version=calendar_version, yield_version=yield_version,
        strategy_benchmark_version=CONFIGURABLE_VERSION, strategy_weight_schema=3,
        strategy_weight_policy='CAPTURED_STRATEGY_OR_LEGACY_BUNDLE_POSITIVE_MISSING_UNKNOWN',
        curve_weights={key:str(value) for key,value in CURVE_WEIGHTS},
        tenor_weights={str(key):str(value) for key,value in TENOR_WEIGHTS},
        yield_host='www.chinamoney.com.cn', yield_request_budget=6, yield_batches_per_local_day=1,
        yield_window='17:15:00-19:00:00 Asia/Shanghai', yield_existing_job='bond-contract-refresh',
        cash_existing_job='valuation-risk-refresh',dca_schedule_policy='DCA_NATURAL_ACCRUAL_V1',
        cash_calibration_policy='DATED_ACCOUNT_BALANCE_EXPLICIT_MONTHLY_SALARY_V1', personal_inputs='UNSET_UNTIL_EXPLICIT_OWNER_ENTRY',
        original_profile_jobs_budgets_month_and_failures_preserved=True)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def install_scope(value):
    global _sealed
    if value != expected_manifest() or encoded(value) != encoded(expected_manifest()):
        raise ValueError('UNREVIEWED_CALCULATION_CLOSURE_SCOPE')
    body = encoded(value)
    if _sealed is not None and _sealed != body:
        raise ValueError('CALCULATION_CLOSURE_SCOPE_ALREADY_INSTALLED')
    _sealed = body


def enabled(profile):
    return (_sealed is not None and getattr(profile, 'profile_sha256', None) == BASE_PROFILE
        and getattr(profile, 'rc_manifest_sha256', None) == BASE_RC)


def require_setting(database):
    row = database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', (SETTING_KEY,)).fetchone()
    if _sealed is None or row is None or row[0] != SETTING_VERSION or encoded(json.loads(row[1])) != _sealed:
        raise ValueError('CALCULATION_CLOSURE_SETTING_MISMATCH')


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row = SystemSetting.objects.filter(pk=SETTING_KEY).values('version', 'value').first()
    if _sealed is None or row is None or row['version'] != SETTING_VERSION or encoded(row['value']) != _sealed:
        raise ValueError('CALCULATION_CLOSURE_SETTING_MISMATCH')
