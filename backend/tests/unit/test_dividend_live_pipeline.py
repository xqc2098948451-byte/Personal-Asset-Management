from datetime import date, datetime, timedelta, timezone

import pytest

from pam.jobs.collection_schedule import slots
from pam.market.dividend_live_nav import (catalog, new_codes, resolve_contract,
                                           DividendEIDRequest, exact_navs)
from pam.market.dividend_live_scope import slot_parents, expected_manifest as nav_manifest
from pam.market.dividend_return_scope import expected_manifest as return_manifest
from pam.market.dividend_return_collection import selected_periods
from pam.market.dividend_return_store import make_payload
from pam.market.fund_return_parsers import parse_domestic_report


def test_exact_scope_and_five_daily_nav_checks(trial_collection_calendar):
    assert len(catalog()['parents']) == 67
    assert len(catalog()['shares']) == 149
    assert len(new_codes()) == 147
    assert nav_manifest()['share_codes'] == list(new_codes())
    day = date(2026, 11, 8)
    slots_for_day = slots('dividend-nav', day)
    assert slots_for_day == tuple(datetime(2026, 11, 8, hour, tzinfo=timezone.utc) for hour in range(10, 15))
    shards = [slot_parents(slot) for slot in slots_for_day]
    assert sum(map(len, shards)) == 67 * 5
    assert len({parent for shard in shards for parent in shard}) == 67
    assert max(map(len, shards)) == 67
    assert resolve_contract('009051').metadata['parent_code'] == '009051'
    with pytest.raises(ValueError):
        resolve_contract('020602')
    with pytest.raises(ValueError):
        DividendEIDRequest('detail', '999999')


def test_exact_parent_detail_rejects_share_class_change():
    body = '''<span id="sp_fundCode">009051</span>
    <span id="sp_fundName">易方达中证红利交易型开放式指数证券投资基金发起式联接基金</span>
    <div id="isShowClassification1"><table>
    <tr><td>净值日报易方达中证红利ETF联接A(009051)</td><td><a href="list_net_classification.do?fundCode=009051&amp;classification=2030-1010">更多</a></td></tr>
    <tr><td>估值日期</td><td>单位净值</td><td>累计净值</td></tr>
    <tr><td>2026-11-06</td><td>1.2333</td><td>1.5403</td></tr></table></div>'''.encode()
    # A partial parent page is rejected; no single share can silently pass as
    # complete when the frozen official catalog has A, C and Y classes.
    with pytest.raises(ValueError, match='SHARE_SET_CHANGED'):
        exact_navs('009051', body, observed_on=date(2026, 11, 6))


def shifted_detail():
    from tests.collector.test_dividend_live_collection import detail

    body = detail('007466').decode()
    start = body.rindex('<div', 0, body.index('(022951)'))
    end = body.index('</div>', start) + len('</div>')
    y = body[start:end]
    t = y.replace(catalog()['shares']['022951']['share_name'], '华泰柏瑞红利低波ETF联接T').replace(
        '(022951)', '(032123)').replace('id="isShowClassification', 'id="isShowClassification9')
    return body[:start] + t + y.replace('2030-1050', '2030-1060') + body[end:]


def test_inline_t_only_shifts_admitted_ordinals():
    from pam.market.dividend_data_store import profile_from_detail

    body = shifted_detail().encode()
    day = date(2026, 12, 26)
    profile = profile_from_detail('007466', body, observed_on=day)
    assert profile['unadmitted_share_codes'] == ['032123']
    expected = {'007466', '007467', '022678', '022951'}
    assert {row['code'] for row in profile['shares']} == expected
    assert next(row for row in profile['shares'] if row['code'] == '022951')['classification'] == '2030-1060'
    assert resolve_contract('022951').metadata['classification'] == '2030-1050'
    assert set(exact_navs('007466', body, observed_on=day)) == expected


@pytest.mark.parametrize('old,new', [
    ('2030-1050', '2030-1070'),  # extra share follows Y
    ('2030-1050', '2030-1060'),  # collision
    ('2030-1050', '2030-100'), ('2030-1050', '2030-１０５０'),
    ('2030-1060', '2031-1060'), ('2030-1060', '2030-10600'),
    ('2030-1040', '2030-1070'),  # I and Y reversed
    ('联接Y(', '联接A('),
    *(('联接Y(', f'联接{currency}Y(') for currency in ('美元', '港币', 'USD', 'HKD')),
])
def test_inline_shift_rejects_unexplained_or_unsafe_changes(old, new):
    body = shifted_detail().replace(old, new).encode()
    with pytest.raises(ValueError, match='DIVIDEND_SHARE_IDENTITY_CHANGED'):
        exact_navs('007466', body, observed_on=date(2026, 12, 26))


def test_shift_requires_extra_share_and_never_moves_backwards():
    from tests.collector.test_dividend_live_collection import detail

    original = detail('007466').decode()
    backward = shifted_detail().replace('2030-1050', '2030-1030').replace('2030-1060', '2030-1045')
    for body in (original.replace('2030-1050', '2030-1060'), backward):
        with pytest.raises(ValueError, match='DIVIDEND_SHARE_IDENTITY_CHANGED'):
            exact_navs('007466', body.encode(), observed_on=date(2026, 12, 26))


def test_report_schedule_and_same_report_column_three_deviation(trial_collection_calendar):
    assert return_manifest()['benchmark'] == 'DUAL_DOMESTIC_CNY_TOTAL_RETURN'
    sunday = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)
    scheduled = slots('dividend-returns', sunday.date())
    assert scheduled == tuple(sunday + timedelta(hours=offset) for offset in range(5))
    for slot in scheduled:
        assert selected_periods(slot) == ('2026Q3', '2025Y')
    shares = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                         target_index=row['index_code']) for code, row in catalog()['shares'].items()}
    text = ('009051 009052 022925 易方达中证红利ETF联接2026年第3季度报告 '
            '3.2.1基金份额净值增长率'
            '易方达中证红利ETF联接A 阶段 过去三个月10.36%0.95%8.91%0.96%1.45%-0.01%'
            '易方达中证红利ETF联接C 阶段 过去三个10.33%0.95%8.91%0.96%1.42%-0.01%'
            '易方达中证红利ETF联接Y 阶段 过去三个月10.37%0.95%8.91%0.96%1.46%-0.01%'
            '3.2.2自基金合同生效以来')
    rows = parse_domestic_report('009051', '2026Q3', text, shares=shares, include_benchmark=True)
    assert [row['benchmark_return_pct'] for row in rows] == ['8.91'] * 3
    assert [make_payload(row, '2026-10-27')['deviation_pp'] for row in rows] == ['1.45','1.42','1.46']
