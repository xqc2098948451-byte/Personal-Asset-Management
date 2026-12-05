"""Optional bounded official dividend product-summary fee lane."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from pam.jobs.collection_scope import encoded
from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, MONTH, _config_bytes
from .dividend_live_nav import FEE_HISTORY_START, catalog

from .source_seal import SourceSeal, installed, profile_enabled, recheck_seal, collector_job

KEY = 'dividend-product-summaries-v1'
JOB_KEY = 'dividend-fee-refresh'
_seal = SourceSeal(KEY, 'DIVIDEND_FEE')
_value = None
_binding = None
EXTENSION_KEY = 'dividend-fee-catalog-v2'
_extension = None
_extension_binding = None


def expected_catalog_extension(recheck_shares=()):
    codes = sorted(recheck_shares)
    if len(codes) != len(set(codes)) or set(codes) - catalog()['shares'].keys():
        raise ValueError('DIVIDEND_FEE_RECHECK_SCOPE')
    return dict(kind='PAMDividendFeeCatalogV2', schema_version=2, base_scope=KEY,
                scope_sha256=catalog()['scope_sha256'], report_types=['FA010070','FA010080'],
                start_upload_date=FEE_HISTORY_START.isoformat(), max_catalog_rows_per_type=400, recheck_shares=codes)


def catalog_extension():
    return deepcopy(_extension)


def job_row():
    return collector_job(KEY, JOB_KEY, '2026-11-08T10:00:00+00:00', {'parents': sorted(catalog()['parents'])})


def expected_manifest():
    return dict(kind='PAMDividendProductSummariesV1', schema_version=1,
                profile_sha256=BASE_PROFILE, rc_manifest_sha256=BASE_RC,
                month_sha256=MONTH, scope_sha256=catalog()['scope_sha256'],
                job=job_row(), timezone='Asia/Shanghai', local_hours=[18,19,20,21,22],
                max_parents_per_slot=14, max_requests_per_slot=32,
                host_interval_seconds=5.1, max_window_seconds=900,
                source='EID_FA010080_OFFICIAL_SUMMARY', no_purchase_status_or_limits=True,
                retry='NEXT_PLANNED_SLOT', original_jobs_unchanged=True)


def install_scope(value):
    global _value
    _value = installed(value, _value, expected_manifest(), 'DIVIDEND_FEE_UNREVIEWED_SCOPE')


def enabled(profile=None):
    return profile_enabled(_value, profile)


def require_live_setting():
    _seal.require_live(_value, enabled())


def load_from_config(config_root):
    from pam.config.trial_profile import strict_json

    global _binding, _extension, _extension_binding
    _binding = _seal.load(config_root, _value, _binding, install_scope)
    if _binding is None:
        return
    extension = Path(config_root) / (EXTENSION_KEY + '.json')
    if not extension.exists() and not extension.is_symlink():
        if _extension_binding is not None:
            raise ValueError('DIVIDEND_FEE_CATALOG_CONFIG_REMOVED')
        return
    raw = _config_bytes(extension)
    binding = (str(extension.absolute()), sha256(raw).hexdigest())
    if _extension_binding is not None:
        if binding != _extension_binding:
            raise ValueError('DIVIDEND_FEE_CATALOG_CONFIG_CHANGED')
        return
    value = strict_json(raw)
    if type(value) is not dict or type(value.get('recheck_shares')) is not list or encoded(value) != encoded(
            expected_catalog_extension(value['recheck_shares'])):
        raise ValueError('DIVIDEND_FEE_CATALOG_CONFIG_INVALID')
    _extension, _extension_binding = value, binding


def recheck_config():
    recheck_seal(_binding, load_from_config)


def require_setting(database):
    _seal.require_sql(database, _value, enabled())
