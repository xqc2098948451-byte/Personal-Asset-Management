"""Scheduled report collection publishes the fund's own benchmark comparison."""
from datetime import datetime, timedelta, timezone

from pam.market.dividend_live_nav import catalog as full_catalog
from pam.market.dividend_return_collection import run_collection
from pam.market.dividend_return_store import read
from pam.market.http import PublicResponse
from tests.collector.test_retention_foundation import env, market_template


SLOT = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)
REPORT = ('009051 009052 022925 易方达中证红利ETF联接2026年第3季度报告 '
          '3.2.1基金份额净值增长率'
          '易方达中证红利ETF联接A 阶段 过去三个月10.36%0.95%8.91%0.96%1.45%-0.01%'
          '易方达中证红利ETF联接C 阶段 过去三个月10.33%0.95%8.91%0.96%1.42%-0.01%'
          '易方达中证红利ETF联接Y 阶段 过去三个月10.37%0.95%8.91%0.96%1.46%-0.01%'
          '3.2.2自基金合同生效以来')


class Reader:
    blocked = False

    def __init__(self):
        self.calls = []

    def get(self, request, *, guard):
        guard()
        self.calls.append(request.kind)
        if request.kind == 'detail':
            body = ('<tr><td>2026-10-27</td><td><a href="'
                    'instance_show_pdf_id.do?instanceid=1608323">'
                    '易方达中证红利ETF联接2026年第3季度报告</a></td></tr>').encode()
        else:
            body = b'%PDF-1.4 bounded report fixture'
        return PublicResponse(body, {'content-type': 'text/html' if request.kind == 'detail'
                                     else 'application/pdf'},
                              request.url.replace('https://', 'http://', 1),
                              SLOT + timedelta(seconds=30))


def test_due_report_slot_archives_and_publishes_three_shares(env, monkeypatch):
    from pam.jobs import calendar_collection_policy
    from pam.market import dividend_return_collection as collector
    from pam.market import dividend_return_scope
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence
    from pam.market.dividend_return_models import DividendReturnObservation

    # The forward report policy checks catalogues on Sunday independently of
    # the fund subscription calendar. Legacy scheduling remains unchanged.
    monkeypatch.setattr(calendar_collection_policy, '_value', None)
    calendar_collection_policy.install_policy(calendar_collection_policy.expected_manifest(
        '2026-11-08T00:00:00+00:00'))
    complete = full_catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={'009051': complete['parents']['009051']},
        shares={code: row for code, row in complete['shares'].items()
                if row['parent_code'] == '009051'}))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    monkeypatch.setattr(collector, 'extract_report_pdf', lambda body: REPORT)
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    reader = Reader()
    result = run_collection(slot=SLOT, parents=('009051',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    assert result == dict(periods=['2026Q3', '2025Y'], attempted=2, published=3, failed=0)
    assert reader.calls == ['detail', 'document']
    assert (FundReturnAttempt.objects.count(), FundReturnResult.objects.count(),
            FundReturnEvidence.objects.count(), DividendReturnObservation.objects.count()) == (3, 3, 2, 3)
    values = {row['share_code']: row for row in read('2026Q3', at=SLOT + timedelta(minutes=1))}
    assert [values[code]['deviation_pp'] for code in ('009051', '009052', '022925')] == [
        '1.45', '1.42', '1.46']
