"""Synthetic positional excerpts, no downloaded documents or live sources."""
from datetime import date
from decimal import Decimal
import io

import pytest

from pam.market.fund_portfolio_parsers import extract_layout, parse_layout, parse_report

TITLE = '2026年第3季度报告'


def line(text):
    return [(42, text)]


def cover(parent, share=None, title=TITLE, end='2026年9月30日'):
    rows = [line('测试基金' + title), line('报告期末：' + end), line('基金管理人：示例'),
            line('§2 基金产品概况'), line('2.1 基金基本情况'), [(42, '基金主代码'), (180, parent)]]
    if share:
        rows += [[(42, '下属分级基金的交易代码'), (180, parent), (260, share)]]
    return rows


def stocks(section='5.3', label='占基金资产净值比例（%）'):
    return [line(section + ' 期末按公允价值占基金资产净值比例大小排序的前十名股票投资明细'),
            [(40, '序号'), (100, '股票代码'), (180, '股票名称'), (320, '公允价值'), (470, label)]]


def stock(i, code, weight='3.14'):
    return [(40, str(i)), (100, code), (180, '测试'), (320, '1,200.00'), (470, weight)]


@pytest.mark.parametrize('parent,share', [('016452', '016453'), ('020602', '020603'), ('161125', None)])
def test_qdii_wrapped_and_empty_chinese(parent, share):
    pages = [cover(parent, share) + [line('5.4 期末前十名权益投资明细'),
        [(40, '序号'), (85, '公司名称(英文)'), (185, '公司名称(中文)'), (280, '证券代码'),
         (345, '所在证券市场'), (430, '公允价值'), (508, '占基金资')],
        [(508, '产净值比')], [(508, '例（%）')],
        [(40, '1'), (85, 'Alphabet'), (280, 'GOOG'), (345, '美国'), (430, '12,345'), (508, '7.')]],
        [line('第 8 页 共 20 页'), [(280, 'L'), (508, '35')],
         [(40, '2'), (85, 'NVIDIA'), (280, 'NV\nDA'), (345, '纳斯达克'), (508, '5.20')],
         [(40, '3'), (85, 'Broadcom'), (280, 'A VGO'), (345, '美国'), (508, '2.01')],
         [(40, '4'), (85, 'Alphabet'), (280, 'GOOG'), (345, '美国'), (508, '1.01')]]]
    report = parse_layout(pages, share_code=share or parent, parent_code=parent)
    assert report.report_end_date == date(2026, 9, 30)
    assert [p.security_id for p in report.holdings] == ['GOOGL', 'NVDA', 'AVGO', 'GOOG']
    assert all(p.instrument_kind == 'EQUITY' and p.market == 'US' for p in report.holdings)
    assert report.holdings[0].weight_of_nav == Decimal('0.0735')


@pytest.mark.parametrize('code', ['563020', '515080', '159547', '159525'])
def test_direct(code):
    report = parse_layout([cover(code) + stocks() + [stock(1, '600000'), stock(2, '00700.HK')]],
                          share_code=code, parent_code=code)
    assert [(p.market, p.security_id) for p in report.holdings] == [('CN', '600000'), ('HK', '00700')]
    assert sum(p.weight_of_nav for p in report.holdings) == Decimal('0.0628')


@pytest.mark.parametrize('title,end', [('2025年年度报告', '2025年12月31日'), ('2026年中期报告', '2026年6月30日')])
def test_all_rows_full_report(title, end):
    pages = [cover('515080', title=title, end=end)] + [[] for _ in range(26)]
    pages += [stocks('8.3') + [stock(i, str(600000+i)) for i in range(1, 11)],
              stocks('8.3')[1:] + [stock(i, str(600000+i)) for i in range(11, 38)]]
    report = parse_layout(pages, share_code='515080', parent_code='515080')
    assert report.report_type == 'FB010' and len(report.holdings) == 37


def feeder(name='测试红利交易型开放式指数证券投资基金'):
    return cover('021707') + [line('2.1.1 目标ETF基本情况'),
        line('基金名称 测试红利交易型开放式指数证券投资基金'), line('基金主代码 159525'),
        line('2.2 基金产品说明'), line('5.2 期末投资目标基金明细'),
        [(40, '序号'), (100, '基金名称'), (280, '基金管理人'), (400, '公允价值'), (490, '占基金资产净值比例%')],
        [(40, '1'), (100, name), (280, '示例'), (400, '12,000'), (490, '92.08')]]


def test_feeder():
    report = parse_layout([feeder() + stocks('5.4') + [stock(1, '000001')]],
                          share_code='021707', parent_code='021707')
    assert report.target_etf.security_id == '159525'
    assert report.target_etf.weight_of_nav == Decimal('0.9208')
    assert len(report.holdings) == 2
    with pytest.raises(ValueError, match='TARGET_MISMATCH'):
        parse_layout([feeder('另一只基金')], share_code='021707', parent_code='021707')


def test_fof():
    rows = cover('007721') + [line('5.9 期末按公允价值占基金资产净值比例大小排序的前十名基金投资明细'),
        [(40, '序号'), (85, '基金代码'), (170, '基金名称'), (350, '基金类型'), (500, '占基金资产净值比例（%）')]]
    names = ['State Street SPDR S&P 500 ETF Trust', 'iShares Core S&P 500 ETF', 'Vanguard S&P 500 ETF']
    for i, ticker in enumerate(['SPY', 'IVV', 'VOO']):
        rows.append([(40, str(i+1)), (85, ticker), (170, names[i]), (350, 'ETF'), (500, '12.5')])
    report = parse_layout([rows], share_code='007721', parent_code='007721')
    assert [p.name for p in report.holdings] == names
    assert all(p.instrument_kind == 'FUND' for p in report.holdings)
    assert not report.target_etf


@pytest.mark.parametrize('label', ['占基金总资产比例（%）', '占基金资产净值增长率', '比例', '占股票投资比例'])
def test_denominator(label):
    with pytest.raises(ValueError, match='DENOMINATOR'):
        parse_layout([cover('515080') + stocks(label=label) + [stock(1, '600000')]],
                     share_code='515080', parent_code='515080')


def test_share_must_be_in_section_two():
    for extra in ([], [line('基金主代码016453')], [line('下属分级基金交易代码016453016453')]):
        with pytest.raises(ValueError):
            parse_layout([cover('016452') + extra + stocks() + [stock(1, '016453')]],
                         share_code='016453', parent_code='016452')


def test_wrapped_class_label_and_centered_qdii_cells():
    rows = cover('016452') + [
        [(42, '下属分级基金的交易'), (180, '016452'), (260, '016453')], line('代码'),
        line('5.3 期末前十名权益投资明细'),
        [(470, '占基金资产')],
        [(40, '序号'), (100, '证券代码'), (180, '公司名称(英文)'), (470, '净值比例')],
        [(470, '（%）')], [(100, 'NV'), (180, 'NVIDIA')],
        [(40, '1'), (100, 'DA'), (180, 'CORP'), (470, '3.21')]]
    report = parse_layout([rows], share_code='016453', parent_code='016452')
    assert report.holdings[0].security_id == 'NVDA'
    assert report.holdings[0].name == 'NVIDIA CORP'


def test_name_only_fof():
    rows = cover('007721') + [line('5.9 期末基金投资明细'),
        [(40, '序号'), (100, '基金名称'), (310, '基金管理人名称'), (480, '占基金资产净值比例')],
        [(40, '1'), (100, 'State Street SPDR'), (310, '管理人'), (480, '18.23')],
        [(100, 'S&P 500 ETF Trust')]]
    report = parse_layout([rows], share_code='007721', parent_code='007721')
    assert report.holdings[0].name == 'State Street SPDR S&P 500 ETF Trust'
    assert report.holdings[0].instrument_kind == 'FUND'
    assert report.target_etf is None


def test_period_and_sequence_conflicts():
    for rows in [cover('515080', end='2026年9月29日') + stocks() + [stock(1, '600000')],
                 cover('515080') + stocks() + [stock(1, '600000'), stock(3, '600001')],
                 cover('515080') + stocks() + [stock(1, '600000'), stock(2, '600000')]]:
        with pytest.raises(ValueError):
            parse_layout([rows], share_code='515080', parent_code='515080')


@pytest.mark.parametrize('code,year', [('019172', '2026'), ('017641', '2026'),
                                       ('021707', '二0二六'), ('161125', '二〇二六')])
def test_cover_before_section_one(code, year):
    rows = [line('测试基金'), line(year + '年第'), line('基金管理人：测试'),
            line('第1页共17页'), line('3季度报告'), line('二○二六年九月三十日'),
            line('报告送出日期：二零二六年十月二十七日'), line('§1 重要提示'),
            line('2026年10月26日')] + cover(code)[3:] + stocks() + [stock(1, 'NVDA')]
    report = parse_layout([rows], share_code=code, parent_code=code)
    assert (report.report_type, report.report_end_date) == ('FB030', date(2026, 9, 30))


@pytest.mark.parametrize('above', [True, False])
def test_offset_codes(above):
    main = [line('基金主代码'), [(199.2, '016452')]]
    classes = [[(95.4, '下属分级基金的交')], [(95.4, '易代码')]]
    values = [(199, '016452'), (303, '016453'), (407, '021000')]
    if above:
        main[0] = [(95.4, '基金主代码')]
        main.reverse()
        classes.insert(0, values)
    else:
        classes.append(values)
    rows = cover('016452')[:-1] + main + [line('基金运作方式 契约型')] + classes
    report = parse_layout([rows + stocks() + [stock(1, 'NVDA')]], share_code='016453', parent_code='016452')
    assert report.share_codes == ('016452', '016453', '021000')


@pytest.mark.parametrize('parent,target,weight', [('020602', '563020', '94.62'), ('021707', '159525', '94.71')])
def test_feeder_target_code_above_label(parent, target, weight):
    rows = cover(parent) + [line('2.1.1 目标ETF基本情况'), line('基金名称 示例ETF'),
                            line('基金简称 示例'), [(199, target)], [(95, '基金主代码')], line('2.2 基金产品说明')]
    rows += [line('5.2 期末投资目标基金明细'),
             [(40, '序号'), (100, '基金名称'), (350, '公允价值'), (455, '占基金资产净值比例')],
             [(40, '1'), (100, '示例ETF'), (350, '1,234.56'), (500, weight)]]
    report = parse_layout([rows], share_code=parent, parent_code=parent)
    assert (report.target_etf.security_id, report.target_etf.weight_of_nav) == (target, Decimal(weight)/100)


def test_fof_offset_units():
    rows = cover('007721') + [line('5.9 期末基金投资明细'),
        [(40, '序号'), (100, '基金名称'), (335, '公允价值'), (455, '占基金资产')],
        [(369, '(人民币元)'), (455, '净值比例')], [(500.62, '（%）')],
        [(40, '1'), (100, 'State Street SPDR S&P 500 ETF Trust'), (350, '12,345.00'), (498, '9.76')]]
    report = parse_layout([rows], share_code='007721', parent_code='007721')
    assert report.holdings[0].weight_of_nav == Decimal('0.0976')


def qdii_header():
    return [line('5.4.1 期末前十名权益投资明细'),
            [(40, '序号'), (85, '公司名称(英文)'), (165, '公司名称(中文)'), (230, '证券代'),
             (285, '所在证'), (350, '数量'), (412, '公允价值(人民币'), (485, '占基金资产')],
            [(230, '码'), (285, '券市场'), (350, '（股）'), (485, '净值比例')],
            [(412, '元)'), (500, '(%)')]]


@pytest.mark.parametrize('parent,first,w1,second,w2', [
    ('016452', 'GOOG', '2.60', 'GOOGL', '2.79'), ('161125', 'GOOGL', '2.76', 'GOOG', '2.22')])
def test_asymmetric_and_dual_class(parent, first, w1, second, w2):
    rows = cover(parent) + qdii_header() + [
        [(85, 'NVIDI'), (350, '763,608')], [(285, '纳斯达'), (412, '1,174,5')],
        [(165, '英伟达'), (230, 'NVDA')], [(40, '1'), (85, 'A'), (285, '克'), (412, '68.00'), (490, '8.11')],
        [(40, '2'), (85, 'Broadcom'), (230, 'A VGO'), (412, '900.00'), (490, '7.')],
        [(85, 'Inc')], [(490, '12')]]
    rank = 3 if parent == '016452' else 4
    if rank == 4:
        rows.append([(40, '3'), (85, 'Apple'), (230, 'AAPL'), (412, '800.00'), (490, '4.18')])
    rows += [[(85, 'Alphabet'), (230, first), (412, '700.00'), (490, w1)],
             [(40, str(rank)), (85, 'Inc')],
             [(230, second), (412, '600.00'), (490, w2)],
             [(40, str(rank+1)), (85, 'Tesla'), (230, 'TSLA'), (412, '500.00'), (490, '1.32')]]
    report = parse_layout([rows], share_code=parent, parent_code=parent)
    assert [p.security_id for p in report.holdings[:2]] == ['NVDA', 'AVGO']
    assert report.holdings[1].weight_of_nav == Decimal('0.0712')
    assert [(p.security_id, p.weight_of_nav, p.name) for p in report.holdings[-3:-1]] == [
        (first, Decimal(w1)/100, 'Alphabet Inc'), (second, Decimal(w2)/100, 'Alphabet Inc')]
    assert report.holdings[-1].security_id == 'TSLA'


@pytest.mark.parametrize('extra', [[(100, 'GOOGL'), (320, '500.00')],
                                    [(320, '500.00'), (470, '2.79')]])
def test_incomplete_subrows_rejected(extra):
    with pytest.raises(ValueError):
        parse_layout([cover('016452') + stocks() + [stock(1, 'GOOG', '2.60'), extra]],
                     share_code='016452', parent_code='016452')


def test_real_efund_q3_fof_baselines():
    from pathlib import Path

    pdf = Path(__file__).parents[1] / 'fixtures' / 'gold' / '1609164.pdf'
    report = parse_report(pdf.read_bytes(), share_code='007976', parent_code='161116')
    assert report.report_end_date == date(2026, 9, 30)
    assert report.share_codes == ('161116', '007976')
    assert all(p.instrument_kind == 'FUND' for p in report.holdings)
    assert [(p.name, p.weight_of_nav) for p in report.holdings] == [
        ('abrdn Physical Gold Shares ETF', Decimal('0.1977')),
        ('SPDR Gold MiniShares Trust', Decimal('0.1943')),
        ('SPDR Gold Shares', Decimal('0.1942')),
        ('iShares Gold Trust', Decimal('0.1790')),
        ('UBS Gold ETF', Decimal('0.1415')),
        ('VanEck Gold Miners ETF', Decimal('0.0373')),
    ]


def test_adjacent_unranked_class_keeps_shared_name():
    rows = cover('016452') + stocks() + [stock(1, 'GOOG', '2.60'),
        [(100, 'GOOGL'), (320, '1,234.00'), (470, '2.79')], stock(2, 'AVGO')]
    report = parse_layout([rows], share_code='016452', parent_code='016452')
    assert [(p.security_id, p.name) for p in report.holdings] == [
        ('GOOG', '测试'), ('GOOGL', '测试'), ('AVGO', '测试')]


def test_short_tickers_with_missing_second_percentage_do_not_merge():
    rows = cover('016452') + stocks() + [stock(1, 'A', '2.60'), [(100, 'B'), (320, '500.00')]]
    with pytest.raises(ValueError, match='CLASS_INCOMPLETE'):
        parse_layout([rows], share_code='016452', parent_code='016452')


def test_conflicting_above_and_below_identity():
    rows = cover('016452')[:-1] + [[(199, '016452')], [(95, '基金主代码')], [(199, '016453')]]
    with pytest.raises(ValueError, match='AMBIGUOUS_CODE'):
        parse_layout([rows + stocks() + [stock(1, 'NVDA')]], share_code='016452', parent_code='016452')


def test_non_nav_label_with_offset_unit():
    rows = cover('007721') + [line('5.9 期末基金投资明细'),
        [(40, '序号'), (100, '基金名称'), (335, '公允价值'), (455, '占基金总资产比例')],
        [(500.62, '(%)')], [(40, '1'), (100, 'ETF'), (350, '12,345.00'), (498, '9.76')]]
    with pytest.raises(ValueError, match='DENOMINATOR'):
        parse_layout([rows], share_code='007721', parent_code='007721')


def test_first_weight_above_rank_across_page_break():
    from pam.market.fund_portfolio_parsers import _Line
    page1 = cover('016452') + stocks() + [
        _Line(0, 65, [(100, 'NVDA'), (320, '800.00'), (470, '5.10')])]
    page2 = [_Line(1, 745, [(40, '1'), (180, 'NVIDIA')]),
             _Line(1, 700, [(40, '2'), (100, 'GOOG'), (180, 'Alphabet'), (320, '700.00'), (470, '2.60')]),
             _Line(1, 685, [(100, 'GOOGL'), (320, '600.00'), (470, '2.79')])]
    result = parse_layout([page1, page2], share_code='016452', parent_code='016452')
    assert [p.security_id for p in result.holdings] == ['NVDA', 'GOOG', 'GOOGL']


@pytest.mark.parametrize('parent,share,target,weight', [
    ('020602', '020603', '563020', '94.62'), ('021707', '021707', '159525', '94.71')])
def test_feeder_split_labels_and_centered_legal_name(parent, share, target, weight):
    rows = cover(parent)
    if share != parent:
        rows += [[(96.26, '下属'), (122.42, '分'), (135.5, '级基金的交易代')],
                 [(237, '020602'), (332, '020603'), (427, '027261')], [(96.26, '码')]]
    rows += [line('2.1.1 目标ETF基本情况'),
             [(237, '测试红利交易型开放式指数证券投资基')],
             [(96.26, '基金'), (122.42, '名称')], [(237, '金')],
             [(96.26, '基金简称'), (237, '测试红利ETF')],
             [(96.26, '基金主代码'), (237, target)], line('2.2 基金产品说明'),
             line('5.2 期末投资目标基金明细'),
             [(40, '序号'), (100, '基金名称'), (350, '公允价值'), (455, '占基金资产净值比例')],
             [(40, '1'), (100, '测试红利ETF'), (350, '1,234.56'), (500, weight)]]
    report = parse_report(chinese_pdf([rows]), share_code=share, parent_code=parent)
    if share != parent:
        assert report.share_codes == ('020602', '020603', '027261')
    assert report.target_etf.security_id == target
    assert report.target_etf.weight_of_nav == Decimal(weight) / 100
    rows[-1][1] = (100, '其他红利ETF')
    with pytest.raises(ValueError, match='TARGET_MISMATCH'):
        parse_layout([rows], share_code=share, parent_code=parent)


@pytest.mark.parametrize('middle_x', [126.38, 127.0])
def test_161130_q3_centered_target_header_with_left_aligned_wrapped_name(middle_x):
    name = '易方达纳斯达克100交易型开放式指数证券投资基金(QDII)'
    rows = cover('161130') + [
        line('2.1.1 目标ETF基本情况'), line('基金名称 ' + name), line('基金主代码 159696'),
        line('2.2 基金产品说明'), line('5.2 期末投资目标基金明细'),
        [(95.78, '序号'), (157.34, '基金名称'), (254.81, '基金类型'),
         (316, '基金运作方式'), (390, '公允价值'), (465, '占基金资产净值比例（%）')],
        [(126.38, '易方达纳斯达克'), (215.57, '100')],
        [(102, '1'), (middle_x, '交易型开放式指数'), (223.61, '证'),
         (245, '股票型'), (316, '开放式'), (390, '1,234.56'), (490, '93.05')],
        [(126.38, '券投资基金(QDII)')]]
    report = parse_layout([rows], share_code='161130', parent_code='161130')
    assert report.target_etf.security_id == '159696'
    assert report.target_etf.weight_of_nav == Decimal('0.9305')
    assert ''.join(report.target_etf.name.split()) == name

    rows[-2][2] = (223.61, '债')
    with pytest.raises(ValueError, match='PORTFOLIO_TARGET_MISMATCH'):
        parse_layout([rows], share_code='161130', parent_code='161130')


def test_target_short_name_in_section_two_still_requires_exact_code():
    rows = feeder()
    rows[7] = line('基金名称 测试红利ETF')
    rows[-2].insert(1, (70, '基金代码'))
    rows[-1].insert(1, (70, '159525'))
    report = parse_layout([rows], share_code='021707', parent_code='021707')
    assert report.target_etf.security_id == '159525'
    rows[-1][1] = (70, '563020')
    with pytest.raises(ValueError, match='TARGET_MISMATCH'):
        parse_layout([rows], share_code='021707', parent_code='021707')


@pytest.mark.parametrize('main', [line('基金主代码016452'), [(95, '基金主代码'), (199, '016452')]])
def test_separate_numeric_lines_do_not_extend_main_code(main):
    rows = cover('016452')[:-1] + [main, [(199, '016452')],
        [(95, '下属分级基金的交易代码'), (199, '016452'), (303, '016453')]]
    report = parse_layout([rows + stocks() + [stock(1, 'NVDA')]],
                          share_code='016453', parent_code='016452')
    assert report.share_codes == ('016452', '016453')


@pytest.mark.parametrize('parent', ['019172', '017641'])
def test_morgan_cents_and_split_page_footer(parent):
    head = [line('5.4.1 期末前十名权益投资明细'),
            [(95, '序号'), (160, '证券代码'), (250, '公司名称(英文)'),
             (414, '公允价值'), (479.44, '占基金资产净值比例(%)')]]
    pages = [cover(parent) + head + [
        [(95, '1'), (160, 'NVDA'), (250, 'NVIDIA'), (414, '342,344,132'), (480, '7.89')],
        [(450.76, '.57')], line('第 12 页 共'), line('17 页')],
        [line('摩根测试基金2026年第3季度报告'), [(95, '续表')],
         [(95, '2'), (160, 'GOOG'), (250, 'Alphabet'), (414, '120,620,000')],
         [(450.76, '.23'), (501, '3.21')]]]
    report = parse_report(chinese_pdf(pages), share_code=parent, parent_code=parent)
    assert [(p.security_id, p.weight_of_nav) for p in report.holdings] == [
        ('NVDA', Decimal('0.0789')), ('GOOG', Decimal('0.0321'))]


@pytest.mark.parametrize('note', ['本基金对以上证券代码采用当地市场代码。', '注：以上为本期数据。',
                                   '说明如下', '合计'])
def test_unprefixed_table_note_ends_positions(note):
    rows = cover('016452', '016453') + stocks('5.4.1')
    rows.extend(stock(i, str(600000+i)) for i in range(1, 11))
    rows += [line(note), [(40, '11'), (100, 'SHOULDNOTPARSE'), (470, '90.00')]]
    report = parse_layout([rows], share_code='016453', parent_code='016452')
    assert len(report.holdings) == 10 and report.holdings[-1].security_id == '600010'


def test_real_pdf_subprocess():
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer = PdfWriter()
    for _ in range(26):
        page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):
        DictionaryObject({NameObject('/F1'): font})})
    stream = DecodedStreamObject()
    stream.set_data(b'BT /F1 10 Tf 100 700 Td (AVGO) Tj ET BT /F1 10 Tf 400 700 Td (8.91) Tj ET')
    page[NameObject('/Contents')] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    layout = extract_layout(buffer.getvalue())
    assert len(layout) == 26 and layout[-1] == [[[100, 'AVGO'], [400, '8.91']]]
    with pytest.raises(ValueError):
        extract_layout(b'%PDF-damaged')


def chinese_pdf(pages):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer = PdfWriter()
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type0'),
                             NameObject('/Encoding'): NameObject('/UniGB-UTF16-H'),
                             NameObject('/BaseFont'): NameObject('/STSong-Light')})
    for rows in pages:
        page = writer.add_blank_page(width=600, height=800)
        if not rows:
            continue
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):
            DictionaryObject({NameObject('/F1'): font})})
        stream = DecodedStreamObject()
        commands = [f'BT /F1 10 Tf {x} {760 - i*20} Td <{value.encode("utf-16-be").hex()}> Tj ET'
                    for i, row in enumerate(rows) for x, value in row]
        stream.set_data('\n'.join(commands).encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_chinese_pdf_across_pages():
    pages = [cover('016452', '016453')] + [[] for _ in range(24)] + [
        stocks() + [stock(1, 'GOOG', '7.')], [[(100, 'L'), (470, '35')], stock(2, 'A VGO')]]
    report = parse_report(chinese_pdf(pages), share_code='016453', parent_code='016452')
    assert [(p.security_id, p.weight_of_nav) for p in report.holdings] == [
        ('GOOGL', Decimal('0.0735')), ('AVGO', Decimal('0.0314'))]


@pytest.mark.parametrize('symbol', ['GOOGL', 'NVDA'])
def test_bloomberg_composite_suffix(symbol):
    rows = cover('016452') + qdii_header() + [
        [(40, '1'), (85, 'Test'), (230, symbol+' UW'), (285, '美国'), (485, '2.30')]]
    item, = parse_layout([rows], share_code='016452', parent_code='016452').holdings
    assert (item.market, item.security_id) == ('US', symbol)


def test_wide_header_percentage():
    rows = cover('515080') + stocks(label='占基金资产净值比例') + [[(550, '(%)')], stock(1, '600000')]
    item, = parse_layout([rows], share_code='515080', parent_code='515080').holdings
    assert item.weight_of_nav == Decimal('0.0314')


@pytest.mark.parametrize('section', [
    [line('5.4 期末基金投资明细'), line('无。')],
    [line('5.5 期末股指期货持仓和损益明细'), line('股指期货合约及损益')],
])
def test_empty_or_unrelated_section(section):
    rows = cover('515080') + stocks() + [stock(1, '600000')] + section
    item, = parse_layout([rows], share_code='515080', parent_code='515080').holdings
    assert item.security_id == '600000'


def test_equity_layout_whitespace():
    from pam.market.fund_portfolio_parsers import _position

    for name, expected in [('腾 讯\n控 股', '腾讯控股'), ('APPLE   INC', 'APPLE INC')]:
        assert _position(dict(name=name, code='00700', weight='1'), 'EQUITY', None).name == expected
