from datetime import timedelta

import pytest

from pam.jobs.models import SystemSetting
from pam.market import disclosure_reuse, fund_return_collection as collector, fund_return_scope as scope
from pam.market.fund_return_models import FundReturnAttempt
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_fund_return_collection import SUNDAY


def test_wave3_budget_rotates_before_failed_parents(env, monkeypatch):
    monkeypatch.setattr(scope, '_value', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.KEY, version=1, value=scope.expected_manifest())
    parents = {str(100000+i): {'fund_id': str(100000+i)} for i in range(130)}
    shares = {code: {'parent_code': code} for code in parents}
    monkeypatch.setattr(collector, 'share_scope', lambda: shares)
    monkeypatch.setattr(collector, 'catalog_data', lambda: {'parents': parents})
    monkeypatch.setattr(collector, 'target_periods', lambda _: ['2025Y'])
    monkeypatch.setattr(collector, 'report_check_due', lambda *a, **kw: True)
    monkeypatch.setattr(disclosure_reuse, 'slot_detail', lambda *a, fetch, **kw: fetch())
    calls = []

    def wire(url, guard):
        calls.append(url.split('fundId=')[-1])
        if len(calls) > 128:
            raise RuntimeError('next slot observed')
        raise ValueError('FUND_RETURN_NETWORK')

    monkeypatch.setattr(collector, 'public_fetch', wire)

    def run(slot):
        monkeypatch.setattr(collector, 'utc_now', lambda: slot)
        collector.run_fund_return_collection(at=slot, slot_at=slot, store=env['store'],
                                             guard=lambda: None, write_guard=lambda: None)

    with pytest.raises(ValueError, match='FUND_RETURN_REQUEST_BUDGET'):
        run(SUNDAY)
    assert calls == list(parents)[:128]
    assert FundReturnAttempt.objects.filter(slot_at=SUNDAY).count() == 128
    with pytest.raises(RuntimeError, match='next slot observed'):
        run(SUNDAY + timedelta(days=7))
    assert calls[-1] == '100128'


def test_wave3_missing_and_interrupted_precede_verified(env, monkeypatch):
    from pam.market.fund_return_store import accept_input, archive_evidence

    codes = ['000834', '007721', '017641']
    monkeypatch.setattr(collector, 'share_scope', lambda: {c: {'parent_code': c} for c in codes})
    evidence = archive_evidence(body=b'report', store=env['store'], write_guard=lambda: None,
        url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123',
        captured_at=SUNDAY)
    for code in codes[:2]:
        accept_input('DOMESTIC', code, '2026Q3', dict(nav_return_pct='0', publication_date='2026-10-26'),
                     evidence, observed_at=SUNDAY)
    next_slot = SUNDAY + timedelta(days=7)
    order = collector._parent_order(['2026Q3'], next_slot, next_slot)
    assert [parent for parent, url in order] == ['017641', '000834', '007721']
    FundReturnAttempt.objects.create(request_key=collector._wire_key(dict(order)['007721']),
                                     slot_at=SUNDAY, claimed_at=SUNDAY)
    assert [p for p, url in collector._parent_order(['2026Q3'], next_slot, next_slot)] == [
        '017641', '007721', '000834']
