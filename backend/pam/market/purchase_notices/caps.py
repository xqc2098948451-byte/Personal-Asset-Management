import re
from decimal import Decimal
from datetime import date, timedelta

from .common import _day, _events, _one, _operations, _validate_dated_changes, _validate_remaining_operations
from .patterns import (
    _CAP_ROW, _CODE, _DAY, _EFFECTIVE_FROM, _LARGE_OPS, _NUMBER, _OPERATIVE_START, _OPS,
    _PARTIAL_QUALIFIER, _RULE_BOUNDARY, _TABLE_AMOUNT,
)
from .tables import _parent_or_share_table, _validate_table_date, _verify_share_table

_AMOUNT_WAN = _NUMBER + r'(?:\.[0-9]{1,2})?万元'
_TERM = '单个基金账户对本基金单个基金份额日累计金额超过'
_REJECT = rf'{_TERM}(?P<cap>{_AMOUNT_WAN})\(不含(?P<excluded>{_AMOUNT_WAN})\)的(?P<ops>{_OPS})业务申请'
_LIMIT_CLAUSE = re.compile(rf'本基金管理人决定自(?P<day>{_DAY})起暂停接受{_REJECT}(?=[,。])')
_REMOVAL_CLAUSE = re.compile(rf'(?:本基金管理人)?现决定自(?P<day>{_DAY})起恢复接受{_REJECT}(?=。)')
_PREVIOUS_CLAUSE = re.compile(rf'本基金管理人原决定自(?P<day>{_DAY})起暂停接受{_REJECT}(?=[(。;,])')
_PERMITTED_CLAUSE = re.compile(
    rf'自(?P<day>{_DAY})起,在暂停本基金[^。;]{{1,120}}期间,本基金单日单个基金账户单个基金份额'
    rf'累计金额(?P<cap>{_AMOUNT_WAN})\(含(?P<included>{_AMOUNT_WAN})\)以下的(?P<ops>{_OPS})业务'
    r'(?:以及赎回(?:、转换转出等)?业务)?正常办理。'
)
_AMOUNT_LABELS = {
    'PURCHASE': ('申购金额',),
    'DCA': ('大额定期定额投资金额', '大额定期定额投资'),
    'TRANSFER_IN': ('转换转入金额',),
}
_DAILY_SHARE = r'(?:单个基金账户对本基金单个基金份额日|单日单个基金账户(?:对本基金)?单个基金份额)累计'
_CAP_AMOUNT = rf'{_NUMBER}(?:\.[0-9]{{1,2}})?万?元'
_ADJUST_START = rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:将|调整)?(?:本基金的?)?{_DAILY_SHARE}(?P<ops>{_LARGE_OPS})'
_ADJUST_AMOUNT = rf'(?P<separate>分别)?(?:调整)?为(?P<cap>{_CAP_AMOUNT})(?:\(含(?P<included>{_CAP_AMOUNT})?\))?。'
_ADJUST_RULE = re.compile(
    _ADJUST_START + r'(?:业务)?(?:的)?(?:金额)?上限' + _ADJUST_AMOUNT
)
_V6_ADJUST_RULE = re.compile(
    _ADJUST_START + r'(?:业务)?(?:的)?(?:金额上限|上限|金额限制|限额)' + _ADJUST_AMOUNT
)
_RESUME_CAP_RULE = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金管理人|本公司)?(?:现)?决定自(?P<day>{_DAY})起,?恢复接受{_REJECT}(?=。)'
)


def _amount_wan(value):
    whole, _, fraction = value.removesuffix('万元').replace(',', '').partition('.')
    amount = Decimal(int(whole) * 10_000 + int(fraction.ljust(2, '0')) * 100)
    if not 0 < amount < 10**15:
        raise ValueError('Out of range cap')
    return amount


def _large_cap(body, heading, shares, published, *, expanded=False, extended=False, updated=False):
    verb, operation_text = heading.group('verb', 'ops')
    operations = _operations(operation_text)
    if _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or channel')
    temporary = verb == '暂停及恢复'
    action = r'暂停(?:及恢复)?大额' if temporary else f'{verb}大额'
    if updated:
        table = _parent_or_share_table(body, heading.string, shares, action, operations, amount_rows=verb != '恢复')
        codes = re.findall(_CODE, table['codes']) if table else shares
    else:
        codes, table = _verify_share_table(body, shares, action, operations, extended=extended)

    removal = _RESUME_CAP_RULE if updated else _REMOVAL_CLAUSE
    clause = _one(removal if verb == '恢复' else _LIMIT_CLAUSE, body)
    effective, capacity = _day(clause['day']), _amount_wan(clause['cap'])
    if _amount_wan(clause['excluded']) != capacity or _operations(clause['ops']) != operations:
        raise ValueError('Scope or threshold is inconsistent')
    if expanded:
        _validate_table_date(body, '恢复' if verb == '恢复' else '暂停', effective)
    if verb != '恢复':
        permitted = _one(_PERMITTED_CLAUSE, body)
        if (_day(permitted['day']) != effective or _operations(permitted['ops']) != operations
                or any(_amount_wan(permitted[key]) != capacity for key in ('cap', 'included'))):
            raise ValueError('The permitted amount contradicts the restriction')
        if table or not updated:
            _validate_amount_cells(body, codes, operations, capacity)
        elif re.search(r'限制(?:申购|转换转入|大额定期定额投资)金额', body):
            raise ValueError('Unverified amount table')
        if not temporary:
            _validate_dated_changes(body, clause)
            if updated and not table:
                _validate_remaining_operations(body, heading.string, clause, permitted)
            return _events(codes, operations, effect='LIMITED', day=effective, capacity=capacity)
        resume = _one(_REMOVAL_CLAUSE, body)
        resumed = _day(resume['day'])
        if (resumed <= effective or _operations(resume['ops']) != operations
                or any(_amount_wan(resume[key]) != capacity for key in ('cap', 'excluded'))):
            raise ValueError('The resumption does not identify the same temporary cap')
        _validate_table_date(body, '恢复', resumed)
        _validate_dated_changes(body, clause, resume)
        if updated and not table:
            _validate_remaining_operations(body, heading.string, clause, permitted, resume)
        end = (date.fromisoformat(resumed) - timedelta(days=1)).isoformat()
        return _events(codes, operations, effect='LIMITED', day=effective, end=end, capacity=capacity)

    previous = _one(_PREVIOUS_CLAUSE, body)
    started = _day(previous['day'])
    if (started >= effective or started > published or _operations(previous['ops']) != operations
            or any(_amount_wan(previous[key]) != capacity for key in ('cap', 'excluded'))):
        raise ValueError('The notice does not identify the same earlier cap')
    _validate_dated_changes(body, previous, clause)
    if updated and not table:
        _validate_remaining_operations(body, heading.string, previous, clause)
    return _events(codes, operations, effect='LIMIT_REMOVED', day=effective, capacity=capacity, previous=started)


def _validate_amount_cells(body, codes, operations, capacity):
    rows = _CAP_ROW.findall(body)
    expected = set(operations)
    for row in rows:
        amounts = re.findall(_TABLE_AMOUNT, row)
        label = re.sub(_TABLE_AMOUNT, '', row).replace('(单位:元)', '', 1)
        matching = [operation for operation in expected if label in _AMOUNT_LABELS[operation]]
        if (len(matching) != 1 or len(amounts) != len(codes)
                or row.count('(单位:元)') != 1
                or any(Decimal(value.replace(',', '')) != capacity for value in amounts)):
            raise ValueError('The per-share amount contradicts the operative clause')
        expected.remove(matching[0])
    if expected:
        raise ValueError('A required per-operation amount is absent')


def _adjust_cap(body, title, heading, shares, *, v6=False):
    operative = body.removeprefix(title)
    clause = _one(_V6_ADJUST_RULE if v6 else _ADJUST_RULE, operative)
    operations = _operations(clause['ops'])

    def amount(value):
        return _amount_wan(value) if value.endswith('万元') else Decimal(value.removesuffix('元').replace(',', ''))

    capacity = amount(clause['cap'])
    if (operations != _operations(heading['ops']) or _operations(title[:heading.start()])
            or (len(operations) > 1 and not clause['separate'] and not (
                v6 and re.fullmatch(r'(?:大额)?申购\(含定期定额投资\)', clause['ops'])))
            or not 0 < capacity < 10**15 or (clause['included'] and amount(clause['included']) != capacity)):
        raise ValueError('Adjusted cap does not match the heading or the inclusive amount')
    table = _parent_or_share_table(body, title, shares, '调整(?:大额)?', operations)
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause, *((table,) if table else ()))
    return _events(shares, operations, effect='LIMITED', day=_day(clause['day']), capacity=capacity)
