import re
from datetime import date, timedelta

from .common import _day, _events, _one, _operations, _validate_dated_changes, _validate_remaining_operations
from .patterns import (
    _CODE, _CONTINUING_HISTORY, _DAY, _DIVIDEND_ACTION, _DIVIDEND_OP, _DIVIDEND_OPS, _EFFECTIVE_FROM,
    _OPS, _PARTIAL_QUALIFIER, _RULE_BOUNDARY, _SHARE_CODE_LABEL,
)
from .tables import _parent_or_share_table, _verify_share_table

_DIVIDEND_CLAUSES = re.compile(
    rf'(?:^|(?<=[。;]))(?:本基金(?:管理人)?(?:决定|将)?)?[自于](?P<start>{_DAY})'
    rf'(?P<ex>\(除息日\))?起?,?暂停(?:办理|接受)?(?:本基金的?)?(?P<suspended>{_DIVIDEND_OPS})业务[,。;]'
    rf'并?(?:本基金(?:将)?)?[自于](?P<resume>{_DAY})起?,?恢复(?:办理|接受)?(?:本基金的?)?'
    rf'(?:(?P<resumed>{_DIVIDEND_OPS})|上述)业务。'
)
_DIVIDEND_DATE = re.compile(rf'(?:(?<![\u4e00-\u9fff])|(?<=日))(?:除息日|'
                            rf'(?P<verb>暂停|恢复)(?P<op>{_DIVIDEND_OP})(?:起始日|恢复日|日期|日))'
                            rf'[:为]?(?P<day>{_DAY})')
_DIVIDEND_OTHER_RULE = re.compile(rf'(?:暂停|恢复|停止|开放|调整|取消|限制)[^。;]{{0,40}}{_DIVIDEND_OP}|'
                                  r'限额|金额限制|申购金额上限|超过|仅|部分|美元|外币|机构(?:投资者|客户)|个人投资者|直销|代销')
_REMINDER_HISTORY = re.compile(
    rf'(?:(?:{_RULE_BOUNDARY}|(?<=\())基金代码:?(?P<code>{_CODE})\)|{_RULE_BOUNDARY}本基金(?:管理人)?(?:原决定)?)'
    rf'{_EFFECTIVE_FROM}暂停(?:接受|办理)?(?:本基金的?)?(?P<ops>{_OPS})业务。'
)
_REMINDER_CONFIRMATION = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金|本公司决定)(?:继续|仍|目前仍)暂停(?:接受|办理)?(?:本基金的?)?'
    rf'(?P<ops>{_OPS})(?:业务)?。'
)
_REMINDER_FUTURE = re.compile(
    rf'{_RULE_BOUNDARY}恢复(?:(?:接受|办理)?(?:本基金的?)?(?P<ops>{_OPS})业务的)?(?:具体)?时间将另行公告。'
)
_V6_REMINDER_CONFIRMATION = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金(?:管理人(?:决定)?)?|本公司(?:决定)?)'
    rf'(?:将|决定)?(?:继续|仍将|仍|目前仍)暂停(?:接受|办理)?(?:本基金的?)?'
    rf'(?P<ops>{_OPS})(?:业务)?(?:。|,(?=(?:具体)?恢复))'
)
_V6_REMINDER_FUTURE = re.compile(
    rf'(?:{_RULE_BOUNDARY}|(?<=,))(?:具体)?恢复(?:(?:接受|办理)?(?:本基金的?)?(?:(?P<ops>{_OPS})|上述)业务的?)?'
    r'(?:具体)?(?:时间|日期)(?:将|以本基金管理人)?另行公告。'
)


def _continuing_suspension(body, title, parent, shares, published, *, resolved_scope=False):
    if set(shares) != {parent} or _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or share scope')
    previous = (_one(_CONTINUING_HISTORY, body) if resolved_scope else
                _one(rf'基金代码:{parent}\)自(?P<start>{_DAY})起暂停(?P<ops>{_OPS})业务。', body))
    if resolved_scope and previous['code'] != parent:
        raise ValueError('Continuing notice refers to a different fund')
    continuing = _one(rf'本基金继续暂停(?P<ops>{_OPS})业务。', body)
    footer = _one(rf'(?P<day>{_DAY})$', body)
    start = _day(previous['start'])
    operations = _operations(continuing['ops'])
    if (_day(footer['day']) != published or start > published
            or _operations(previous['ops']) != operations or _operations(title) != operations):
        raise ValueError('Original date, current confirmation or scope differs')
    _validate_dated_changes(body, previous)
    return _events(shares, operations, effect='SUSPENDED', day=start)


def _dividend_suspension(body, heading, parent, shares):
    operations = _operations(heading['ops'])
    if not operations:
        raise ValueError('No monitored operations in the dividend notice')
    if set(shares) != {parent} or re.search(_SHARE_CODE_LABEL, body):
        _, table = _verify_share_table(body, shares, _DIVIDEND_ACTION, operations, extended=True, dividend=True)
        body = body[:table.start()] + body[table.end():]

    body = body.replace('暂停相关业务的起始日及原因说明', '').replace('恢复相关业务的日期及原因说明', '')
    ex_dates = set()
    dates = {'暂停': {}, '恢复': {}}
    for cell in _DIVIDEND_DATE.finditer(body):
        day = _day(cell['day'])
        if cell['verb']:
            for operation in _operations(cell['op']):
                dates[cell['verb']].setdefault(operation, set()).add(day)
        else:
            ex_dates.add(day)
    body = _DIVIDEND_DATE.sub('', body)
    clause = _DIVIDEND_CLAUSES.search(body)
    if clause:
        start, resume = _day(clause['start']), _day(clause['resume'])
        if (_operations(clause['suspended']) != operations
                or clause['resumed'] and _operations(clause['resumed']) != operations):
            raise ValueError('Dividend suspension and resumption cover different operations')
        if clause['ex']:
            ex_dates.add(start)
        body = body[:clause.start()] + body[clause.end():]
    else:
        for columns in dates.values():
            if set(columns) != set(operations) or len(set.union(*columns.values())) != 1:
                raise ValueError('Dividend dates do not cover all operations')
        start, = dates['暂停'][operations[0]]
        resume, = dates['恢复'][operations[0]]

    for verb, expected in (('暂停', start), ('恢复', resume)):
        if any(operation not in operations or values != {expected} for operation, values in dates[verb].items()):
            raise ValueError('Dividend date cells differ from the operative dates')
    if (ex_dates != {start} or resume <= start or _operations(body)
            or _DIVIDEND_OTHER_RULE.search(body) or _PARTIAL_QUALIFIER.search(body)):
        raise ValueError('Dividend suspension duration or scope is unresolved')
    end = (date.fromisoformat(resume) - timedelta(days=1)).isoformat()
    return _events(shares, operations, effect='SUSPENDED', day=start, end=end)


def _updated_continuing_suspension(body, title, heading, parent, shares, published, *, v6=False):
    operative = body.removeprefix(title)
    history = tuple(_REMINDER_HISTORY.finditer(operative))
    if len(history) > 1:
        raise ValueError('Conflicting suspension history')
    continuing = _one(_V6_REMINDER_CONFIRMATION if v6 else _REMINDER_CONFIRMATION, operative)
    future = (_V6_REMINDER_FUTURE if v6 else _REMINDER_FUTURE).search(operative)
    operations = _operations(heading['ops'])
    # An explicit current status establishes a lower bound at publication when the original start is absent.
    start = published
    if history:
        previous, = history
        start = _day(previous['day'])
        if (previous['code'] not in (None, parent) or start > published or previous.start() >= continuing.start()
                or operations != _operations(previous['ops'])):
            raise ValueError('Original date or scope differs')
    if (operations != _operations(continuing['ops']) or future
            and (future.start() <= continuing.start() or future['ops'] and operations != _operations(future['ops']))):
        raise ValueError('Original date, confirmation or scope differs')
    table = _parent_or_share_table(body, title, shares, '暂停', operations)
    _validate_dated_changes(operative, *history)
    _validate_remaining_operations(operative, '', continuing, *history, *(match for match in (future, table) if match))
    return _events(shares, operations, effect='SUSPENDED', day=start)
