import re
from decimal import Decimal

from .common import _compact, _day, _events, _matching_heading, _one, _operations
from .contracts import COMBINED_AGGREGATION
from .patterns import (
    _CODE, _COMBINED_HEADING, _COMBINED_PURCHASE, _DAY, _NUMBER, _PARTIAL_QUALIFIER, _SCOPE_WORDS,
    _SHARE_CLASS_LABEL, _SHARE_CODE_LABEL, _SHARE_QUALIFIER, _TABLE_AMOUNT, _UNEXPLAINED_CHANGE,
)
from .tables import _share_classes_match

_COMBINED_SECTIONS = '1.公告基本信息', '2.其他需要提示的事项'
_COMBINED_RMB_AMOUNT = rf'{_NUMBER}(?:\.[0-9]{{1,2}})?'
_COMBINED_FUND_TABLE = re.compile(
    rf'基金名称(?P<name>[^。;]{{1,160}}?)基金简称[^。;]{{1,160}}?基金主代码{_CODE}'
    rf'基金管理人名称[\u4e00-\u9fff]{{1,80}}?公告依据根据有关法律法规和'
    r'《(?P=name)基金合同》、《(?P=name)招募说明书》'
)
_COMBINED_MAIN_TABLE = re.compile(
    rf'限制大额申购起(?P<purchase_day>{_DAY})始日限制定期定额投(?P<dca_day>{_DAY})资起始日'
    rf'限制申购金额\(单(?P<purchase>{_TABLE_AMOUNT})调整相关业务的位:人民币元\)'
    rf'起始日、金额及原限制定期定额投(?P<dca>{_TABLE_AMOUNT})因说明资金额\(单位:人民币元\)'
    rf'限制\(大额\)申购为保证本基金的稳定运作,保护基金份额持有人利益,'
    rf'\(定期定额投资\)以及根据《[^。;]{{1,200}}?证的原因说明券投资基金[^。;]{{1,120}}?基金合同》的相关规定。'
)
_COMBINED_SHARE_TABLE = re.compile(
    rf'{_SHARE_CLASS_LABEL}(?P<names>[^。;]{{1,2048}}?){_SHARE_CODE_LABEL}'
    rf'(?P<codes>(?:{_CODE}){{2,40}})该分级基金是否限制\(大额\)申购\(含(?P<answers>是{{2,40}})定期定额投资\)'
    rf'下属分级基金的限制申购金额\(单位:(?P<purchase>(?:{_TABLE_AMOUNT}){{2,40}})人民币元\)'
    rf'下属分级基金的限制定期定额投资金(?P<dca>(?:{_TABLE_AMOUNT}){{2,40}})额\(单位:人民币元\)'
)
# The archived Huatai PDF interleaves the three name columns within each wrapped line.
_HUATAI_WRAPPED_NAMES = re.compile(
    r'(?:华泰柏瑞纳斯达){3}克100ETF发起克100ETF发起式克100ETF发起'
    r'式联接\(QDII\)([A-Z])联接\(QDII\)([A-Z])式联接\(QDII\)([A-Z])'
)
_COMBINED_RULE = re.compile(
    rf'本基金自(?P<day>{_DAY})起大额{_COMBINED_PURCHASE}业务限制金额由(?P<former>{_COMBINED_RMB_AMOUNT})元'
    rf'调整为(?P<cap>{_COMBINED_RMB_AMOUNT})元,即自(?P=day)起限制单日单个基金账户单笔或累计'
    rf'超过(?P=cap)元\(不含(?P=cap)元\)的{_COMBINED_PURCHASE}'
    rf'申请\((?P<classes>[A-Z](?:、[A-Z]){{1,39}})份额合并计算\):'
    rf'如单日单个基金账户单笔{_COMBINED_PURCHASE}本基金的金额超过(?P=cap)元\(不含(?P=cap)元\),'
    rf'对于该笔{_COMBINED_PURCHASE}申请,本公司有权拒绝;'
    rf'如单日单个基金账户多笔累计{_COMBINED_PURCHASE}本基金的金额超过(?P=cap)元\(不含(?P=cap)元\),'
    rf'对超过限额的该笔或多笔{_COMBINED_PURCHASE}申请,本公司有权拒绝。'
    rf'在本基金限制大额{_COMBINED_PURCHASE}期间,本基金的赎回等业务正常办理。'
    rf'本基金恢复办理正常{_COMBINED_PURCHASE}的具体时间将另行公告。'
)


def _combined_cap(text, title, shares, published):
    heading = _COMBINED_HEADING.search(title)
    if not heading or _operations(title[:heading.start()]) or _SHARE_QUALIFIER.search(title):
        raise ValueError('Unverified joint limit heading')
    pages = [page for raw in text.split('\f') if (page := _compact(raw))]
    parts = []
    for number, page in enumerate(pages, start=1):
        page_heading = _matching_heading(page, title)
        folio = f'第{number}页共{len(pages)}页'
        if not page_heading or (len(pages) > 1 and not page.endswith(folio)):
            raise ValueError('Unverified joint limit page heading or number')
        parts.append(page.removeprefix(page_heading).removesuffix(folio))
    footer = re.search(rf'{_DAY}[。.]?$', parts[-1])
    if not footer or _day(footer[0]) != published:
        raise ValueError('Joint limit publication footer differs')
    body = ''.join(parts).removeprefix(title)
    cover, basic, operative = body.partition(_COMBINED_SECTIONS[0])
    table, notes, operative = operative.partition(_COMBINED_SECTIONS[1])
    if (not basic or not notes or not re.fullmatch(rf'公告送出日期:?{_DAY}[。]?', cover)):
        raise ValueError('Unverified joint limit table layout')
    main = _one(_COMBINED_MAIN_TABLE, table)
    fund = _COMBINED_FUND_TABLE.fullmatch(table[:main.start()])
    classes = _COMBINED_SHARE_TABLE.fullmatch(table[main.end():])
    rule = _COMBINED_RULE.match(operative)
    if not fund or fund['name'] != title[:heading.start()] or not classes or not rule:
        raise ValueError('Unverified joint limit operative rule or share table')
    remainder = operative[rule.end():]
    if (_operations(remainder) or _UNEXPLAINED_CHANGE.search(remainder) or _SCOPE_WORDS.search(title + body)
            or _PARTIAL_QUALIFIER.search(title + body) or _SHARE_QUALIFIER.search(remainder)):
        raise ValueError('Additional scope or limit needs review')

    codes = re.findall(_CODE, classes['codes'])
    if len(codes) != len(set(codes)) or not set(codes) <= shares.keys():
        raise ValueError('Joint limit does not cover the exact reviewed share codes')
    kinds = [shares[code] for code in codes]
    operative_kinds = rule['classes'].split('、')
    names = _HUATAI_WRAPPED_NAMES.fullmatch(classes['names'])
    if (len(kinds) != len(operative_kinds) or len(set(kinds)) != len(kinds) or set(kinds) != set(operative_kinds)
            or classes['answers'] != '是' * len(codes)
            or (list(names.groups()) != kinds if names else not _share_classes_match(classes['names'], kinds))):
        raise ValueError('Joint limit and exact share classes disagree')
    effective = _day(rule['day'])
    capacity = Decimal(rule['cap'].replace(',', ''))
    if (not 0 < capacity < 10**15 or Decimal(rule['former'].replace(',', '')) <= 0
            or any(_day(main[key]) != effective for key in ('purchase_day', 'dca_day'))):
        raise ValueError('Unverified joint limit date or amount')
    for operation in ('purchase', 'dca'):
        amounts = re.findall(_TABLE_AMOUNT, classes[operation])
        if (len(amounts) != len(codes)
                or any(Decimal(cell.replace(',', '')) != capacity for cell in [main[operation], *amounts])):
            raise ValueError('Joint limit and tabulated amounts disagree')
    events = _events(codes, ('PURCHASE', 'DCA'), effect='LIMITED', day=effective, capacity=capacity)
    return [dict(event, aggregation=COMBINED_AGGREGATION, aggregation_codes=sorted(codes)) for event in events]
