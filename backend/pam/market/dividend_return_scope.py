"""Optional forward report lane for official dividend fund benchmark returns."""

from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH
from .dividend_live_nav import catalog

from .source_seal import SourceSeal, installed, profile_enabled, recheck_seal, collector_job

KEY = 'dividend-report-deviation-v1'
JOB_KEY = 'dividend-return-refresh'
_seal = SourceSeal(KEY, 'DIVIDEND_RETURN')
_value = None
_binding = None


def job_row():
    return collector_job(KEY, JOB_KEY, '2026-11-08T10:00:00+00:00', {'parents': sorted(catalog()['parents'])})


def expected_manifest():
    return dict(kind='PAMDividendReportDeviationV1', schema_version=1,
                profile_sha256=BASE_PROFILE, rc_manifest_sha256=BASE_RC,
                month_sha256=MONTH, scope_sha256=catalog()['scope_sha256'],
                job=job_row(), timezone='Asia/Shanghai', local_hours=[18,19,20,21,22],
                report_check_dates='SAME_AS_FUND_RETURN', quarterly_window=[20, 31],
                annual_window=['03-25', '04-05'], weekly_day=6,
                parents_count=67, max_requests_per_slot=237,
                benchmark='DUAL_DOMESTIC_CNY_TOTAL_RETURN',
                benchmark_host='www.csindex.com.cn', host_interval_seconds=5.1,
                deviation='OFFICIAL_NAV_RETURN_MINUS_SAME_PERIOD_CNY_TR_PP',
                retry='NEXT_DUE_SLOT', original_jobs_unchanged=True)


def install_scope(value):
    global _value
    _value = installed(value, _value, expected_manifest(), 'DIVIDEND_RETURN_UNREVIEWED_SCOPE')


def enabled(profile=None):
    return profile_enabled(_value, profile)


def require_live_setting():
    _seal.require_live(_value, enabled())


def load_from_config(config_root):
    global _binding
    _binding = _seal.load(config_root, _value, _binding, install_scope)


def recheck_config():
    recheck_seal(_binding, load_from_config)


def require_setting(database):
    _seal.require_sql(database, _value, enabled())
