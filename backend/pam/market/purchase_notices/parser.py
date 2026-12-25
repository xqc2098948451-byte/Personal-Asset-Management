import re
import unicodedata
from collections.abc import Mapping
from datetime import date

from .calendars import CALENDARS
from .caps import _adjust_cap, _large_cap
from .combined import _combined_cap
from .common import (
    _compact, _day, _matching_heading, _normalized_heading, _one, _operations, _validate_dated_changes,
    _verified_fund_codes, _verify_alternate_identity, _without_repeated_page_headings, relevant_title,
)
from .contracts import NOTICE_V6_1, NOTICE_V6_2, NOTICE_V7, NOTICE_V8, NOTICE_V9, NOTICE_V10, NOTICE_V11, PARSER_VERSION, REPLAY_PARSER_VERSIONS, VERSION_LEVEL
from .holidays import _bosera_holiday_only
from .operations import _simple_rule, _v6_rmb_resumption
from .patterns import (
    _AUDIENCE, _CODE, _COMBINED_HEADING, _CONTINUING_HISTORY, _DAY, _DIVIDEND_ACTION, _DIVIDEND_OPS,
    _LARGE_OPS, _NOTICE_END, _OP, _OPS, _PARTIAL_QUALIFIER, _PUBLICATION_FOOTER, _PUBLICATION_LABEL,
    _SCOPED_RULE, _SCOPE_WORDS, _SHORT_SHARE_SCOPE, _UNSCOPED_RULE, _V6_RMB_RESUME,
)
from .scope import (
    _UnresolvedScope, _institution_only, _resolve_scope, _scope_values, _untracked_share_only,
    _v6_outside_scope,
)
from .suspensions import _continuing_suspension, _dividend_suspension, _updated_continuing_suspension
from .v62 import parse_extension
from .v8 import parse_v8

_FEE_ONLY_HEADING = re.compile(rf'{_OP}(?:费率|费用)(?:优惠|折扣)(?:活动)?(?:的)?公告$')
_INSTITUTIONAL_HEADING = re.compile(rf'(暂停|恢复)(?:接受|办理)?机构(?:投资者|客户)的?(?:大额)?({_OPS})业务的公告$')
_INSTITUTIONAL_CLAUSE = re.compile(rf'{_DAY}起,?(暂停|恢复)(?:接受|办理)机构(?:投资者|客户)的?(?:大额)?({_OPS})业务(?=[,。])')
_PERSONAL_MENTION = re.compile(r'(?:个人投资者|个人客户|自然人)[^。;]{0,80}')
_T_SHARE = r'T类(?:基金)?份额+'
_T_ACTION = r'(?:暂停|恢复|调整)'
_T_SHARE_CHANGE = re.compile(rf'{_T_SHARE}{_T_ACTION}(?:大额)?申购')
_T_DATED_RULE = re.compile(
    rf'{_DAY}起,?(?:本基金的?)?(?:{_T_SHARE}{_T_ACTION}(?:接受|办理)?|'
    rf'{_T_ACTION}(?:接受|办理)?(?:本基金的?)?{_T_SHARE}的?)(?:大额)?{_OPS}(?:业务)?(?=[。;,]|$)'
)
_DIVIDEND_HEADING = re.compile(rf'(?:分红|收益分配){_DIVIDEND_ACTION}(?P<ops>{_DIVIDEND_OPS})(?:业务)?(?:的)?公告$')
_ADJUST_HEADING = re.compile(rf'调整(?P<ops>{_LARGE_OPS})(?:业务)?(?:的)?(?:金额)?上限(?:的)?公告$')
_REMINDER_HEADING = re.compile(rf'(?:继续)?暂停(?P<ops>{_OPS})业务的提示性公告$')
_V6_RMB_HEADING = re.compile(_V6_RMB_RESUME + _NOTICE_END)
_V6_ADJUST_HEADING = re.compile(rf'调整(?P<ops>大额{_OPS})业务的公告$')


def parse_notice(text, *, title, parent, shares, published_on, parser_version=PARSER_VERSION):
    """Read exact share-level monitoring evidence from a catalog-bound notice body."""
    def result(disposition, reason, events=()):
        return dict(disposition=disposition, reason=reason, events=list(events))

    if (parser_version not in REPLAY_PARSER_VERSIONS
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

    if parser_version in (NOTICE_V10, NOTICE_V11):
        from .v10 import monitor
        return monitor(parent, shares, title, text, published_on, parser_version)
    if parser_version == NOTICE_V9:
        from .us_equity import monitor
        return monitor(parent, shares, title, text, published_on)
    body, title = _compact(text), _compact(title)
    level = VERSION_LEVEL[parser_version]
    expanded = level >= 2
    v6 = level >= 6
    v8 = parser_version == NOTICE_V8
    original_body, original_title = body, title
    if v6 and '\f' in text:
        body = _without_repeated_page_headings(text, title)
    updated = level >= 5
    resolved_scope = level >= 4
    extended = level >= 3
    if extended:
        body, title = (value.replace('定期定额申购', '定期定额投资') for value in (body, title))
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
        calendar = (CALENDARS.get((parent, _normalized_heading(title)))
                    if parser_version in (NOTICE_V6_1, NOTICE_V6_2, NOTICE_V8) else None)
        if calendar:
            if _bosera_holiday_only(text, body, title, shares, published_on, calendar):
                return result('IRRELEVANT', 'FOREIGN_HOLIDAY_CALENDAR_ONLY')
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
        if v8:
            extension = parse_v8(text, original_body, original_title, parent, shares, published_on)
            if extension is not None:
                return result(*extension)
        if parser_version in (NOTICE_V6_2, NOTICE_V8):
            extension = parse_extension(text, original_body, original_title, parent, shares, published_on, v8=v8)
            if extension is not None:
                return result(*extension)
        main_code = re.findall(rf'基金主代码:?(?P<code>{_CODE})(?![0-9])', body)
        source_days = re.findall(rf'公告送出日期:?({_DAY})', body)
        if expanded and not updated and _institution_only(body, title, parent, published_on, main_code, source_days,
                                                          resolved_scope=resolved_scope):
            return result('IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE')
        verified = main_code == [parent] and len(source_days) == 1 and _day(source_days[0]) == published_on
        heading_text = title
        if extended and (not verified or len(re.findall(_PUBLICATION_LABEL, body)) != 1):
            heading_text = _verify_alternate_identity(text, body, title, parent, published_on)
            verified = heading_text is not None
        if updated and verified:
            footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
            if not _verified_fund_codes(body, parent) or footer and _day(footer['day']) != published_on:
                return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
            v6_heading = _matching_heading(body, title) if v6 else None
            if parser_version == NOTICE_V7 and v6_heading and _COMBINED_HEADING.search(v6_heading) and '合并计算' in body:
                return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP',
                              _combined_cap(text, v6_heading, shares, published_on))
            if v6_heading and (outside := _v6_outside_scope(body, v6_heading, shares)):
                return result('IRRELEVANT', outside)
            if v6_heading:
                heading_text = v6_heading
            if _institution_only(body, heading_text, parent, published_on, main_code, source_days,
                                 resolved_scope=True, updated=True):
                return result('IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE')
            if _untracked_share_only(body, heading_text, shares):
                return result('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
            reminder = _REMINDER_HEADING.search(title)
            if reminder and not v6_heading:
                if _SCOPE_WORDS.search(body) or _PARTIAL_QUALIFIER.search(body):
                    return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
                if _operations(title[:reminder.start()]):
                    return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
                events = _updated_continuing_suspension(body, heading_text, reminder, parent, shares, published_on)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
        if (resolved_scope and not updated and verified and '暂停' in title and title.endswith('业务的提示性公告')
                and _CONTINUING_HISTORY.search(body)):
            if _SCOPE_WORDS.search(body):
                return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
            events = _continuing_suspension(body, title, parent, shares, published_on, resolved_scope=True)
            return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
        if not verified:
            has_publication_label = extended and re.search(_PUBLICATION_LABEL, body)
            if (not updated and not main_code and not source_days and not has_publication_label
                    and '暂停' in title and title.endswith('业务的提示性公告')):
                if resolved_scope and _SCOPE_WORDS.search(body):
                    return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
                events = _continuing_suspension(body, title, parent, shares, published_on, resolved_scope=resolved_scope)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')

        if expanded and not updated and _T_SHARE_CHANGE.search(title) and 'T' not in shares.values():
            if re.search(r'[ACDEFIY]类', title):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            operative = body.removeprefix(title)
            clause = _one(_T_DATED_RULE, operative)
            _validate_dated_changes(operative, clause)
            if not _UNSCOPED_RULE.search(operative[:clause.start()] + operative[clause.end():]):
                return result('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
            return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')

        if expanded and not resolved_scope and re.search(_AUDIENCE, title):
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
        if extended and _SHORT_SHARE_SCOPE.search(title):
            return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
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

        dividend = _DIVIDEND_HEADING.search(title) if extended else None
        if dividend:
            if _operations(title[:dividend.start()]) or re.search(r'[A-Z]类(?:基金)?份额', title):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            matching = _matching_heading(body, title)
            if not matching:
                return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
            if resolved_scope and _SCOPE_WORDS.search(body[len(matching):]):
                return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
            events = _dividend_suspension(body[len(matching):], dividend, parent, shares)
            return result('PARSED', 'EXPLICIT_DIVIDEND_SUSPENSION', events)

        personal_resume = False
        if resolved_scope:
            if updated:
                personal_resume = any(match['verb'] == '恢复' and _scope_values(match)[0] == 'PERSONAL'
                                      and re.search(r'恢复(?:接受|办理)', match[0])
                                      for match in _SCOPED_RULE.finditer(body.removeprefix(heading_text)))
            body, heading_text, customer, channel = _resolve_scope(body, heading_text)
            title = heading_text
        if v6 and v6_heading and (reminder := _REMINDER_HEADING.search(title)):
            if _PARTIAL_QUALIFIER.search(body) or _operations(title[:reminder.start()]):
                return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
            events = _updated_continuing_suspension(body, title, reminder, parent, shares, published_on, v6=True)
            return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION',
                          [dict(event, customer=customer, channel=channel) for event in events])
        if v6 and v6_heading and (rmb_resume := _V6_RMB_HEADING.search(title)):
            events = _v6_rmb_resumption(body, title, rmb_resume, shares)
            return result('PARSED', 'EXPLICIT_OPERATION_RULE',
                          [dict(event, customer=customer, channel=channel) for event in events])
        adjustment = (_ADJUST_HEADING.search(title) if updated else None)
        if v6 and v6_heading and (short_adjustment := _V6_ADJUST_HEADING.search(title)):
            adjustment = short_adjustment
        if adjustment:
            events = _adjust_cap(body, title, adjustment, shares, v6=v6 and bool(v6_heading))
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP',
                          [dict(event, customer=customer, channel=channel) for event in events])

        verb = '暂停及恢复|暂停|恢复' if expanded else '暂停|恢复'
        ending = r'(?:业务)?(?:的)?公告' if expanded else '业务的公告'
        heading = re.search(rf'(?P<verb>{verb})大额(?P<ops>{_OPS}){ending}$', title)
        if heading:
            if expanded and (_operations(title[:heading.start()]) or re.search(r'[A-Z]类(?:基金)?份额', title)):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            events = _large_cap(body, heading, shares, published_on, expanded=expanded, extended=extended, updated=updated)
            if resolved_scope:
                events = [dict(event, customer=customer, channel=channel) for event in events]
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events)
        events = _simple_rule(body, heading_text, parent, shares, expanded=expanded, extended=extended,
                              updated=updated, personal_resume=personal_resume)
        if resolved_scope:
            events = [dict(event, customer=customer, channel=channel) for event in events]
        return result('PARSED', 'EXPLICIT_OPERATION_RULE', events)
    except _UnresolvedScope:
        return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
    except (ValueError, ArithmeticError):
        return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
