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


def test_due_report_slot_archives_and_publishes_three_shares(env, monkeypatch, trial_collection_calendar):
    from pam.core.transactions import run_short_write
    from pam.market import dividend_return_collection as collector
    from pam.market import dividend_return_scope
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence
    from pam.market.dividend_return_models import DividendReturnObservation

    complete = full_catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={'009051': complete['parents']['009051']},
        shares={code: row for code, row in complete['shares'].items()
                if row['parent_code'] == '009051'}))
    clock = [SLOT + timedelta(seconds=30)]
    monkeypatch.setattr(collector, 'utc_now', lambda: clock[0])

    def extract(body):
        clock[0] = SLOT + timedelta(minutes=16)
        return REPORT

    monkeypatch.setattr(collector, 'extract_report_pdf', extract)
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    reader = Reader()
    result = run_collection(slot=SLOT, parents=('009051',), store=env['store'],
        guard=lambda: run_short_write(lambda: None), write_guard=lambda: None, transport=reader)
    assert result == dict(periods=['2026Q3', '2025Y'], attempted=2, published=3, failed=0)
    assert reader.calls == ['detail', 'document']
    assert (FundReturnAttempt.objects.count(), FundReturnResult.objects.count(),
            FundReturnEvidence.objects.count(), DividendReturnObservation.objects.count()) == (3, 3, 2, 3)
    values = {row['share_code']: row for row in read('2026Q3', at=clock[0])}
    assert [values[code]['deviation_pp'] for code in ('009051', '009052', '022925')] == [
        '1.45', '1.42', '1.46']


@pytest.mark.parametrize('newer_report', [False, True])
def test_due_report_replays_archived_catalogue_and_pdf_without_network(env, monkeypatch, newer_report):
    from pam.market import dividend_return_collection as collector, dividend_return_scope
    from pam.market.dividend_live_nav import DividendEIDRequest
    from pam.market.dividend_return_store import publish
    from pam.market.fund_return_store import archive_evidence

    class BlockedReader:
        blocked = True

    scope = full_catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={'009051': scope['parents']['009051']},
        shares={code: row for code, row in scope['shares'].items() if row['parent_code'] == '009051'}))
    clock = SLOT + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: clock)
    monkeypatch.setattr(collector, 'selected_periods', lambda slot: ('2026Q3',))
    monkeypatch.setattr(collector, 'extract_report_pdf', lambda body: REPORT)
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    for request in (DividendEIDRequest('detail', '009051'), DividendEIDRequest('document', '009051', offset=1608323)):
        response = Reader().get(request, guard=lambda: None)
        archive_evidence(body=response.body, url=response.url, captured_at=SLOT - timedelta(days=1),
            store=env['store'], write_guard=lambda: None)
    if newer_report:
        evidence = archive_evidence(body=b'%PDF-1.4 corrected',
            url=DividendEIDRequest('document', '009051', offset=1608324).url.replace('https://', 'http://', 1),
            captured_at=SLOT - timedelta(minutes=1), store=env['store'], write_guard=lambda: None)
        publish(dict(share_code='009051', parent_code='009051', share_class='A', currency='CNY', index='000922',
            period='2026Q3', status='AVAILABLE', nav_return_pct='10.40', benchmark_return_pct='8.91', reason=None),
            '2026-10-27', evidence, observed_at=SLOT)
    totals = run_collection(slot=SLOT, parents=('009051',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=BlockedReader())
    if newer_report:
        assert totals['published'] == 0
        assert next(row for row in read('2026Q3', at=clock) if row['share_code'] == '009051')['nav_return_pct'] == '10.40'
        return
    assert totals == dict(periods=['2026Q3'], attempted=0, published=3, failed=0)
    assert [row['share_code'] for row in read('2026Q3', at=clock) if row['status'] == 'AVAILABLE'] == [
        '009051', '009052', '022925']


def test_archive_replay_records_verified_partial_year_and_preserves_legacy_restore(env, monkeypatch):
    from pam.backup.dividend_returns import validate_originals
    from pam.market import dividend_return_collection as collector, dividend_return_scope, fund_return_parsers
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.dividend_return_store import publish
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from pam.market.fund_return_store import archive_evidence

    class NoNetwork:
        blocked = True

    parent, period, published = '024630', '2025Y', '2026-03-30'
    scope = full_catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={parent: scope['parents'][parent]},
        shares={code: r for code,r in scope['shares'].items() if r['parent_code']==parent}))
    text = ('024630 024631 红利基金2025年年度报告 本报告期自2025年07月21日起至2025年12月31日止。'
            '3.2.1基金份额净值增长率 A 阶段 过去三个月2.30%0.55%2.37%0.55%-0.07%0.00%'
            'C 阶段 过去三个月2.15%0.55%2.37%0.55%-0.22%0.00%3.2.2累计净值')
    captured, now = SLOT-timedelta(days=1), SLOT+timedelta(seconds=40)
    monkeypatch.setattr(collector, 'selected_periods', lambda slot: (period,))
    monkeypatch.setattr(collector, 'utc_now', lambda: now)
    monkeypatch.setattr(collector, 'extract_report_pdf', lambda body: text)
    monkeypatch.setattr(fund_return_parsers, 'extract_report_pdf', lambda body: text)
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    detail = collector.DividendEIDRequest('detail', parent).url.replace('https://','http://',1)
    doc = collector.DividendEIDRequest('document', parent, offset=1460824).url.replace('https://','http://',1)
    html = f'<tr><td>{published}</td><td><a href="{doc}">红利基金2025年度报告</a></td></tr>'.encode()
    archive_evidence(body=html,url=detail,captured_at=captured,store=env['store'],write_guard=lambda:None)
    original = archive_evidence(body=b'%PDF-1.4 partial year',url=doc,captured_at=captured,
                                store=env['store'],write_guard=lambda:None)
    publish(dict(share_code='024631', parent_code=parent, share_class='C',currency='CNY',
        index='H30269', period=period,status='PENDING',nav_return_pct=None,benchmark_return_pct=None,
        reason='REPORT_TABLE_LAYOUT_UNSUPPORTED'), published, original, observed_at=SLOT)

    values = dict(parents=(parent,),store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=NoNetwork())
    assert run_collection(slot=SLOT, **values)==dict(periods=[period],attempted=0,published=2,failed=0)
    assert FundReturnResult.objects.get().status=='SUCCEEDED'
    now += timedelta(hours=1)
    assert run_collection(slot=SLOT+timedelta(hours=1), **values)['published']==0
    assert FundReturnAttempt.objects.count()==1
    rows={row.pk:row for row in DividendReturnObservation.objects.all()}
    validate_originals({'market_dividendreturnobservation':rows},env['store'].read)
    assert {r['reason'] for r in read(period,at=now) if r['parent_code']==parent}=={'REPORT_PERIOD_NOT_COVERED'}


def test_backup_accepts_only_historical_results_reproducible_by_historical_parser(monkeypatch):
    from hashlib import sha256
    from types import SimpleNamespace
    from pam.backup.dividend_returns import validate_originals
    from pam.backup.restore import RestoreInvalid
    from pam.market import fund_return_parsers
    from pam.market.dividend_return_store import make_payload

    parent, period, published = '024630', '2025Y', '2026-03-30'
    shares = {code: dict(parent_code=r['parent_code'], share_class=r['share_class'], target_index=r['index_code'])
              for code,r in full_catalog()['shares'].items() if r['parent_code']==parent}
    intro = '024630 024631 红利基金2025年年度报告 本报告期自2025年07月21日起至2025年12月31日止。'
    annual = ('3.2.1基金份额净值增长率 A 阶段 过去一年 2.30%0.55%2.37%0.55%-0.07%0.00%'
              '3.2.2累计净值')
    body=b'%PDF-1.4 annual'
    evidence=SimpleNamespace(body_id=sha256(body).hexdigest())
    monkeypatch.setattr(fund_return_parsers, 'extract_report_pdf', lambda body: intro+annual)
    historical = fund_return_parsers.parse_domestic_report(
        parent, period, intro+annual, shares=shares, include_benchmark=True)[0]
    assert historical['status']=='AVAILABLE'
    row=SimpleNamespace(share_code=parent,period=period,evidence=evidence,payload=make_payload(historical,published))
    rows={'market_dividendreturnobservation':{1:row}}
    validate_originals(rows, lambda digest: body)

    no_readable_table = intro+annual.replace('过去一年', '自基金合同生 效数据表')
    new = fund_return_parsers.parse_domestic_report(parent, period, no_readable_table,
        shares=shares, include_benchmark=True, verify_annual_coverage=True)[0]
    row.payload=make_payload(new,published)
    monkeypatch.setattr(fund_return_parsers, 'extract_report_pdf', lambda body: no_readable_table)
    validate_originals(rows, lambda digest: body)
    row.payload['reason']='FULL_PERIOD_RETURN_MISSING'
    with pytest.raises(RestoreInvalid, match='Dividend report performance original differs'):
        validate_originals(rows, lambda digest: body)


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
