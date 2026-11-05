"""Parse tier facts only; never calculate personal fees or execute page scripts."""
from decimal import Decimal
from hashlib import sha256
import re
from pam.core.values import require_utc
from .eid_transport import _HTML
from .fund_fee_contracts import VERSION, MAX_BYTES, fee_url


def _number(value):
    text = format(value, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _rate(text, *, annual=False):
    text = ' '.join(text.split())
    if text in ('--', '---', '-', '未提供', '暂无数据'):
        return dict(kind='UNKNOWN', value=None, text=text)
    value = re.sub(r'[（(]每年[）)]', '', text).strip() if annual else text
    match = re.fullmatch(r'(\d+(?:\.\d{1,8})?)\s*%', value)
    if match:
        number = Decimal(match[1]) / 100
        if number > 1:
            raise ValueError('FEE_RATE_OUTSIDE_RANGE')
        return dict(kind='PERCENT', value=_number(number), text=text)
    match = re.fullmatch(r'每笔\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*元', value)
    if match and not annual:
        return dict(kind='FIXED_CNY', value=_number(Decimal(match[1].replace(',', ''))), text=text)
    raise ValueError('FEE_RATE_FORMAT_REJECTED')


def _table(box):
    tables = [n for n in box.walk() if n.tag == 'table']
    if len(tables) != 1:
        raise ValueError('FEE_TABLE_AMBIGUOUS')
    return tables[0]


def _tiers(box, *, purchase):
    table = _table(box)
    head = [n.text() for n in table.walk() if n.tag == 'thead']
    if len(head) != 1 or not head[0].startswith('适用金额' if purchase else '适用期限'):
        raise ValueError('FEE_TABLE_HEADER_REJECTED')
    has_discount = '天天基金优惠费率' in head[0]
    if has_discount and '原费率' not in head[0] or not purchase and '赎回费率' not in head[0]:
        raise ValueError('FEE_STANDARD_HEADER_MISSING')
    if purchase and not has_discount and head[0] not in ('适用金额 费率', '适用金额 申购费率'):
        raise ValueError('FEE_PURCHASE_HEADER_REJECTED')
    rows = []
    for tr in (n for n in table.walk() if n.tag == 'tr'):
        cells = [n for n in tr.children if getattr(n, 'tag', None) == 'td']
        if not cells:
            continue
        if len(cells) != 2 or not 0 < len(cells[0].text()) <= 200:
            raise ValueError('FEE_TIER_ROW_REJECTED')
        parts = [s.strip() for s in cells[1].text().split('|')]
        if len(parts) > 2 or len(parts) == 2 and not has_discount:
            raise ValueError('FEE_DISCOUNT_BINDING_REJECTED')
        rows.append(dict(condition=cells[0].text(), standard=_rate(parts[0]),
            platform_discount=_rate(parts[1]) if len(parts) == 2 else None))
    if not 1 <= len(rows) <= 32 or len({r['condition'] for r in rows}) != len(rows):
        raise ValueError('FEE_TIERS_INCOMPLETE')
    return rows


def parse_fee_schedule(code, body, *, captured_at):
    url = fee_url(code)
    require_utc(captured_at)
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES:
        raise ValueError('FEE_BODY_BOUND')
    try:
        root = _HTML(body).root
        titles = [n.text() for n in root.walk() if n.tag == 'title']
        if len(titles) != 1:
            raise ValueError('FEE_IDENTITY_MISSING')
        match = re.fullmatch(r'(.+)\(' + re.escape(code) + r'\)基金费率\s*_\s*基金档案\s*_\s*天天基金网', titles[0])
        if not match or '美元' in match[1] or '港币' in match[1]:
            raise ValueError('FEE_SHARE_IDENTITY_MISMATCH')
        sections = {}
        for box in root.walk():
            if box.tag != 'div' or 'boxitem' not in box.attrs.get('class', '').split():
                continue
            heads = [n.text() for n in box.walk() if n.tag == 'h4']
            if len(heads) == 1 and heads[0] in ('运作费用', '申购费率', '赎回费率'):
                if heads[0] in sections:
                    raise ValueError('FEE_SECTION_DUPLICATE')
                sections[heads[0]] = box
        if set(sections) != {'运作费用', '申购费率', '赎回费率'}:
            raise ValueError('FEE_SECTION_MISSING')
        annual = {}; labels = {'管理费率': 'management', '托管费率': 'custody', '销售服务费率': 'sales_service'}
        cells = [n.text() for n in _table(sections['运作费用']).walk() if n.tag == 'td']
        if len(cells) != 6:
            raise ValueError('FEE_OPERATING_TABLE_REJECTED')
        for label, text in zip(cells[::2], cells[1::2]):
            if label not in labels or labels[label] in annual:
                raise ValueError('FEE_OPERATING_IDENTITY_REJECTED')
            annual[labels[label]] = _rate(text, annual=True)
        subscription = _tiers(sections['申购费率'], purchase=True)
        redemption = _tiers(sections['赎回费率'], purchase=False)
        rates = list(annual.values()) + [r['standard'] for r in subscription + redemption]
        return dict(version=VERSION, code=code, name=match[1], currency='CNY', source_url=url,
            source_name='天天基金公开费率参考', source_date=None, captured_at=captured_at.isoformat(),
            body_sha256=sha256(body).hexdigest(), subscription=subscription, redemption=redemption,
            operating=annual, other_operating=None, operating_included_in_nav=True,
            status='PARTIAL' if any(r['kind'] == 'UNKNOWN' for r in rates) else 'COMPLETE')
    except (UnicodeError, RecursionError) as error:
        raise ValueError('FEE_PAGE_FORMAT_REJECTED') from error
