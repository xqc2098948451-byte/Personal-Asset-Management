from datetime import datetime,timedelta,timezone
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize(('vendor', 'in_atomic_block', 'expected'), [
    ('postgresql', False, ['read']),
    ('postgresql', True, ['fence']),
    ('sqlite', False, ['write', 'fence']),
])
def test_collection_fence_uses_read_only_postgresql_preflight(monkeypatch, vendor, in_atomic_block, expected):
    from pam.jobs.calculation_closure import _fenced_context

    calls = []
    monkeypatch.setattr('django.db.connection', SimpleNamespace(vendor=vendor, in_atomic_block=in_atomic_block))
    monkeypatch.setattr('pam.jobs.scheduler.check_context_readonly', lambda context: calls.append('read'))
    monkeypatch.setattr('pam.jobs.scheduler._check_context', lambda context: calls.append('fence'))

    def write(operation):
        calls.append('write')
        return operation()

    monkeypatch.setattr('pam.core.transactions.run_short_write', write)
    _fenced_context(object())
    assert calls == expected


def test_fee_extension_is_after_source02_and_under_original_lease_window(monkeypatch):
    from pam.market import fund_fee_scope,fund_fee_runtime,calculation_closure_scope
    from pam.jobs import trial_runtime,scheduler,calculation_closure
    calls=[];at=datetime(2026,11,6,1,tzinfo=timezone.utc)
    monkeypatch.setattr(fund_fee_scope,'enabled',lambda p=None:True)
    monkeypatch.setattr(fund_fee_scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(calculation_closure_scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(trial_runtime,'_metric_progress_scope',lambda *a,**kw:calls.append('scope'))
    monkeypatch.setattr(trial_runtime,'check_job_scope',lambda *a:calls.append('publication'))
    monkeypatch.setattr(scheduler,'_check_context',lambda ctx:SimpleNamespace(started_at=at,scheduled_slot=at))
    monkeypatch.setattr(calculation_closure,'_fenced_context',lambda ctx:SimpleNamespace(started_at=at,scheduled_slot=at))
    monkeypatch.setattr('django.utils.timezone.now',lambda:at+timedelta(seconds=1))
    def collect(**kw):
        kw['guard']();kw['write_guard']();calls.append('fees')
    monkeypatch.setattr(fund_fee_runtime,'run_fund_fees',collect)
    def original(context):calls.append('source02');return 'original-result'
    assert calculation_closure.fee_handler(object(),original)(object())=='original-result'
    assert calls[0]=='source02' and calls[-2:]==['fees','publication']
