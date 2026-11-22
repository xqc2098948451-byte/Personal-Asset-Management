"""Parse explicit public purchase rules for monitoring. No trading decisions."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
import re
import unicodedata


PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V1'
_CODE = r'[0-9]{6}'
_DAY = r'20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日'
_NUMBER = r'(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[0-9]{1,12})'
_AMOUNT_WAN = _NUMBER + r'(?:\.[0-9]{1,2})?万元'
_TABLE_AMOUNT = _NUMBER + r'\.[0-9]{2}'
_OP = r'(?:申购(?:\(含定期定额投资\))?|转换转入|定期定额投资|定投)'
_OPS = rf'{_OP}(?:(?:、|及|以及|和){_OP}){{0,2}}'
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
_SIMPLE_CLAUSE = re.compile(
    rf'本基金管理人决定自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?[,]?'
    rf'(?P<verb>暂停|恢复)(?:接受|办理)(?:本基金)?(?P<customer>个人投资者的?)?'
    rf'(?P<channel>直销渠道的?)?(?P<ops>{_OPS})业务(?:申请)?(?P<open>,且不设申购金额限制)?。'
)
_PARTIAL_QUALIFIER = re.compile(r'代销|部分销售|其他(?:申购)?限制|仅(?:限|适用|针对|接受|对)|除[^。;]{1,50}外|美元|机构(?:投资者|客户)')
_DATED_CHANGE = re.compile(rf'{_DAY}起,?(?:暂停|恢复|调整|取消|开放|停止|限制)')
_FEE_ONLY_HEADING = re.compile(rf'{_OP}(?:费率|费用)(?:优惠|折扣)(?:活动)?(?:的)?公告$')
_INSTITUTIONAL_HEADING = re.compile(rf'(暂停|恢复)(?:接受|办理)?机构(?:投资者|客户)的?(?:大额)?({_OPS})业务的公告$')
_INSTITUTIONAL_CLAUSE = re.compile(rf'{_DAY}起,?(暂停|恢复)(?:接受|办理)机构(?:投资者|客户)的?(?:大额)?({_OPS})业务(?=[,。])')
_PERSONAL_MENTION = re.compile(r'(?:个人投资者|个人客户|自然人)[^。;]{0,80}')
_TABLE_ROW_END = r'(?=下属分级基金的限制|2[.、]其他需要提示的事项|本基金管理人(?:原)?决定自)'
_AMOUNT_LABELS = {
    'PURCHASE': ('申购金额',),
    'DCA': ('大额定期定额投资金额', '大额定期定额投资'),
    'TRANSFER_IN': ('转换转入金额',),
}


def _compact(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def _day(value):
    year, month, day = re.findall(r'[0-9]+', value)
    return date(int(year), int(month), int(day)).isoformat()


def _amount_wan(value):
    whole, _, fraction = value.removesuffix('万元').replace(',', '').partition('.')
    amount = Decimal(int(whole) * 10_000 + int(fraction.ljust(2, '0')) * 100)
    if not 0 < amount < 10**15:
        raise ValueError('Out of range cap')
    return amount


def _operations(value):
    operations = []
    if '申购' in value:
        operations.append('PURCHASE')
    if '定期定额投资' in value or '定投' in value:
        operations.append('DCA')
    if '转换转入' in value:
        operations.append('TRANSFER_IN')
    return tuple(operations)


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


def _large_cap(body, heading, shares, published):
    verb, operation_text = heading.group('verb', 'ops')
    operations = _operations(operation_text)
    if _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or channel')
    table = _one(
        rf'下属分级基金的交易代码(?P<codes>(?:{_CODE}){{1,40}})该分级基金是否{verb}大额'
        rf'(?P<approval>[^。;]{{1,160}}?){_TABLE_ROW_END}', body)
    codes = re.findall(_CODE, table['codes'])
    # PDF layout extraction can put the numeric cells in the middle of a label
    # when the label spans multiple lines. Check both parts before using either.
    answers = _one(r'[是否]+', table['approval'])
    approval_label = table['approval'][:answers.start()] + table['approval'][answers.end():]
    if (len(codes) != len(set(codes)) or set(codes) != set(shares)
            or not re.fullmatch(rf'{_OPS}(?:业务)?', approval_label)
            or _operations(approval_label) != operations or answers[0] != '是' * len(codes)):
        raise ValueError('Shares or scope differ in the document table')

    clause = _one(_LIMIT_CLAUSE if verb == '暂停' else _REMOVAL_CLAUSE, body)
    effective, capacity = _day(clause['day']), _amount_wan(clause['cap'])
    if _amount_wan(clause['excluded']) != capacity or _operations(clause['ops']) != operations:
        raise ValueError('Scope or threshold is inconsistent')
    if verb == '暂停':
        permitted = _one(_PERMITTED_CLAUSE, body)
        if (_day(permitted['day']) != effective or _operations(permitted['ops']) != operations
                or any(_amount_wan(permitted[key]) != capacity for key in ('cap', 'included'))):
            raise ValueError('The permitted amount contradicts the restriction')
        _validate_amount_cells(body, codes, operations, capacity)
        _validate_dated_changes(body, clause)
        return _events(codes, operations, effect='LIMITED', day=effective, capacity=capacity)

    previous = _one(_PREVIOUS_CLAUSE, body)
    started = _day(previous['day'])
    if (started >= effective or started > published or _operations(previous['ops']) != operations
            or any(_amount_wan(previous[key]) != capacity for key in ('cap', 'excluded'))):
        raise ValueError('The notice does not identify the same earlier cap')
    _validate_dated_changes(body, previous, clause)
    return _events(codes, operations, effect='LIMIT_REMOVED', day=effective, capacity=capacity, previous=started)


def _validate_amount_cells(body, codes, operations, capacity):
    rows = re.findall(rf'下属分级基金的限制([^。;]{{1,768}}?){_TABLE_ROW_END}', body)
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


def _simple_rule(body, title, parent, shares):
    if set(shares) != {parent} or _PARTIAL_QUALIFIER.search(body):
        raise ValueError('Unresolved share or customer scope')
    clause = _one(_SIMPLE_CLAUSE, body)
    effective = _day(clause['start'])
    end = _day(clause['end']) if clause['end'] else None
    operations = _operations(clause['ops'])
    if (clause['verb'] not in title or _operations(title) != operations or (end and end < effective)
            or ('个人投资者' in body and not clause['customer']) or ('直销渠道' in body and not clause['channel'])):
        raise ValueError('Timing or scope is inconsistent')
    effect = 'SUSPENDED'
    if clause['verb'] == '恢复':
        if operations != ('PURCHASE',) or not clause['open']:
            raise ValueError('Complete operation-specific resumption is not stated')
        effect = 'OPEN'
    elif clause['open']:
        raise ValueError('The suspension contains an unrestricted operation')
    _validate_dated_changes(body, clause)
    return _events(shares, operations, effect=effect, day=effective, end=end,
                   customer='PERSONAL' if clause['customer'] else 'ALL',
                   channel='MANAGER_OWN_DIRECT' if clause['channel'] else 'ALL')


def _continuing_suspension(body, title, parent, shares, published):
    if set(shares) != {parent} or _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or share scope')
    previous = _one(rf'基金代码:{parent}\)自(?P<start>{_DAY})起暂停(?P<ops>{_OPS})业务。', body)
    continuing = _one(rf'本基金继续暂停(?P<ops>{_OPS})业务。', body)
    footer = _one(rf'(?P<day>{_DAY})$', body)
    start = _day(previous['start'])
    operations = _operations(continuing['ops'])
    if (_day(footer['day']) != published or start > published
            or _operations(previous['ops']) != operations or _operations(title) != operations):
        raise ValueError('Original date, current confirmation or scope differs')
    _validate_dated_changes(body, previous)
    return _events(shares, operations, effect='SUSPENDED', day=start)


def relevant_title(title):
    title = _compact(title)
    return bool(_operations(title) or re.search(r'限额|暂停.*交易|恢复.*交易|更正|补充公告', title))


def parse_notice(text, *, title, parent, shares, published_on):
    """Read exact share-level monitoring evidence from a catalog-bound notice body."""
    def result(disposition, reason, events=()):
        return dict(disposition=disposition, reason=reason, events=list(events))

    if (not isinstance(text, str) or len(text) > 200_000 or not isinstance(title, str) or not 0 < len(title) <= 2048
            or not isinstance(parent, str) or not re.fullmatch(_CODE, parent)
            or not isinstance(shares, Mapping) or not 1 <= len(shares) <= 40
            or any(not isinstance(code, str) or not re.fullmatch(_CODE, code)
                   or not isinstance(kind, str) or not 0 < len(kind) <= 64 for code, kind in shares.items())
            or not isinstance(published_on, str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', published_on)):
        return result('PENDING', 'INVALID_NOTICE_INPUT')
    try:
        date.fromisoformat(published_on)
    except ValueError:
        return result('PENDING', 'INVALID_NOTICE_INPUT')

    body, title = _compact(text), _compact(title)
    relevant = relevant_title(title)
    fee_heading = _FEE_ONLY_HEADING.search(title)
    if not relevant or (fee_heading and not _operations(title[:fee_heading.start()])):
        return result('IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE')
    if not _operations(title) and re.search(r'更正|补充公告', title):
        if _operations(body) or re.search(r'限额|暂停.*交易|恢复.*交易', body):
            return result('PENDING', 'NOTICE_CORRECTION_SCOPE_UNVERIFIED')
        return result('IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE')

    try:
        main_code = re.findall(rf'基金主代码:?(?P<code>{_CODE})(?![0-9])', body)
        source_days = re.findall(rf'公告送出日期:?({_DAY})', body)
        if main_code != [parent] or len(source_days) != 1 or _day(source_days[0]) != published_on:
            if not main_code and not source_days and '暂停' in title and title.endswith('业务的提示性公告'):
                events = _continuing_suspension(body, title, parent, shares, published_on)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')

        if re.search(r'机构(?:投资者|客户)', title):
            institution_heading = _INSTITUTIONAL_HEADING.search(title)
            institution_only = _one(_INSTITUTIONAL_CLAUSE, body)
            personal = _PERSONAL_MENTION.findall(body.removeprefix(title))
            _validate_dated_changes(body, institution_only)
            if (institution_heading and institution_heading[1] == institution_only[1]
                    and _operations(institution_heading[2]) == _operations(institution_only[2])
                    and all(clause.endswith('不受影响') for clause in personal)):
                return result('IRRELEVANT', 'INSTITUTION_ONLY')
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')

        heading = re.search(rf'(?P<verb>暂停|恢复)大额(?P<ops>{_OPS})业务的公告$', title)
        if heading:
            events = _large_cap(body, heading, shares, published_on)
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events)
        events = _simple_rule(body, title, parent, shares)
        return result('PARSED', 'EXPLICIT_OPERATION_RULE', events)
    except (ValueError, ArithmeticError):
        return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
