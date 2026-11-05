"""Explicit, sealed nonproduction display-only source extension."""
from hashlib import sha256
from dataclasses import asdict
import json
from .fund_live_scope import BASE_PROFILE, BASE_RC, MONTH
from .daily_reference_contracts import VERSION, feed_catalog, source_spec

SETTING_KEY = "daily-market-references-v2"
_sealed = None


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def expected_manifest():
    return dict(kind="PAMDailyMarketReferencesV2", version=VERSION, profile_sha256=BASE_PROFILE,
        rc_manifest_sha256=BASE_RC, month_sha256=MONTH, feeds=feed_catalog(),
        sources=[asdict(source_spec(item["key"])) for item in feed_catalog() if item["enabled"]],
        max_requests_per_feed_day=2, retry_seconds=3600, host_interval_seconds=5,
        timeout_seconds=30, existing_job="bond-contract-refresh", display_only=True,
        us_window="10:00-19:00 Asia/Shanghai", sge_window="18:00-19:00 Asia/Shanghai",
        lbma_requests=0, initial_capture="ONCE_PER_FEED_HOST_COUNTS_TOWARD_EXISTING_DAILY_CAP",
        cfd_session='WEEKDAY_REFERENCE_18:00_AMERICA_NEW_YORK_NOT_LBMA')


def install_scope(value):
    global _sealed
    body = encoded(value)
    if body != encoded(expected_manifest()) or _sealed is not None and body != _sealed:
        raise ValueError("UNREVIEWED_DAILY_REFERENCE_SCOPE")
    _sealed = body


def enabled(profile=None):
    return _sealed is not None and (profile is None or
        (getattr(profile, "profile_sha256", None), getattr(profile, "rc_manifest_sha256", None)) == (BASE_PROFILE, BASE_RC))


def require_live_setting():
    from pam.jobs.models import SystemSetting
    row = SystemSetting.objects.filter(pk=SETTING_KEY).values("version", "value").first()
    if _sealed is None or row is None or row["version"] != 1 or encoded(row["value"]) != _sealed:
        raise ValueError("DAILY_REFERENCE_SETTING_MISMATCH")


def require_setting(database):
    row = database.execute("SELECT version,value FROM jobs_systemsetting WHERE key=?", (SETTING_KEY,)).fetchone()
    if _sealed is None or row is None or row[0] != 1 or encoded(json.loads(row[1])) != _sealed:
        raise ValueError("DAILY_REFERENCE_SETTING_MISMATCH")
