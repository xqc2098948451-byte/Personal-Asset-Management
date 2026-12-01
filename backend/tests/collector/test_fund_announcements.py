from datetime import date
import importlib

import pytest


def parse(parent, title, text, *, day='2026-10-21', instance_id='123456', observed_on=date(2026, 11, 2), **kwargs):
    return importlib.import_module('pam.market.fund_announcements').parse_announcement(
        parent, title=title, text=text, source_date=day, instance_id=instance_id,
        body_sha256='a'*64, observed_on=observed_on, **kwargs)


WJ = '''公告送出日期：2026年10月21日 基金主代码019441
下属分级基金的交易代码019441 019442
限制申购金额（单位：人民币元）5
本公司决定自2026年10月21日起，A类份额和C类份额代销渠道单日单个基金账户单笔或多笔申购
（含定期定额投资）累计金额限制调整为5元（不含5元）（A类、C类份额不合并计算）；
直销渠道单日单个基金账户单笔或多笔申购（含定期定额投资）累计金额限制仍为100元
（不含100元）（A类、C类份额不合并计算）。'''


DACHENG = '''公告送出日期：2026年11月27日 基金主代码000834
调整大额申购起始日 2026年11月30日
限制申购金额 50.00
下属基金份额 000834 008971 50.00
2026年11月30日起，投资人通过本公司直销渠道（包含大成基金APP、官网、微信公众号和直销柜台等）申购本基金A类或C类份额单日单个基金账户的申购及定期定额投资累计金额应不超过50元人民币，各类基金份额的申请金额单独计算。
2026年11月30日起，投资人通过各代销机构申购本基金A类或C类份额单日单个基金账户的申购及定期定额投资累计金额应不超过5元人民币，各类基金份额的申请金额单独计算。'''


def parse_dacheng(text, **kwargs):
    return parse('000834', '大成纳斯达克100指数基金调整大额申购（含定期定额投资）业务的公告', text,
                 day='2026-11-27', instance_id='1626195', observed_on=date(2026, 11, 27), **kwargs)


def test_dacheng_purchase_caps_follow_channel_and_share_specific_clauses():
    from pam.market.fund_announcements import DUAL_CHANNEL_PARSER_VERSION

    result = parse_dacheng(DACHENG, parser_version=DUAL_CHANNEL_PARSER_VERSION)
    assert result['parse_status'] == 'PARSED'
    assert len(result['events']) == 4
    assert {(e['share_code'], e['channel']): e['limit'] for e in result['events']} == {
        (code, channel): amount for code in ('000834', '008971')
        for channel, amount in (('MANAGER_OWN_DIRECT', '50'), ('OTHER', '5'))
    }
    for event in result['events']:
        assert event['status'] == 'LIMITED' and event['effective_date'] == '2026-11-30'
        assert event['threshold_inclusive'] is True and event['aggregation_codes'] == [event['share_code']]


def test_dacheng_legacy_parser_replays_pending_payload():
    result = parse_dacheng(DACHENG)
    assert result['parser_version'] == 'EID_PURCHASE_BODY_CNY_V3' and result['parse_status'] == 'PENDING'
    assert {event['share_code'] for event in result['events']} == {'000834', '008971'}
    for event in result['events']:
        assert (event['status'], event['effective_date'], event['channel']) == ('UNKNOWN', '2026-11-27', 'ALL_CHANNELS')


@pytest.mark.parametrize(('original', 'replacement'), [
    ('各代销机构', '部分代销机构'),
    ('各代销机构申购本基金A类或C类', '各代销机构申购本基金C类'),
    ('调整大额申购起始日 2026年11月30日', '调整大额申购起始日 2026年11月29日'),
    ('各代销机构申购本基金A类或C类份额单日', '各代销机构申购本基金A类或C类份额单笔'),
])
def test_dacheng_does_not_infer_a_dual_channel_cap_from_an_ambiguous_notice(original, replacement):
    from pam.market.fund_announcements import DUAL_CHANNEL_PARSER_VERSION

    result = parse_dacheng(DACHENG.replace(original, replacement), parser_version=DUAL_CHANNEL_PARSER_VERSION)
    assert result['parse_status'] == 'PENDING'
    assert all(e['status'] == 'UNKNOWN' for e in result['events'])


def test_direct_limit_is_taken_from_body_channel_not_first_table_amount():
    result = parse('019441', '调整大额申购（含定期定额投资）业务金额限制的公告', WJ)
    assert result['parse_status'] == 'PARSED'
    events = result['events']
    assert {e['share_code'] for e in events} == {'019441', '019442'}
    for event in events:
        assert event['status'] == 'LIMITED' and event['limit'] == '100'
        assert event['channel'] == 'MANAGER_OWN_DIRECT'
        assert event['scope'] == 'DAILY_SINGLE_ACCOUNT_AGGREGATE'
        assert event['aggregation_codes'] == [event['share_code']]
        assert event['threshold_inclusive'] is False


def test_explicit_suspension_only_publishes_cny_codes_from_mixed_currency_document():
    result = parse('040046', '暂停申购及定期定额投资的公告',
        '公告送出日期2026年10月20日 基金主代码040046 下属分级交易代码040046 040047 014978 040048 '
        '本基金自2026年10月21日起暂停申购及定期定额投资业务。恢复日期本公司将另行公告。', day='2026-10-20')
    assert result['parse_status'] == 'PARSED'
    assert {e['share_code'] for e in result['events']} == {'040046', '014978'}
    assert all(e['currency'] == 'CNY' and e['status'] == 'SUSPENDED' and e['effective_date'] == '2026-10-21'
               for e in result['events'])


def test_continued_suspension_records_confirmation_date_without_faking_original_start():
    result = parse('270042', '继续暂停申购业务的提示性公告',
        '基金主代码270042。本公司决定继续暂停本基金的申购（包含转换转入、定期定额及不定额投资）业务。'
        '事项详见2026年9月10日美元份额公告和2026年10月14日人民币份额公告。特此公告2026年10月29日。', day='2026-10-29')
    assert result['parse_status'] == 'PARSED'
    assert len(result['events']) == 3
    assert all(e['effective_date'] == '2026-10-29' and e['effective_date_basis'] == 'CONTINUED_STATUS_CONFIRMATION'
               for e in result['events'])


def test_new_distributor_notice_is_irrelevant_to_manager_direct_status():
    result = parse('539001', '增加国泰证券为销售机构的公告', '基金主代码539001，新增销售机构。')
    assert result['parse_status'] == 'IRRELEVANT' and result['events'] == []


def test_resumption_with_unclear_remaining_limit_is_unknown_not_unlimited_open():
    result = parse('019441', '恢复申购业务的公告',
        '基金主代码019441，自2026年10月21日起恢复申购，其他限制参照相关公告。')
    assert result['parse_status'] == 'PENDING'
    assert all(e['status'] == 'UNKNOWN' and e['limit'] is None for e in result['events'])


@pytest.mark.parametrize('change', ['wrong_parent', 'source_date', 'currency', 'amount', 'aggregation'])
def test_ambiguity_is_not_promoted_to_a_purchase_permission(change):
    text = WJ
    if change == 'wrong_parent': text = text.replace('019441', '000834').replace('019442', '008971')
    if change == 'source_date': text = text.replace('公告送出日期：2026年10月21日', '公告送出日期：2026年10月22日')
    if change == 'currency': text = text.replace('人民币元', '美元')
    if change == 'amount': text = text.replace('仍为100元', '仍为100元或200元')
    if change == 'aggregation': text = text.replace('不合并计算', '按另行规则计算')
    result = parse('019441', '调整大额申购业务金额限制的公告', text)
    assert result['parse_status'] == 'PENDING'
    assert all(e['status'] == 'UNKNOWN' for e in result['events'])


def test_future_effective_date_is_preserved_not_rewritten_to_fetch_date():
    result = parse('040046', '暂停申购公告',
        '公告送出日期2026年10月21日 基金主代码040046，本基金自2026年11月10日起暂停申购。')
    assert result['events'][0]['effective_date'] == '2026-11-10'


def test_pdf_text_extraction_is_bounded_and_rejects_non_pdf_bytes():
    mod = importlib.import_module('pam.market.fund_announcements')
    with pytest.raises(ValueError): mod.extract_pdf(b'not-a-pdf')


def test_a_share_only_announcement_does_not_change_c_share_permission():
    text=WJ.replace('019441 019442','019441').replace('A类份额和C类份额','A类份额').replace('A类、C类份额','A类份额')
    result=parse('019441','A类份额调整大额申购业务金额限制的公告',text)
    assert result['parse_status']=='PARSED'
    assert {e['share_code']for e in result['events']}=={'019441'}

def test_current_parser_handles_exact_running_header_inside_channel_clause():
    title = '大成纳指基金调整大额申购公告'
    text = DACHENG.replace('各代销机构申购本基金', '各代销机构第2页共3页' + title + '申购本基金')
    result = parse('000834', title, text, day='2026-11-27', instance_id='1626195',
                   observed_on=date(2026, 11, 30), parser_version='EID_PURCHASE_BODY_CNY_V5')
    assert result['parse_status'] == 'PARSED'
    assert {(e['share_code'], e['channel'], e['limit']) for e in result['events']} == {
        (code, channel, limit) for code in ('000834', '008971')
        for channel, limit in (('MANAGER_OWN_DIRECT', '50'), ('OTHER', '5'))
    }


def test_current_parser_does_not_widen_explicit_untracked_t_share_scope():
    result = parse('270042', '广发纳指基金T类基金份额暂停大额申购的公告',
                   '基金主代码270042。本基金自2026年12月1日起T类基金份额暂停大额申购。',
                   day='2026-11-30', instance_id='1637847', observed_on=date(2026, 12, 1),
                   parser_version='EID_PURCHASE_BODY_CNY_V5')
    assert result['parse_status'] == 'IRRELEVANT'
    assert result['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    assert result['events'] == []
