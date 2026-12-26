from datetime import date
import json

import pytest

from pam.market.eid_product_summaries import catalog_page, summary_identity, subscription_tiers


def test_reviewed_seed_follows_its_module_in_a_runtime_overlay(tmp_path, monkeypatch):
    """The package loader can still refer to the sealed base after __path__ changes."""
    from pathlib import Path
    from importlib import resources
    from pam.market import eid_product_summaries as summaries

    raw = (Path(summaries.__file__).parent / 'data/eid-product-summaries-v1.json').read_bytes()
    overlay = tmp_path / 'overlay'
    (overlay / 'data').mkdir(parents=True)
    (overlay / 'data/eid-product-summaries-v1.json').write_bytes(raw)
    monkeypatch.setattr(summaries, '__file__', str(overlay / 'eid_product_summaries.py'))
    monkeypatch.setattr(resources, 'files', lambda _package: tmp_path / 'sealed-base')

    assert summaries.verified_summaries() == json.loads(raw)['records']
    (overlay / 'data/eid-product-summaries-v1.json').write_bytes(raw + b' ')
    with pytest.raises(ValueError, match='EID_SUMMARY_REVIEWED_SEED_CHANGED'):
        summaries.verified_summaries()


def test_catalog_binds_exact_code_complete_page_and_source_date():
    row = dict(fundCode='017641', reportCode='FA010080', reportName='基金产品资料概要更新',
               reportSendDate='2026-06-05', uploadInfoId=1502144, tableName='PDF')
    raw = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    assert catalog_page('017641', raw, observed_on=date(2026, 11, 6)) == (1, [row])
    with pytest.raises(ValueError):
        catalog_page('019172', raw, observed_on=date(2026, 11, 6))
    with pytest.raises(ValueError):
        catalog_page('017641', raw, observed_on=date(2026, 6, 4))


def test_header_uses_share_code_not_parent_code():
    text = '基金产品资料概要更新\n基金代码 017641\n下属基金交易代码 017643\n交易币种 美元\n二、基金投资与净值表现'
    assert summary_identity(text) == ('017643', 'USD')
    with pytest.raises(ValueError):
        summary_identity(text.replace('017643', '017641 017643'))


def test_product_summary_catalog_accepts_official_shortened_title():
    row = dict(fundCode='017028', reportCode='FA010080', reportName='国泰标普500ETF（A人民币）产品资料概要更新',
               reportSendDate='2026-09-21', uploadInfoId=1581069, tableName='PDF')
    raw = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    assert catalog_page('017028', raw, observed_on=date(2026, 11, 6)) == (1, [row])


def test_share_class_suffixed_code_requires_matching_document_title():
    text = ('天弘标普500发起式证券投资基金（QDII-FOF）(D类份额)基金产品资料概要（更新）'
            '\n基金代码007721\n基金代码D022523\n交易币种人民币\n二、基金投资')
    assert summary_identity(text) == ('022523', 'CNY')
    with pytest.raises(ValueError):
        summary_identity(text.replace('(D类份额)', '(C类份额)'))
    with pytest.raises(ValueError):
        summary_identity(text.replace('基金代码D022523', '基金代码D022523022524'))


def test_catalog_identities_exclude_only_the_t_share_from_a_combined_summary():
    from pam.market.eid_product_summaries import catalog_summary_identities

    text = ('万家纳斯达克100指数基金产品资料概要更新\n送出日期2026年11月30日\n'
            '本概要提供本基金的重要信息。\n基金代码019441\n'
            '下属基金简称 万家纳指(QDII)A 下属基金代码019441\n'
            '下属基金简称 万家纳指(QDII)C 下属基金代码019442\n'
            '下属基金简称 万家纳指(QDII)T 下属基金代码031256\n交易币种人民币\n二、基金投资')
    row = dict(fundCode='019441', reportSendDate='2026-11-30')
    shares = {'019441': {'parent_code': '019441'}, '019442': {'parent_code': '019441'}}

    assert catalog_summary_identities(text, row=row, shares=shares) == [('019441', 'CNY'), ('019442', 'CNY')]


@pytest.mark.parametrize('issue', ['parent', 'date', 'currency', 'admitted_share', 'other_share'])
def test_catalog_identities_do_not_skip_an_unverified_suffixed_t_document(issue):
    from pam.market.eid_product_summaries import catalog_summary_identities

    text = ('天弘标普500发起式基金（T类份额）基金产品资料概要更新\n送出日期2026年12月1日\n'
            '本概要提供本基金的重要信息。\n基金代码007721\n'
            '基金简称T 天弘标普500发起T 基金代码T 031530\n交易币种人民币\n二、基金投资')
    row = dict(fundCode='018043' if issue == 'parent' else '007721',
               reportSendDate='2026-12-02' if issue == 'date' else '2026-12-01')
    shares = {'007721': {'parent_code': '007721'}}
    if issue == 'currency':
        text = text.replace('人民币', '美元')
    if issue == 'admitted_share':
        text = text.replace('031530', '007722')
        shares['007722'] = {'parent_code': '007721'}
    if issue == 'other_share':
        text = text.replace('交易币种', '基金代码D022523\n交易币种')

    with pytest.raises(ValueError, match='EID_FEE_ADVISORY_IDENTITY'):
        catalog_summary_identities(text, row=row, shares=shares)


def test_single_code_class_specific_summary_is_bound_to_the_class():
    text = ('南方纳斯达克100指数发起式证券投资基金（QDII）（I类份额）基金产品资料概要（更新）'
            '\n基金简称南方纳斯达克100指数发起（QDII）I 基金代码021000\n交易币种人民币\n二、基金投资')
    assert summary_identity(text) == ('021000', 'CNY')
    with pytest.raises(ValueError):
        summary_identity(text.replace('021000', '016452'))
    with pytest.raises(ValueError):
        summary_identity(text.replace('（I类份额）', ''))


def test_reviewed_unlettered_single_class_uses_its_only_exact_code():
    text = '国泰纳斯达克100指数证券投资基金基金产品资料概要更新\n基金代码160213\n交易币种人民币\n二、投资'
    assert summary_identity(text) == ('160213','CNY')
    with pytest.raises(ValueError):
        summary_identity(text.replace('160213', '017641'))


def test_combined_summary_binds_both_exact_codes_and_their_own_annual_tables():
    from pam.market.eid_product_summaries import summary_identities, parse_summary
    text = ('万家纳斯达克100指数型发起式证券投资基金(QDII)基金产品资料概要更新\n'
            '送出日期2026年10月20日\n'
            '下属基金代码019441\n下属基金代码019442\n交易币种人民币\n二、基金投资\f'
            '万家纳斯达克100指数发起式(QDII)A\n基金运作综合费率（年化）\n持有期间0.68%\n'
            '万家纳斯达克100指数发起式(QDII)C\n基金运作综合费率（年化）\n持有期间0.88%\n注：按年报测算。\n四、风险')
    assert summary_identities(text) == [('019441','CNY'), ('019442','CNY')]
    with pytest.raises(ValueError):
        summary_identity(text)
    for code, expected in [('019441','0.68'), ('019442','0.88')]:
        parsed = parse_summary(code, text, row=dict(uploadInfoId=1595421, reportSendDate='2026-10-20', reportName='基金产品资料概要'), body_sha256='a'*64)
        assert parsed['comprehensive_rate'] == expected
        assert parsed['comprehensive_rate_page'] == 2


def test_morgan_amount_tiers_are_contiguous_and_not_redemption_fees():
    text = '''基金销售相关费用
    0元≤M＜50万元 1.20%
    申购费 50万元≤M＜100万元 0.80%
    （前收费）100万元≤M＜500万元 0.30%
    M≥500万元 1000元/笔
    赎回费 0天≤N＜7天 1.50%
    基金运作相关费用 管理费 0.50%'''
    result = subscription_tiers('017641', text)
    assert result[0] == dict(lower='0', upper='500000', kind='RATE', value='0.012')
    assert result[-1] == dict(lower='5000000', upper=None, kind='FIXED', value='1000')
    with pytest.raises(ValueError):
        subscription_tiers('017641', text.replace('50万元≤', '60万元≤'))


def test_fullgoal_uses_ordinary_investor_column():
    text = '''基金销售相关费用
    费率（普通客户） 费率（特定客户）
    M＜100万 1.2% 0.12%
    申购费（前端）100万≤M＜500万 0.8% 0.08%
    M≥500万 1000元/笔 1000元/笔
    赎回费 N＜7天 1.5%
    基金运作相关费用 管理费 0.15%'''
    assert subscription_tiers('021707', text)[0]['value'] == '0.012'
    with pytest.raises(ValueError):
        subscription_tiers('021707', text.replace('普通客户', '未明确客户'))


GOLD_1650501 = (
    '易方达黄金ETF联接A基金产品资料概要更新\n送出日期：2026年12月22日\n本概要提供本基金的重要信息。\n'
    '基金代码000307 下属基金代码000307 交易币种人民币\n二、投资信息\n\f 2 / 4\n'
    '基金销售相关费用\nM < 100 万元 1.00% 非特定投资群体\n'
    '100 万元 ≤ M < 500 万元 0.50% 非特定投资群体\n'
    'M ≥ 500 万元   按笔收取，1000 非特定投资群体 \n\x0c 3 / 4 \n \n元/笔 \n'
    'M ≥ 500 万元 100元/笔 特定投资群体\n基金运作相关费用\n基金运作综合费率（年化）0.66%')


def test_000307_1650501_fixed_fee_across_pages_preserves_source_and_ordinary_tiers():
    from pam.market.eid_product_summaries import parse_summary
    result = parse_summary('000307', GOLD_1650501, body_sha256='a'*64, row=dict(
        uploadInfoId=1650501, reportSendDate='2026-12-22', reportName='易方达黄金ETF联接A基金产品资料概要更新'))
    assert result['subscription'] == [
        dict(lower='0', upper='1000000', kind='RATE', value='0.01'),
        dict(lower='1000000', upper='5000000', kind='RATE', value='0.005'),
        dict(lower='5000000', upper=None, kind='FIXED', value='1000')]
    assert result['subscription_reason'] is None
    assert '\f 3 / 4 ' in result['legal_fee_excerpt']
    assert result['fee_pages'] == [2] and result['comprehensive_rate_page'] == 3


@pytest.mark.parametrize('invalid', ['3 / 4元', '费率3/4', '3/4%', '3.4'])
def test_000307_does_not_discard_non_page_lines(invalid):
    with pytest.raises(ValueError, match='FEE_AMBIGUOUS'):
        subscription_tiers('000307', GOLD_1650501.replace('3 / 4', invalid))


def test_000307_advisory_only_1650499_is_not_the_ordinary_share():
    from pam.market.confirmed_funds import catalog
    from pam.market.eid_product_summaries import catalog_summary_identities
    from tests.unit.test_advisory_fee_documents import document

    text = document('000307', '下属基金简称 易方达黄金ETF联接T 下属基金代码 030475',
                    date_line='送出日期：2026年12月22日')
    row = dict(fundCode='000307', uploadInfoId=1650499, reportSendDate='2026-12-22')
    assert catalog_summary_identities(text, row=row, shares=catalog()['shares']) == []


def test_unknown_format_never_becomes_zero():
    with pytest.raises(ValueError):
        subscription_tiers('017641', '申购费未提供')


def test_comprehensive_rate_is_annual_disclosed_value_with_its_page():
    from pam.market.eid_product_summaries import comprehensive_fee
    result = comprehensive_fee('管理费0.5%\f基金运作综合费率（年化）\n0.66%\n注：按年报测算。')
    assert result['comprehensive_rate'] == '0.66'
    assert result['comprehensive_rate_page'] == 2
    assert result['comprehensive_rate_reason'] is None


def test_note_repeating_annual_rate_label_does_not_create_another_table():
    from pam.market.eid_product_summaries import comprehensive_fee
    text = ('基金运作综合费用测算\n基金运作综合费率（年化）\n0.66%\n'
            '注：基金运作综合费率（年化）测算日期为2026年08月13日；基金运作综合费率（年化）测算结果可能高于实际费率。')
    assert comprehensive_fee(text)['comprehensive_rate'] == '0.66'


def test_comprehensive_rate_not_measured_note_overrides_printed_number():
    from pam.market.eid_product_summaries import comprehensive_fee
    result = comprehensive_fee('基金运作综合费率（年化）0.29%\n注：本基金暂未披露过年度报告，暂无综合费率测算。\n四、风险')
    assert result['comprehensive_rate'] is None
    assert result['disclosed_comprehensive_rate'] == '0.29'
    assert result['comprehensive_rate_reason'] == 'EID_COMPREHENSIVE_NOT_MEASURED'


@pytest.mark.parametrize('text', [
    '基金运作相关费用 管理费0.5% 托管费0.1%',
    '基金运作综合费率（年化）A0.6% C0.8%',
    '基金运作综合费率（年化）未披露\n注：其他运作费用占比0.02%',
    '基金运作综合费率（年化）-0.66%',
])
def test_comprehensive_fee_never_uses_component_or_ambiguous_value(text):
    from pam.market.eid_product_summaries import comprehensive_fee
    assert comprehensive_fee(text)['comprehensive_rate'] is None


def test_separate_dash_placeholder_cell_is_not_a_negative_rate():
    from pam.market.eid_product_summaries import comprehensive_fee
    assert comprehensive_fee('基金运作综合费率（年化）\n-                         0.68%')['comprehensive_rate'] == '0.68'


def test_parse_unknown_subscription_preserves_comprehensive_rate():
    from pam.market.eid_product_summaries import parse_summary
    text = ('基金产品资料概要更新\n送出日期2026年06月01日\n下属基金代码008971\n交易币种人民币\n二、投资'
            '\n基金运作综合费率（年化）0.88%\n注：按年报测算。')
    result = parse_summary('008971', text, row=dict(uploadInfoId=1, reportSendDate='2026-06-01', reportName='概要'), body_sha256='a'*64)
    assert result['subscription'] == []
    assert result['subscription_reason'] == 'EID_SUMMARY_LAYOUT_UNSUPPORTED'
    assert result['comprehensive_rate'] == '0.88'
    assert result['field_evidence']['comprehensive_rate'] == dict(
        source_url=result['source_url'], publication_date='2026-06-01', body_sha256='a'*64, pages=[1])


def test_verified_summary_selects_latest_date_then_appended_revision(monkeypatch):
    import pam.market.eid_product_summaries as module
    rows = [dict(code='017641', publication_date='2026-06-05', revision='old'),
            dict(code='017641', publication_date='2026-06-05', revision='reviewed'),
            dict(code='017641', publication_date='2025-06-01', revision='historical')]
    monkeypatch.setattr(module, 'verified_summaries', lambda: rows)
    assert module.verified_summary('017641')['revision'] == 'reviewed'
    assert module.verified_summary('000307') is None


def test_collector_selects_latest_exact_share_and_preserves_catalog_hash():
    from datetime import datetime, timezone
    from hashlib import sha256
    from types import SimpleNamespace
    from pam.market.eid_product_collection import collect_product_summary
    rows = [dict(fundCode='017641', reportCode='FA010080', reportName='基金产品资料概要更新',
                 reportSendDate=day, uploadInfoId=ident, tableName='PDF')
            for ident, day in ((9003, '2026-10-01'), (9002, '2026-09-01'), (9001, '2026-08-01'))]
    raw = json.dumps(dict(iTotalRecords=3, aaData=rows)).encode()
    requested = []
    class Client:
        def get(self, request, *, guard):
            requested.append((request.kind, request.offset))
            body = raw if request.kind == 'summary' else str(request.offset).encode()
            return SimpleNamespace(body=body, url=request.url, fetched_at=datetime(2026,11,6,tzinfo=timezone.utc))
    def extract(body):
        code = '019305' if body == b'9003' else '017641'
        day = '2026年10月01日' if body == b'9003' else '2026年09月01日'
        return (f'基金产品资料概要更新\n送出日期{day}\n下属基金交易代码{code}\n交易币种人民币\n二、投资\n'
                '基金销售相关费用\nM<500万元 1.20%\nM≥500万元 1000元/笔\n'
                '基金运作相关费用\n基金运作综合费率（年化）0.66%')
    parsed, evidence = collect_product_summary('017641', client=Client(), guard=lambda:None, observed_on=date(2026,11,6), extract=extract)
    assert parsed['publication_date'] == '2026-09-01'
    assert requested == [('summary',0), ('document',9003), ('document',9002)]
    assert parsed['catalog_sha256'] == sha256(raw).hexdigest()
    assert parsed['catalog_sha256s'] == [sha256(raw).hexdigest()]


def test_collector_does_not_fall_back_past_unreadable_newer_document():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from pam.market.eid_product_collection import collect_product_summary
    row = dict(fundCode='017641', reportCode='FA010080', reportName='基金产品资料概要更新',
               reportSendDate='2026-10-01', uploadInfoId=9003, tableName='PDF')
    raw = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    class Client:
        def get(self, request, *, guard):
            return SimpleNamespace(body=raw if request.kind == 'summary' else b'pdf',
                                   url=request.url, fetched_at=datetime(2026,11,6,tzinfo=timezone.utc))
    with pytest.raises(ValueError, match='EID_SUMMARY_HEADER_MISSING'):
        collect_product_summary('017641', client=Client(), guard=lambda:None, observed_on=date(2026,11,6), extract=lambda _: 'unreadable')


def test_summary_rejects_catalog_date_not_matching_the_document_publication():
    from pam.market.eid_product_summaries import parse_summary
    text = ('基金产品资料概要更新\n送出日期2026年06月05日\n下属基金代码017641\n交易币种人民币\n二、投资')
    with pytest.raises(ValueError, match='EID_SUMMARY_PUBLICATION_DATE_MISMATCH'):
        parse_summary('017641', text, row=dict(uploadInfoId=1,reportName='概要',reportSendDate='2026-06-04'), body_sha256='a'*64)


def test_fullgoal_title_publication_is_not_its_information_cutoff():
    from pam.market.eid_product_summaries import parse_summary
    text = ('富国中证红利低波动联接基金（A类份额）基金产品资料概要更新\n'
            '2026年08月12日（信息截至：2026年08月11日）\n本概要提供本基金的重要信息。\n'
            '份额代码021707\n交易币种人民币\n二、投资')
    row = dict(uploadInfoId=1550527, reportName='概要',reportSendDate='2026-08-12')
    result = parse_summary('021707', text, row=row, body_sha256='a'*64)
    assert result['document_publication_date'] == '2026-08-12'
    assert result['information_as_of'] == '2026-08-11'
    with pytest.raises(ValueError, match='EID_SUMMARY_PUBLICATION_DATE_MISMATCH'):
        parse_summary('021707', text, row=dict(row,reportSendDate='2026-08-11'), body_sha256='a'*64)


def _captured_summary_text(code):
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    evidence = root / 'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106'
    records = json.loads((evidence/'all-reviewed-records.json').read_text(encoding='utf-8'))
    record = next(r for r in records if r['code'] == code)
    return (evidence/record['evidence_path']).with_suffix('.txt').read_text(encoding='utf-8')


@pytest.mark.parametrize('code', [
    '006075','006479','007722','008971','012860','012870','015300','016057','016453',
    '017030','018044','018065','018738','018967','019173','019305','019442','019525',
    '019548','021000','021773','021778','022523','022525','022664','024237',
])
def test_reviewed_explicit_zero_purchase_statement(code):
    assert subscription_tiers(code, _captured_summary_text(code)) == [dict(lower='0',upper=None,kind='RATE',value='0')]


@pytest.mark.parametrize('code,first,last', [
    ('000834','0.012','1000'), ('007721','0.01','1000'), ('015299','0.012','1000'),
    ('016055','0.01','300'), ('016452','0.012','1000'), ('016532','0.01','1000'),
    ('017028','0.01','100'), ('018043','0.01','1000'), ('018064','0.012','1000'),
    ('018966','0.012','1000'), ('019524','0.012','1000'), ('019547','0.012','1000'),
    ('019736','0.012','1000'), ('040046','0.012','1000'), ('050025','0.012','1000'),
    ('160213','0.015','1000'), ('270042','0.013','1000'), ('539001','0.012','1000'),
    ('161125','0.012','1000'), ('161130','0.012','1000'),
    ('019441','0.01','1000'), ('020602','0.012','1000'),
])
def test_reviewed_ordinary_purchase_table_not_special_customer_or_initial_offering(code,first,last):
    result = subscription_tiers(code, _captured_summary_text(code))
    assert result[0]['value'] == first and result[0]['kind'] == 'RATE'
    assert result[-1]['value'] == last and result[-1]['kind'] == 'FIXED'
    assert result[0]['lower'] == '0' and result[-1]['upper'] is None


@pytest.mark.parametrize('code',['012752','014978','016533','019737','021838','023422'])
def test_missing_purchase_statement_in_redemption_only_table_is_unknown(code):
    with pytest.raises(ValueError):
        subscription_tiers(code, _captured_summary_text(code))


@pytest.mark.parametrize('sales', [
    '特定客户C类份额不收取申购费',
    '本基金C类份额不收取申购费\n申购费0.5%',
])
def test_zero_claim_is_not_taken_from_special_customers_or_conflicting_purchase_rate(sales):
    with pytest.raises(ValueError):
        subscription_tiers('006075','基金销售相关费用\n'+sales+'\n基金运作相关费用')


def test_reviewed_package_preserves_legacy_and_has_complete_latest_exact_share_evidence():
    from pathlib import Path
    from hashlib import sha256
    from pam.market.fund_fee_contracts import fee_codes
    from pam.market.eid_product_summaries import verified_summaries, verified_summary, summary_identities, parse_summary
    root = Path(__file__).resolve().parents[3]
    evidence = root/'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106'
    legacy = json.loads((evidence/'receipt.json').read_text(encoding='utf-8'))['records']
    rows = verified_summaries()
    assert rows[:4] == legacy and len(rows) == 62
    receipt = json.loads((evidence/'all-collection-receipt.json').read_text(encoding='utf-8'))
    assert receipt['verified_exact_shares'] == 58 and receipt['known_comprehensive_rates'] == 57
    assert set(r['code'] for r in receipt['coverage']) == set(fee_codes())
    documents = {str(r['row']['uploadInfoId']):r for r in receipt['documents']}
    latest = [verified_summary(code) for code in fee_codes()]
    assert sum(bool(r['subscription']) for r in latest) == 52
    assert [r['code'] for r in latest if r['comprehensive_rate'] is None] == ['021707']
    for row in latest:
        path = evidence/row['evidence_path']
        assert sha256(path.read_bytes()).hexdigest() == row['body_sha256']
        text = path.with_suffix('.txt').read_text(encoding='utf-8')
        assert (row['code'],'CNY') in summary_identities(text)
        ident = row['source_url'].split('=')[-1]
        parsed = parse_summary(row['code'],text,row=documents[ident]['row'],body_sha256=row['body_sha256'])
        for key,value in parsed.items():
            assert row[key] == value, (row['code'],key)
