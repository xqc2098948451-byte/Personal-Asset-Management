"""Scheduled report collection publishes the fund's own benchmark comparison."""
from datetime import datetime, timedelta, timezone

import pytest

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

    def __init__(self, at=SLOT + timedelta(seconds=30)):
        self.calls = []
        self.at = at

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
                              self.at)


def test_due_report_slot_archives_and_publishes_three_shares(env, monkeypatch):
    from pam.core.transactions import run_short_write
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
        guard=lambda: run_short_write(lambda: None), write_guard=lambda: None, transport=reader)
    assert result == dict(periods=['2026Q3', '2025Y'], attempted=2, published=3, failed=0)
    assert reader.calls == ['detail', 'document']
    assert (FundReturnAttempt.objects.count(), FundReturnResult.objects.count(),
            FundReturnEvidence.objects.count(), DividendReturnObservation.objects.count()) == (3, 3, 2, 3)
    values = {row['share_code']: row for row in read('2026Q3', at=SLOT + timedelta(minutes=1))}
    assert [values[code]['deviation_pp'] for code in ('009051', '009052', '022925')] == [
        '1.45', '1.42', '1.46']


@pytest.mark.parametrize(('stage', 'reason', 'retry'), [
    ('自基金合同生效起至今', 'REPORT_PERIOD_NOT_COVERED', False),
    ('过去三周', 'REPORT_TABLE_LAYOUT_UNSUPPORTED', True),
])
def test_mixed_report_publishes_siblings_and_retries_technical_gaps(env, monkeypatch, stage, reason, retry):
    from pam.market import dividend_return_collection as collector, dividend_return_scope
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.fund_return_models import FundReturnResult

    complete = full_catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={'009051': complete['parents']['009051']},
        shares={code: row for code, row in complete['shares'].items() if row['parent_code'] == '009051'}))
    now = [SLOT + timedelta(seconds=30)]
    monkeypatch.setattr(collector, 'utc_now', lambda: now[0])
    monkeypatch.setattr(collector, 'selected_periods', lambda slot: ('2026Q3',))
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    parsed = []

    def extract(body):
        parsed.append(body)
        return REPORT.replace('过去三个月10.36%', stage + '10.36%', 1) if len(parsed) == 1 else REPORT

    monkeypatch.setattr(collector, 'extract_report_pdf', extract)
    arguments = dict(parents=('009051',), store=env['store'], guard=lambda: None, write_guard=lambda: None)
    first = run_collection(slot=SLOT, transport=Reader(now[0]), **arguments)
    values = {row['share_code']: row for row in read('2026Q3', at=now[0])}
    assert (first['published'], first['failed']) == (3, int(retry))
    assert values['009051']['reason'] == reason
    assert [values[code]['deviation_pp'] for code in ('009052', '022925')] == ['1.42', '1.46']
    assert FundReturnResult.objects.get(attempt__request_key__startswith='dividend-parse/').status == (
        'FAILED' if retry else 'SUCCEEDED')

    following = SLOT + timedelta(hours=1)
    now[0] = following + timedelta(seconds=30)
    reader = Reader(now[0])
    second = run_collection(slot=following, transport=reader, **arguments)
    assert (second['published'], second['failed']) == (int(retry), 0)
    assert reader.calls == ['detail']
    assert len(parsed) == 1 + int(retry)
    assert DividendReturnObservation.objects.count() == 3 + int(retry)
    assert next(row for row in read('2026Q3', at=now[0]) if row['share_code'] == '009051')['reason'] == (
        None if retry else reason)
