"""Bounded official CN calendar parsing; excerpts retain the live HTML structure."""
from datetime import date, datetime, timezone
import importlib.util
import json

import pytest


AT = datetime(2026, 11, 7, tzinfo=timezone.utc)
CFETS_URL = 'https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html'
SSE_URL = 'https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml'
SGE_URL = 'https://www.sge.com.cn/jjsnotice/10007108'
# Exact relevant paragraphs from the 2026 annual notices fetched 2026-11-07.
CFETS_PARAGRAPHS = [
    '全国银行间债券市场成员：',
    '根据《国务院办公厅关于2026年部分节假日安排的通知》（国办发明电〔2025〕7号），现将2026年全国银行间债券市场节假日期间休市安排通知如下：',
    '一、“元旦”', '1.2026年1月1日至1月3日，休市三天。',
    '2.2026年1月4日（星期日）债券交易、清算和结算业务正常进行。',
    '二、“春节”', '1.2026年2月15日至2月23日，休市九天。',
    '2.2026年2月14日（星期六）、2月28日（星期六）债券交易、清算和结算业务正常进行。',
    '三、“清明节”', '1.2026年4月4日至4月6日，休市三天。',
    '四、“劳动节”', '1.2026年5月1日至5月5日，休市五天。',
    '2.2026年5月9日（星期六）债券交易、清算和结算业务正常进行。',
    '五、“端午节”', '1.2026年6月19日至6月21日，休市三天。',
    '六、“中秋节”', '1.2026年9月25日至9月27日，休市三天。',
    '七、“国庆节”', '1.2026年10月1日至10月7日，休市七天。',
    '2.2026年9月20日（星期日）、10月10日（星期六）债券交易、清算和结算业务正常进行。',
    '银行间债券市场柜台业务节假日在本通知前述条款休市安排的基础上，增加安排2025年12月31日、2026年2月14日、4月3日、4月30日、6月18日、9月24日及9月30日休市。',
]
SSE_PARAGRAPHS = [
    '根据中国证监会有关通知要求，上海证券交易所（以下简称本所）现将2026年部分节假日休市安排通知如下。',
    '（一）元旦：1月1日（星期四）至1月3日（星期六）休市，1月5日（星期一）起照常开市。另外，1月4日（星期日）为周末休市。',
    '（二）春节：2月15日（星期日）至2月23日（星期一）休市，2月24日（星期二）起照常开市。另外，2月14日（星期六）、2月28日（星期六）为周末休市。',
    '（三）清明节：4月4日（星期六）至4月6日（星期一）休市，4月7日（星期二）起照常开市。',
    '（四）劳动节：5月1日（星期五）至5月5日（星期二）休市，5月6日（星期三）起照常开市。另外，5月9日（星期六）为周末休市。',
    '（五）端午节：6月19日（星期五）至6月21日（星期日）休市，6月22日（星期一）起照常开市。',
    '（六）中秋节：9月25日（星期五）至9月27日（星期日）休市，9月28日（星期一）起照常开市。',
    '（七）国庆节：10月1日（星期四）至10月7日（星期三）休市，10月8日（星期四）起照常开市。另外，9月20日（星期日）、10月10日（星期六）为周末休市。',
    '二、有关清算事宜，根据中国证券登记结算有限责任公司的安排进行。',
    '三、有关春节、国庆节测试事宜，本所将另行通知。',
]
SGE_PARAGRAPHS = [
    '按照《国务院办公厅关于2026年部分节假日安排的通知（国办发明电〔2025〕7号）》，结合上海黄金交易所实际情况，就2026年度部分节假日的休市安排公告如下：',
    '一、元旦：1月1日（星期四，元旦）至1月3日（星期六）休市，2025年12月31日（星期三）晚上无夜市交易。1月4日（星期日）照常周末休市，1月5日（星期一）起照常开市。',
    '二、春节：2月15日(星期日，农历腊月二十八)至2月23日（星期一，正月初七）休市。2月14日（星期六）、2月28日（星期六）照常周末休市。2月13日（星期五）晚上无夜市交易。2月24日（星期二）起照常开市。',
    '三、清明节：4月4日（星期六）至4月6日（星期一）休市。4月3日（星期五）晚上无夜市交易。4月7日（星期二）起照常开市。',
    '四、劳动节：5月1日（星期五，劳动节）至5月5日（星期二）休市。5月9日（星期六）照常周末休市。4月30日（星期四）晚上无夜市交易。5月6日（星期三）起照常开市。',
    '五、端午节：6月19日（星期五，端午节）至6月21日（星期日）休市。6月18日（星期四）晚上无夜市交易。6月22日（星期一）起照常开市。',
    '六、中秋节：9月25日（星期五，中秋节）至9月27日（星期日）休市。9月24日（星期四）晚上无夜市交易。9月28日（星期一）起照常开市。',
    '七、国庆节：10月1日（星期四，国庆节）至10月7日（星期三）休市。9月20日（星期日）、10月10日（星期六）照常周末休市。9月30日（星期三）晚上无夜市交易。10月8日（星期四）起照常开市。',
]


def api():
    assert importlib.util.find_spec('pam.market.calendar_cn') is not None, 'CN calendar parser is missing'
    from pam.market import calendar_cn
    return calendar_cn


@pytest.mark.parametrize('reference', ['节假日休市安排公告', '节假日休市安排的通知'])
def test_sge_10007750_new_year_risk_control(reference):
    body = document('sge', '关于做好2027年元旦期间市场风险控制工作的通知', [
        '各会员单位：',
        f'根据交易所{reference}，交易所于2027年1月1日（星期五）至1月3日（星期日）休市，'
        '1月4日（星期一）起照常开市，2026年12月31日（星期四）晚上不进行夜市交易。',
        '一、2026年12月30日收盘清算时起，调整Au（T+D）合约保证金比例。',
        '二、2027年1月4日（星期一）恢复交易后，自第一个未出现单边市的交易日收盘清算时起，'
        'Au（T+D）等合约保证金比例下调为12%；Ag（T+D）合约保证金比例下调为18%。',
    ], '2026-12-30')
    url = 'https://www.sge.com.cn/jjsnotice/10007750'
    row, = api().parse_cn('sge', url, '<html><body>' + body + '</body></html>', date(2027, 1, 1))
    assert row['closed_dates'] == ['2027-01-01', '2027-01-02', '2027-01-03']
    assert row['open_dates'] == ['2027-01-04']
    for bad in ('不休市', '部分合约休市', '连续3天休市'):
        with pytest.raises(ValueError):
            api().parse_cn('sge', url, body.replace('（星期日）休市', bad), date(2027, 1, 1))


def document(source, title, paragraphs, published='2025-12-22'):
    content = ''.join(f'<p>{text}</p>' for text in paragraphs)
    if source == 'chinamoney':
        return f'<div class="article-a-head"><div class="title-heading">{title}</div></div><div class="article-a-toolbar"><span>{published} 16:00</span></div><div class="article-a-content"><div id="ewebeditor_content">{content}</div></div>'
    if source == 'sse':
        return f'<div class="article-infor"><h2>{title}</h2><div class="article_opt"><i>{published}</i></div><div class="allZoom">{content}</div></div>'
    return f'<div class="jzk_newsCenter_meeting"><div class="title"><h1>{title}</h1><p><span><i>时间:</i>{published}</span></p></div><div class="content">{content}</div></div>'


def annual(source):
    title, paragraphs, published = {
        'chinamoney': ('关于2026年全国银行间债券市场节假日休市安排的通知', CFETS_PARAGRAPHS, '2025-12-19'),
        'sse': ('关于上海证券交易所2026年部分节假日休市安排的通知', SSE_PARAGRAPHS, '2025-12-22'),
        'sge': ('关于2026年度部分节假日休市安排的公告', SGE_PARAGRAPHS, '2025-12-22'),
    }[source]
    return document(source, title, paragraphs, published)


def test_cfets_annual_preserves_counter_extras_without_closing_interbank_weekends():
    rows = api().parse_cn('chinamoney', CFETS_URL, annual('chinamoney').encode(), AT)
    rows = {row['calendar_id']: row for row in rows if row['kind'] == 'ANNUAL'}
    assert set(rows) == {'cn_interbank_bond', 'abc_counter_bond'}
    interbank, counter = rows['cn_interbank_bond'], rows['abc_counter_bond']
    assert interbank['open_dates'] == ['2026-01-04', '2026-02-14', '2026-02-28', '2026-05-09', '2026-09-20', '2026-10-10']
    assert counter['open_dates'] == ['2026-01-04', '2026-02-28', '2026-05-09', '2026-09-20', '2026-10-10']
    assert len(interbank['closed_dates']) == 33
    assert set(counter['closed_dates']) - set(interbank['closed_dates']) == {'2026-02-14', '2026-04-03', '2026-04-30', '2026-06-18', '2026-09-24', '2026-09-30'}
    assert (interbank['coverage_start'], interbank['coverage_end'], interbank['complete']) == ('2026-01-01', '2026-12-31', True)
    assert interbank['published_on'] == '2025-12-19'
    assert all(day.startswith('2026-') for day in counter['closed_dates'])


def test_next_year_annual_keeps_explicit_prior_december_counter_exception_as_notice():
    rows = api().parse_cn('chinamoney', CFETS_URL, annual('chinamoney'), date(2025, 12, 22))
    notices = [row for row in rows if row['kind'] == 'NOTICE']
    assert len(notices) == 1
    assert notices[0]['calendar_id'] == 'abc_counter_bond'
    assert notices[0]['year'] == 2025 and notices[0]['closed_dates'] == ['2025-12-31']
    assert notices[0]['complete'] is False and notices[0]['coverage_start'] is None


@pytest.mark.parametrize('source,url,identifier', [('sse', SSE_URL, 'cn_sse'), ('sge', SGE_URL, 'cn_sge')])
def test_exchange_annual_does_not_turn_makeup_weekends_or_cancelled_nights_into_open_dates(source, url, identifier):
    row, = api().parse_cn(source, url, annual(source), AT)
    assert row['calendar_id'] == identifier
    assert row['year'] == 2026 and row['kind'] == 'ANNUAL' and row['complete']
    assert row['early_closes'] == {}
    assert '2026-02-14' in row['closed_dates']
    assert '2026-09-20' in row['closed_dates']
    assert '2026-04-03' not in row['closed_dates']
    assert '2025-12-31' not in row['closed_dates']
    assert set(row) == {'calendar_id', 'year', 'timezone', 'kind', 'published_on', 'complete', 'coverage_start', 'coverage_end', 'closed_dates', 'open_dates', 'early_closes'}


def test_real_sge_temporary_extension_has_exact_dates_without_margin_dates():
    body = document('sge', '上海黄金交易所关于做好2020年春节假期调整工作的通知', [
        '根据《国务院办公厅关于延长2020年春节假期的通知》有关要求，上海黄金交易所调整延长春节休市时间，具体安排如下：',
        '一、2020年1月31日继续休市，即1月24日（星期五）至2月2日（星期日）休市，2月3日（星期一）起照常开市。',
        '二、2020年2月3日（星期一）恢复交易后，自第一个未出现单边市的交易日收盘清算时起，Au（T+D）合约保证金比例恢复为6%。',
    ], '2020-01-28')
    row, = api().parse_cn('sge', 'https://www.sge.com.cn/jjsnotice/5146910', body, date(2020, 1, 28))
    assert row['kind'] == 'NOTICE' and row['complete'] is False
    assert row['coverage_start'] is None and row['coverage_end'] is None
    assert row['closed_dates'] == ['2020-01-24', '2020-01-25', '2020-01-26', '2020-01-27', '2020-01-28', '2020-01-29', '2020-01-30', '2020-01-31', '2020-02-01', '2020-02-02']
    assert row['open_dates'] == ['2020-02-03']


def test_real_risk_control_notice_parses_only_market_holiday_clauses():
    body = document('sge', '关于做好2026年中秋节与国庆节期间市场风险控制工作的通知', [
        '根据假期安排，中秋节我所9月25日（星期五）至9月27日（星期日）休市，9月28日（星期一）照常开市，9月24日（星期四）晚上不进行夜市交易；国庆节我所10月1日（星期四）至10月7日（星期三）休市，10月8日（星期四）照常开市，9月30日（星期三）晚上不进行夜市交易。',
        '自2026年9月28日（星期一）收盘清算时起，Au（T+D）合约的保证金比例从15%调整为18%。',
    ], '2026-09-23')
    row, = api().parse_cn('sge', 'https://www.sge.com.cn/jjsnotice/10007575', body, AT)
    assert len(row['closed_dates']) == 10
    assert row['open_dates'] == ['2026-09-28', '2026-10-08']
    assert '2026-09-24' not in row['closed_dates']


@pytest.mark.parametrize('captured',[date(2026,12,23),date(2027,1,1)])
def test_explicit_cross_year_notice_preserves_both_years_and_future_weekend_opening(captured):
    body = document('sge', '关于2027年元旦休市安排的通知', [
        '上海黄金交易所2026年12月31日至2027年1月3日休市，2027年1月4日起照常开市。',
    ], '2026-12-22')
    rows = api().parse_cn('sge', SGE_URL, body, captured)
    assert [(row['year'], row['closed_dates'], row['open_dates']) for row in rows] == [
        (2026, ['2026-12-31'], []),
        (2027, ['2027-01-01', '2027-01-02', '2027-01-03'], ['2027-01-04']),
    ]


def test_counter_only_temporary_notice_does_not_close_interbank_market():
    body = document('chinamoney', '关于2026年银行间债券市场柜台业务临时休市安排的通知', [
        '银行间债券市场柜台业务2026年11月9日休市，11月10日起正常办理业务。',
    ], '2026-11-07')
    row, = api().parse_cn('chinamoney', CFETS_URL, body, AT)
    assert row['calendar_id'] == 'abc_counter_bond'
    assert row['closed_dates'] == ['2026-11-09']
    assert row['open_dates'] == ['2026-11-10']


def test_contract_only_closure_never_marks_the_whole_sge_closed():
    body = document('sge', '关于做好2026年市场风险控制工作的通知', [
        'Au（T+D）合约2026年11月9日休市，11月10日起照常开市。',
    ], '2026-11-07')
    with pytest.raises(ValueError): api().parse_cn('sge', SGE_URL, body, AT)


def test_actual_lending_market_listing_title_is_outside_the_bond_calendar_scope():
    payload={'head':{'rep_code':'200'},'records':[
        {'title':'关于2026年全国银行间拆借市场节假日休市安排的通知',
         'draftPath':'/chinese/rdgz/20251219/3254577.html'},
        {'title':'关于2026年全国银行间债券市场节假日休市安排的通知',
         'draftPath':'/chinese/rdgz/20251219/3254572.html'}]}
    rows=api().discover_cn('chinamoney','https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents',
        json.dumps(payload).encode(),AT)
    assert [row['url']for row in rows]==[CFETS_URL]


def test_explicit_lending_only_dates_never_close_either_bond_market():
    body=document('chinamoney','关于2026年全国银行间拆借市场节假日休市安排的通知',[
        '全国银行间拆借市场成员：','全国银行间拆借市场2026年11月9日休市，11月10日起照常开市。'],
        '2026-11-07')
    assert api().parse_cn('chinamoney',CFETS_URL,body,AT)==[]
    assert api().is_irrelevant_cn_notice('chinamoney',CFETS_URL,body,AT)


def test_lending_title_that_also_names_bonds_is_retained_for_interpretation():
    payload={'head':{'rep_code':'200'},'records':[{
        'title':'关于2026年全国银行间拆借市场及债券市场临时休市安排的通知',
        'draftPath':'/chinese/rdgz/20251219/3254577.html'}]}
    rows=api().discover_cn('chinamoney','https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents',
        json.dumps(payload).encode(),AT)
    assert len(rows)==1 and rows[0]['kind']=='NOTICE'


@pytest.mark.parametrize('extra',['本币市场','银行间债券市场','柜台业务'])
def test_lending_title_with_a_managed_scope_in_the_body_is_not_silently_ignored(extra):
    body=document('chinamoney','关于2026年全国银行间拆借市场节假日休市安排的通知',[
        '全国银行间拆借市场2026年11月9日休市。',f'{extra}2026年11月10日休市。'],'2026-11-07')
    assert not api().is_irrelevant_cn_notice('chinamoney',CFETS_URL,body,AT)
    with pytest.raises(ValueError):api().parse_cn('chinamoney',CFETS_URL,body,AT)


@pytest.mark.parametrize('name,slug,closed,opened,published',[
    ('spring','20260205_10808618',list(range(15,24)),['2026-02-24'],'2026-02-05'),
    ('qingming','20260331_10813622',list(range(4,7)),['2026-04-07'],'2026-03-31'),
    ('labor','20260423_10816345',list(range(1,6)),['2026-05-06'],'2026-04-23'),
    ('dragon','20260611_10821419',list(range(19,22)),['2026-06-22'],'2026-06-11'),
    ('mid-autumn-national','20260915_10832273',None,['2026-09-28','2026-10-08'],'2026-09-17'),
])
def test_real_sse_notices_do_not_treat_the_closure_section_heading_as_a_dated_event(name,slug,closed,opened,published):
    from pathlib import Path
    body=(Path(__file__).parents[1]/'fixtures/calendars'/f'sse-2026-{name}.shtml').read_bytes()
    url=f'https://www.sse.com.cn/disclosure/announcement/general/c/c_{slug}.shtml'
    row,=api().parse_cn('sse',url,body,AT)
    assert row['kind']=='NOTICE'and row['calendar_id']=='cn_sse'and row['published_on']==published
    assert row['open_dates']==opened and row['complete']is False
    month={'spring':2,'qingming':4,'labor':5,'dragon':6}.get(name)
    expected={f'2026-{month:02}-{day:02}'for day in closed}if month else {
        *[f'2026-09-{day:02}'for day in range(25,28)],*[f'2026-10-{day:02}'for day in range(1,8)]}
    extras={'spring':['2026-02-14','2026-02-28'],'labor':['2026-05-09'],
        'mid-autumn-national':['2026-09-20','2026-10-10']}.get(name,[])
    assert set(row['closed_dates'])==expected|set(extras)


@pytest.mark.parametrize('paragraph',[
    '一、休市安排：2026年11月9日不休市。',
    '一、休市安排：个别产品2026年11月9日休市。',
    '一、休市安排：休市三天。',
])
def test_closure_heading_does_not_relax_negative_product_or_undated_rejections(paragraph):
    body=document('sse','关于2026年临时休市安排的公告',[paragraph],'2026-11-07')
    with pytest.raises(ValueError):api().parse_cn('sse',SSE_URL,body,AT)


def test_explicit_market_reopening_can_be_a_standalone_notice():
    body = document('sge', '关于2026年恢复交易安排的通知', [
        '上海黄金交易所2026年11月10日起恢复交易。',
    ], '2026-11-07')
    row, = api().parse_cn('sge', SGE_URL, body, AT)
    assert row['closed_dates'] == [] and row['open_dates'] == ['2026-11-10']


@pytest.mark.parametrize('closure',['停市','暂停交易'])
def test_dated_closure_and_reopening_cannot_publish_only_the_reopen(closure):
    body=document('sse','关于2026年临时停市安排的公告',[
        f'上海证券交易所2026年11月9日{closure}，11月10日起恢复交易。'],'2026-11-07')
    row,=api().parse_cn('sse',SSE_URL,body,AT)
    assert row['closed_dates']==['2026-11-09']and row['open_dates']==['2026-11-10']


def test_explicit_start_through_end_range_keeps_every_intermediate_closed_day():
    body=document('sse','关于2026年临时停市安排的公告',[
        '上海证券交易所自2026年11月9日起至11月12日止暂停交易，11月13日起照常开市。'],'2026-11-07')
    row,=api().parse_cn('sse',SSE_URL,body,AT)
    assert row['closed_dates']==['2026-11-09','2026-11-10','2026-11-11','2026-11-12']


def test_reopening_after_clause_in_margin_rule_is_not_market_reopening():
    body = document('sge', '关于做好2026年市场风险控制工作的通知', [
        '2026年11月10日恢复交易后，自第一个未出现单边市的交易日收盘清算时起，合约保证金比例恢复为6%。',
    ], '2026-11-07')
    assert api().parse_cn('sge', SGE_URL, body, AT) == []


@pytest.mark.parametrize('phrase', ['延长春节休市至2026年2月24日', '春节休市时间延长至2026年2月24日', '春节休市安排延期至2026年2月24日'])
def test_end_only_extension_word_order_cannot_publish_only_the_reopen(phrase):
    body = document('sge', '关于2026年春节假期调整的通知', [phrase + '，2月25日起照常开市。'], '2026-02-20')
    with pytest.raises(ValueError, match='starting date'):
        api().parse_cn('sge', SGE_URL, body, AT)


def test_cfets_listing_schema_failure_is_a_closed_parse_error():
    with pytest.raises(ValueError):
        api().discover_cn('chinamoney', CFETS_URL, '{"head":null,"records":[]}', AT)


def test_cfets_foreign_only_notice_is_not_a_bond_candidate_or_calendar():
    title = '关于2026年银行间外汇市场休市安排的通知'
    body = document('chinamoney', title, ['银行间外汇市场2026年11月9日休市，11月10日起恢复交易。'], '2026-11-07')
    with pytest.raises(ValueError): api().parse_cn('chinamoney', CFETS_URL, body, AT)
    listing = f'<a href="{CFETS_URL}">{title}</a>'
    assert api().discover_cn('chinamoney', CFETS_URL, listing, AT) == []


def test_cfets_foreign_exchange_section_is_not_a_bond_market_closure():
    body = document('chinamoney', '关于调整2026年银行间本外币市场休市安排的通知', [
        '一、银行间本币市场',
        '银行间本币市场2026年11月9日至11月10日休市，11月11日起恢复交易。',
        '二、银行间外汇市场',
        '银行间外汇市场2026年11月12日休市，11月13日起恢复交易。',
    ], '2026-11-07')
    rows = api().parse_cn('chinamoney', CFETS_URL, body, AT)
    assert len(rows) == 2
    assert all(row['closed_dates'] == ['2026-11-09', '2026-11-10'] for row in rows)


@pytest.mark.parametrize('mutation', ['truncate', 'missing_range', 'preset', 'future', 'bad_date', 'duplicate_holiday'])
def test_missing_or_provisional_annual_data_never_becomes_complete(mutation):
    body = annual('sse')
    if mutation == 'truncate': body = body.replace(SSE_PARAGRAPHS[3], '')
    if mutation == 'missing_range': body = body.replace(SSE_PARAGRAPHS[3], '（三）清明节：休市安排待定。')
    if mutation == 'preset': body = body.replace('部分节假日休市安排', '2027年预设节假日')
    if mutation == 'future': body = body.replace('2026', '2028')
    if mutation == 'bad_date': body = body.replace('2月23日', '2月30日')
    if mutation == 'duplicate_holiday': body = body.replace('（三）清明节', '（三）春节')
    with pytest.raises(ValueError): api().parse_cn('sse', SSE_URL, body, AT)


def test_unrecognized_market_scope_and_end_only_extensions_are_rejected():
    for text in ['Au（T+D）合约2026年11月9日暂停交易。', '延长2026年春节休市至2月24日，2月25日起正常开市。']:
        body = document('sge', '关于调整交易安排的通知', [text], '2026-02-20')
        with pytest.raises(ValueError): api().parse_cn('sge', SGE_URL, body, AT)


def test_discovery_uses_official_cfets_json_links_and_ignores_presets_and_offsite():
    body = json.dumps({'head': {'rep_code': '200'}, 'data': {'total': 3, 'pageTotalSize': 1}, 'records': [
        {'title': '关于本币交易系统2027年预设节假日的说明', 'draftPath': '/chinese/bbjjr/20251219/3254570.html', 'releaseDate': '2025-12-19'},
        {'title': '关于2026年全国银行间债券市场节假日休市安排的通知', 'draftPath': '/chinese/rdgz/20251219/3254572.html', 'releaseDate': '2025-12-19'},
        {'title': '关于调整银行间本外币市场2026年春节假期休市安排的通知', 'url': 'https://evil.invalid/notices/1', 'releaseDate': '2026-01-28'},
    ]})
    assert api().discover_cn('chinamoney', 'https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents', body, AT) == [{'url': CFETS_URL, 'kind': 'ANNUAL'}]


def test_discovery_catches_risk_and_holiday_adjustment_titles_without_selecting_fund_suspensions():
    body = '<a class="title" href="/jjsnotice/10007575"><span class="txt">关于做好2026年中秋节与国庆节期间市场风险控制工作的通知</span><span class="fr">26-09-23</span></a><a href="/jjsnotice/5146910">上海黄金交易所关于做好2020年春节假期调整工作的通知</a><a href="/jjsnotice/10007148">关于易方达黄金交易型开放式证券投资基金调整黄金现货合约申购赎回对价、最小申购赎回单位及暂停申购赎回业务的通知</a>'
    assert api().discover_cn('sge', 'https://www.sge.com.cn/jjsnotice', body, AT) == [{'url': 'https://www.sge.com.cn/jjsnotice/10007575', 'kind': 'NOTICE'}]


def test_sge_annual_listing_text_date_does_not_downgrade_annual_kind():
    body = '<a class="title fs14 clear" href="/jjsnotice/10007108"><i></i><span class="txt fl">关于2026年度部分节假日休市安排的公告</span><span class="fr">25-12-22</span></a>'
    assert api().discover_cn('sge', 'https://www.sge.com.cn/jjsnotice', body, AT) == [{'url': SGE_URL, 'kind': 'ANNUAL'}]


@pytest.mark.parametrize('source,url,title,paragraph,published', [
    ('chinamoney', 'https://www.chinamoney.com.cn/chinese/rdgz/20200128/1521870.html', '关于调整银行间本外币市场2020年春节假期休市安排的通知', '（一）银行间本币市场（含债券通、银行间债券市场柜台业务）延长春节假期休市至2020年2月2日，2月3日起恢复交易和清算结算。', '2020-01-28'),
    ('sse', 'https://www.sse.com.cn/disclosure/announcement/general/c/c_20200127_4991582.shtml', '关于调整2020年春节休市相关安排的公告', '一、延长2020年春节休市至2月2日（星期日），2月3日（星期一）正常开市。', '2020-01-27'),
])
def test_real_end_only_extension_is_rejected_atomically_even_with_explicit_reopen(source, url, title, paragraph, published):
    with pytest.raises(ValueError, match='starting date'):
        api().parse_cn(source, url, document(source, title, [paragraph], published), date(2020, 1, 28))


def test_domain_path_bounds_and_oversized_input_are_rejected():
    for url in ['https://www.sge.com.cn.evil.invalid/jjsnotice/10007108', 'https://www.sge.com.cn/jjsnotice/../other/10007108']:
        with pytest.raises(ValueError): api().parse_cn('sge', url, annual('sge'), AT)
    with pytest.raises(ValueError): api().discover_cn('sge', SGE_URL, ' ' * 2_000_001, AT)
