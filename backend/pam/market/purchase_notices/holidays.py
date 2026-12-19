import re
import unicodedata

from .common import _day, _matching_heading
from .patterns import _DAY, _PUBLICATION_FOOTER, _PUBLICATION_LABEL



def _bosera_holiday_only(text, body, title, shares, published, calendar):
    """A calendar closure expires on the next open day. It cannot lift an existing cap."""
    heading = _matching_heading(body, title)
    nasdaq = title.startswith('博时纳斯达克100')
    if nasdaq:
        cny = {'016055': 'A', '016057': 'C', '024237': 'I'}
        usd = {'016056': 'A', '016058': 'C'}
    else:
        cny = {'050025': 'A', '006075': 'C', '018738': 'E'}
        usd = {'013425': 'A', '013499': 'C'}
    if (not heading or {code: kind for code, kind in shares.items() if code not in usd} != cny
            or any(code in shares and shares[code] != kind for code, kind in usd.items())
            or len(re.findall(_PUBLICATION_LABEL, body)) != 1 or '基金主代码' in body):
        return False
    stamp = re.match(rf'公告送出日期:?({_DAY})', body[len(heading):])
    footer = (_PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
              or re.search(rf'博时基金管理有限公司({_DAY})[。.]?$', body))
    if (not stamp or _day(stamp[1]) != published or published[:4] != str(calendar.year)
            or footer and _day(footer[1]) != published):
        return False
    content = body[len(heading) + stamp.end():]
    resume = '并自下列节假日的下一开放日恢复本基金的上述业务'
    caveat = '如本基金因其他原因暂停申购、赎回或有其他交易状态限制的,具体业务办理以相关公告为准'
    if content.count(resume) != 1 or content.count(caveat) != 1 or '基金代码' in content:
        return False
    before, remainder = content.split(resume)
    table, separator, notes = remainder.partition(caveat)
    if not separator:
        return False
    # Nested currency parentheses distinguish CNY classes from USD classes.
    opening = before.split('。', 1)[0]
    expected_fields = {(kind, '人民币', code) for code, kind in cny.items()}
    expected_fields.update((kind, '美元现汇', code) for code, kind in usd.items())
    expected_fields.add(('T', '人民币', '030171' if nasdaq else '031837'))
    if nasdaq:
        opening = opening.replace('I类份额:024237', 'I类份额(人民币):024237')
    fields = re.findall(r'([A-Z])类份额\(([^()]{1,12})\):([0-9]{6})(?![0-9])', opening)
    if (set(fields) != expected_fields or opening.count('类份额(') != len(expected_fields)
            or opening.count('类份额') != len(expected_fields)
            or sorted(re.findall(r'[0-9]{6,}', content.replace('博时一线通:95105568', '')))
            != sorted(code for _, _, code in expected_fields)):
        return False
    # Exclude the contract's conditional closure language, not a second operative rule.
    before = before.replace('因节假日而暂停交易,基金管理人可以暂停本基金的申购赎回等业务', '')
    if (not re.search(rf'{calendar.year}年境外主要市场节假日暂停本基金的申购、赎回[^。]{{0,100}},$', before)
            or before.count('暂停') != 1 or '恢复' in before
            or re.search(r'暂停|恢复|申购|赎回|定投|转换转入', table + notes)
            or re.search(r'限额|大额|上限|限购|限制|累计|单日|每[日笔]|[0-9]元', before + table + notes)):
        return False
    # Compact PDF columns can join the numeric month and day (1 19 -> 119).
    expected = calendar.days
    if '月份日期' in table:
        return re.findall(r'[0-9]+', table) == [f'{month}{day}' for month, day in expected]
    return re.findall(r'[0-9]+月[0-9]+日|[0-9]+', table) == [f'{month}月{day}日' for month, day in expected]
