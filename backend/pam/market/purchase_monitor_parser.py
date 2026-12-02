"""Parse explicit public purchase rules for monitoring. No trading decisions."""

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
import re
import unicodedata


LEGACY_PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V1'
PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V2'
SUPPORTED_PARSER_VERSIONS = (LEGACY_PARSER_VERSION, PARSER_VERSION)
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
_AUDIENCE = r'(?:机构(?:投资者|客户)|非个人(?:投资者|客户))'
_INVESTOR_HEADING = re.compile(
    rf'(?P<verb>暂停|恢复)?(?:接受|办理)?(?:面向|针对|对)?{_AUDIENCE}的?(?:大额)?'
    rf'(?P<ops>{_OPS})(?:业务)?(?:的)?(?:提示性)?公告$'
)
_GENERAL_HEADING = re.compile(rf'(?P<verb>暂停|恢复)(?:大额)?(?P<ops>{_OPS})(?:业务)?(?:的)?公告$')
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
_UNSCOPED_RULE = re.compile(
    rf'(?:^|[。;,]|(?=本基金|同时))(?:本基金(?:管理人)?(?:将|已|决定)?|同时)?'
    rf'(?:暂停|恢复|停止|开放|调整|限制)(?:接受|办理)?(?:本基金的?)?(?:全部|所有)?(?:大额)?'
    rf'{_OPS}(?:业务(?:申请)?)?(?=[。;,]|$)'
)
_T_SHARE = r'T类(?:基金)?份额+'
_T_ACTION = r'(?:暂停|恢复|调整)'
_T_SHARE_CHANGE = re.compile(rf'{_T_SHARE}{_T_ACTION}(?:大额)?申购')
_T_DATED_RULE = re.compile(
    rf'{_DAY}起,?(?:本基金的?)?(?:{_T_SHARE}{_T_ACTION}(?:接受|办理)?|'
    rf'{_T_ACTION}(?:接受|办理)?(?:本基金的?)?{_T_SHARE}的?)(?:大额)?{_OPS}(?:业务)?(?=[。;,]|$)'
)
_EXPANDED_SIMPLE_CLAUSE = re.compile(
    rf'(?:(?:本基金管理人|本公司)(?:现)?决定|本基金)?自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?,?'
    rf'(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?(?P<customer>个人投资者的?)?'
    rf'(?P<channel>直销渠道的?)?(?P<ops>{_OPS})(?:业务(?:申请)?)?'
    r'(?P<open>,(?:且不设申购金额限制|不再限制申购金额|取消申购金额限制))?。'
)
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


def _verify_share_table(body, shares, action, operations):
    table = _one(
        rf'下属分级基金的交易代码(?P<codes>(?:{_CODE}){{1,40}})该分级基金是否{action}'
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
    return codes


def _validate_table_date(body, label, expected):
    dates = {_day(match) for match in re.findall(rf'{label}大额申购(?:起始日|恢复日|日期|日):?({_DAY})', body)}
    if dates and dates != {expected}:
        raise ValueError('Table and operative dates differ')


def _large_cap(body, heading, shares, published, *, expanded=False):
    verb, operation_text = heading.group('verb', 'ops')
    operations = _operations(operation_text)
    if _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or channel')
    temporary = verb == '暂停及恢复'
    action = r'暂停(?:及恢复)?大额' if temporary else f'{verb}大额'
    codes = _verify_share_table(body, shares, action, operations)

    clause = _one(_REMOVAL_CLAUSE if verb == '恢复' else _LIMIT_CLAUSE, body)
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
        _validate_amount_cells(body, codes, operations, capacity)
        if not temporary:
            _validate_dated_changes(body, clause)
            return _events(codes, operations, effect='LIMITED', day=effective, capacity=capacity)
        resume = _one(_REMOVAL_CLAUSE, body)
        resumed = _day(resume['day'])
        if (resumed <= effective or _operations(resume['ops']) != operations
                or any(_amount_wan(resume[key]) != capacity for key in ('cap', 'excluded'))):
            raise ValueError('The resumption does not identify the same temporary cap')
        _validate_table_date(body, '恢复', resumed)
        _validate_dated_changes(body, clause, resume)
        end = (date.fromisoformat(resumed) - timedelta(days=1)).isoformat()
        return _events(codes, operations, effect='LIMITED', day=effective, end=end, capacity=capacity)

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


def _simple_rule(body, title, parent, shares, *, expanded=False):
    if _PARTIAL_QUALIFIER.search(body) or (not expanded and set(shares) != {parent}):
        raise ValueError('Unresolved share or customer scope')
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
        if operations != ('PURCHASE',) or not clause['open']:
            raise ValueError('Complete operation-specific resumption is not stated')
        effect = 'OPEN'
    elif clause['open']:
        raise ValueError('The suspension contains an unrestricted operation')
    if set(shares) != {parent}:
        _verify_share_table(body, shares, clause['verb'], operations)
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


def _institution_only(body, title, parent, published_on, main_codes, source_days):
    operative = body.removeprefix(title)
    heading = _INVESTOR_HEADING.search(title)
    scope = _INVESTOR_SCOPE.search(operative)
    cancellation = _INVESTOR_LIMIT_REMOVAL.search(operative)
    if not (heading or scope or cancellation) or _PERSONAL_CLAUSE.search(title):
        return False
    heading = heading or _GENERAL_HEADING.search(title)
    if (not heading or _operations(title[:heading.start()])
            or re.search(r'(?:暂停|恢复)(?:及|和|并)(?:暂停|恢复)', title)):
        return False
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
        clause = _one(_SCOPED_GENERIC_CLAUSE if scope and not _INVESTOR_CLAUSE.search(operative)
                      else _INVESTOR_CLAUSE, operative)
        verb = clause['verb']
    _day(clause['day'])
    if (heading['verb'] and heading['verb'] != verb
            or _operations(heading['ops']) != _operations(clause['ops'])):
        return False
    _validate_dated_changes(operative, clause)
    remaining = operative[:clause.start()] + operative[clause.end():]
    return not _UNSCOPED_RULE.search(remaining) and all(
        _PERSONAL_UNCHANGED.fullmatch(sentence)
        or (sentence.endswith(('不受影响', '不受本公告影响', '正常办理'))
            and not re.search(r'暂停|恢复|限额|限制|除外', sentence))
        for sentence in re.split(r'[。;,]', remaining) if _PERSONAL_CLAUSE.search(sentence))


def parse_notice(text, *, title, parent, shares, published_on, parser_version=PARSER_VERSION):
    """Read exact share-level monitoring evidence from a catalog-bound notice body."""
    def result(disposition, reason, events=()):
        return dict(disposition=disposition, reason=reason, events=list(events))

    if (parser_version not in SUPPORTED_PARSER_VERSIONS
            or not isinstance(text, str) or len(text) > 200_000 or not isinstance(title, str) or not 0 < len(title) <= 2048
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
    expanded = parser_version == PARSER_VERSION
    if expanded:
        inclusion = r'申购\(含(转换转入(?:、|及|和)定期定额投资|定期定额投资(?:、|及|和)转换转入)\)'
        body, title = (re.sub(inclusion, r'申购、\1', value) for value in (body, title))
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
        if expanded and _institution_only(body, title, parent, published_on, main_code, source_days):
            return result('IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE')
        if main_code != [parent] or len(source_days) != 1 or _day(source_days[0]) != published_on:
            if not main_code and not source_days and '暂停' in title and title.endswith('业务的提示性公告'):
                events = _continuing_suspension(body, title, parent, shares, published_on)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')

        if expanded and _T_SHARE_CHANGE.search(title) and 'T' not in shares.values():
            if re.search(r'[ACDEFIY]类', title):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            operative = body.removeprefix(title)
            clause = _one(_T_DATED_RULE, operative)
            _validate_dated_changes(operative, clause)
            if not _UNSCOPED_RULE.search(operative[:clause.start()] + operative[clause.end():]):
                return result('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
            return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')

        if expanded and re.search(_AUDIENCE, title):
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
        if not expanded and re.search(r'机构(?:投资者|客户)', title):
            institution_heading = _INSTITUTIONAL_HEADING.search(title)
            institution_only = _one(_INSTITUTIONAL_CLAUSE, body)
            personal = _PERSONAL_MENTION.findall(body.removeprefix(title))
            _validate_dated_changes(body, institution_only)
            if (institution_heading and institution_heading[1] == institution_only[1]
                    and _operations(institution_heading[2]) == _operations(institution_only[2])
                    and all(clause.endswith('不受影响') for clause in personal)):
                return result('IRRELEVANT', 'INSTITUTION_ONLY')
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')

        verb = '暂停及恢复|暂停|恢复' if expanded else '暂停|恢复'
        ending = r'(?:业务)?(?:的)?公告' if expanded else '业务的公告'
        heading = re.search(rf'(?P<verb>{verb})大额(?P<ops>{_OPS}){ending}$', title)
        if heading:
            if expanded and (_operations(title[:heading.start()]) or re.search(r'[A-Z]类(?:基金)?份额', title)):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            events = _large_cap(body, heading, shares, published_on, expanded=expanded)
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events)
        events = _simple_rule(body, title, parent, shares, expanded=expanded)
        return result('PARSED', 'EXPLICIT_OPERATION_RULE', events)
    except (ValueError, ArithmeticError):
        return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
