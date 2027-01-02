"""Shared CNY notice interpretation for SOURCE04 V7 and monitor V9."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import re

from .. import fund_announcements as live
from ..adapters.purchase_constraints_reviewed import load_reviewed
from ..confirmed_funds import catalog
from ..contracts import canonical
from .contracts import COMBINED_AGGREGATION, NOTICE_V8, NOTICE_V11


def umbrella_shares(parent, text):
    '''Bind only printed CNY shares, or the full fund when it is named as a whole.'''
    from ..dividend_live_nav import catalog as dividend
    from ..gold_catalog import catalog as gold
    from ..purchase_monitor_scope import universe

    entry = universe().get(parent)
    if not entry or entry['pool'] not in ('GOLD', 'DIVIDEND'):
        return set()
    scope = gold() if entry['pool'] == 'GOLD' else dividend()
    identity = scope['parents'][parent]
    body = live.compact(text)
    codes = set(entry['shares'])
    named = {code for code in codes if live.compact(scope['shares'][code]['share_name']) in body}
    printed = codes.intersection(re.findall(r'(?<!\d)\d{6}(?!\d)', body))
    name = live.compact(identity.get('name') or identity['fund_name'])
    if name in body and not (printed or named):
        return codes
    return printed | named


def umbrella_identity(parent, text):
    '''Only a named target fund or its exact CNY code in the body can bind an umbrella.'''
    from ..eid_transport import UMBRELLA_MANAGERS
    if parent not in UMBRELLA_MANAGERS:
        return False
    data = catalog()
    body = live.compact(text)
    if parent not in data['parents']:
        return bool(umbrella_shares(parent, body))
    codes = [c for c in data['parents'][parent]['share_codes'] if data['shares'][c]['currency'] == 'CNY']
    index = '标普500' if data['shares'][parent]['target_index'] == 'SP500' else '(?:纳斯达克|纳指)100'
    name = UMBRELLA_MANAGERS[parent] + index + '(?:指数|交易型开放式指数证券投资基金联接|ETF联接)'
    return bool(re.search(r'(?<!\d)(?:' + '|'.join(codes) + r')(?!\d)', body) or re.search(name, body))


def _morgan_table(parent, body):
    """The agent line precedes the A row, the direct line follows it."""
    index, c_code = {'017641': ('标普500', '019305'), '019172': ('纳斯达克100', '019173')}[parent]
    table, separator, notes = body.partition('二、特别提示')
    if (not separator or '份额代码份额简称限制规则' not in table
            or '单个基金账户单个份额类别的单日申购(含定期定额投资及转换转入)金额累计不得超过限额' not in notes
            or '申购(含定期定额投资及转换转入,下同)' not in table):
        return None
    starts = {live._day(m) for m in re.finditer('自' + live.DATE + '起', body)}
    name = re.escape('摩根' + index + '指数(QDII)人民币')
    match = re.search(r'代销机构:限额([1-9]\d{0,11}(?:\.\d{1,4})?)元'
                      + parent + name + r'A直销机构:暂停申购\d{0,2}'
                      + c_code + name + r'C暂停申购(?=\d{6}|$)', table)
    if not match or len(starts) != 1 or table.count(parent) != 1 or table.count(c_code) != 1:
        return None
    day = starts.pop()
    return [_rule(parent, day, channel='MANAGER_OWN_DIRECT'),
            _rule(parent, day, match[1], True, 'OTHER'), _rule(c_code, day)]


def _holiday_only(body):
    # Remove only the explicit carry-forward disclaimer, never a new restriction.
    remaining = body.replace(
        '各基金如因其他原因已暂停申购、赎回、转换、定期定额投资、大额申购、大额转换转入业务或有其他交易状态限制的,'
        '本次恢复后仍受相关交易状态限制,具体业务办理以相关公告为准。', '')
    return (re.search('境外主要投资市场(?:休市|节假日)', remaining)
            and '将暂停申购、赎回、转换、定期定额投资业务' in remaining
            and re.search('于' + live.DATE + '恢复办理上述业务', remaining)
            and not re.search('大额|限额|金额限制|额度调整|另行通知|不得超过|取消限制|直销|代销', remaining))


def _umbrella_rules(parent, title, body, codes):
    if not umbrella_identity(parent, body.removeprefix(title)):
        return None
    if parent in ('017641', '019172') and '摩根基金管理(中国)有限公司' in body and '适用基金及限制规则' in body:
        return _morgan_table(parent, body)
    if '旗下部分基金' in body and _holiday_only(body):
        return []
    if ('节假日' in title and '节假日' in body and '境外' in body
            and re.search(r'下一(?:个)?开放日|不再另行公告|休市', body)
            and not re.search(r'大额|限额|金额限制|额度调整|另行通知', body)):
        return []
    if not re.search('旗下|部分基金|下列基金|以下基金', title + body):
        return None
    if re.search('大额|限额|金额限制|直销|代销|部分销售|机构投资者|美元|恢复|至20[0-9]{2}年', body):
        return None
    # A single common action must govern the entire list. A class-specific
    # or mixed-operation table needs explicit row bindings.
    starts = re.findall(r'自' + live.DATE + r'起,?(?:本公司)?暂停(?:办理|接受)?(?:旗下|以下|下列)', body)
    if (len(starts) == 1 and '暂停' in title and '申购' in body and re.search('定期定额|定投', body)
            and not re.search('[A-Z]类|仅限|除外|不含|不涉及|赎回业务暂停', body)):
        return [_rule(c, date(*map(int, starts[0])).isoformat()) for c in codes]
    return None


def _class_rules(parent, body, codes):
    """Bind amounts to operative clauses, never to the first number in a flattened table."""
    if parent not in body or re.search('另限额|取消限额|仅限机构|仅限个人|另有规定|至20[0-9]{2}年', body):
        return None
    days = {live._day(m) for m in re.finditer('自' + live.DATE + '起', body)}
    if len(days) != 1:
        return None
    day = days.pop()
    amount = r'([1-9]\d{0,11}(?:\.\d{1,4})?)'
    if parent == '539001' and '不同份额分别计算' in body:
        general = re.findall(r'人民币份额\(基金代码:539001\(A类\)、012752\(C类\)、023422\(D类\)\)'
                             r'投资者单日单个基金账户单笔或多笔累计高于' + amount + '元', body)
        direct = re.findall(r'建信基金直销渠道[^。;]{1,120}539001\(A类\)、012752\(C类\)\)'
                            r'[^。;]{1,80}申购、定投金额高于' + amount + '元', body)
        if len(general) == len(direct) == 1:
            return [_rule('023422', day, general[0])] + [
                _rule(c, day, value, channel=channel) for c in ('539001', '012752')
                for channel, value in [('MANAGER_OWN_DIRECT', direct[0]), ('OTHER', general[0])]]
    if parent in ('019736', '040046') and '代销' not in body:
        limits = set(re.findall(r'每一类基金份额单日每个基金账户的累计申购(?:及定期定额投资|\(含定期定额投资\))'
                                r'的金额应不超过' + amount + '元', body))
        if len(limits) == 1 and all(c in body for c in codes):
            value = limits.pop()
            return [_rule(c, day, value) for c in codes]
    if parent in ('017641', '019172') and not re.search('直销|代销', body):
        caps = re.findall(r'单个基金账户单个人民币份额类别的单日申购、定期定额投资及转换转入金额累计限额为'
                          + amount + r'元\(含\1元\)', body)
        if len(caps) == 1 and all(c in body for c in codes):
            return [_rule(c, day, caps[0]) for c in codes]
    if parent == '016452' and '各类基金份额的申请金额每类单独计算' in body:
        caps = re.findall('调整后本基金(A类、C类|I类)基金份额限额' + amount + '元', body)
        if not caps and '调整本基金I类基金份额' in body:
            caps = [('I类', value) for value in re.findall('调整后限额' + amount + '元', body)]
        if len(caps) == 1:
            classes, value = caps[0]
            members = ['021000'] if classes == 'I类' else ['016452', '016453']
            if all(c in body for c in members) and f'不超过{value}元(含{value}元)' in body:
                return [_rule(c, day, value) for c in members]
    if parent in ('007721', '018043') and all(c in body for c in codes):
        if ('A类基金份额、C类基金份额暂停申购' in body and 'D类基金份额仍按照' in body
                and '暂停申购起始日' in body):
            return [_rule(c, day) for c in codes if catalog()['shares'][c]['share_class'] in ('A', 'C')]
        caps = re.findall('单个基金账户单日累计申购单个基金份额的金额不得超过' + amount + r'元\(不含\1元\)', body)
        if len(caps) == 1 and '恢复办理本基金的申购(含定期定额投资)业务' in body:
            return [_rule(c, day, caps[0], False) for c in codes]
    if parent == '019524' and all(c in body for c in codes) and 'T类' not in body:
        caps = re.findall(r'限制单日单个基金账户单笔或累计超过' + amount +
                          r'元\(不含\1元\)的申购\(含定期定额投资\)申请\(A、C、I份额合并计算\)', body)
        if len(caps) == 1:
            return [_rule(c, day, caps[0], True, members=sorted(codes)) for c in codes]
    if parent in ('015299', '018064') and all(c in body for c in codes):
        caps = re.findall('金额各类别均应不超过人民币' + amount + '元', body)
        if (len(caps) == 1 and '直销电子交易平台的定期定额申购业务' in body
                and '直销柜台及代销机构仍暂停办理申购及定期定额申购业务' in body):
            return _online_rules(codes, day, caps[0])
    return None


def _online_rules(codes, day, amount):
    return [_rule(c, day, amount, channel='MANAGER_OWN_DIRECT',
                  notes={'purchase_channel': 'DIRECT_ONLINE', 'DIRECT_COUNTER': 'SUSPENDED',
                         'dca_status': 'SUSPENDED'}) for c in codes] + [
            _rule(c, day, channel='OTHER') for c in codes]


def _rules(parent, title, body, source, codes):
    # Exact normalized body binding also covers tables where extraction interleaves columns.
    digest = sha256(body.encode()).hexdigest()
    data = load_reviewed()
    for doc, meta in data['documents'].items():
        if digest != meta['text_sha256'] or parent != meta['parent']:
            continue
        rows = [r for r in data['facts'] if r['notes']['document_id'] == doc]
        if source != meta['source_date'] and not any(r['source_date'] == source for r in rows):
            return None
        if meta['kind'] == 'CALENDAR':
            return []
        if meta['kind'] == 'ONLINE':
            return _online_rules(codes, '2026-08-03', '100')
        if doc in ('1573957', '1573958'):
            return [_rule(c, '2026-09-02', '100', False) for c in codes]
        return [_rule(r['share_code'], r['effective_date'], r['limit'], r['threshold_inclusive'],
                      r['channel'], r['aggregation_codes'], r['notes']) for r in rows]

    if (not live.related_title(title) or any(live._day(m) != source for m in
            re.finditer('公告送出日期:?' + live.DATE, body))):
        return None
    main = set(re.findall(r'基金主代码:?(\d{6})(?!\d)', body))
    if main and main != {parent}:
        return None
    umbrella = _umbrella_rules(parent, title, body, codes)
    if umbrella is not None:
        return umbrella
    if parent == '019441' and '代销渠道' in body and '直销渠道' in body and '全渠道' not in body:
        matches = re.findall(r'(代销|直销)渠道单日单个基金账户单笔或多笔申购\(含定期定额投资\)'
                             r'累计金额限制(?:调整为|仍为)(\d+(?:\.\d+)?)元\(不含\2元\)'
                             r'\(A类、C类份额(不?)合并计算\)', body)
        starts = sorted(set(re.findall('自' + live.DATE + '起', body)))
        if (parent in body and len(starts) == 1 and len(matches) == 2 and 'A类份额和C类份额' in body
                and {m[0] for m in matches} == {'代销', '直销'} and not re.search('取消限额|另限额|暂停申购业务', body)):
            day = date(*map(int, starts[0])).isoformat()
            return [_rule(c, day, amount, False, 'OTHER' if ch == '代销' else 'MANAGER_OWN_DIRECT',
                          [c] if separate else sorted(codes))
                    for ch, amount, separate in matches for c in codes]
    return _class_rules(parent, body, codes)


def _rule(code, day, limit=None, inclusive=True, channel='ALL_CHANNELS', members=None, notes=None):
    return dict(share_code=code, channel=channel, effective_date=day, end_date=None,
                effective_date_basis='EXPLICIT_BODY_EFFECTIVE_DATE', notes=notes or {},
                status='LIMITED' if limit else 'SUSPENDED', limit=limit,
                scope='DAILY_SINGLE_ACCOUNT_AGGREGATE' if limit else 'SUBSCRIPTION_AND_DCA',
                limit_unit='CURRENCY_AMOUNT' if limit else None, aggregation_codes=members or [code],
                threshold_inclusive=inclusive if limit else None)


def announcement(parent, title, text, source, instance, digest, observed):
    def replay(version, original=text):
        return live.parse_announcement(parent, title=title, text=original, source_date=source,
            instance_id=instance, body_sha256=digest, observed_on=observed, parser_version=version)

    # The PDF's full heading can differ from the catalogue abbreviation.
    # Remove only an exact repeat of its opening heading after a page footer.
    body = live.compact(text)
    heading = re.match(r'关于大成纳斯达克100[^。]{1,130}?的公告(?=公告送出日期)', body)
    cleaned = text
    if parent == '000834' and heading:
        cleaned = re.sub(r'第[1-9]\d*页共[1-9]\d*页' + re.escape(heading[0]), '', body)
    result = replay(live.SCOPE_PARSER_V6, cleaned)
    shares = catalog()['shares']
    codes = [c for c in catalog()['parents'][parent]['share_codes'] if shares[c]['currency'] == 'CNY']
    try:
        rules = _rules(parent, live.compact(title), body, source, codes)
    except ValueError:
        rules = None
    previous = result['events']
    result['parser_version'] = live.CURRENT_PARSER_VERSION
    if rules is not None:
        if not rules:
            return dict(result, parse_status='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
        result.update(parse_status='PARSED', reason='EXPLICIT_CODE_CHANNEL_DATE_RULE', events=rules)
    old = (replay(live.SCOPE_PARSER_V6)['events'] if cleaned != text
           else [dict(event) for event in previous])
    if result['parse_status'] == 'PARSED':
        for version in live.SUPPORTED_PARSER_VERSIONS[:-2]:
            old.extend(replay(version)['events'])
    for event in result['events']:
        code = event['share_code']
        if result['parse_status'] == 'PARSED':
            event['supersedes'] = sorted({e['revision'] for e in old if e['share_code'] == code})
        if parent == '019524' and 'A、C、I、T类份额合并计算' in live.compact(text):
            event['notes'] = {'out_of_pool_aggregation_codes': ['032048'], 'share_class': 'T'}
        event.update(share_class=shares[code]['share_class'], currency='CNY', source_date=source,
                     source_url=live.DOCUMENT_URL_PREFIX + instance, body_sha256=digest,
                     parser_version=live.CURRENT_PARSER_VERSION)
        event.pop('revision', None)
        event['revision'] = sha256(canonical(event).encode()).hexdigest()
    return result


_AMOUNT = r'(?:[1-9]\d{0,2}(?:,\d{3}){1,4}|[1-9]\d{0,14}|0)(?:\.\d{1,4})?万?'
_SOUTHERN = '南方纳斯达克100指数发起式证券投资基金(QDII)'


def _yuan(value):
    number = Decimal(value.rstrip('万').replace(',', '')) * (10000 if value.endswith('万') else 1)
    if not 0 < number < 10**15:
        raise ValueError('Invalid notice amount')
    return format(number.normalize(), 'f')


class _UnsafeScope(ValueError):
    # Explicit contradictions must not fall through to a more permissive legacy parser.
    pass


_CLAUSE_END = re.compile(r'[。；;\n]')
_EXCLUDED = re.compile(
    r'不适用于?(?:本)?(?:基金)?(?:定期定额|定投|申购)'
    r'|(?:定期定额(?:投资)?|定投)(?:业务)?(?:不受(?:限制|影响)|不限制|正常办理)'
    r'|暂不开通(?:定期定额|定投)')
_COMBINED = re.compile(
    r'(?:各类|各|不同|全部)(?:类别)?基金份额[^。;]{0,12}合并计算'
    r'|[ACEITY]类[^。;]{0,20}合并计算'
    r'|合并计算[^。;,]{0,12}基金份额')


def _start(body):
    # Conversion may start later. It does not produce a purchase or DCA event.
    starts = {live._day(m) for m in re.finditer(
        r'(?:暂停|调整)?(?:大额)?(?:申购|定投|定期定额(?:投资)?)(?:业务)?起始日:?' + live.DATE, body)}
    # A conversion service can open before its large-transfer cap takes effect.
    opening, conversion = set(), set()
    for match in re.finditer('自' + live.DATE + '起', body):
        before = body[max(0, match.start() - 24):match.start()]
        after = body[match.end():match.end() + 48]
        action = re.match(
            r',?(?:本公司)?(?:本基金)?(?:将)?(暂停|调整|限制|开通)?(?:对)?(?:本基金)?(?:下属各类基金份额)?(?:的)?(?:大额)?转换转入',
            after,
        )
        end = _CLAUSE_END.search(body, match.end())
        clause = re.sub(
            r'与(?:本基金)?(?:的)?(?:大额)?申购(?:[、及和](?:大额)?(?:定投|定期定额投资))+(?:业务)?保持一致',
            '',
            body[match.end():end.start() if end else None],
        )
        if re.search('申购|定投|定期定额', clause):
            starts.add(live._day(match))
        elif action and action[1] == '开通':
            opening.add(live._day(match))
        elif action or re.search(r'转换转入(?:业务)?(?:的)?(?:起始日|开始时间)?[:为]?$', before):
            conversion.add(live._day(match))
        else:
            starts.add(live._day(match))
    if not starts:
        raise ValueError('No explicit purchase start')
    if (len(starts) != 1 or len(opening) > 1 or len(conversion) > 1
            or any(day < min(starts) for day in opening | conversion)
            or opening and conversion and min(opening) > min(conversion)):
        raise _UnsafeScope('Ambiguous purchase start')
    return starts.pop()


def _southern_caps(body, codes, day):
    if (not re.search(r'不含(?:本数|该金额|人民币|\d|以上|限额|[),。])', body)
            or '不涉及本基金' in body):
        return None
    if not re.search(r'(?:暂停|调整)?(?:大额)?(?:定投|定期定额(?:投资)?)(?:业务)?起始日'
                     r'|大额申购[、及和](?:大额)?(?:定投|定期定额投资)', body):
        raise _UnsafeScope('No operative DCA clause')
    amount = r'(?:为|:)?(?:人民币)?(' + _AMOUNT + r')元'
    separator = r'(?:\(不含[^)]{0,24}\))?[,;、]'
    multi = re.findall('调整后非个人投资者和本公司直销渠道以外个人投资者限额' + amount + separator
                       + '本公司直销渠道个人投资者限额' + amount, body)
    split = re.findall('调整后本基金A类、C类基金份额限额' + amount + separator
                       + 'I类基金份额限额' + amount, body)
    direct = '本基金此次调整仅针对本公司直销渠道个人投资者' in body
    if len(multi) + len(split) + direct != 1:
        return None
    if multi:
        return [_rule(c, day, _yuan(value), False, channel) for c in codes
                for channel, value in zip(('OTHER', 'MANAGER_OWN_DIRECT'), multi[0])]
    if split:
        ac_limit, i_limit = map(_yuan, split[0])
        return [_rule(c, day, i_limit if kind == 'I' else ac_limit, False) for c, kind in codes.items()]
    caps = re.findall(r'调整后(?:本公司直销渠道个人投资者|本基金)?限额' + amount, body)
    if not caps:
        caps = re.findall(r'(?:超过|高于|达到|限额为)(?:人民币)?(' + _AMOUNT + r')元\(不含', body)
    if len(set(caps)) == 1:
        return [_rule(c, day, _yuan(caps[0]), False, 'MANAGER_OWN_DIRECT') for c in codes]


def _v11_rules(parent, title, body, source, codes):
    if parent not in ('016452', '017641', '019172') or '申购' not in title:
        return None
    if re.search('更正|补充公告|取消限额|另限额|至20[0-9]{2}年', title + body):
        return None
    if any(live._day(m) != source for m in re.finditer('公告送出日期:?' + live.DATE, body)):
        return None
    if parent == '016452' and re.fullmatch(
            '关于' + re.escape(_SOUTHERN) + r'20[0-9]{2}年境外主要市场节假日申购赎回安排的公告', title):
        footer = re.search('南方基金管理股份有限公司' + live.DATE + r'(?:第\d+页共\d+页)?$', body)
        if (title in body and footer and live._day(footer) == source
                and not re.search('大额|限额|限制|额度|金额|渠道|直销|代销|不得超过', body)):
            return []
        return None
    if parent not in body or any(c != parent for c in re.findall(r'基金主代码:?(\d{6})', body)):
        return None
    if _EXCLUDED.search(body) or _COMBINED.search(body):
        raise _UnsafeScope('Excluded operation or combined share classes')
    day = _start(body)
    if day < source:
        return None
    if parent == '016452':
        if _SOUTHERN not in title or '调整' not in title:
            return None
        return _southern_caps(body.removeprefix(title), codes, day)
    direct = '直销渠道' in title
    if ('摩根' not in title or direct != ('直销渠道' in body.removeprefix(title))
            or '代销渠道' in title or not direct and re.search('直销机构|代销机构', body)
            or not all(c in body for c in codes)):
        return None
    caps = re.findall(r'单个基金账户(?:通过直销渠道)?单个人民币份额类别的单日申购、定期定额投资及转换转入'
                      r'金额累计限额为(' + _AMOUNT + r')元\(含(' + _AMOUNT + r')元\)', body)
    if len(caps) == 1 and _yuan(caps[0][0]) == _yuan(caps[0][1]):
        channel = 'MANAGER_OWN_DIRECT' if direct else 'ALL_CHANNELS'
        return [_rule(c, day, _yuan(caps[0][0]), True, channel) for c in codes]


def monitor(parent, shares, title, text, published, parser_version=None):
    from .parser import parse_notice
    data = catalog()
    if parent in data['parents']:
        expected = {c: data['shares'][c]['share_class'] for c in data['parents'][parent]['share_codes']
                    if data['shares'][c]['currency'] == 'CNY'}
        if shares == expected:
            try:
                reviewed = live._year_end_scope(parent, data['parents'][parent]['detail']['fields']['sp_fundName'],
                                                 live.compact(title), live.compact(text), published, None, shares)
            except ValueError:
                return dict(disposition='PENDING', reason='UNSUPPORTED_OR_AMBIGUOUS_NOTICE', events=[])
            if reviewed is not None:
                reason, rules = reviewed
                if reason:
                    return dict(disposition='IRRELEVANT', reason=reason, events=[])
                return dict(disposition='PARSED', reason='EXPLICIT_CODE_CHANNEL_DATE_RULE',
                            events=[event for rule in rules for event in _monitor_rows(rule)])
            if parser_version == NOTICE_V11:
                try:
                    rules = _v11_rules(parent, live.compact(title), live.compact(text), published, shares)
                except _UnsafeScope:
                    return dict(disposition='PENDING', reason='UNSUPPORTED_OR_AMBIGUOUS_NOTICE', events=[])
                except ValueError:
                    rules = None
                if rules == []:
                    return dict(disposition='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
                if rules:
                    return dict(disposition='PARSED', reason='EXPLICIT_CODE_CHANNEL_DATE_RULE',
                                events=[event for rule in rules for event in _monitor_rows(rule)])
            parsed = announcement(parent, title, text, published, '1', '0' * 64, date.fromisoformat(published))
            if parsed['parse_status'] == 'PARSED':
                events = []
                for row in parsed['events']:
                    events.extend(_monitor_rows(row))
                return dict(disposition='PARSED', reason=parsed['reason'], events=events)
            if parsed['parse_status'] == 'IRRELEVANT' and parsed['reason'] == 'FOREIGN_HOLIDAY_CALENDAR_ONLY':
                return dict(disposition='IRRELEVANT', reason=parsed['reason'], events=[])
    return parse_notice(text, title=title, parent=parent, shares=shares,
                        published_on=published, parser_version=NOTICE_V8)


def _monitor_rows(row):
    channel = 'ALL' if row['channel'] == 'ALL_CHANNELS' else row['channel']
    notes = row.get('notes', {})
    online = notes.get('purchase_channel') == 'DIRECT_ONLINE'
    if online:
        channels = ('DIRECT_ONLINE', 'DIRECT_COUNTER')
    elif notes.get('direct_channels') and channel == 'ALL':
        channels = (*notes['direct_channels'], 'OTHER')
    else:
        channels = (channel,)
    operations = ('PURCHASE',) if row['scope'] == 'SUBSCRIPTION_ONLY' else ('PURCHASE', 'DCA')
    for op in operations:
        # Both manager routes suspend DCA. Emit their common rule under the
        # execution channel that plans can actually select.
        scopes = channels
        if op == 'DCA' and 'DIRECT_ONLINE' in channels:
            scopes = ('MANAGER_OWN_DIRECT',) + tuple(c for c in channels if c == 'OTHER')
        for scope in scopes:
            blocked = online and (op == 'DCA' or scope == 'DIRECT_COUNTER')
            limit = None if blocked else row['limit']
            event = dict(share_code=row['share_code'], operation=op, customer='ALL', channel=scope,
                         effect='SUSPENDED' if blocked else row['status'], effective_date=row['effective_date'],
                         end_date=row['end_date'], previous_effective_date=None, limit=limit,
                         inclusive=row['threshold_inclusive'] if limit else None,
                         aggregation='DAILY_ACCOUNT_SHARE' if limit else None)
            if limit and len(row['aggregation_codes']) > 1:
                event.update(aggregation=COMBINED_AGGREGATION, aggregation_codes=sorted(row['aggregation_codes']))
            if notes.get('out_of_pool_aggregation_codes'):
                event['notes'] = notes
            yield event
