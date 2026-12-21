"""Reviewed V8 layouts. A failed match in a selected family is final."""
import re
from decimal import Decimal

from .combined import _combined_cap
from .common import _day, _events, _matching_heading, _one
from .huaan import FOUR_CLASS_TITLES, four_class_notice, holiday_only
from .patterns import _COMBINED_HEADING, _DAY, _PUBLICATION_DAY
from .v62 import _identity, _opening
from .v62_caps import cap_events as share_caps
from .v62_tables import ALL, check, same_day, share_row, until
from .v8_caps import JOINT, _amounts, _cells, _columns, _governing, _heading, cap_events, printed_cap

_RESTRICTED = (r'另设|另有|同时|仅限|仅对|仅适用|除外|暂停定投|暂不恢复|仍限|仍受|限购|'
               r'直销|代销|渠道|自然人|个人|机构投资者|美元|非人民币|并非|不适用|不再办理|部分销售')
_FOOTER = re.compile(rf'(?:有限公司|[。])(?:1)?({_PUBLICATION_DAY})(?:2|[。.])?$')
_HUABAO = r'申购\(含定投及转换(?:转入)?\)'


def _gold(body, title, shares, published):
    check(shares == {'164701': 'A', '018543': 'C'} and '黄金' in title
          and title.endswith('调整场内最低申购金额、场内最低赎回份额的公告'))
    check(not re.search(r'限制|暂停|恢复|限额|定投|大额|个人|机构|仅限', title))
    check('164701' in body and re.search(rf'{_DAY}[。.]?$', body))
    check(_day(re.search(rf'{_DAY}(?=[。.]?$)', body)[0]) == published)
    if '基金份额代码' in body:
        check('A类份额调整场内' in title and 'A类份额(基金份额代码:164701,' in body)
        disclosure = ('本公告仅对调整本基金A类份额场内最低申购金额、场内最低赎回份额予以说明。'
                      '本基金A类份额在各代销机构设置的最低申购金额不得低于本公司设定的上述最低申购金额,但可以等于或高于该最低申购金额。'
                      '投资者通过代销机构申购本基金A类份额,须遵循代销机构所设定的最低申购金额的限制,敬请投资者留意。')
        check(body.count(disclosure) == 1 and same_day(body, published, 2))
        body = body.replace(disclosure, '')
    check(not re.search(r'暂停|恢复|限制|上限|限额|限购|渠道|大额|超过|定投|定期定额|转换转入|'
                        r'拒绝|停止|最高|个人|机构投资者|仅限|不再|场外申购', body))
    purchase = _one(r'场内(?:单笔)?最低申购金额(?:由(?:人民币)?\d+元)?(?:调整)?为(?:人民币)?1(?:\.00)?元', body)
    redeem = _one(r'场内(?:单笔)?最低赎回份额(?:由\d+份)?(?:调整)?为1(?:\.00)?份', body)
    rest = body.replace(purchase[0], '').replace(redeem[0], '')
    check(not re.search(r'申购|最低赎回|[0-9]+元|[0-9]+份', rest))
    check(len(re.findall(rf'{_DAY}起', rest)) <= 1)
    return 'IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE'


def _pause(body, title, parent, shares, published):
    action, ops = _heading(title)
    check(action == '暂停' and ops == ALL and not re.search(_RESTRICTED + '|恢复后|合并|合计|取消', body))
    table, _, notes = re.split(r'(注:|2[.、]?其他需要提示的事项)', body.partition('公告基本信息')[2], maxsplit=1)
    check('暂停大额申购' in table and '恢复' not in table)
    _columns(table, shares, action, 'AC', '')
    start = same_day(table)
    check(start >= published and [_day(d) for d in re.findall(_DAY, notes)] == [start])
    taikang = parent == '021415'
    cap = 100_000 if taikang else 500_000
    _cells(table, cap, 2, '', ALL)
    notes = _amounts(notes, cap)
    if taikang:
        term = (r'单日单个基金账户的?累计申购\(含转换转入及定投\)本基金A类或C类基金份额总金额均应不高于#'
                r'\(本基金A类、C类基金份额申请金额分别计算\)')
    else:
        term = r'单日单个基金账户单笔或多笔累计申购、转换转入、定期定额投资金额应不超过#(?:\(含#\))?'
    clause = _one(rf'自{_DAY}起,?(?:本基金)?{term}。', notes)
    rest = notes.replace(clause[0], '')
    rest = re.sub(r'恢复(?:办理)?(?:大额申购、转换转入及定期定额投资)?(?:业务)?的?(?:具体)?时间将?另行公告。', '', rest)
    check(not re.search('暂停|恢复|申购|定投|转换|定期定额|限制|上限|限额|#|[A-Z]类', rest))
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', _events(
        shares, ALL, effect='LIMITED', day=start, capacity=Decimal(cap))


def _huabao(body, title, shares, published):
    institution = '机构投资者' in title
    who = '机构投资者' if institution else ''
    business = rf'(?:{_HUABAO}|申购)' if institution else _HUABAO
    heading = _one(rf'恢复(?:办理)?{who}大额{business}(?:业务)?的?公告$', title)
    check(not re.search(_RESTRICTED + '|申购|暂停|恢复|[A-Z]类', title[:heading.start()]))
    check(not re.search(_RESTRICTED.replace('|机构投资者', '') + '|暂停|限额|仍有|不超过|合并|合计|[0-9]元', body))
    check(institution or '机构投资者' not in body)
    table, _, notes = re.split(r'(注:|2[.、]?其他需要提示的事项)', body.partition('公告基本信息')[2], maxsplit=1)
    printed = '基金名称' in table
    if printed:
        fund = _one(r'^基金名称([^。;:]{1,90})基金简称', table)[1]
        check(title.startswith(fund + '恢复') and body.count('基金主代码') == 1)
        check(not re.search(r'限制|取消|另行|调整|部分|拒绝|除外|机构投资者|[A-Z]类', table))
        check(('金额限制' in notes) == institution)
        check(('暂未开通转换业务' in notes) == ('501029' in shares))
    table = re.sub(rf'恢复大额申购起始({_DAY})日', r'恢复大额申购起始日\1', table)
    if '501029' in shares and institution:
        note = '华宝标普中国A股红利机会ETF联接A(LOF)场内简称为“红利基金LOF”,该份额暂未开通转换业务。'
        notes = notes.removeprefix(note)
        table = table.replace('华宝标普中国A股', '华宝标普中国股')
    notes = re.sub(r'^(?:2其他需要提示的事项)?\(1\)为满足广大投资者的投资需求,根据法律法规及本基金基金合同的相关规定,'
                   r'(?:本公司|本基金管理人)决定', '', notes)
    check(re.search(r'恢复(?:大额)?申购(?:起始日|日)', table) and not re.search(r'[0-9]\.00|[A-Z]类恢复', table))
    day = same_day(table, count=3 if printed else None)
    if printed:
        approval = table.partition('是否')[2].replace('是是', '', 1)
        check(re.fullmatch(r'恢复大额' + _HUABAO, approval))
        check(table.count('恢复大额') == 5 and table.count('定期定额') == 1)
    check(day >= published and set(shares.values()) == {'A', 'C'} and len(shares) == 2)
    check(set(share_row(table, shares, '恢复')) == set(shares))
    audience = '(?:机构投资者)?' if institution else ''
    clause = _one(rf'自({_DAY})起,?取消本基金{audience}的?{_HUABAO}金额(?:上限|限制),'
                  rf'恢复办理本基金{audience}的?大额{_HUABAO}业务。', notes)
    check(not printed or notes.startswith(clause[0]))
    check(day == _day(clause[1]) and not re.search(
        rf'{_DAY}|取消|恢复|申购|转换|定投|定期定额|上限|限制|投资者|[A-Z]类', notes.replace(clause[0], '')))
    if institution:
        return 'IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    return 'PARSED', 'EXPLICIT_OPERATION_RULE', _events(shares, ALL, day=day, effect='OPEN')


def _ipo(body, title, shares, published, parent):
    # These statements describe a distribution outlet, not fund-wide eligibility.
    note = (r'(?:本基金)?C类基金份额暂不通过(?:本公司)?直销(?:机构|中心|柜台)销售。' if parent == '026671' else
            r'(?:本公司)?(?:(?:网上直销系统|网上交易系统|网上直销平台)(?:目前)?仅(?:对|向)个人投资者(?:开放|开通)'
            r'|目前仅对个人投资者开通网上(?:直销|交易)(?:系统|业务))。')
    if parent == '026671':
        note += '|本基金C类基金份额暂不在基金管理人直销渠道发售。'
        body = body.replace('(基金管理人公告暂停申购、赎回、转换或定期定额投资时除外)', '', 1)
    else:
        note += (r'|本公司网上直销系统\(仅限个人客户\)和直销中心\(仅限机构客户\)销售本基金A类基金份额,'
                 r'C类基金份额暂不通过直销机构销售,C类基金份额后续若在直销机构上线销售,届时将在基金管理人网站公示。')
        # Only fixed word breaks are page numbers. Never strip a digit from
        # an amount, share identifier or date.
        for left, number, right in (('中', '1', '国证监会'), ('如下:', '2', '申购金额(M,含申购费)'),
                                    ('遵', '3', '循销售机构'), ('具体计算', '4', '方式详见'),
                                    ('转换业务。', '5', '(4)其他转换'), ('83936999', '6', '客服传真'),
                                    ('相关信息。', '7', '风险提示')):
            body = body.replace(left + number + right, left + right, 1)
        body = body.replace('追加申购时最低申购限额及投资金额级差详见各销售机构网点公告。', '', 1)
        body = body.replace('当接受申购申请对存量基金份额持有人利益构成潜在重大不利影响时,基金管理人应当采取设定单一投资者'
                            '申购金额上限或基金单日净申购比例上限、拒绝大额申购、暂停基金申购等措施,切实保护存量基金份额持有人的合法权益。', '', 1)
    body = body.replace('但基金管理人根据法律法规、中国证监会的要求或基金合同的规定公告暂停申购、赎回时除外。', '', 1)
    body, removed = re.subn(note, '', body)
    check(not re.search('暂不在|暂停|拒绝大额|申购金额上限|仅向|仅对(?:机构|个人)|停止申购|另行限制|不再受理', body))
    for day in re.findall(rf'从({_DAY})开始办理日常转换转入', body):
        check(_day(day) == _day(_one(rf'申购起始日({_DAY})', body)[1]))
    check(removed <= 1)
    if '基金名称' in body:
        check(removed == 1 and body.count('基金主代码') == 1)
        fund = _one(r'基金名称([^。;:]{1,90}?)基金简称', body)[1]
        check(fund in title)
        check(body.count('赎回起始日') == body.count('转换转入起始日') == body.count('转换转出起始日') == 1)
        check(body.count('定期定额投资起始日') == 1)
        check(not re.search('申购金额不得超过|申购上限|不予办理|不予受理|暂缓|不予接受|仅供|仅适用|暂未开通', body))
    check(not re.search(r'仅(?:向|对|限)|直销|代销|机构投资者|部分份额', title))
    check(not re.search(r'暂不通过|仅向|仅对个人|直销渠道除外|限制申购|另设|申购上限|同时暂停|暂不销售|'
                        r'暂停办理|停止办理|仅限|不受理|不接受|尚未开放|不支持|不办理|不销售', body))
    check(set(shares.values()) == {'A', 'C'} and len(shares) == 2)
    check(not re.search(r'另行(?:暂停|限制|调整)|申购限额|暂停定期定额|不开放|不适用|仅面向|部分渠道|恢复办理|不得办理|除外|新增限制|仍受限制', body))
    return _opening(body, title, shares, published)


def _heading_variant(value):
    return re.sub(r'恢复(?:办理)?大额申购、(?:大额)?转换转入[、及和](?:大额)?定期定额投资(?:业务)?的?公告',
                  '恢复大额申购、转换转入及定期定额投资业务的公告', value)


def _layout(original, title, parent):
    body = original.removeprefix(title).removeprefix(title)
    repeat = re.escape(title)
    if parent == '012761' and title.endswith('业务的公告'):
        repeat = re.escape(title[:-3]) + '(?:金额限制)?的公告'
    pages = re.findall(r'第(\d+)页,?共(\d+)页', body)
    if pages:
        total = int(pages[-1][1])
        check(1 <= total <= 12 and int(pages[0][0]) in (1, 2))
        check(pages == [(str(i), str(total)) for i in range(int(pages[0][0]), total + 1)])
        check(re.search(rf'第{total}页,?共{total}页$', body))
    body = re.sub(rf'第[0-9]+页,?共[0-9]+页(?:{repeat})?', '', body)
    body = re.sub(rf'^(公告送出日期:?{_DAY}(?:1、)?){repeat}(?=1[.、]?公告|公告基本信息)', r'\1', body)
    if parent == '027137' and body.endswith('日8'):
        check(re.search(rf'广发基金管理有限公司{_DAY}8$', body))
        body = body[:-1]
    if parent in ('161907', '022342') and '-1-' in body:
        check(body.count('-1-') == 1 and body.endswith('-2-') and not re.search(r'\d-1-\d', body))
        if parent == '161907':
            check(any(mark in body for mark in ('事项-1-(1)自', '金额-1-2.其他', '定额投-1-资)金额')))
        body = body[:-3].replace('-1-', '')
    if parent in ('023321', '501029'):
        body = body.replace('1.公告的基本信息', '1.公告基本信息')
        if body.endswith('日2'):
            marker = _one(r'。1在本基金暂停|按照申1请金额|限1额的申请|确认失1败|有限公司1', body)[0]
            body = body.replace(marker, marker.replace('1', ''), 1)
        body = re.sub(rf'(有限公司{_DAY})[12]$', r'\1', body)
    return body


def _great_wall(body, title, shares, published):
    # Entire date column is absent. Only the reviewed, signed January window
    # can use the publication day as a conservative lower bound.
    fund = '长城中证红利低波动100交易型开放式指数证券投资基金联接基金'
    ops = '大额申购、转换转入和定期定额投资业务'
    check(title == fund + '暂停及恢复大额申购、转换转入、定期定额投资业务的公告')
    check(published == '2026-01-31' and body.endswith('长城基金管理有限公司2026年1月31日'))
    table, _, notes = body.partition('注:')
    check(table == ('公告送出日期:2026年1月31日1、公告基本信息基金名称' + fund +
                    '暂停大额申购起始日暂停大额转换转入起始日暂停相关业务的起始暂停大额定期定额投日、金额及原因说明资起始日'
                    '暂停大额申购、大额转换转入、大额定期定额投资的原因说明'
                    '长城中证红利低波长城中证红利低波100ETF联接A100ETF联接C022097022098是是' + '5,000,000.00' * 4))
    _governing(
        rf'上述申购业务含定期定额投资。2、其他需要提示的事项\(1\)自2026年2月5日起,本基金将恢复办理{ops},届时不再另行公告。'
        rf'\(2\)本基金暂停{ops}期间,单日每个基金账户对本基金A类、C类单一基金份额的累计申购\(含转换转入、定期定额投资\)金额均不得超过500万元。'
        rf'\(3\)本基金暂停{ops}期间,本基金的赎回、转换转出等其他业务仍照常办理。', notes.removesuffix('2026年1月31日'))
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', _events(
        shares, ALL, effect='LIMITED', day=published, end=until(published, '2026-02-05'), capacity=Decimal(5000000))


def _taiping_resume(body, shares, published):
    table, _, notes = body.partition('2.其他需要提示的事项')
    table = table.partition('公告基本信息')[2]
    table = table.replace('交易代023182023183码', '交易代码023182023183')
    check(set(share_row(table, shares, '恢复')) == set(shares))
    check(not re.search(_RESTRICTED + r'|暂停|调整|限制|合计|合并|[0-9]元', table))
    day = same_day(table, count=3)
    check(day >= published and '恢复大额申购、大额转换转入、是是定期定额投资' in table)
    m = _governing(
        rf'\(1\)本基金管理人于({_DAY})发布公告,自({_DAY})起太平中证红利指数型证券投资基金单日基金账户的累计申购、转换转入、'
        rf'定期定额投资金额应不超过50万元;现根据法律法规及本基金基金合同的相关规定,本基金管理人决定从({_DAY})起取消上述限制,'
        r'恢复办理本基金的正常大额申购、转换转入及定期定额投资业务。', notes)
    check(_day(m[1]) == _day(m[2]) <= published and _day(m[2]) < day == _day(m[3]))
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', _events(
        shares, ALL, effect='LIMIT_REMOVED', day=day, previous=_day(m[2]), capacity=Decimal(500000))


def parse_v8(text, original, title, parent, shares, published):
    if parent == '019524' and _COMBINED_HEADING.search(title) and '合并计算' in original:
        heading = _matching_heading(original, title)
        check(heading)
        body = re.sub(r'第\d+页共\d+页$', '', original.removeprefix(heading))
        _identity(text, body, title, parent, shares, published)
        return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP', _combined_cap(text, heading, shares, published)
    huaan = parent == '040046' and ('境外主要市场节假日' in title or title in FOUR_CLASS_TITLES)
    gold = parent == '164701' and '场内最低' in title
    ipo = parent in ('026671', '027137') and '开放' in title and '申购' in title
    resume = (parent in ('023321', '501029') and '恢复' in title and '暂停' not in title
              and ('含定投及转换' in title or '恢复机构投资者大额申购' in title))
    pause = parent in ('021415', '023182') and re.search(r'暂停(?:大额|\(大额\))申购', title)
    great_wall = parent == '022097' and '暂停及恢复' in title and '基金主代码' not in original
    pengyang = parent == '020115' and 'A类和C类' in original
    variant = parent == '023182' and re.search('恢复(?:办理)?大额', title) and not original.startswith(title)
    joint = parent in JOINT and re.search('暂停|限制|调整', title) and '大额' in title + original
    if parent == '012643' and '大额' in title and re.search('暂停|限制|调整', title):
        if re.search('非个人投资者|机构投资者|机构客户', title):
            # Let the existing extension reconcile both operative audiences.
            return None
        return 'PENDING', 'UNRESOLVED_SHARE_SCOPE'
    if not any((huaan, gold, ipo, resume, pause, great_wall, pengyang, variant, joint)):
        return None
    if variant:
        original, title = map(_heading_variant, (original, title))
        title = _matching_heading(original, title) or title
    if ipo and original.startswith('广发基金管理有限公司' + title):
        original = original.removeprefix('广发基金管理有限公司')
    check(original.startswith(title) and not re.search(r'更正|补充|仅限|部分渠道|另行调整', title))
    body = _layout(original, title, parent)
    if great_wall:
        check(shares == {'022097': 'A', '022098': 'C'} and '基金代码' not in body
              and '022097022098' in body and '长城' in title and body.count('公告基本信息') == 1)
        if '交易代码' not in body:
            return _great_wall(body, title, shares, published)
        check(body.count('交易代码') == 1)
        body = body.replace('公告基本信息', '公告基本信息基金主代码022097', 1)
    _identity(text, body, title, parent, shares, published, v8=True)
    if huaan:
        if title in FOUR_CLASS_TITLES:
            return four_class_notice(title, body, published)
        check(holiday_only(title, body, published))
        return 'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE'
    if gold:
        return _gold(body, title, shares, published)
    footer = _FOOTER.search(body)
    if footer:
        check(_day(footer[1]) == published)
        body = body[:footer.start(1)]
    if ipo:
        return _ipo(body, title, shares, published, parent)
    if resume:
        return _huabao(body, title, shares, published)
    if variant and '本基金管理人于' in body:
        check(title == '太平中证红利指数型证券投资基金恢复大额申购、转换转入及定期定额投资业务的公告')
        return _taiping_resume(body, shares, published)
    if ((joint or pause) and '基金名称' in body or pengyang and '申请金额合计不应超过' in body):
        return printed_cap(body, title, parent, shares, published)
    if joint:
        if parent == '023321':
            title = title.replace('申购(含定投及转换)', '申购(含定投及转换转入)')
            body = body.replace('申购(含定投及转换)', '申购(含定投及转换转入)')
        return cap_events(body, title, parent, shares, published)
    if pause:
        return _pause(body, title, parent, shares, published)
    if pengyang:
        check(body.count('合并计算') == 1 and body.count('合计') == 1)
        summed = _one(r'申购、(?:转换转入[、和及]定期定额投资|定期定额投资[、和及]转换转入)'
                      r'的?(?:申请)?金额合并计算', body)
        body = body.replace(summed[0], '').replace('A类和C类基金份额的合计申请金额各类别均',
                                                   'A类或C类基金份额的合计申请金额各类别均')
    check(not re.search(_RESTRICTED + '|合并|另行调整|仍有|不再恢复|追加|暂停办理|仍需|限制申购业务', body))
    notes = re.split(r'注:|2[.、]?其他需要提示的事项', body, maxsplit=1)[-1]
    check(not re.search(r'20\d\d[-./]\d', notes))
    check(len(re.findall(_DAY, notes)) == (1 if great_wall else 2))
    check(notes.count('申购') == 2 and notes.count('恢复') == 1 and '暂停' not in notes)
    result = share_caps(body, title, parent, shares, published)
    check(result)
    if great_wall:
        check(all(e['limit'] == '5000000' and e['end_date'] for e in result[2]))
    return result
