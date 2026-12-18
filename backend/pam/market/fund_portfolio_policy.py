"""Independent formal opt-in. Never changes the original market seal."""
from contextvars import ContextVar
from hashlib import sha256

from pam.jobs.collection_scope import encoded

KEY = 'formal-fund-portfolio-v1'
JOB = 'fund-portfolio-refresh'
LANE = 'fund-portfolio'
WAKE = 'fund-portfolio-wakeup'
binding = ContextVar('portfolio_admission', default=None)
binding_version = ContextVar('portfolio_admission_version', default=1)


def expected_manifest(manifest):
    return dict(market_admission_sha256=sha256(encoded(manifest)).hexdigest(),
                job=JOB, schema_version=1, interval_seconds=1800,
                report_types=['FB030', 'FB010'], parser_version='FUND_PORTFOLIO_V1')


def disabled_manifest(manifest):
    return dict(market_admission_sha256=sha256(encoded(manifest)).hexdigest(),
                job=JOB, enabled=False)


def admission(manifest):
    from pam.jobs.models import SystemSetting
    setting = SystemSetting.objects.filter(pk=KEY).first()
    if setting is None:
        return None
    if encoded(setting.value) == encoded(disabled_manifest(manifest)):
        return None
    if encoded(setting.value) != encoded(expected_manifest(manifest)):
        raise ValueError('PORTFOLIO_SETTING_MISMATCH')
    return setting.value['market_admission_sha256']


def setting_version():
    return binding_version.get()


def enabled():
    return binding.get() is not None


def require_live_setting():
    from pam.jobs.models import SystemSetting
    from pam.jobs.formal_collection_scope import SETTING_KEY
    manifest = SystemSetting.objects.get(pk=SETTING_KEY, version=1).value
    if not enabled() or admission(manifest) != binding.get():
        raise ValueError('PORTFOLIO_DISABLED')


def wakeup():
    from django.db.models import F
    from pam.core.values import utc_now
    from pam.jobs.models import SystemSetting
    row = SystemSetting.objects.filter(pk=KEY).first()
    if row is None or not isinstance(row.value, dict) or not row.value.get('job') or row.value.get('enabled') is False:
        return
    wake, created = SystemSetting.objects.get_or_create(pk=WAKE, defaults={'value': True})
    if not created and wake.value is not True:
        SystemSetting.objects.filter(pk=WAKE, version=wake.version).update(
            value=True, version=F('version') + 1, updated_at=utc_now())
