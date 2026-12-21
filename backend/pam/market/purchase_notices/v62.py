"""Extra PDF layouts for V6.2 only. Fail closed on conflicting evidence."""
import re
import unicodedata
from datetime import date, timedelta

from .common import _day, _events, _one, _operations, _verified_fund_codes
from .patterns import _ALL_INVESTORS, _DAY, _PUBLICATION_DAY, _PUBLICATION_FOOTER, _PUBLICATION_LABEL
from .v62_caps import cap_events
from .v62_gold import gold_events
from .v62_tables import ALL, check, same_day, share_row

_CN = '〇一二三四五六七八九'
_CN_DATE = r'二[〇○零一二三四五六七八九]{3}年[一二三四五六七八九十]{1,3}月[一二三四五六七八九十]{1,3}日'
_SIGNATURE = re.compile(rf'有限公司({_PUBLICATION_DAY}|{_CN_DATE})(?:[。.]|[0-9]{{1,2}}|-?[0-9]{{1,2}}-)?$')
_INSTITUTION = r'机构投资者|机构客户|非个人投资者'
_SCOPE = re.compile(rf'(?P<action>暂停及恢复|暂停|恢复|取消|限制)(?:接受|办理)?[^。;]{{0,100}}?'
                    rf'(?P<who>{_INSTITUTION})的?(?:大额)?申购[^。;]{{0,60}}公告$')


def _stamp(value):
    if value[0].isdigit():
        return _day(value)
    year, month, day = re.findall('[^年月日]+', value.replace('○', '〇').replace('零', '〇'))

    def number(part):
        if '十' not in part:
            return _CN.index(part)
        tens, units = part.split('十')
        return 10 * _CN.index(tens or '一') + _CN.index(units or '〇')

    return date(int(''.join(str(_CN.index(c)) for c in year)), number(month), number(day)).isoformat()


def _identity(text, body, title, parent, shares, published, *, v8=False):
    labels = re.findall(rf'{_PUBLICATION_LABEL}:?({_PUBLICATION_DAY})', body)
    check(len(labels) == len(re.findall(_PUBLICATION_LABEL, body)) <= 1)
    days = [_stamp(value) for value in labels]
    signature = _SIGNATURE.search(body)
    check(len(re.findall(rf'有限公司(?:{_PUBLICATION_DAY}|{_CN_DATE})', body)) == int(bool(signature)))
    if signature:
        days.append(_stamp(signature[1]))
    footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
    if footer:
        days.append(_day(footer[1]))
    header = re.match(rf'。?({_DAY})1[.、]?公告基本信息', body)
    if header:
        days.append(_day(header[1]))
    check(days and len(set(days)) == 1)
    if days[0] != published:
        # The signed E Fund suspension may take effect on the following Monday.
        check(title.startswith('易方达') and '暂停' in title and labels and signature
              and '易方达基金管理有限公司' + signature[1] in body
              and '基金管理人名称易方达基金管理有限公司' in body
              and date.fromisoformat(days[0]) - date.fromisoformat(published) == timedelta(days=1)
              and parent in ('009051', '020602', '024564', '161116')
              and ('机构客户' in title or parent == '161116' and 'A类人民币份额暂停' in title))
        effective = _day(_one(rf'决定自({_DAY})起暂停', body)[1])
        stamp = date.fromisoformat(days[0])
        monday = stamp + timedelta(days=2)
        check(effective == _day(_one(rf'暂停(?:大额)?申购起始日({_DAY})', body)[1])
              and (effective == days[0] or stamp.weekday() == 5 and effective == monday.isoformat()))
    # Currency-specific subsidiary codes must not be mistaken for a second parent.
    if v8 and parent == '040046' and '华安纳斯达克100' in title:
        from .huaan import CNY, subsidiary_codes
        check(shares == CNY)
        body = subsidiary_codes(body)
    if v8 and parent == '022342':
        pair = '(A类基金代码:022342,C类基金代码:022343)'
        check(shares == {'022342': 'A', '022343': 'C'} and body.count(pair) <= 1)
        body = body.replace(pair, '')
    if v8 and parent == '164701' and '场内最低' in title and '基金份额代码' in body:
        check(body.count('基金份额代码') == 1 and not re.search('基金主?代码', body))
        body = body.replace('基金份额代码:164701,', '基金代码:164701,')
    if parent == '161116' and title.startswith('易方达黄金主题'):
        check(not re.search('C类|美元', title))
        check(shares == {'161116': 'A', '007976': 'C'})
        for kind, code in (('A类人民币', parent), ('C类人民币', '007976'),
                           ('A类美元', '007977'), ('C类美元', '007978')):
            body, matches = re.subn(rf'{kind}份额(?:\(基金代码:{code}\)|基金代码为{code}(?!\d))', '', body)
            check(matches <= 1)
    if parent == '008701' and title.startswith('华夏黄金'):
        check(shares == {'008701': 'A', '008702': 'C'}
              and 'A类基金份额代码:008701,C类基金份额代码:008702,' in body
              and body.count('基金份额代码') == 2 and not re.search('基金主?代码', body))
    else:
        check(_verified_fund_codes(body.replace('单独设置基金代码,', ''), parent))


def _institution(body, title):
    body = body.replace('公告的基本信息', '公告基本信息')
    heading = _SCOPE.search(title)
    neutral = re.search(r'(?:限制|恢复)大额申购、定投和转换转入业务的公告$', title)
    if not heading and not (neutral and '非个人投资者' in body):
        return False
    who = heading['who'] if heading else '非个人投资者'
    action = heading['action'] if heading else ('恢复' if '恢复' in title else '限制')
    check(not re.search(r'(?<!非)个人|自然人|同时|并非|除外', title))
    if '公告基本信息' not in body:
        # Existing short-form grammar handles simple announcements without tables.
        if not re.search(r'[ACEIT]类|取消', title):
            return False
        clause = _one(rf'自({_DAY})起,?(?:本基金)?{action}(?:接受|办理)?(?:本基金)?'
                      rf'(?:[ACEIT]类(?:基金)?(?:份额)?[、和及]?)*{who}的?(?:大额)?申购'
                      r'(?:、转换转入)?(?:及定期定额投资)?业务(?:的限制)?。', body)
        _day(clause[1])
        check(re.findall('[ACEIT]类', title) == re.findall('[ACEIT]类', clause[0])
              and _operations(title) == _operations(clause[0])
              and not re.search('申购|定投|转换转入|定期定额|暂停|恢复|上限|限额|限制|个人|仅适用', body.replace(clause[0], '')))
        return True

    body = body.replace('本基金T类份额仅面向基金投资顾问业务的个人投资者。', '')
    body = body.replace('非直销渠道的个人投资者及直销渠道(如有)投资者关于本基金C类基金份额的申购、定期定额投资业务不受限制,'
                        '本基金A类基金份额的申购、定期定额投资业务不受限制,本基金A类基金份额、C类基金份额的赎回等业务正常办理。', '')
    notes = body.split('其他需要提示的事项')[-1]
    if '易方达' in title:
        notes = body.partition('注:')[2]
    check(body.count('其他需要提示的事项') == 1)
    check(notes and who in notes and not re.search(r'并非|并不(?!预示|构成)|另有|另设|另将|同时暂停|同时恢复|自然人|'
                                                  r'仅限|仅针对|适用于|除外|个人客户|(?<!非)个人投资者', notes))
    check(not re.search(r'(?<!非)个人投资者|个人客户|自然人', body))
    check(set(re.findall(_INSTITUTION, notes)) == {who})
    table = body[:body.index(notes)]
    changes = list(re.finditer(rf'({_DAY})起(?!始)([^。;]{{1,350}})', notes))
    check(changes and len(changes) <= 2)
    for change in changes:
        clause = change[2]
        check(who in clause and '申购' in clause and re.search(r'暂停|恢复|取消|调整为|上限设置为', clause))
    operative = changes[0] if action in ('暂停', '限制', '暂停及恢复') else changes[-1]
    start = _day(operative[1])
    check(all(_day(m[1]) < _day(n[1]) for m, n in zip(changes, changes[1:])))
    check(re.search('恢复|取消' if action in ('恢复', '取消') else '暂停|调整为|上限设置为', operative[2]))
    kinds = set(re.findall('[ACEIT]类', title))
    if kinds:
        check(kinds == set(re.findall('[ACEIT]类', operative[2])))
    check(re.search('恢复' if action in ('恢复', '取消') else '暂停|限制', table))
    same_day(table.partition('公告基本信息')[2], start)
    check(not re.search(r'同时|所有投资者|全体投资者|本次.{0,12}适用|另行限制|另行调整', notes))
    # Reject any additional operative sentence lacking the advertised audience.
    for sentence in re.split('[。;]', notes):
        if who in sentence or not re.search('申购|转换转入|定投|定期定额|限额|上限|限制|暂停|恢复', sentence):
            continue
        if re.search(r'恢复办理.{0,70}另行公告|在本基金限制大额.{0,40}其他业务照常办理|'
                     r'本基金所有基金份额申购等业务金额均不设上限|'
                     r'投资者在基金合同约定之外|^如单日单个基金账1?户|^超过|'
                     r'本基金恢复办理大额.{0,40}另行公告', sentence):
            continue
        raise ValueError('Additional scope')
    return True


def parse_extension(text, body, title, parent, shares, published, *, v8=False):
    """Return a disposition tuple, or None to continue with the V6 grammar."""
    title = title.replace('T类份额类份额开放', 'T类份额开放')
    body = body.replace('T类份额类份额开放', 'T类份额开放')
    # Only locally summed amounts with explicit independent classes can proceed.
    combined = re.sub('A类或C类基金份额的合计申请金额各类别均|集合计划', '', body)
    if re.search('机构投资者|非个人投资者', body):
        # Summing transactions is not the same as pooling share classes.
        if '每类单独计算' in body:
            combined = combined.replace('申购、定投和转换转入的申请金额合并计算,', '')
        if '不同份额的申请将单独计算限额' in body:
            combined = re.sub(r'及转换转入本基金(?:该类基金份额)?合计超过', '', combined)
        combined = combined.replace('机构投资者单日单个基金账户申购(含转换转入、定期定额和不定额投资)合计不得超过', '')
        combined = re.sub('本基金[AC]类1?基金份额的合计金额超过', '', combined)
    check(not re.search('合并计算|合计|合并计入|合并累计|共同限额', combined))
    if body.startswith('广发基金管理有限公司' + title):
        body = body.removeprefix('广发基金管理有限公司')
    if parent == '021707' and '恢复大额申购' in title:
        title = title.replace('转换转入、定期定额投资', '转换转入及定期定额投资')
        body = body.replace('转换转入、定期定额投资', '转换转入及定期定额投资')
    if not body.startswith(title):
        return None
    body = body.removeprefix(title).removeprefix(title)
    body = re.sub(r'第[0-9]+页,?共[0-9]+页(?:' + re.escape(title) + ')?', '', body)
    try:
        _identity(text, body, title, parent, shares, published, v8=v8)
    except ValueError:
        return 'PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED'
    # V6 reconciles the heading and operative audience. IPO eligibility lists
    # can also mention both groups without changing the scope of an opening.
    if re.search(_ALL_INVESTORS, title) or (re.search('暂停|恢复|取消|限制', title) and re.search(_ALL_INVESTORS, body)):
        return None
    check(not re.search(r'直销渠道除外|并非|新增限额|另设|另有金额|同时(?:暂停|恢复|调整|适用)|'
                        r'另将|仅对[AC]类份额|仅适用于?[AC]类(?!美元)|不同渠道|各销售渠道限额|'
                        r'另行限制|另行暂停|暂不恢复|申购限额为|仍限额', body))
    scope = re.search(r'本次限额(?:和恢复)?相关业务安排仅涉及(A类、C类(?:和I类|、I类及Y类))份额,T类份额暂不涉及。', body)
    if scope:
        check(set(re.findall('[ACIY]', scope[1])) == set(shares.values()) and re.search(_INSTITUTION, body))
        body = body.replace(scope[0], '', 1)
    check(not re.search(r'仅涉及|仅限(?:直销|代销|部分)|(?<!最低)限额(?:为|是|:)?(?:人民币)?[0-9]|'
                        rf'自{_DAY}起,?(?:暂停|恢复)(?:办理)?(?:定投|转换转入)', body))
    if _institution(body, title):
        return 'IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    if re.search(r'参加部分销售机构申购及/或定期定额投资申购费率优惠活动的公告$', title):
        check('申购费率优惠活动' in body and not re.search('暂停|恢复|取消|限额|上限|大额|限购|不得超过|仅限|仅适用于(?:机构|个人)|限制申购', body))
        return 'IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE'
    if re.search(r'(?:开放(?:日常)?|关于开放[^。]{1,100}日常)申购[、(]?赎回', title):
        return _opening(body, title, shares, published)
    caps = cap_events(body, title, parent, shares, published)
    if caps:
        return caps
    return gold_events(body, title, parent, shares, published)


def _opening(body, title, shares, published):
    check(re.search(r'申购[、(]?赎回[、及](?:基金)?转换[、和及](?:定投|定期定额投资)\)?业务的?公告$', title))
    check(not re.search(r'大额|暂停|恢复|限额|机构|个人|仅限|调整', title))
    check(not re.search(r'(?<!公告)暂停(?:办理|接受|大额|本基金)|(?:起|同时|另行|决定)暂停|'
                        r'仅(?:对|向|针对|适用于)|上限(?:为|调整)|不得超过|单日.{0,30}不超过|'
                        r'限额[为:0-9]|[A-Z]类(?:基金)?份额(?:暂停|暂不|不开放)', body.replace('最低限额', '最低额')
                        .replace('本公告仅对', '').replace('仅对A类基金份额收取申购费用', '')
                        .replace('目前仅对个人投资者开通', '')))
    rows = _one(rf'申购起始日({_DAY})赎回起始日({_DAY})转换转入起始日({_DAY})转换转出起始日({_DAY})'
                rf'(?:定期定额投资|定投)起(?:始日)?({_DAY})(?:始日)?', body)
    day = same_day(rows[0], count=5)
    check(day >= published and body.count('申购起始日') == 1)
    for announced in re.findall(rf'({_DAY})起(?:开始办理|开放|开通|在销售机构开始办理)', body):
        check(_day(announced) == day)
    check(not re.search(r'暂停申购(?!、赎回|、暂停赎回的有关规定|的情形时)|恢复申购|(?:仅限|仅面向)(?:机构|个人)投资者|'
                        r'仅(?:限|面向|向)[A-Z]类|本基金.{0,8}不开放申购|暂停定投', body))
    if 'T类份额开放' in title:
        check('T' not in shares.values() and not re.search('[ACEIY]类|[ACEIY]、', title))
        cell = _one(r'基金简称[^。:]{1,80}T下属分级基金的交易代码([0-9]{6})该分级基金是否开放申购、(-+)是赎回', body)
        check(cell[1] not in shares and len(cell[2]) == len(shares))
        same_day(_one(rf'本基金T类基金份额自{_DAY}起开放日常申购', body)[0], day)
        return 'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE'
    if 'Y类份额开放' in title:
        check(not re.search('[ACEIT]类|[ACEIT]、', title))
        codes = share_row(body, shares, '开放', 'ACY', '--是')
        same_day(_one(rf'自{_DAY}起开放本基金Y类基金份额', body)[0], day)
        if not codes:
            return 'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE'
    else:
        check(not re.search('[A-Z]类|[A-Z]份额', title))
        codes = share_row(body.replace('1该分级基金是否开放', '该分级基金是否开放'), shares, '开放')
        check(set(codes) == set(shares))
    return 'PARSED', 'EXPLICIT_OPERATION_RULE', _events(codes, ALL, effect='OPEN', day=day)
