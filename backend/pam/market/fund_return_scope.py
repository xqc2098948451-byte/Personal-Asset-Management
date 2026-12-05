"""Optional forward capability; importing code never registers or enables a job."""
from .fund_product_summary_scope import BASE_PROFILE,BASE_RC,MONTH

from .source_seal import SourceSeal, installed, profile_enabled, recheck_seal, collector_job

KEY='fund-return-comparison-v1'
JOB_KEY='fund-return-refresh'
_seal = SourceSeal(KEY, 'FUND_RETURN')
_value=None
_binding=None


def job_row():
    return collector_job(KEY, JOB_KEY, '2026-11-08T12:00:00+00:00', {}, interval_seconds=86400)


def expected_manifest():
    return dict(kind='PAMFundReturnComparisonV1',schema_version=1,profile_sha256=BASE_PROFILE,rc_manifest_sha256=BASE_RC,
        month_sha256=MONTH,job=job_row(),scope='55_CNY_23_PARENTS',benchmarks={'SP500':'VOO','NASDAQ100':'QQQM'},
        local_hour=20,timezone='Asia/Shanghai',quarter_window=[20,31],annual_window=['03-25','04-05'],weekly_day=6,
        max_requests_per_slot=128,max_documents_per_parent_period=1,host_interval_seconds=5.1,
        retry='NEXT_SLOT_ONLY',max_bytes=16777216,max_callback_seconds=900,original_trial_unchanged=True)


def install_scope(value):
    global _value
    _value = installed(value, _value, expected_manifest(), 'FUND_RETURN_UNREVIEWED_SCOPE')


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
