from decimal import localcontext
from unittest import TestCase

from pam.market.purchase_monitor_parser import parse_notice


def _both(parent, title, body, stamp, instance):
    from datetime import date
    from hashlib import sha256
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION, parse_announcement
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_parser import NOTICE_V11
    from pam.market.purchase_monitor_store import _validate_event

    shares = universe()[parent]['shares']
    report = parse_announcement(parent, title=title, text=body, source_date=stamp, instance_id=instance,
        observed_on=date.fromisoformat(stamp), body_sha256=sha256(body.encode()).hexdigest(),
        parser_version=CURRENT_PARSER_VERSION)
    monitor = parse_notice(body, parent=parent, title=title, published_on=stamp,
                           shares=shares, parser_version=NOTICE_V11)
    assert report['parse_status'] == monitor['disposition'], (parent, report['reason'], monitor['reason'])
    for event in monitor['events']:
        _validate_event(event, shares, NOTICE_V11)
    if report['parse_status'] == 'PARSED':
        assert {(e['share_code'], e['operation'], e['limit'], e['effective_date']) for e in monitor['events']} == {
            (e['share_code'], op, e['limit'], e['effective_date'])
            for e in report['events'] for op in ('PURCHASE', 'DCA')}
    return report


def test_2027_foreign_holidays_both_paths():
    from pam.market.confirmed_funds import catalog
    cases = [
        ('016452', '1665808', '关于', '境外主要市场节假日申购赎回安排', '南方基金管理股份有限公司'),
        ('270042', '1700819', '关于', '境外主要交易市场节假日暂停申购赎回等业务', '广发基金管理有限公司'),
        ('539001', '1678145', '建信基金管理有限责任公司关于', '因境外主要交易市场休市暂停申购、赎回等业务', '建信基金管理有限责任公司'),
        ('019524', '1650056', '', '境外主要投资场所节假日暂停申购(含定期定额投资)和赎回业务', '华泰柏瑞基金管理有限公司'),
    ]
    for parent, doc, prefix, suffix, manager in cases:
        title = prefix + catalog()['parents'][parent]['detail']['fields']['sp_fundName'] + '2027年' + suffix + '的公告'
        for extra in ('', '申购金额为2元', '直销渠道', '限额调整', '继续暂停定投'):
            body = title + '境外节假日暂停本基金申购、赎回。' + extra + manager + '2026年12月29日'
            report = _both(parent, title, body, '2026-12-29', doc)
            if extra:
                assert report['parse_status'] == 'PENDING'
            else:
                assert report['reason'] == 'FOREIGN_HOLIDAY_CALENDAR_ONLY' and not report['events']


def test_december_exact_cny_tables_both_paths():
    from pam.market.confirmed_funds import catalog
    cases = [
        ('016452', '1691788', '关于调整', '申购、定投及转换转入业务金额限制的公告', '2026-12-30',
         '调整大额申购起始日2026年12月31日调整大额定投起始日2026年12月31日'
         '下属基金份额的代码016452016453032025021000该基金份额的限制金额2元2元2元40元'
         '调整后本基金A类、C类、T类基金份额限额2元，I类基金份额限额40元，各类基金份额的申请金额每类单独计算。'
         '不超过2元(含2元)。不超过40元(含40元)。', {'016452': '2', '016453': '2', '021000': '40'}),
        ('019736', '1677460', '', '暂停申购、定期定额投资业务的公告', '2026-12-30',
         '暂停申购起始日2026年12月31日暂停定期定额投资起始日2026年12月31日'
         '下属分级基金的交易代码019736019737是否暂停申购是是', {'019736': None, '019737': None}),
        ('019524', '1656273', '', 'I类份额暂停申购(含定期定额投资)业务的公告', '2026-12-28',
         '下属分级基金的交易代码019524019525022664032048该分级基金是否暂否否是否停申购'
         '决定自2027年1月4日起暂停本基金I类份额的基金申购(含定期定额投资)业务。', {'022664': None}),
        ('018966', '1639326', '关于', 'T类份额暂停申购、定期定额投资业务的公告', '2026-12-01',
         '基金主018966代码'
         '基金份额018966018967018969018968021773030574该基金份额是否暂停-----是。'
         '本基金人民币T暂停申购、定期定额投资业务期间，其他业务仍照常办理。', {}),
    ]
    for parent, doc, prefix, suffix, stamp, table, expected in cases:
        title = prefix + catalog()['parents'][parent]['detail']['fields']['sp_fundName'] + suffix
        main_clause = '' if '基金主' + parent + '代码' in table else '基金主代码' + parent
        body = title + '公告送出日期:2026年12月' + stamp[-2:] + '日' + main_clause + table
        report = _both(parent, title, body, stamp, doc)
        if expected:
            assert report['parse_status'] == 'PARSED'
            assert {e['share_code']: e['limit'] for e in report['events']} == expected
            assert {e['effective_date'] for e in report['events']} == {
                '2027-01-04' if parent == '019524' else '2026-12-31'}
        else:
            assert report['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE' and not report['events']
        for extra in ('直销渠道', '各类基金份额合并计算', '另限额5元'):
            assert _both(parent, title, body + extra, stamp, doc)['parse_status'] == 'PENDING'


LIMIT_TITLE = '关于示例联接基金暂停大额申购、转换转入及定期定额投资业务的公告'
REMOVE_TITLE = '关于示例联接基金恢复大额申购、转换转入及定期定额投资业务的公告'
OPERATIONS = '申购、转换转入及定期定额投资业务'
CLASSES = {'123456': 'A', '123457': 'C'}
TABLE = '下属分级基金的交易代码 123456 123457'
LIMITS = (
    '下属分级基金的限制申购金额（单位：元） 10,000,000.00 10,000,000.00\n'
    '下属分级基金的限制转换转入金额 10,000,000.00 10,000,000.00（单位：元）\n'
    '下属分级基金的限制大额定期定额投资金额（单位：元） 10,000,000.00 10,000,000.00\n'
)
LIMIT = (
    '本基金管理人决定自2026年11月17日起暂停接受单个基金账户对本基金单个基金份额'
    '日累计金额超过1,000万元（不含1,000万元）的' + OPERATIONS + '申请。\n'
    '自2026年11月17日起，在暂停本基金大额业务期间，本基金单日单个基金账户单个基金份额'
    '累计金额1,000万元（含1,000万元）以下的' + OPERATIONS + '以及赎回业务正常办理。'
)
RESUME = (
    '本基金管理人原决定自2026年11月17日起暂停接受单个基金账户对本基金单个基金份额'
    '日累计金额超过1,000万元（不含1,000万元）的' + OPERATIONS + '申请（详见2026年11月17日公告）；'
    '本基金管理人现决定自2026年11月23日起恢复接受单个基金账户对本基金单个基金份额'
    '日累计金额超过1,000万元（不含1,000万元）的' + OPERATIONS + '申请。'
)


class PurchaseMonitorNoticeTest(TestCase):
    def read(self, title, body, *, day='2026-11-17', shares=CLASSES, body_parent='123456'):
        year, month, number = day.split('-')
        prefix = f'{title}\n公告送出日期：{year}年{int(month)}月{int(number)}日\n基金主代码 {body_parent}\n'
        return parse_notice(prefix + body, title=title, parent='123456', shares=shares, published_on=day)

    def test_daily_account_limit_binds_both_shares_and_each_operation(self):
        result = self.read(LIMIT_TITLE, TABLE + '\n该分级基金是否暂停大额申购、转换转入、定期定额投资 是 是\n'
                           + LIMITS + LIMIT)
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(result['events'], [
            dict(share_code=code, operation=operation, customer='ALL', channel='ALL',
                 effect='LIMITED', effective_date='2026-11-17', end_date=None, limit='10000000',
                 inclusive=True, aggregation='DAILY_ACCOUNT_SHARE', previous_effective_date=None)
            for code in ('123456', '123457') for operation in ('PURCHASE', 'DCA', 'TRANSFER_IN')
        ])

    def test_removal_keeps_exact_cap_terms_and_new_effective_date(self):
        result = self.read(REMOVE_TITLE, TABLE + '\n该分级基金是否恢复大额申购、转换转入及定期定额投资 是 是\n'
                           + RESUME, day='2026-11-20')
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(len(result['events']), 6)
        for event in result['events']:
            self.assertEqual((event['effect'], event['effective_date'], event['end_date']),
                             ('LIMIT_REMOVED', '2026-11-23', None))
            self.assertEqual((event['limit'], event['inclusive'], event['aggregation'], event['previous_effective_date']),
                             ('10000000', True, 'DAILY_ACCOUNT_SHARE', '2026-11-17'))

    def test_pdf_extraction_interleaves_cap_amounts_and_approval_with_table_labels(self):
        body = (TABLE + '\n该分级基金是否暂停大额申购、    是   是\n转换转入、定期定额   投资\n'
                '下属分级基金的限制申购金额 10,000,000.00  10,000,000.00\n（单位：元）\n\f\n'
                '下属分级基金的限制转换转入 10,000,000.00  10,000,000.00\n金额（单位：元）\n'
                '下属分级基金的限制大额定期 10,000,000.00  10,000,000.00\n定额投资（单位：元）\n'
                '2. 其他需要提示的事项\n' + LIMIT)
        result = self.read(LIMIT_TITLE, body)
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(len(result['events']), 6)

        body = (TABLE + '\n该分级基金是否恢复大额申购、转    是    是\n换转入 及 定期定额投资\n'
                '2. 其他需要提示的事项\n' + RESUME)
        result = self.read(REMOVE_TITLE, body, day='2026-11-20')
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(len(result['events']), 6)

    def test_removal_with_mismatched_reference_is_pending(self):
        body = TABLE + '\n该分级基金是否恢复大额申购、转换转入及定期定额投资 是 是\n' + RESUME.replace(
            '日累计金额超过1,000万元（不含1,000万元）的', '日累计金额超过2,000万元（不含2,000万元）的', 1)
        self.assertEqual(self.read(REMOVE_TITLE, body, day='2026-11-20')['disposition'], 'PENDING')

    def test_partial_or_ambiguous_cap_does_not_leak_positive_events(self):
        header = TABLE + '\n该分级基金是否暂停大额申购、转换转入、定期定额投资 是 是\n'
        for body in (
            header + LIMITS + LIMIT.replace('1,000万元（含1,000万元）', '900万元（含900万元）'),
            header + LIMITS + LIMIT.replace('以下的', '以上的'),
            header + LIMITS + LIMIT.replace('本基金管理人决定自', '本基金管理人仅对部分销售渠道决定自'),
            header.replace('是 是', '是 否') + LIMITS + LIMIT,
            header.replace('123457', '123458') + LIMITS + LIMIT,
            header + LIMITS.replace('10,000,000.00', '9,000,000.00', 1) + LIMIT,
            header + LIMITS + LIMIT + '自2026年11月17日起暂停办理本基金的所有申购。',
        ):
            with self.subTest(body=body):
                result = self.read(LIMIT_TITLE, body)
                self.assertEqual((result['disposition'], result['events']), ('PENDING', []))

    def test_amount_round_trip_ignores_callers_decimal_precision(self):
        body = (TABLE + '\n该分级基金是否暂停大额申购、转换转入、定期定额投资 是 是\n' + LIMITS + LIMIT)
        body = body.replace('1,000万元', '1,234.56万元').replace('10,000,000.00', '12,345,600.00')
        with localcontext() as context:
            context.prec = 3
            result = self.read(LIMIT_TITLE, body)
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual({event['limit'] for event in result['events']}, {'12345600'})

    def test_single_share_personal_purchase_suspension_does_not_suspend_dca(self):
        title = '关于示例基金暂停接受个人投资者申购业务的公告'
        result = self.read(title, '本基金管理人决定自2026年11月18日起暂停接受个人投资者的申购业务申请。',
                           shares={'123456': 'A'})
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(result['events'], [dict(share_code='123456', operation='PURCHASE', customer='PERSONAL',
                                               channel='ALL', effect='SUSPENDED', effective_date='2026-11-18',
                                               end_date=None, limit=None, inclusive=None, aggregation=None,
                                               previous_effective_date=None)])

    def test_temporary_direct_dca_suspension_has_inclusive_end(self):
        title = '关于示例基金暂停定期定额投资业务的公告'
        body = '本基金管理人决定自2026年11月18日起至2026年11月20日止暂停办理本基金直销渠道的定期定额投资业务。'
        result = self.read(title, body, shares={'123456': 'A'})
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual(result['events'], [dict(share_code='123456', operation='DCA', customer='ALL',
                                               channel='MANAGER_OWN_DIRECT', effect='SUSPENDED',
                                               effective_date='2026-11-18', end_date='2026-11-20',
                                               limit=None, inclusive=None, aggregation=None, previous_effective_date=None)])

    def test_open_requires_explicit_unrestricted_supported_operation(self):
        title = '关于示例基金恢复申购业务的公告'
        body = '本基金管理人决定自2026年11月18日起恢复办理本基金申购业务，且不设申购金额限制。'
        evidence = self.read(title, body, shares={'123456': 'A'})
        self.assertEqual([e['effect'] for e in evidence['events']], ['OPEN'])
        ambiguous = self.read(title, body.replace('，且不设申购金额限制', ''), shares={'123456': 'A'})
        self.assertEqual((ambiguous['disposition'], ambiguous['events']), ('PENDING', []))

    def test_institution_only_change_cannot_supply_personal_status(self):
        title = '关于示例基金暂停机构投资者大额申购业务的公告'
        body = '本基金管理人决定自2026年11月18日起暂停接受机构投资者大额申购业务，个人投资者申购业务不受影响。'
        result = self.read(title, body)
        self.assertEqual((result['disposition'], result['events']), ('IRRELEVANT', []))
        mixed = self.read(title, body.replace('个人投资者申购业务不受影响', '暂停个人投资者申购业务'))
        self.assertEqual((mixed['disposition'], mixed['events']), ('PENDING', []))
        general = self.read(title, body + '自2026年11月18日起暂停办理本基金申购业务。')
        self.assertEqual((general['disposition'], general['events']), ('PENDING', []))
        undisclosed = self.read(title, body.replace('个人投资者申购业务不受影响', '暂停个人客户申购业务'))
        self.assertEqual((undisclosed['disposition'], undisclosed['events']), ('PENDING', []))

    def test_marketing_and_redemption_do_not_supply_status(self):
        for title in ('关于示例基金申购费率优惠活动的公告', '关于示例基金暂停申购费率优惠活动的公告',
                      '关于示例基金开放赎回、转换转出业务的公告',
                      '关于示例基金基金经理变更的公告'):
            with self.subTest(title=title):
                result = self.read(title, '')
                self.assertEqual((result['disposition'], result['events']), ('IRRELEVANT', []))

    def test_unrecognized_purchase_layout_is_pending(self):
        for title, body in ((LIMIT_TITLE, LIMITS), ('关于示例基金申购事项的公告', '本公告仅供参考。'),
                            ('关于示例基金恢复申购业务的公告', '自2026年11月18日起恢复部分销售渠道申购。')):
            with self.subTest(title=title):
                result = self.read(title, body)
                self.assertEqual((result['disposition'], result['events']), ('PENDING', []))

    def test_body_parent_and_publication_date_must_match_catalog(self):
        title = '关于示例基金暂停申购业务的公告'
        body = '本基金管理人决定自2026年11月18日起暂停办理本基金申购业务。'
        wrong_parent = self.read(title, body, shares={'123456': 'A'}, body_parent='123457')
        self.assertEqual((wrong_parent['disposition'], wrong_parent['events']), ('PENDING', []))
        conflict = self.read(title, body + '公告送出日期：2026年11月18日', shares={'123456': 'A'})
        self.assertEqual((conflict['disposition'], conflict['events']), ('PENDING', []))

    def test_continuing_single_share_suspension_uses_original_effective_date(self):
        title = '关于示例黄金基金（LOF）暂停申购（含定期定额投资）业务的提示性公告'
        body = (f'{title}\n基金代码：123456）自2026年2月3日起暂停申购（含定期定额投资）业务。'
                '本基金继续暂停申购（含定期定额投资）业务。'
                '赎回业务正常办理。恢复办理本基金的申购（含定期定额投资）业务的具体时间将另行公告。'
                '\n示例基金管理公司\n2026年11月13日')
        result = parse_notice(body, title=title, parent='123456', shares={'123456': 'BASE'}, published_on='2026-11-13')
        self.assertEqual(result['disposition'], 'PARSED')
        self.assertEqual([(e['operation'], e['effect'], e['effective_date']) for e in result['events']],
                         [('PURCHASE', 'SUSPENDED', '2026-02-03'), ('DCA', 'SUSPENDED', '2026-02-03')])
        unconfirmed = parse_notice(body.replace('继续暂停', '曾暂停'), title=title,
                                   parent='123456', shares={'123456': 'BASE'}, published_on='2026-11-13')
        self.assertEqual((unconfirmed['disposition'], unconfirmed['events']), ('PENDING', []))
        conflicting_parent = parse_notice('基金主代码123457\n' + body, title=title,
                                          parent='123456', shares={'123456': 'BASE'}, published_on='2026-11-13')
        self.assertEqual((conflicting_parent['disposition'], conflicting_parent['events']), ('PENDING', []))
