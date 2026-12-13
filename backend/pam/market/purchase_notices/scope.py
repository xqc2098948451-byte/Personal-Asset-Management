import re

from .common import (
    _day, _one, _operations, _scoped_operations, _validate_dated_changes, _validate_remaining_operations,
)
from .patterns import (
    _ALL_INVESTORS, _ALL_SALES, _AUDIENCE, _BUSINESS, _CODE, _DAY, _DIRECT, _EFFECTIVE_FROM,
    _GENERAL_HEADING, _LARGE_OPS, _NOTICE_END, _OPERATIVE_START, _OPS, _PERSONAL, _SCOPED_AUDIENCE,
    _SCOPED_CHANNEL, _SCOPED_RULE, _SCOPE_WORDS, _SHARE_QUALIFIER, _UNEXPLAINED_CHANGE, _UNSCOPED_RULE,
)

_INVESTOR_HEADING = re.compile(
    rf'(?P<verb>暂停|恢复)?(?:接受|办理)?(?:面向|针对|对)?{_AUDIENCE}的?(?:大额)?'
    rf'(?P<ops>{_OPS})(?:业务)?(?:的)?(?:提示性)?公告$'
)
_INVESTOR_CLAUSE = re.compile(
    rf'(?P<day>{_DAY})起,?(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?'
    rf'(?:面向|针对|对)?{_AUDIENCE}的?(?:大额)?(?P<ops>{_OPS})(?:业务(?:申请)?)?(?=[,。;]|$)'
)
_INVESTOR_LIMIT_REMOVAL = re.compile(
    rf'(?P<day>{_DAY})起,?取消(?:本基金)?对{_AUDIENCE}的?大额(?P<ops>{_OPS})的限制'
    rf'(?:,恢复办理(?:本基金的?)?正常(?P<resumed_ops>{_OPS})业务)?(?=[。;]|$)'
)
_INVESTOR_SCOPE = re.compile(rf'(?:本公告|本次(?:业务)?调整)仅(?:适用于|针对|对){_AUDIENCE}(?=[。;]|$)')
_SCOPED_GENERIC_CLAUSE = re.compile(
    rf'(?P<day>{_DAY})起,?(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?(?:大额)?'
    rf'(?P<ops>{_OPS})(?:业务(?:申请)?)?(?=[,。;]|$)'
)
_PERSONAL_CLAUSE = re.compile(r'(?<!非)个人投资者|(?<!非)个人客户|自然人')
_PERSONAL_UNCHANGED = re.compile(
    rf'(?:本公告|本次(?:业务)?调整)?不(?:影响|涉及)(?:个人投资者|个人客户|自然人)的?(?:大额)?{_OPS}业务'
)
_SCOPED_HEADING = re.compile(
    rf'(?P<verb>暂停及恢复|暂停|恢复)(?:接受|办理)?{_SCOPED_AUDIENCE}{_SCOPED_CHANNEL}'
    rf'(?P<rule>(?:大额)?{_OPS}(?:业务)?(?:的)?公告)$'
)
_SCOPE_STATEMENT = re.compile(
    rf'(?:^|(?<=[。;]))(?:本公告|本次(?:业务)?调整)(?:仅)?(?:适用于|适用对象为|面向|针对)'
    rf'(?:(?P<audience>{_ALL_INVESTORS}|{_PERSONAL})|(?P<sales>{_ALL_SALES}|{_DIRECT}))(?=[。;]|$)'
)
_INSTITUTION_SCOPE = re.compile(
    rf'(?:本公告|本次(?:业务)?调整)适用对象为{_AUDIENCE}(?=[。;]|$)'
)
_SALES_CONTACT = re.compile(r'(?:^|(?<=[。;]))投资者可(?:通过|向)(?:本基金的?)?各?销售机构咨询'
                            r'(?:有关|相关)?详情(?=[。;]|$)')
_ACTION = r'(?P<verb>暂停|恢复)(?:接受|办理)?'
_INSTITUTIONAL_AUDIENCE = rf'(?:面向|针对|对)?(?:(?:非直销|直销|代销)渠道的?)?{_AUDIENCE}的?'
_INSTITUTIONAL_NOTICE = re.compile(rf'{_ACTION}{_INSTITUTIONAL_AUDIENCE}(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_INSTITUTIONAL_CHANGE = re.compile(
    rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}{_ACTION}(?:本基金的?)?{_INSTITUTIONAL_AUDIENCE}'
    rf'(?P<ops>{_LARGE_OPS}){_BUSINESS}(?=[,。;]|$)'
)
_SHARE_SUFFIX = r'类(?:基金)?份额+'
_CLASS_CHANGE = (
    rf'(?:(?P<leading_class>[A-Z]){_SHARE_SUFFIX}(?P<leading_action>暂停|恢复)(?:接受|办理)?|'
    rf'(?P<trailing_action>暂停|恢复)(?:接受|办理)?(?:本基金的?)?(?P<trailing_class>[A-Z]){_SHARE_SUFFIX}的?)'
    rf'(?P<ops>{_LARGE_OPS})'
)
_CLASS_NOTICE = re.compile(_CLASS_CHANGE + _NOTICE_END)
_CLASS_RULE = re.compile(rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:本基金的?)?{_CLASS_CHANGE}{_BUSINESS}(?=[。;,]|$)')
_V6_TARGET = rf'(?:{_AUDIENCE}|(?:[A-Z]类)?美元(?:现汇|现钞)?(?:基金)?份额|[A-Z]{_SHARE_SUFFIX})'
_V6_EXCLUSIVE = r'(?:仅(?:限于|限|适用于|适用|针对|面向|对)|只(?:针对|面向|适用于)|适用对象为)'
_V6_OUTSIDE_STATEMENT = re.compile(
    rf'(?:^|(?<=[。;]))(?:本公告|本次(?:业务)?调整){_V6_EXCLUSIVE}(?P<scope>{_V6_TARGET})(?=[。;]|$)'
)
_V6_SCOPE_PREFIX = rf'(?:{_V6_EXCLUSIVE}|针对|面向|对)?'
_V6_LEADING_TARGET = rf'{_V6_SCOPE_PREFIX}(?P<leading>{_V6_TARGET})(?:的)?'
_V6_TRAILING_TARGET = rf'{_V6_SCOPE_PREFIX}(?P<trailing>{_V6_TARGET})(?:的)?'
_V6_NOTICE_ACTION = r'(?:继续)?(?:暂停|恢复|调整)(?:接受|办理)?'
_V6_TARGETED_CHANGE = (
    rf'(?P<leading_action>{_V6_NOTICE_ACTION}){_V6_TRAILING_TARGET}|'
    rf'{_V6_LEADING_TARGET}(?P<trailing_action>{_V6_NOTICE_ACTION})'
)
_V6_OUTSIDE_HEADING = re.compile(rf'(?:{_V6_TARGETED_CHANGE})(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_V6_GENERIC_CHANGE = re.compile(rf'(?P<action>{_V6_NOTICE_ACTION})(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_V6_SCOPE_CONFLICT = re.compile(r'不(?:仅|限于|适用|涉及|含)|不限|并非|除外|同时|另[对将]|更正')


def _scope_values(match):
    audience, sales = match.group('audience', 'sales') if match else (None, None)
    customer = 'PERSONAL' if re.fullmatch(_PERSONAL, audience or '') else 'ALL'
    channel = 'MANAGER_OWN_DIRECT' if re.fullmatch(_DIRECT, sales or '') else 'ALL'
    return customer if audience else None, channel if sales else None


class _UnresolvedScope(ValueError):
    pass


def _resolve_scope(body, title):
    # Remove only verified scope phrases, then send the resulting rule through
    # the existing operation, share, date and amount checks.
    heading = _SCOPED_HEADING.search(title)
    title_scope = _scope_values(heading)
    unscoped_title = title
    if any(title_scope):
        unscoped_title = title[:heading.start()] + heading['verb'] + heading['rule']

    has_heading = body.startswith(title)
    operative = body.removeprefix(title)
    scope = [set(), set()]

    def record(match):
        explicit = _scope_values(match)
        for values, value in zip(scope, explicit, strict=True):
            if value:
                values.add(value)
        return any(explicit)

    def remove_statement(match):
        record(match)
        return ''

    def remove_clause_scope(match):
        if not record(match):
            return match[0]
        start = match.start('verb') - match.start() + len(match['verb'])
        return match[0][:start] + match['ops'] + (match['open'] or '') + '。'

    operative = _SCOPE_STATEMENT.sub(remove_statement, _SALES_CONTACT.sub('', operative))
    operative = _SCOPED_RULE.sub(remove_clause_scope, operative)
    if (_SCOPE_WORDS.search(unscoped_title) or _SCOPE_WORDS.search(operative)
            or any(len(values) > 1 or expected and values != {expected}
                   for values, expected in zip(scope, title_scope, strict=True))):
        raise _UnresolvedScope
    customer, channel = (next(iter(values), 'ALL') for values in scope)
    return (unscoped_title + operative if has_heading else operative,
            unscoped_title, customer, channel)


def _v6_target(value, shares):
    if re.fullmatch(_AUDIENCE, value):
        return ('OUTSIDE_PERSONAL_INVESTOR_SCOPE', None)
    if '美元' in value:
        return ('OUTSIDE_CNY_QUERY_SCOPE', 'USD')
    kind = value[0]
    if kind not in shares.values() and all(re.fullmatch(r'[A-Z]', item) for item in shares.values()):
        return ('OUTSIDE_CNY_QUERY_SCOPE', kind)
    return None


def _v6_outside_scope(body, title, shares):
    operative = body.removeprefix(title)
    heading = _V6_OUTSIDE_HEADING.search(title)
    statement = _V6_OUTSIDE_STATEMENT.search(operative)
    declared = _v6_target(statement['scope'], shares) if statement else None
    if heading:
        target = _v6_target(heading['leading'] or heading['trailing'], shares)
        action = heading['leading_action'] or heading['trailing_action']
    else:
        target = declared
        heading = _V6_GENERIC_CHANGE.search(title)
        action = heading['action'] if heading else None
    if not target or not heading or (statement and declared != target):
        return None
    prefix = title[:heading.start()]
    if (_operations(prefix) or _SHARE_QUALIFIER.search(prefix) or _SCOPE_WORDS.search(prefix)
            or re.search(r'[A-Z][、,/及和与]$', prefix)):
        return None

    def same_scope(value):
        return _v6_target(value, shares) == target

    if any(not same_scope(match['scope']) for match in _V6_OUTSIDE_STATEMENT.finditer(operative)):
        return None
    operative = _V6_OUTSIDE_STATEMENT.sub('', operative)
    confirmed = declared is not None
    operations = set(_operations(heading['ops']))
    verb = re.search('暂停|恢复|调整', action)[0]
    for sentence in re.split(r'[。;]', operative):
        if _PERSONAL_UNCHANGED.fullmatch(sentence):
            continue
        targets = tuple(re.finditer(_V6_TARGET, sentence))
        remainder = re.sub(_V6_TARGET, '', sentence)
        if (any(not same_scope(match[0]) for match in targets) or targets and _V6_SCOPE_CONFLICT.search(remainder)
                or _SHARE_QUALIFIER.search(remainder) or _SCOPE_WORDS.search(remainder)):
            return None
        if _UNEXPLAINED_CHANGE.search(remainder) and _operations(remainder):
            verbs = {m[0] for m in re.finditer('暂停|恢复|开放|调整|停止|取消', remainder)}
            if (not targets and not declared or not set(_operations(remainder)) <= operations
                    or (verbs and verbs != {verb})
                    or _V6_SCOPE_CONFLICT.search(remainder)):
                return None
            days = re.findall(_DAY, remainder)
            for day in days:
                _day(day)
            if targets:
                # A title-bound exception needs corroboration in a dated
                # operative clause, or an explicit whole-notice scope statement.
                if not days or set(re.findall('暂停|恢复|调整', remainder)) != {verb}:
                    return None
                confirmed = True
    return target[0] if confirmed else None


def _untracked_share_only(body, title, shares):
    heading = _CLASS_NOTICE.search(title)
    if not heading or not all(re.fullmatch(r'[A-Z]', kind) for kind in shares.values()):
        return False
    kind = heading['leading_class'] or heading['trailing_class']
    if kind in shares.values():
        return False
    prefix = title[:heading.start()]
    if (_operations(prefix) or _SHARE_QUALIFIER.search(prefix) or _SCOPE_WORDS.search(prefix)
            or re.search(r'[A-Z][、,/及和与]$', prefix)):
        raise ValueError('Mixed share scope in the heading')
    operative = body.removeprefix(title)
    clause = _one(_CLASS_RULE, operative)
    _day(clause['day'])
    if ((clause['leading_class'] or clause['trailing_class']) != kind
            or (clause['leading_action'] or clause['trailing_action']) != (heading['leading_action'] or heading['trailing_action'])
            or _scoped_operations(clause['ops']) != _scoped_operations(heading['ops'])):
        raise ValueError('The share class, action or operations do not match')
    remaining = operative[:clause.start()] + operative[clause.end():]
    if _SHARE_QUALIFIER.search(remaining) or _SCOPE_WORDS.search(remaining):
        raise ValueError('Mixed share scope in the body')
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause)
    return True


def _institution_only(body, title, parent, published_on, main_codes, source_days, *, resolved_scope=False, updated=False):
    operative = body.removeprefix(title)
    heading = (_INSTITUTIONAL_NOTICE.search(title) if updated else None) or _INVESTOR_HEADING.search(title)
    investor_clause = _INSTITUTIONAL_CHANGE if updated else _INVESTOR_CLAUSE
    scope = _INVESTOR_SCOPE.search(operative)
    if resolved_scope and not scope:
        scope = _INSTITUTION_SCOPE.search(operative)
    cancellation = _INVESTOR_LIMIT_REMOVAL.search(operative)
    if (not (heading or scope or cancellation or resolved_scope and investor_clause.search(operative))
            or _PERSONAL_CLAUSE.search(title) or resolved_scope and re.search(_ALL_INVESTORS, title)):
        return False
    heading = heading or _GENERAL_HEADING.search(title)
    if (not heading or _operations(title[:heading.start()])
            or re.search(r'(?:暂停|恢复)(?:及|和|并)(?:暂停|恢复)', title)):
        return False
    if not updated:
        codes = main_codes or re.findall(rf'(?<!主)基金代码:?({_CODE})(?![0-9])', body)
        days = source_days or re.findall(rf'({_DAY})[。.]?(?:第[0-9]+页共[0-9]+页)?$', body)
        if ((codes and set(codes) != {parent}) or any(_day(day) != published_on for day in days)
                or (not codes or not days) and not body.startswith(title)):
            return False
    if cancellation:
        clause = _one(_INVESTOR_LIMIT_REMOVAL, operative)
        verb = '恢复'
        if clause['resumed_ops'] and _operations(clause['resumed_ops']) != _operations(clause['ops']):
            return False
    else:
        clause = _one(_SCOPED_GENERIC_CLAUSE if scope and not investor_clause.search(operative)
                      else investor_clause, operative)
        verb = clause['verb']
    _day(clause['day'])
    if (heading['verb'] and heading['verb'] != verb
            or _operations(heading['ops']) != _operations(clause['ops'])):
        return False
    _validate_dated_changes(operative, clause)
    remaining = operative[:clause.start()] + operative[clause.end():]
    if resolved_scope and re.search(_ALL_INVESTORS, remaining):
        return False

    def personal_unchanged(sentence):
        return (_PERSONAL_UNCHANGED.fullmatch(sentence)
                or (sentence.endswith(('不受影响', '不受本公告影响', '正常办理'))
                    and not re.search(r'暂停|恢复|限额|限制|除外', sentence)))

    return not _UNSCOPED_RULE.search(remaining) and all(
        personal_unchanged(sentence) if _PERSONAL_CLAUSE.search(sentence)
        else not (updated and _operations(sentence) and _UNEXPLAINED_CHANGE.search(sentence))
        for sentence in re.split(r'[。;,]', remaining))
