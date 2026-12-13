import re

from .common import _day, _events, _one, _operations, _validate_dated_changes, _validate_remaining_operations
from .patterns import (
    _BUSINESS, _DAY, _EFFECTIVE_FROM, _EXPANDED_SIMPLE_END, _EXPANDED_SIMPLE_START, _GENERAL_HEADING,
    _OPERATIVE_START, _OPS, _PARTIAL_QUALIFIER, _RULE_BOUNDARY, _SHARE_CODE_LABEL, _SHARE_QUALIFIER,
    _UNSCOPED_RULE, _V6_RMB_RESUME,
)
from .tables import _parent_or_share_table, _verify_share_table

_SIMPLE_CLAUSE = re.compile(
    rf'本基金管理人决定自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?[,]?'
    rf'(?P<verb>暂停|恢复)(?:接受|办理)(?:本基金)?(?P<customer>个人投资者的?)?'
    rf'(?P<channel>直销渠道的?)?(?P<ops>{_OPS})业务(?:申请)?(?P<open>,且不设申购金额限制)?。'
)
_EXPANDED_SIMPLE_CLAUSE = re.compile(
    _EXPANDED_SIMPLE_START + r'(?P<customer>个人投资者的?)?(?P<channel>直销渠道的?)?' + _EXPANDED_SIMPLE_END
)
_CURRENT_SIMPLE_RULE = re.compile(_RULE_BOUNDARY + _EXPANDED_SIMPLE_CLAUSE.pattern)
_V6_RMB_RULE = re.compile(
    rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:本基金的?)?{_V6_RMB_RESUME}{_BUSINESS}'
    r'(?:,(?:且不设申购金额限制|不再限制申购金额|取消申购金额限制))?。'
)


def _simple_rule(body, title, parent, shares, *, expanded=False, extended=False, updated=False, personal_resume=False):
    if _PARTIAL_QUALIFIER.search(body) or (not expanded and set(shares) != {parent}):
        raise ValueError('Unresolved share or customer scope')
    if updated:
        clause = _one(_CURRENT_SIMPLE_RULE, body.removeprefix(title))
    else:
        clause = _one(_EXPANDED_SIMPLE_CLAUSE if expanded else _SIMPLE_CLAUSE, body)
    effective = _day(clause['start'])
    end = _day(clause['end']) if clause['end'] else None
    operations = _operations(clause['ops'])
    if (clause['verb'] not in title or _operations(title) != operations or (end and end < effective)
            or ('个人投资者' in body and not clause['customer']) or ('直销渠道' in body and not clause['channel'])):
        raise ValueError('Timing or scope is inconsistent')
    if expanded:
        remaining = body.removeprefix(title).replace(clause[0], '', 1)
        if (re.search(r'大额(?:申购|定期定额|转换转入)|暂停及恢复|更正|补充公告|[A-Z]类(?:基金)?份额', title)
                or _UNSCOPED_RULE.search(remaining)):
            raise ValueError('Simple rule does not explain the other advertised changes')
        if clause['verb'] == '恢复' and re.search(r'限额|金额限制|不得超过|累计申购金额|申购金额上限', remaining):
            raise ValueError('Resumption contains an unresolved threshold')
    effect = 'SUSPENDED'
    if clause['verb'] == '恢复':
        if not personal_resume and (operations != ('PURCHASE',) or not clause['open']):
            raise ValueError('Complete operation-specific resumption is not stated')
        effect = 'OPEN'
    elif clause['open']:
        raise ValueError('The suspension contains an unrestricted operation')
    if updated:
        table = _parent_or_share_table(body, title, shares, clause['verb'], operations)
        if personal_resume or (not table and set(shares) != {parent}):
            heading = _GENERAL_HEADING.search(title)
            if not heading or heading['verb'] != clause['verb'] or _operations(title[:heading.start()]):
                raise ValueError('A parent-level rule needs a matching operation in the heading')
            _validate_remaining_operations(body, title, clause, *((table,) if table else ()))
    elif set(shares) != {parent} or extended and re.search(_SHARE_CODE_LABEL, body):
        _verify_share_table(body, shares, clause['verb'], operations, extended=extended)
    _validate_dated_changes(body.removeprefix(title) if updated else body, clause)
    return _events(shares, operations, effect=effect, day=effective, end=end,
                   customer='PERSONAL' if clause['customer'] else 'ALL',
                   channel='MANAGER_OWN_DIRECT' if clause['channel'] else 'ALL')


def _v6_rmb_resumption(body, title, heading, shares):
    operative = body.removeprefix(title)
    clause = _one(_V6_RMB_RULE, operative)
    title_kinds = re.findall(r'([A-Z])类', heading['leading'] or heading['trailing'])
    body_kinds = re.findall(r'([A-Z])类', clause['leading'] or clause['trailing'])
    operations = _operations(heading['ops'])
    prefix = title[:heading.start()]
    remaining = operative[:clause.start()] + operative[clause.end():]
    if (len(set(title_kinds)) != len(title_kinds) or sorted(title_kinds) != sorted(body_kinds)
            or operations != _operations(clause['ops']) or _operations(prefix)
            or _SHARE_QUALIFIER.search(prefix) or _SHARE_QUALIFIER.search(remaining)):
        raise ValueError('Unresolved RMB share or operation scope')
    codes = [code for code, kind in shares.items() if kind in title_kinds]
    if not codes or len(codes) != len({shares[code] for code in codes}):
        raise ValueError('Ambiguous monitored RMB share codes')
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause)
    return _events(codes, operations, effect='OPEN', day=_day(clause['day']))
