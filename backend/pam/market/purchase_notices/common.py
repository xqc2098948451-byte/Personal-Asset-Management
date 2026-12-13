import re
import unicodedata
from datetime import date

from .patterns import (
    _CODE, _DAY, _OP, _PUBLICATION_DAY, _PUBLICATION_FOOTER, _PUBLICATION_LABEL, _UNEXPLAINED_LIMIT,
)

_DATED_CHANGE = re.compile(rf'{_DAY}起,?(?:暂停|恢复|调整|取消|开放|停止|限制)')
_FUND_CODE_LABEL = r'基金主代码|(?<!下属分级基金的)(?<!分级)(?<!份额)基金代码'


def _compact(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def _day(value):
    year, month, day = re.findall(r'[0-9]+', value)
    return date(int(year), int(month), int(day)).isoformat()


def _normalized_heading(value):
    value = re.sub(r'交易型开放式指数证券投资基金(?=(?:发起式)?联接)', 'ETF', value)
    value = re.sub(r'ETF(?:发起式联接(?:基金)?|联接(?:基金)?(?:\(发起式\)|发起式))', 'ETF联接发起式', value)
    value = value.replace('ETF联接基金', 'ETF联接')
    return re.sub(r'指数(?:型证券投资基金|证券投资基金|型基金)', '指数', value)


def _matching_heading(body, title):
    heading = re.match(r'[^。;]{1,2048}?公告', body)
    if heading and _normalized_heading(heading[0]) == _normalized_heading(title):
        return heading[0]
    return None


def _without_repeated_page_headings(text, title):
    first, *later = map(_compact, text.split('\f'))
    if not _matching_heading(first, title):
        return first + ''.join(later)
    return first + ''.join(page.removeprefix(_matching_heading(page, title) or '') for page in later)


def _verify_alternate_identity(text, body, title, parent, published):
    heading = _matching_heading(body, title)
    if not heading:
        return None
    if not _verified_fund_codes(body, parent):
        return None
    days = re.findall(rf'{_PUBLICATION_LABEL}:?({_PUBLICATION_DAY})', body)
    if len(days) != len(re.findall(_PUBLICATION_LABEL, body)):
        return None
    footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
    if footer:
        days.append(footer[1])
    try:
        if {_day(day) for day in days} == {published}:
            return heading
    except ValueError:
        return None
    return None


def _verified_fund_codes(body, parent):
    codes = re.findall(rf'(?:{_FUND_CODE_LABEL}):?({_CODE})(?![0-9])', body)
    return set(codes) == {parent} and len(codes) == len(re.findall(_FUND_CODE_LABEL, body))


def _operations(value):
    operations = []
    if '申购' in value:
        operations.append('PURCHASE')
    if '定期定额投资' in value or '定投' in value:
        operations.append('DCA')
    if '转换转入' in value:
        operations.append('TRANSFER_IN')
    return tuple(operations)


def _scoped_operations(value):
    return {(operation, bool(large)) for large, name in re.findall(rf'(大额)?({_OP})', value)
            for operation in _operations(name)}


def _events(codes, operations, *, effect, day, end=None, capacity=None, customer='ALL', channel='ALL', previous=None):
    return [dict(share_code=code, operation=operation, customer=customer, channel=channel, effect=effect,
                 effective_date=day, end_date=end,
                 limit=format(capacity, 'f') if capacity is not None else None,
                 inclusive=True if capacity is not None else None,
                 aggregation='DAILY_ACCOUNT_SHARE' if capacity is not None else None,
                 previous_effective_date=previous)
            for code in sorted(codes) for operation in operations]


def _one(pattern, body):
    matches = tuple(re.finditer(pattern, body))
    if len(matches) != 1:
        raise ValueError('Missing or conflicting assertions')
    return matches[0]


def _validate_dated_changes(body, *clauses):
    if any(not any(clause.start() <= change.start() < clause.end() for clause in clauses)
           for change in _DATED_CHANGE.finditer(body)):
        raise ValueError('An additional business change needs review')


def _validate_remaining_operations(body, title, *clauses):
    remaining = body.removeprefix(title)
    for clause in clauses:
        remaining = remaining.replace(clause[0], '', 1)
    if _operations(remaining) or _UNEXPLAINED_LIMIT.search(remaining):
        raise ValueError('An additional operation or limit needs review')


def relevant_title(title):
    title = _compact(title)
    return bool(_operations(title) or re.search(r'限额|暂停.*交易|恢复.*交易|更正|补充公告', title))
