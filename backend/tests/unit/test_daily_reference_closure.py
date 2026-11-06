from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from django.db.migrations.loader import MigrationLoader
from pam.backup.schema_compat import trusted_migrations
from pam.backup import split_all_sources_contract as backup


def test_current_and_previous_market_migration_prefixes():
    current = set(MigrationLoader(None).disk_migrations)
    previous = current - {("market", "0026_daily_market_references"),("market", "0027_fund_fee_references"),("market", "0028_mainland_daily_references")}
    assert trusted_migrations([list(item) for item in sorted(previous)])
    # A migration hole under a retained child is never a valid prefix.
    assert not trusted_migrations([list(item) for item in sorted(current - {("market", "0025_yield_collection")})])


def test_market_backup_carries_current_raw_snapshot_not_personal_or_runtime_replay():
    name = "market_dailyreferencesnapshot"
    assert backup.TABLES[name] == tuple("id feed_key business_date payload payload_hash captured_at".split())
    assert "market_dailyreferenceattempt" in backup.AUDIT_ONLY
    assert "market_dailyreferenceresult" in backup.AUDIT_ONLY
    assert "market_dailyreferenceattempt" not in backup.TABLES


def test_original_reference_callback_then_yield_then_daily_only_when_scope_enabled(monkeypatch):
    from pam.market import calculation_closure_scope, daily_reference_scope, yield_runtime, daily_reference_runtime
    from pam.jobs import trial_runtime, scheduler
    from pam.jobs.calculation_closure import reference_handler
    at = datetime(2026,11,4,10,tzinfo=timezone.utc)
    calls=[]
    monkeypatch.setattr(calculation_closure_scope,"enabled",lambda p: True)
    monkeypatch.setattr(calculation_closure_scope,"require_live_setting",lambda: None)
    monkeypatch.setattr(daily_reference_scope,"enabled",lambda p=None: True)
    monkeypatch.setattr(trial_runtime,"_metric_progress_scope",lambda *a,**kw: None)
    monkeypatch.setattr(trial_runtime,"check_job_scope",lambda *a: calls.append("publication"))
    monkeypatch.setattr(scheduler,"_check_context",lambda ctx: SimpleNamespace(started_at=at,scheduled_slot=at))
    monkeypatch.setattr("django.utils.timezone.now",lambda:at+timedelta(seconds=1))
    monkeypatch.setattr(yield_runtime,"run_daily_yield_collection",lambda **kw:calls.append("yield"))
    monkeypatch.setattr(daily_reference_runtime,"run_daily_references",lambda **kw:calls.append("daily"))
    def original(context):
        calls.append("original")
        return {"original":True}
    assert reference_handler(object(),original)(object()) == {"original":True}
    assert calls == ["original","yield","daily","publication"]
    calls.clear()
    monkeypatch.setattr(daily_reference_scope,"enabled",lambda p=None:False)
    reference_handler(object(),original)(object())
    assert calls == ["original","yield","publication"]
