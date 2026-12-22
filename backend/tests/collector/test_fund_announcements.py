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


@pytest.mark.parametrize('share_text', ['T类基金份额', 'T类基金份额额'])
def test_t_share_title_and_body_scope_resolves_all_cny_pending_shares(share_text):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION, SCOPE_PARSER_V5
    from pam.market.fund_disclosure_store import has_pending_announcements, select_current_constraint

    title = f'广发纳指基金{share_text}暂停大额申购的公告'
    body = f'{title}。基金主代码270042。本基金自2026年12月1日起{share_text}暂停大额申购。'
    args = dict(day='2026-11-30', instance_id='1637847', observed_on=date(2026, 12, 1))
    current = parse('270042', title, body, parser_version=CURRENT_PARSER_VERSION, **args)
    assert (current['parse_status'], current['reason'], current['events']) == (
        'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE', [])
    if share_text.endswith('额额'):
        previous = parse('270042', title, body, parser_version=SCOPE_PARSER_V5, **args)
        assert previous['parse_status'] == 'PENDING'
        assert {e['share_code'] for e in previous['events']} == {'270042', '006479', '021778'}
        records = [SimpleNamespace(payload=payload, pk=index,
                    observed_at=datetime(2026, 12, 1, index, tzinfo=timezone.utc))
                   for index, payload in enumerate((previous, current))]
        assert has_pending_announcements(records[:1], on_date=args['observed_on'])
        assert not has_pending_announcements(records, on_date=args['observed_on'])
        assert all(select_current_constraint(code, on_date=args['observed_on'], disclosures=records) is None
                   for code in ('270042', '006479', '021778'))
    mixed = parse('270042', title, body + '本基金自2026年12月1日起暂停办理人民币份额申购。',
                  parser_version=CURRENT_PARSER_VERSION, **args)
    assert mixed['parse_status'] == 'PENDING'


def read_monitor(parent, title, body, *, verbose_identity=True, **kwargs):
    from pam.market.purchase_monitor_parser import parse_notice
    from pam.market.purchase_monitor_scope import universe

    prefix = f'{title}。'
    if verbose_identity:
        prefix += f'公告送出日期：2026年12月1日。基金主代码：{parent}。'
    return parse_notice(prefix + body, title=title, parent=parent,
                        shares=universe()[parent]['shares'], published_on='2026-12-01', **kwargs)


@pytest.mark.parametrize(('parent', 'heading', 'action'), [
    ('009051', '暂停机构客户大额申购', '暂停机构客户大额申购'),
    ('020602', '恢复机构客户大额申购', '恢复办理机构客户的大额申购'),
    ('012643', '非个人投资者大额申购', '暂停接受非个人投资者大额申购'),
])
def test_dividend_institution_notices_skip_with_explicit_scope(parent, heading, action):
    from pam.market.purchase_monitor_parser import LEGACY_PARSER_VERSION

    title = f'关于红利基金{heading}的公告'
    clause = f'本基金管理人决定自2026年12月2日起，{action}，个人投资者申购业务不受影响。'
    body = f'基金代码：{parent}。{clause}基金管理人。2026年12月1日'
    result = read_monitor(parent, title, body, verbose_identity=False)
    assert result == dict(disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
    previous = read_monitor(parent, title, body, verbose_identity=False, parser_version=LEGACY_PARSER_VERSION)
    assert previous['reason'] == 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED'
    for conflicting in (body.replace(parent, '999999'), body.replace('12月1日', '12月2日'),
                        body.replace('不受影响', '暂停办理'), body + '本基金暂停申购业务。'):
        result = read_monitor(parent, title, conflicting, verbose_identity=False)
        assert result['disposition'] == 'PENDING' and not result['events']


def test_dividend_notice_can_bind_non_personal_scope_in_body():
    title = '关于红利基金暂停大额申购的公告'
    body = ('本基金管理人决定自2026年12月2日起暂停大额申购业务。'
            '本公告仅适用于非个人投资者。本次调整不影响个人投资者申购业务。')
    assert read_monitor('020602', title, body)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    mixed = read_monitor('020602', title, body + '自2026年12月3日起开放申购业务。')
    assert mixed['disposition'] == 'PENDING' and not mixed['events']


def test_dividend_resume_only_cancels_explicit_non_personal_caps():
    title = '关于红利基金恢复大额申购、定投及转换转入业务的公告'
    body = (
        '基金主代码020602。'
        '本基金管理人决定自2026年12月2日起取消本基金对非个人投资者大额申购、定投及转换转入的限制，'
        '恢复办理本基金的正常申购、定投及转换转入业务。'
        '基金管理人。2026年12月1日第2页共2页'
    )
    assert read_monitor('020602', title, body, verbose_identity=False)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    mixed = read_monitor('020602', title, body.replace('正常申购、定投及转换转入', '正常申购'),
                         verbose_identity=False)
    assert mixed['disposition'] == 'PENDING' and not mixed['events']
    partial = body.replace('恢复办理本基金的正常申购、定投及转换转入', '恢复本基金的正常申购')
    mixed = read_monitor('020602', title, partial, verbose_identity=False)
    assert mixed['disposition'] == 'PENDING' and not mixed['events']


@pytest.mark.parametrize(('audience', 'channel', 'customer', 'scope'), [
    ('全体投资者', '', 'ALL', 'ALL'),
    ('个人投资者和机构投资者', '', 'ALL', 'ALL'),
    ('机构投资者及个人投资者', '', 'ALL', 'ALL'),
    ('个人及机构投资者', '', 'ALL', 'ALL'),
    ('个人投资者', '本公司直销渠道', 'PERSONAL', 'MANAGER_OWN_DIRECT'),
    ('个人投资者', '所有销售机构(含直销和代销)', 'PERSONAL', 'ALL'),
])
def test_purchase_monitor_resolves_explicit_customer_and_sales_scope(audience, channel, customer, scope):
    title = f'关于示例基金暂停接受{audience}{channel}申购业务的公告'
    body = f'本基金管理人决定自2026年12月2日起暂停接受{audience}的{channel}申购业务。'
    result = read_monitor('160719', title, body + '投资者可通过各销售机构咨询有关详情。')
    assert result['disposition'] == 'PARSED'
    assert [(event['customer'], event['channel'], event['effect']) for event in result['events']] == [
        (customer, scope, 'SUSPENDED'),
    ]


@pytest.mark.parametrize('audience', ['机构投资者', '非个人投资者'])
def test_purchase_monitor_excludes_institutional_body_under_generic_title(audience):
    title = '关于示例基金暂停申购业务的公告'
    body = f'本基金管理人决定自2026年12月2日起暂停接受{audience}的申购业务。'
    assert read_monitor('160719', title, body) == dict(
        disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
    assert read_monitor('160719', title, f'本公告适用对象为{audience}。'
                        '本基金管理人决定自2026年12月2日起暂停申购业务。')['disposition'] == 'IRRELEVANT'


@pytest.mark.parametrize(('heading', 'operative', 'extra'), [
    ('个人投资者', '机构投资者', ''),
    ('个人投资者和机构投资者', '个人投资者', ''),
    ('全体投资者', '全体投资者', '本次调整仅适用于非个人投资者。'),
    ('', '个人投资者通过部分销售渠道', ''),
    ('', '个人投资者通过某银行销售机构', ''),
    ('', '', '本业务面向非个人客户。'),
    ('', '', '本基金暂停办理自然人申购业务。'),
])
def test_purchase_monitor_keeps_conflicting_or_unmapped_scope_pending(heading, operative, extra):
    title = f'关于示例基金暂停接受{heading}申购业务的公告'
    body = f'本基金管理人决定自2026年12月2日起暂停接受{operative}申购业务。{extra}'
    assert read_monitor('160719', title, body) == dict(
        disposition='PENDING', reason='UNRESOLVED_CUSTOMER_SCOPE', events=[])


def test_purchase_monitor_preserves_v3_replay_for_new_customer_wording():
    title = '关于示例基金暂停接受个人投资者和机构投资者申购业务的公告'
    body = '本基金管理人决定自2026年12月2日起暂停接受个人投资者和机构投资者申购业务。'
    assert read_monitor('160719', title, body, parser_version='PURCHASE_MONITOR_NOTICE_V3') == dict(
        disposition='PENDING', reason='UNRESOLVED_CUSTOMER_SCOPE', events=[])
    assert read_monitor('160719', title, body)['disposition'] == 'PARSED'


@pytest.mark.parametrize('scope', ['T类基金份额暂停大额申购', '暂停办理本基金T类基金份额额的大额申购'])
def test_purchase_monitor_skips_only_the_untracked_t_class(scope):
    title = '广发纳指基金T类基金份额额暂停大额申购的公告'
    body = f'本基金自2026年12月2日起{scope}。'
    assert read_monitor('270042', title, body) == dict(
        disposition='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE', events=[])
    mixed = read_monitor('270042', title, body + '本基金自2026年12月3日起恢复申购。')
    assert mixed['disposition'] == 'PENDING' and not mixed['events']


@pytest.mark.parametrize('reason', [
    'UNSUPPORTED_OR_AMBIGUOUS_NOTICE', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED', 'UNRESOLVED_CUSTOMER_SCOPE',
    'UNRESOLVED_SHARE_SCOPE',
])
@pytest.mark.parametrize('version', ['PURCHASE_MONITOR_NOTICE_V3', 'PURCHASE_MONITOR_NOTICE_V4', None])
def test_pending_monitor_revision_reparses_archived_notice_after_parser_upgrade(monkeypatch, reason, version):
    from types import SimpleNamespace
    from pam.market import purchase_monitor_collection as monitor
    from pam.market import purchase_monitor_store as store

    day = date(2026, 12, 3)
    row = {'uploadInfoId': '12345', 'reportSendDate': day.isoformat()}
    catalogue = SimpleNamespace(pk='catalogue')
    original = SimpleNamespace(pk='original', body_id='hash', mime_type='application/pdf')
    previous = {'reviewed_on': day.isoformat(), 'pending_documents': {
        '12345': monitor._pending_entry(catalogue, row, day, reason, original, parser_version=version)}}
    parents = {'009051': {'shares': ('009051',)}}
    assert monitor.due_parents(parents, {'009051': previous}, set(), day) == ['009051']
    current = {**previous, 'pending_documents': {'12345': {
        **previous['pending_documents']['12345'], 'parser_version': monitor.PARSER_VERSION}}}
    assert monitor.due_parents(parents, {'009051': current}, set(), day) == []

    retained = {'catalogue': (b'catalogue', catalogue), 'original': (b'original', original), None: (None, None)}
    monkeypatch.setattr(monitor, '_retained', lambda _, key: retained[key])
    monkeypatch.setattr(monitor, 'decode_catalogue', lambda _: (1, [row]))
    fresh = SimpleNamespace(pk='fresh', body_id='hash', mime_type='application/pdf')
    calls = []

    def read(request, kind):
        calls.append((request.code, request.offset, kind))
        return b'original', fresh

    def build(parent, body, item, *, evidence, catalog_evidence):
        assert (parent, body, item, evidence, catalog_evidence) == ('009051', b'original', row, original, catalogue)
        calls.append('archive')
        return {'disposition': 'IRRELEVANT'}

    def publish(kind, parent, payload, *, evidence, catalog_evidence, **kwargs):
        assert (parent, evidence, catalog_evidence) == ('009051', fresh, catalogue)
        return SimpleNamespace(payload=payload)

    monkeypatch.setattr(store, '_build_payload', build)
    monkeypatch.setattr(store, '_check_evidence', lambda *args: None)
    monkeypatch.setattr(store, '_publish', publish)
    collector = SimpleNamespace(owners=None, clock=lambda: day)
    assert monitor._retry_documents(collector, object(), '009051', previous,
                                    day, read, lambda: True) == {}
    assert calls == ['archive', ('009051', 12345, 'DOCUMENT')]

    def unavailable(*args):
        raise ValueError('Source not available')

    retry, = monitor._retry_documents(collector, object(), '009051', previous,
                                      day, unavailable, lambda: True).values()
    assert retry == {**previous['pending_documents']['12345'], 'last_retry_at': day.isoformat()}


@pytest.mark.parametrize('temporary', [False, True])
@pytest.mark.parametrize('audience', ['', '本公告仅适用于个人投资者。'])
def test_dividend_large_purchase_notice_binds_operations_shares_and_dates(temporary, audience):
    from pam.accounts.purchase_notices import active_events

    ops = '申购（含转换转入、定期定额投资）'
    verb = '暂停及恢复' if temporary else '暂停'
    title = f'关于红利联接基金{verb}大额{ops}的公告'
    table = (
        f'下属分级基金的交易代码 009051 009052 022925 该分级基金是否{verb}大额{ops} 是 是 是'
        + ''.join(f'下属分级基金的限制{label}（单位：元） 100,000.00 100,000.00 100,000.00'
                  for label in ('申购金额', '转换转入金额', '大额定期定额投资金额'))
        + '2.其他需要提示的事项'
    )
    term = f'单个基金账户对本基金单个基金份额日累计金额超过10万元（不含10万元）的{ops}业务申请'
    body = (
        audience + table + f'本基金管理人决定自2026年12月2日起暂停接受{term}。'
        f'自2026年12月2日起，在暂停本基金大额业务期间，本基金单日单个基金账户单个基金份额'
        f'累计金额10万元（含10万元）以下的{ops}业务正常办理。'
    )
    resume = f'本基金管理人现决定自2026年12月5日起恢复接受{term}。'
    if temporary:
        body += resume
    result = read_monitor('009051', title, body)
    assert result['disposition'] == 'PARSED'
    assert {e['customer'] for e in result['events']} == {'PERSONAL' if audience else 'ALL'}
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in ('009051', '009052', '022925')
        for operation in ('PURCHASE', 'TRANSFER_IN', 'DCA')
    }
    assert {(e['limit'], e['effect'], e['effective_date'], e['end_date']) for e in result['events']} == {
        ('100000', 'LIMITED', '2026-12-02', '2026-12-04' if temporary else None),
    }
    if temporary:
        events = [dict(e, document_id='1', published_on='2026-12-01') for e in result['events']
                  if e['share_code'] == '009051']
        assert len(active_events(events, '2026-12-04')) == 3
        assert active_events(events, '2026-12-05') == []
        mismatched = read_monitor('009051', title, body.replace(resume, resume.replace('10万元', '9万元')))
        assert mismatched['disposition'] == 'PENDING' and not mismatched['events']
    mismatched = read_monitor('009051', title, body.replace('100,000.00', '101,000.00', 1))
    assert mismatched['disposition'] == 'PENDING' and not mismatched['events']


def test_dividend_resume_requires_explicit_unrestricted_purchase_and_exact_shares():
    title = '关于红利联接基金恢复申购的公告'
    table = '下属分级基金的交易代码009051009052022925该分级基金是否恢复申购是是是2.其他需要提示的事项'
    body = table + '本基金管理人决定自2026年12月2日起恢复申购，不再限制申购金额。'
    result = read_monitor('009051', title, body)
    assert result['disposition'] == 'PARSED'
    assert {(e['share_code'], e['operation'], e['effect']) for e in result['events']} == {
        (code, 'PURCHASE', 'OPEN') for code in ('009051', '009052', '022925')
    }
    for ambiguous in (body.replace('是是是', '是是否'), body.replace('，不再限制申购金额', ''),
                      body + '本基金仍有其他申购限制。', body + '本基金单日累计申购金额不得超过1000元。'):
        result = read_monitor('009051', title, ambiguous)
        assert result['disposition'] == 'PENDING' and not result['events']


@pytest.mark.parametrize(('catalog_name', 'body_name'), [
    ('中证红利ETF联接（发起式）', '中证红利交易型开放式指数证券投资基金发起式联接基金'),
    ('中证红利指数', '中证红利指数型证券投资基金'),
])
@pytest.mark.parametrize('publication', ['公告发布日期：2026-12-01。', '\n2026年12月1日'])
def test_purchase_monitor_verifies_normalized_heading_and_alternate_metadata(catalog_name, body_name, publication):
    from pam.market.purchase_monitor_parser import parse_notice

    title = f'关于某管理人{catalog_name}暂停申购的公告'
    body = (f'关于某管理人{body_name}暂停申购的公告。基金代码：123450。'
            f'本基金自2026年12月2日起暂停办理申购。{publication}')
    args = dict(title=title, parent='123450', shares={'123450': 'A'}, published_on='2026-12-01')
    result = parse_notice(body, **args)
    assert result['disposition'] == 'PARSED'
    assert [(e['share_code'], e['effective_date'], e['effect']) for e in result['events']] == [
        ('123450', '2026-12-02', 'SUSPENDED')]
    old = parse_notice(body, parser_version='PURCHASE_MONITOR_NOTICE_V2', **args)
    assert old == dict(disposition='PENDING', reason='NOTICE_IDENTITY_OR_DATE_UNVERIFIED', events=[])
    for ambiguous in (body.replace('中证红利', '中证红利低波'), body.replace('123450', '123451'),
                      body.replace('基金代码：123450。', ''), body.replace(publication, ''),
                      body + '。公告送出日期：2026年11月30日。',
                      body.replace(publication, '公告送出日期：2026年11月30日。' + publication)):
        assert parse_notice(ambiguous, **args) == dict(
            disposition='PENDING', reason='NOTICE_IDENTITY_OR_DATE_UNVERIFIED', events=[])


def test_purchase_monitor_reads_multi_share_table_with_explicit_class_and_code_order():
    from pam.market.purchase_monitor_parser import parse_notice

    title = '某管理人红利指数型基金暂停申购的公告'
    classes = '某管理人红利指数A、某管理人红利指数C、某管理人红利指数E、某管理人红利指数I、某管理人红利指数Y'
    codes = '123450、123451、123452、123453、123454'
    table = (f'下属分级基金的基金简称：{classes}。下属分级基金的交易代码：{codes}。'
             '该分级基金是否暂停申购：是、是、是、是、是。2.其他需要提示的事项')
    body = (f'{title}。基金主代码123450。公告送出日期2026年12月1日。{table}'
            '本基金自2026年12月2日起暂停办理申购。')
    args = dict(title=title, parent='123450', shares=dict(zip(codes.split('、'), 'ACEIY', strict=True)),
                published_on='2026-12-01')
    for layout in (body, body.replace(classes, 'A/C/E/I/Y类基金份额'),
                   body.replace(classes, classes.replace('、', ' ')), body.replace(classes, 'A类 C类 E类 I类 Y类')):
        result = parse_notice(layout, **args)
        assert result['disposition'] == 'PARSED'
        assert {(e['share_code'], e['effect']) for e in result['events']} == {
            (code, 'SUSPENDED') for code in args['shares']}
    for ambiguous in (body.replace('123453、123454', '123454、123453'),
                      body.replace('123452、', ''), body.replace('、123454', '、123455'),
                      body.replace('、是。', '、否。'), body.replace('指数E、', '指数T、'),
                      body.replace('指数I、', '指数C、'), body.replace('红利指数E', '沪深300指数E')):
        assert parse_notice(ambiguous, **args) == dict(
            disposition='PENDING', reason='UNSUPPORTED_OR_AMBIGUOUS_NOTICE', events=[])
    for explicit_classes in ('A/C', 'A类、C类'):
        scoped = f'某管理人红利指数{explicit_classes}暂停申购的公告'
        assert parse_notice(body.replace(title, scoped), **(args | {'title': scoped}))['events'] == []


@pytest.mark.parametrize('layout', ['clauses', 'table'])
def test_purchase_monitor_dividend_ex_date_suspension_expires_without_open_event(layout):
    from pam.accounts.purchase_notices import active_events

    title = '某管理人红利ETF联接因分红暂停及恢复申购、定期定额投资业务的公告'
    shares = ('下属分级基金的交易代码009051、009052、022925。'
              '该分级基金是否暂停及恢复申购、定期定额投资业务是、是、是。2.其他需要提示的事项。')
    timing = ('本基金于2026年12月2日（除息日）暂停办理申购、定期定额投资业务，'
              '并于2026年12月3日恢复办理申购、定期定额投资业务。' if layout == 'clauses' else
              '除息日：2026年12月2日。暂停申购起始日：2026年12月2日。'
              '暂停定期定额投资起始日：2026年12月2日。恢复申购日：2026年12月3日。'
              '恢复定期定额投资日：2026年12月3日。')
    result = read_monitor('009051', title, shares + timing)
    assert result['disposition'] == 'PARSED'
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in ('009051', '009052', '022925') for operation in ('PURCHASE', 'DCA')}
    assert {(e['effect'], e['effective_date'], e['end_date']) for e in result['events']} == {
        ('SUSPENDED', '2026-12-02', '2026-12-02')}
    events = [dict(e, document_id='1', published_on='2026-12-01') for e in result['events'] if e['share_code'] == '009051']
    assert len(active_events(events, '2026-12-02')) == 2
    assert active_events(events, '2026-12-03') == []
    if layout == 'clauses':
        wording = timing.replace('本基金于', '本基金将于').replace('恢复办理申购、定期定额投资', '恢复上述')
        assert read_monitor('009051', title, shares + wording) == result
    else:
        wording = timing.replace('除息日：', '除息日为').replace('。暂停', '暂停').replace('。恢复', '恢复')
        assert read_monitor('009051', title, shares + wording) == result

    for ambiguous in (timing.replace('12月3日', '12月2日'), timing.replace('除息日', '权益登记日'),
                      timing.replace('恢复办理申购、定期定额投资', '恢复办理申购').replace('恢复定期定额投资日', '恢复转换转入日'),
                      timing + '自2026年12月4日起暂停申购。', timing + '恢复后单日申购限额100元。',
                      timing + '本次业务仅针对机构客户。', timing + '本基金申购业务不受影响。',
                      timing.replace('除息日', '预计除息日')):
        result = read_monitor('009051', title, shares + ambiguous)
        assert result['disposition'] == 'PENDING' and not result['events']


BOSERA_TITLE = '博时标普500交易型开放式指数证券投资基金联接基金2026年境外主要市场节假日暂停申购、赎回等交易类业务公告'
BOSERA_TABLE = '月份 日期 节日名称 1 19 美国纪念日 4 3 受难日 5 25 纪念日 7 3 独立日 9 7 劳工节 11 26 感恩节 12 25 圣诞节'
BOSERA_BODY = BOSERA_TITLE + """
公告送出日期：2026年12月9日
本基金（A类份额（美元现汇）：013425；A类份额（人民币）：050025；C类份额（人民币）：006075；
C类份额（美元现汇）：013499；E类份额（人民币）：018738；T类份额（人民币）：031837）按开放日办理。
主要市场因节假日而暂停交易，基金管理人可以暂停本基金的申购赎回等业务。
下列2026年境外主要市场节假日暂停本基金的申购、赎回、定期定额申购、分红方式变更、基金转换及转托管等交易类业务，
并自下列节假日的下一开放日恢复本基金的上述业务，届时不再另行公告。
""" + BOSERA_TABLE + """
如本基金因其他原因暂停申购、赎回或有其他交易状态限制的，具体业务办理以相关公告为准。
博时基金管理有限公司
2026年12月9日"""


def bosera_notice(body, *, shares=None, **kwargs):
    from pam.market.purchase_monitor_parser import parse_notice
    from pam.market.purchase_monitor_scope import universe

    return parse_notice(body, title=BOSERA_TITLE, parent='050025', shares=shares if shares is not None else universe()['050025']['shares'],
                        published_on='2026-12-09', **kwargs)


@pytest.mark.parametrize('usd', [{}, {'013425': 'A', '013499': 'C'}])
def test_bosera_catalog_currencies(usd):
    shares = {'050025': 'A', '006075': 'C', '018738': 'E'} | usd
    assert bosera_notice(BOSERA_BODY, shares=shares) == dict(
        disposition='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
    for invalid in ({'013499': 'A'}, {'050025': 'C'}, {'999999': 'C'}):
        assert bosera_notice(BOSERA_BODY, shares=shares | invalid)['disposition'] == 'PENDING'
    for code in ('013425', '013499', '031837'):
        assert bosera_notice(BOSERA_BODY + code, shares=shares)['disposition'] == 'PENDING'
        assert bosera_notice(BOSERA_BODY.replace(code, '999999'), shares=shares)['disposition'] == 'PENDING'


def test_bosera_1643804_only_affects_holiday_calendar():
    from pam.market.purchase_monitor_collection import _parser_upgrade
    from pam.market.purchase_monitor_parser import NOTICE_V6

    for table in (BOSERA_TABLE, '1月19日、4月3日、5月25日、7月3日、9月7日、11月26日、12月25日'):
        assert bosera_notice(BOSERA_BODY.replace(BOSERA_TABLE, table)) == dict(
            disposition='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
    prior = bosera_notice(BOSERA_BODY, parser_version=NOTICE_V6)
    assert prior['disposition'] == 'PENDING'
    assert _parser_upgrade(dict(reason=prior['reason'], parser_version=NOTICE_V6))


@pytest.mark.parametrize(('old', 'new'), [
    ('006075', '006076'), ('018738', '050025'), ('人民币', '美元'), ('12月9日', '12月8日'),
    ('标普500', '标普100'), ('12 25', '12 26'), ('下一开放日', '下月'),
    ('相关公告为准', '相关公告为准。单日申购限额100元'), ('其他原因', '未知情况'),
])
def test_bosera_1643804_rejects_unverified_or_mixed_rules(old, new):
    assert bosera_notice(BOSERA_BODY.replace(old, new, 1))['disposition'] == 'PENDING'


def test_bosera_calendar_registration_is_year_and_title_bound(monkeypatch):
    from pam.market.purchase_monitor_parser import parse_notice
    from pam.market.purchase_notices.calendars import CALENDARS, HolidayCalendar
    from pam.market.purchase_notices.common import _normalized_heading

    title = BOSERA_TITLE.replace('2026', '2027')
    body = BOSERA_BODY.replace('2026', '2027').replace(BOSERA_TABLE, '1月8日')
    kwargs = dict(title=title, parent='050025', shares={'050025': 'A', '006075': 'C', '018738': 'E'},
                  published_on='2027-12-09')
    assert parse_notice(body, **kwargs)['disposition'] == 'PENDING'
    monkeypatch.setitem(CALENDARS, ('050025', _normalized_heading(title)), HolidayCalendar(2027, ((1, 8),)))
    assert parse_notice(body, **kwargs)['reason'] == 'FOREIGN_HOLIDAY_CALENDAR_ONLY'
    assert parse_notice(body.replace('1月8日', '1月9日'), **kwargs)['disposition'] == 'PENDING'
    kwargs['published_on'] = '2026-12-09'
    assert parse_notice(body.replace('2027年12月', '2026年12月'), **kwargs)['reason'] == 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED'


def december(parent, instance, title, body, day=9):
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION

    return parse(parent, title, body, day=f'2026-12-{day:02}', instance_id=instance,
                 observed_on=date(2026, 12, 19), parser_version=CURRENT_PARSER_VERSION)


NASDAQ_TITLE = BOSERA_TITLE.replace('标普500', '纳斯达克100').replace('联接基金', '发起式联接基金(QDII)')
NASDAQ_BODY = (BOSERA_BODY.replace(BOSERA_TITLE, NASDAQ_TITLE).replace('013425', '016056')
               .replace('050025', '016055').replace('006075', '016057').replace('013499', '016058')
               .replace('E类份额（人民币）：018738', 'I类份额：024237').replace('031837', '030171'))


@pytest.mark.parametrize('parent,instance,title,body,code', [
    ('050025', '1643804', BOSERA_TITLE, BOSERA_BODY, '031837'),
    ('016055', '1643800', NASDAQ_TITLE, NASDAQ_BODY, '030171'),
])
def test_current_bosera_calendar(parent, instance, title, body, code):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from pam.market.fund_disclosure_store import disclosure_index, has_pending_announcements

    result = december(parent, instance, title, body)
    assert (result['parse_status'], result['reason'], result['events']) == (
        'IRRELEVANT', 'FOREIGN_HOLIDAY_CALENDAR_ONLY', [])
    pending = december(parent, instance, title, body + '限额5元')
    records = [SimpleNamespace(payload=payload, pk=i, observed_at=datetime(2026, 12, 19, i, tzinfo=timezone.utc))
               for i, payload in enumerate((pending, result))]
    day = date(2026, 12, 22)
    affected = {'016055'} if parent == '016055' else {'050025', '006075', '018738'}
    assert affected <= disclosure_index(records[:1], day).keys()
    assert has_pending_announcements(records[:1], on_date=day)
    assert not disclosure_index(records, day)
    assert not has_pending_announcements(records, on_date=day)
    for invalid in (body.replace(code, '999999'), body.replace('12 25', '12 24'), body + '限额5元',
                    body.replace('下一开放日', '第二天'), body.replace('12月9日', '12月8日'),
                    body.replace('其他原因', '未知原因'), body + '999999'):
        assert december(parent, instance, title, invalid)['parse_status'] == 'PENDING'


@pytest.mark.parametrize('parent,instance,title,classes,codes,flags,extra', [
    ('016055', '1646459', '博时纳斯达克100T类份额暂停申购业务公告', '示例T人民币', '030171', '是',
     '本基金T类份额恢复办理申购业务的时间将另行公告。2026年12月15日15点之后申购上述基金。'),
    ('050025', '1646458', '博时标普500T类份额暂停申购业务公告', '示例T(人民币)', '031837', '是',
     '本基金T类份额暂停申购业务期间,其它业务不变。'),
    ('270042', '1640426', '广发纳指T类基金份额额暂停申购业务公告',
     '人民币A人民币C人民币F人民币T美元A美元C', '270042 006479 021778 030959 000055 006480',
     '(转换转入、定期定额和不定额投资)---是--', '自2026年12月2日起暂停示例基金T类基金份额的申购。'),
    ('539001', '1645079', '建信纳斯达克100T类基金份额暂停大额申购、定期定额投资公告',
     'A美元A人民币C美元C人民币D人民币T人民币', '012751 539001 012753 012752 023422 031065',
     '、定期定额投资-----是', '代销渠道对T类人民币份额(基金代码:031065)限制大额申购。'),
])
def test_current_t_only_tables(parent, instance, title, classes, codes, flags, extra):
    action = '暂停大额申购' if parent == '539001' else '暂停申购'
    body = (f'{title}基金主代码{parent}暂停申购起始日2026年12月2日下属分级基金的基金简称{classes}'
            f'下属分级基金的交易代码{codes}该分级基金是否{action}{flags}。{extra}')
    result = december(parent, instance, title, body)
    assert (result['parse_status'], result['reason'], result['events']) == (
        'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE', [])
    for invalid in (body.replace(codes, '999999'), body.replace(flags, flags.replace('是', '否')),
                    body.replace('基金主代码' + parent, '基金主代码019524'), body + '本基金A类恢复申购。',
                    body + '本基金暂停办理人民币份额申购。', body + '公告送出日期2026年12月1日',
                    body.replace(flags, flags.replace('-', '是', 1)) if '-' in flags else body + 'C类暂停申购。'):
        assert december(parent, instance, title, invalid)['parse_status'] == 'PENDING'


@pytest.mark.parametrize('instance,suffix,body', [
    ('1643301', '2026年境外主要投资场所节假日暂停申购公告', '本基金T类份额（基金代码：032048）'),
])
def test_huatai_standalone_t(instance, suffix, body):
    from pam.market.fund_announcements import t_share_title

    title = '华泰柏瑞纳斯达克100ETF发起式联接(QDII)T类份额' + suffix
    assert t_share_title(title)
    result = december('019524', instance, title, body)
    assert (result['parse_status'], result['reason']) == ('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
    for invalid in (body + '019525', body + 'A、C、I、T类份额合并计算', body + 'C类恢复申购。'):
        assert december('019524', instance, title, invalid)['parse_status'] == 'PENDING'
    assert december('019524', instance, title.replace('华泰柏瑞', '其他'), body)['parse_status'] == 'PENDING'


@pytest.mark.parametrize('wrapped', [False, True])
def test_huatai_t_opening_combined_cap(wrapped):
    title = '华泰柏瑞纳斯达克100ETF发起式联接(QDII)T类份额开放日常申购(赎回、定期定额投资)及限制大额申购公告'
    body = (title + '基金主代码019524。该分级基金是否限制大额申购(定期定额投资)-是'
            '下属分级基金的限制申购金额-5.00注:自2026年12月7日起本基金限制单日单个基金账户单笔或累计'
            f'超过5元(不含5元)的申购(含转换转入、定期定额投资)申请第1页共6页{title}(A、C、I、T类份额合并计算)。'
            + ''.join(f'第{i}页共6页{title}' for i in range(2, 6))
            + '3.1最低申购金额为人民币1元、单笔最低追加申购金额为人民币1元。')
    if wrapped:
        body = (body.replace('申购(定期定额投资)-是', '申-是购(定期定额投资)')
                .replace('金额-5.00', '金-5.00额')
                + '中国证监会的要求或基金合同的规定公告暂停申购、赎回时除外。')
    result = december('019524', '1642403', title, body, 4)
    assert all(e['notes']['out_of_pool_aggregation_codes'] == ['032048'] for e in result['events'])
    from pam.market.purchase_monitor_parser import parse_notice
    from pam.market.purchase_monitor_store import _validate_event
    from pam.market.purchase_monitor_scope import universe
    shares = universe()['019524']['shares']
    monitor = parse_notice(body, title=title, parent='019524', shares=shares, published_on='2026-12-04')
    assert monitor['disposition'] == 'PARSED'
    for item in monitor['events']:
        _validate_event(item, shares, 'PURCHASE_MONITOR_NOTICE_V9')
        assert item['notes']['out_of_pool_aggregation_codes'] == ['032048']
    assert (result['parse_status'], result['reason']) == ('PARSED', 'EXPLICIT_CODE_CHANNEL_DATE_RULE')
    codes = {'019524', '019525', '022664'}
    assert {e['share_code'] for e in result['events']} == codes
    for event in result['events']:
        assert set(event['aggregation_codes']) == codes
        assert (event['status'], event['limit'], event['channel'], event['scope'],
                event['threshold_inclusive'], event['effective_date']) == (
            'LIMITED', '5', 'ALL_CHANNELS', 'DAILY_SINGLE_ACCOUNT_AGGREGATE', False, '2026-12-07')
    for invalid in (body.replace('-5.00', '-6.00'), body.replace('-是', '是是'),
                    body.replace('-是', '-否'), body + '公告暂停申购、赎回。', body + '停止接受本基金的申购。',
                    body.replace('A、C、I、T类份额合并计算', ''), body.replace('不含5元', '含5元'),
                    body + '另限额为8元。', body + '仅限直销渠道。', body.replace('019524', '019525'),
                    body + '自2026年12月8日起取消限额。', '基金主代码019524。本基金T类份额开放申购。'):
        assert december('019524', '1642403', title, invalid, 4)['parse_status'] == 'PENDING'


GF_DAILY = '调整投资者单日单个基金账户申购(含定期定额和不定额投资)及转换转入本基金该类份额的业务限额为'
GF_TITLE = '广发纳指A类、C类及F类人民币份额恢复申购(含转换转入、定期定额和不定额投资)业务公告'
GF_RULE = (f'本基金A类人民币份额、C类人民币份额{GF_DAILY}5.00元。超过5.00元(不含)金额的部分将有权确认失败。'
           f'单日多笔累计申购。本基金F类人民币份额{GF_DAILY}200.00元,申请确认规则同上。'
           '投资者通过多家销售渠道的申请将累计计算,不同份额的申请将单独计算限额。美元份额暂不支持转换业务。')


@pytest.mark.parametrize('parent,instance,title,day,rule,limits,inclusive', [
    ('019441', '1644772', '万家调整大额申购业务金额限制公告', 11,
     'A类份额和C类份额全渠道(本公司直销和代销渠道)单日单个基金账户单笔或多笔申购(含定期定额投资)'
     '累计金额限制调整为5元(不含5元)(A类、C类份额不合并计算)。', {'019441': '5', '019442': '5'}, False),
    ('160213', '1645254', '国泰恢复日常申购及定期定额投资业务(限制大额)公告', 14,
     '恢复接受单个基金账户对本基金单日累计金额10.00元以下(含10.00元)的申购及定期定额投资业务申请。',
     {'160213': '10.00'}, True),
    ('270042', '1642251', GF_TITLE, 4, GF_RULE, {'270042': '5.00', '006479': '5.00', '021778': '200.00'}, True),
])
def test_current_all_channel_caps(parent, instance, title, day, rule, limits, inclusive):
    body = f'基金主代码{parent}。自2026年12月{day}日起,{rule}'
    result = december(parent, instance, title, body, day)
    assert result['parse_status'] == 'PARSED'
    assert {e['share_code']: e['limit'] for e in result['events']} == limits
    from pam.market.purchase_monitor_parser import parse_notice
    from pam.market.purchase_monitor_scope import universe
    monitor = parse_notice(body, title=title, parent=parent, shares=universe()[parent]['shares'],
                           published_on=result['source_date'])
    assert monitor['disposition'] == 'PARSED'
    assert {e['share_code']: e['limit'] for e in monitor['events']} == limits
    assert all(e['inclusive'] is inclusive for e in monitor['events'])
    for e in result['events']:
        assert (e['status'], e['channel'], e['scope'], e['threshold_inclusive']) == (
            'LIMITED', 'ALL_CHANNELS', 'DAILY_SINGLE_ACCOUNT_AGGREGATE', inclusive)
        assert e['aggregation_codes'] == [e['share_code']]
        assert e['effective_date'] == f'2026-12-{day:02}'
    for change in ('恢复申购日2026年12月17日', '基金主代码999999', '另限额为8元', '仅限直销渠道', '暂停申购业务。',
                   '公告送出日期2026年12月18日', '自2026年12月19日起暂停申购。'):
        assert december(parent, instance, title, body + change, day)['parse_status'] == 'PENDING'
    if parent == '270042':
        for invalid in (body.replace('F类', 'C类'), body.replace('规则同上', '规则另定'),
                        body + 'F类人民币份额业务限额为5.00元。'):
            assert december(parent, instance, title, invalid, day)['parse_status'] == 'PENDING'


@pytest.mark.parametrize('parent,instance,title,body', [
    ('016055', '1646459', '博时纳斯达克100T类份额暂停申购业务公告',
     '下属分级基金的示例T人民币基金简称下属分级基金的030171交易代码该分级基金是否是暂停申购。'),
    ('270042', '1640426', '广发纳指T类基金份额额暂停申购业务公告',
     '下属分级基金的基金简称人民币A人民币C人民币F人民币T美元A美元C下属分级基金的交'
     '270042006479021778030959000055006480易代码该分级基金是否暂停申购(转换转入、定期定额和不---是--定额投资)'
     '本基金A类、C类基金份额均已暂停申购(含转换转入、定期定额和不定额投资)业务,'
     '本基金恢复办理申购(含转换转入、定期定额和不定额投资)业务的具体时间将另行公告。'),
    ('539001', '1645079', '建信纳指T类基金份额暂停大额申购、定期定额投资公告',
     '下属分级基金的基金简称A美A人C美C人D人T人元民币元民币民币民币下属分级基金的交易代'
     '012751539001012753012752023422031065码该分级基金是否暂停大-----是额申购、定期定额投资'
     '下属分级基金的限制申-----10元购金额。'),
])
def test_interleaved_t_table_rows(parent, instance, title, body):
    text = f'基金主代码{parent}。{body}'
    assert december(parent, instance, title, text)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    assert december(parent, instance, title, text + 'F类份额暂停申购。')['parse_status'] == 'PENDING'


def test_guangfa_dated_t_suspension():
    title = '广发纳指T类基金份额额暂停申购业务公告'
    body = ('基金主代码270042。下属分级基金的基金简称人民币A人民币C人民币F人民币T美元A美元C'
            '下属分级基金的交易代码270042006479021778030959000055006480该分级基金是否暂停申购---是--。'
            '决定自2026年12月2日起暂停广发纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
            '(以下简称“本基金”)T类基金份额的申购(含转换转入、定期定额和不定额投资)业务。')

    def notice(text):
        return december('270042', '1640426', title, text, 2)

    result = notice(body)
    assert (result['parse_status'], result['reason'], result['events']) == (
        'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE', [])
    wrapped = body.replace('人民币A人民币C人民币F人民币T美元A美元C', '美元人民币A人民币C人民币F人民币T美元AC')
    assert notice(wrapped)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    for letter in 'ACDEFIY':
        assert notice(body.replace('暂停广发', f'暂停{letter}广发'))['parse_status'] == 'PENDING'
    for action in ('暂停', '恢复', '开放', '调整'):
        assert notice(body + action + '本基金申购。')['parse_status'] == 'PENDING'


def test_wanjia_table_matches_exclusive_clause():
    title = '万家调整大额申购业务金额限制的公告'
    text = ('基金主代码019441。下属分级基金的交易代码019441019442031256该分级基金是否暂停大额申购是是否'
            '下属分级基金的限制申购金额(单位:人民币元)55-注:本基金T类份额暂未开放申购。'
            '自2026年12月11日起,A类份额和C类份额全渠道(本公司直销和代销渠道)单日单个基金账户单笔或多笔申购'
            '(含定期定额投资)累计金额限制调整为5元(不含5元)(A类、C类份额不合并计算)。')
    assert december('019441', '1644772', title, text)['parse_status'] == 'PARSED'
    wrapped = text.replace('金额(单位:人民币元)55-', '55-金额(单位:人民币元)')
    assert december('019441', '1644772', title, wrapped)['parse_status'] == 'PARSED'
    for old, new in [('55-', '56-'), ('是是否', '是是是'), ('031256', '999999'), ('不含5元', '含5元')]:
        assert december('019441', '1644772', title, text.replace(old, new))['parse_status'] == 'PENDING'


def test_guotai_prior_suspension_and_current_table():
    title = '国泰恢复申购及定期定额投资业务(限制大额)的公告'
    body = ('基金主代码160213。恢复申购业务(限制大额)起始日:2026年12月14日限制申购金额(单位:元):10.00。'
            '于2026年9月28日起暂停了本基金的申购。自2026年12月14日起,恢复接受单个基金账户对本基金'
            '单日累计金额10.00元以下(含10.00元)的申购及定期定额投资业务申请。')
    assert december('160213', '1645254', title, body)['parse_status'] == 'PARSED'
    for invalid in (body.replace('14日', '15日', 1), body.replace('10.00', '20.00', 1)):
        assert december('160213', '1645254', title, invalid)['parse_status'] == 'PENDING'


@pytest.mark.parametrize('clause', [
    'T类基金份额暂停单日单个基金账户超过10,000.00元的大额申购',
    'T类基金份额暂停投资者单日单个基金账户申购(含定期定额和不定额投资)及转换转入本基金该类基金份额合计超过10,000.00元的大额业务',
])
def test_guangfa_wrapped_t_limit(clause):
    title = '广发纳指基金T类基金份额暂停大额申购的公告'
    body = ('基金主代码270042。下属分级基金的基金简称人民币A人民币C人民币F人民币T美元A美元C'
            '下属分级基金的交270042006479021778030959000055006480易代码'
            '下属分级基金的限制---10,000.00--申购金额(单位:元)'
            '该分级基金是否暂停大额申购(转换转入、---是--定期定额和不定额投资)。'
            f'自2026年12月1日起广发纳指{clause},'
            '不同份额的申请将单独计算限额。')

    def notice(text):
        from pam.market.fund_announcements import CURRENT_PARSER_VERSION
        return parse('270042', title, text, day='2026-11-30', instance_id='1637847',
                     observed_on=date(2026, 12, 1), parser_version=CURRENT_PARSER_VERSION)

    result = notice(body)
    assert (result['parse_status'], result['reason'], result['events']) == (
        'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE', [])
    post_cap = (
        '基金主代码270042。下属分级基金的基金简称人民币A人民币C人民币F人民币T美元A美元C'
        '下属分级基金的交易代码270042006479021778030959000055006480'
        '该分级基金是否暂停大额申购(转换转入、---是--定期定额和不定额投资)'
        '下属分级基金的限制---10,000.00--申购金额(单位:元)'
        '下属分级基金的限制转换转入金额(单位:---10,000.00--元)'
        f'自2026年12月1日起广发纳指{clause},不同份额的申请将单独计算限额。')
    assert notice(post_cap)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    for letter in 'ACDEFIY':
        assert notice(body.replace('份额暂停', f'份额暂停{letter}'))['parse_status'] == 'PENDING'
    for invalid in (body.replace('---是--', '是--是--'), body.replace('---10', '5.00--10'),
                    body + '恢复本基金申购。',
                    body.replace('10,000', '20,000', 1), body.replace('030959', '030958'),
                    body.replace('单独计算', '合并计算'), body + 'F类限额5元。',
                    body.replace('---10,000.00--', '--10,000.00---'),
                    body.replace('10,000.00元', '5,000.00元'), body + '下属分级基金的限制申购金额5.00-----'):
        assert notice(invalid)['parse_status'] == 'PENDING'


def test_guangfa_cap_table_and_class_conflicts():
    body = ('基金主代码270042。下属分级基金的交270042006479021778030959000055006480易代码'
            '该分级基金是否恢复申购(转换转入、是是是---定期定额和不定额投资)。自2026年12月4日起,' + GF_RULE)
    result = december('270042', '1642251', GF_TITLE, body)
    assert result['parse_status'] == 'PARSED'
    assert {e['share_code']: e['limit'] for e in result['events']} == {
        '270042': '5.00', '006479': '5.00', '021778': '200.00'}
    for e in result['events']:
        assert (e['channel'], e['aggregation_codes'], e['threshold_inclusive'], e['effective_date']) == (
            'ALL_CHANNELS', [e['share_code']], True, '2026-12-04')
    heading = '下属分级基金的交易代码'
    codes = '270042006479021778030959000055006480'
    for split in range(1, len(heading) + 1):
        wrapped = body.replace('下属分级基金的交' + codes + '易代码', heading[:split] + codes + heading[split:])
        assert december('270042', '1642251', GF_TITLE, wrapped)['events'] == result['events']
    for old, new in [('是是是---', '是是----'), ('超过5.00', '超过200.00'), ('021778', '999999'),
                     ('单独计算', '合并计算')]:
        assert december('270042', '1642251', GF_TITLE, body.replace(old, new))['parse_status'] == 'PENDING'


def test_huaan_holiday_keeps_both_existing_cny_suspensions():
    from pam.market.fund_announcements import t_share_title
    from pam.market.purchase_monitor_parser import NOTICE_V6_2, parse_notice

    title = ('关于华安纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
             'T类份额2026年境外主要市场节假日暂停申购、赎回及定期定额投资的公告')
    body = (title + '公告送出日期2026年12月18日1.公告基本信息基金主代码040046暂停申购起始日2026年12月25日'
            '下属分级基金的交易代码040046040047014978040048030911该分级基金是否暂停申购是是是是是。'
            '注:自2025年3月5日起暂停了本基金A类美元现钞份额(基金代码:040047)、A类美元现汇份额(基金代码:040048)的申购。'
            '自2026年10月20日起暂停了本基金A类人民币份额(基金代码:040046)、C类人民币份额(基金代码:014978)的申购及定期定额投资。'
            '本公司将暂停本基金T类份额(基金代码:030911)的申购、赎回及定期定额投资业务。日期2026/12/25美国')
    assert t_share_title(title)
    def monitor(text, **kwargs):
        return parse_notice(text, title=title, parent='040046', shares={'040046': 'A', '014978': 'C'},
                            published_on='2026-12-18', **kwargs)
    def current(text):
        return december('040046', '1648913', title, text, day=18)
    result = current(body)
    assert (result['parse_status'], result['reason'], result['events']) == ('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE', [])
    assert monitor(body) == dict(disposition='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE', events=[])
    assert monitor(body, parser_version=NOTICE_V6_2)['disposition'] == 'PENDING'
    for bad in (body.replace('是是是是是', '是是是否是'), body.replace('040047', '040048', 1),
                body.replace('030911)', '030912)'), body.replace('014978)', '040046)'),
                body.replace('10月20日', '10月21日'), body.replace('12月18日', '12月17日'),
                body.replace('12/25', '12/24'), body + '本基金恢复申购。', body + '个人投资者暂停定投。',
                body + 'C类份额调整申购限额。', body + '自2026年12月26日起恢复办理人民币份额申购。'):
        assert current(bad)['parse_status'] == 'PENDING'
        assert monitor(bad)['disposition'] == 'PENDING'

def test_huaan_five_columns_with_dated_history_in_notes():
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION
    from pam.market.purchase_monitor_parser import NOTICE_V8, parse_notice

    fund = '华安纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
    ops = '申购、赎回及定期定额投资'
    title = f'关于{fund}T类份额2026年境外主要市场节假日暂停{ops}的公告'
    def pair(first, second):
        return ','.join(f'{kind}基金份额(基金代码:{code})' for kind, code in (first, second))

    usd = pair(('A类美元现钞', '040047'), ('A类美元现汇', '040048'))
    cny = pair(('A类', '040046'), ('C类', '014978'))
    history = '业务的办理,详情请查阅本公司于{}发布的相关公告'
    stamp = '2026年12月21日'
    body = (f'{title}公告送出日期:{stamp}1.公告基本信息基金主代码040046。'
            '为了保障基金平稳运作,方便投资者办理基金申购、赎回等业务,华安基金管理有限公司决定对处于'
            f'上海证券交易所和深圳证券交易所交易日且同时处于2026年境外主要市场节假日情形暂停{ops}的原因说明的'
            f'{fund}T类份额(基金代码:030911)暂停{ops}业务,并自下一开放日恢复本基金上述业务,届时不再另行公告。'
            '下属分级基金的交易代码040046040047014978040048030911该分级基金是否暂停申购、赎回、定期定额投资是是是是是'
            f'注:{usd}第1页共2页已暂停申购等' + history.format('2025年3月5日') +
            f',{cny}已暂停申购及定期定额投资' + history.format('2026年10月20日') +
            '。2.本基金2026年境外节假日提示如下日期市场2026/12/25美国'
            f'若境外主要市场节假日安排或者其他状况发生变化,或根据法律法规和基金合同的约定,本基金需要调整{ops}业务安排的,'
            f'本公司将另行公告。华安基金管理有限公司{stamp}第2页共2页')

    def both(text, expected):
        announcement = parse('040046', title, text, day='2026-12-21', observed_on=date(2026, 12, 21),
                             parser_version=CURRENT_PARSER_VERSION)
        monitor = parse_notice(text, title=title, parent='040046', shares={'040046': 'A', '014978': 'C'},
                               published_on='2026-12-21', parser_version=NOTICE_V8)
        assert announcement['parse_status'] == monitor['disposition'] == expected
        if expected == 'IRRELEVANT':
            assert monitor['reason'] == announcement['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
            assert not monitor['events'] and not announcement['events']

    both(body, 'IRRELEVANT')
    for old, new in [('主代码040046', '主代码014978'), ('主代码', '主代码040046基金主代码'),
                     ('040047)', '040048)'), ('030911)', '040046)'), ('014978)', '030911)'),
                     ('是是是是是', '是是否是是'), ('现汇', '现钞'), ('下一开放日', '下月'),
                     ('2025年3月5日', '2025年3月6日'), ('10月20日', '10月21日'), ('12/25', '12/26'),
                     ('有限公司' + stamp, '有限公司2026年12月22日'), ('注:', '恢复A类申购。注:')]:
        assert old in body
        both(body.replace(old, new, 1), 'PENDING')
