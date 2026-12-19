"""Gold fund notices with currency-specific scope or explicit closure periods."""
import re
from decimal import Decimal

from .common import _day, _events, _one
from .patterns import _DAY
from .v62_tables import PD, check, same_day, share_row, until

_LION_DAYS = ('01-19', '04-03', '05-14', '05-25', '07-03', '08-31',
              '09-07', '11-26', '12-24', '12-25', '12-28', '12-31')


def _holiday(body, title, parent, shares, published):
    table = body.partition('公告基本信息')[2]
    start = _day(_one(rf'暂停申购起始日({_DAY})', table)[1])
    check(start >= published and re.search('休市|非交易|节假日|假日暂停交易', table))
    same_day(_one(rf'暂停赎回起始日{_DAY}', table)[0], start)
    same_day(_one(rf'暂停定期定额投(?:资起始?日?)?{_DAY}', table)[0], start)
    codes = shares
    if parent == '164701':
        check('因境外主要市场节假日暂停' in title and body.count('恢复') == 1)
        codes = share_row(table, shares, '暂停')
        resume = _day(_one(rf'({_DAY}),本基金将恢复办理申购、赎回、定期定额投资业务,申购限额仍为\d+人民币元,届时不再公告', table)[1])
        same_day(table.partition('其他需要提示的事项')[0], start, 4)
    else:
        check(parent in ('160719', '161116') and '境外主要市场节假日暂停' not in title)
        dates = _one(rf'({_DAY})(?:至(\d{{1,2}}月\d{{1,2}}日))?暂停申购、赎回及定期定额投资业务的公告$', title)
        check(_day(dates[1]) == start)
        resume = _day(_one(rf'恢复申购日({_DAY})', table)[1])
        for label in ('赎回', '定期定额投资'):
            same_day(_one(rf'恢复{label}日{_DAY}', table)[0], resume)
        if dates[2]:
            last = _day(start[:4] + '年' + dates[2])
            check(start < last < resume and dates[2] in table.replace('明暂停申购、赎回、定期定额', ''))
        if parent == '161116':
            check('易方达黄金主题' in title and not re.search(r'起,?恢复|恢复申购(?!日|、赎回|和定期定额投资)', table))
            share_row(table, shares, '暂停')
            check('本公告中暂停及恢复申购和定期定额投资业务仅针对本基金A类人民币份额。' in table
                  and 'A类美元份额、C类人民币份额、C类美元份额自' in table
                  and '本次暂停及恢复赎回业务针对本基金所有基金份额类别' in table
                  and len(re.findall(r'份额基金代码为\d{6}', table)) == 4)
            codes = [parent]
        else:
            check(set(shares) == {parent} and '嘉实黄金' in title
                  and not re.search(r'日起,?(?:恢复|暂停)', table))
            same_day(_one(rf'{_DAY}起\(含{_DAY}\)恢复本基金的日常申购\(含定期定额投资\)、赎回业务', table)[0], resume)
    # No OPEN event: the pre-holiday limit remains in force.
    return _events(codes, PD, effect='SUSPENDED', day=start, end=until(start, resume))


def _efund(body, title, parent, shares):
    check('A类人民币份额' in title and '易方达黄金主题' in title and not re.search('C类|美元', title))
    codes = share_row(body, shares, '暂停', answers='是-')
    check(codes == [parent])
    table, _, notes = body.partition('注:')
    day = same_day(table.partition('公告基本信息')[2])
    if title.endswith('A类人民币份额暂停申购及定期定额投资业务的公告'):
        same_day(_one(rf'决定自{_DAY}起暂停本基金A类人民币份额的申购及定期定额投资业务,赎回业务照常办理。'
                      r'本基金A类人民币份额恢复办理申购、定期定额投资业务的时间将另行公告。', notes)[0], day)
        check(notes.count('申购') == 2 and '限额' not in notes)
        return _events(codes, PD, effect='SUSPENDED', day=day)
    check('恢复' not in notes and notes.count('暂停') == 1)
    check(title.endswith('A类人民币份额调整大额申购业务限制的公告')
          and '本次调整大额申购业务限制仅针对本基金A类人民币份额(基金代码:161116)' in notes
          and notes.count('基金代码:') == 4 and '仍暂停申购及定期定额投资业务' in notes)
    clause = _one(rf'决定自({_DAY})起调整本基金A类人民币份额大额申购业务限制,具体调整为:'
                  r'单日单个基金账户在全部销售机构累计申购\(含定期定额投资,下同\)本基金A类人民币份额的金额不超过([1-9]\d{0,8})元\(含\)', notes)
    cap = clause[2]
    check(_day(clause[1]) == day and re.findall(r'\d+元', notes) == [cap + '元'] * 6
          and re.findall(r'[\d,]{1,20}\.\d\d-?', table) == [cap + '.00-'])
    return _events(codes, PD, effect='LIMITED', capacity=Decimal(cap), day=day)


def gold_events(body, title, parent, shares, published):
    if parent not in ('160719', '161116', '164701', '320013') or '黄金' not in title:
        return None
    check(not re.search(r'(?:暂停|恢复)(?:办理|接受)?(?:本基金的?)?(?:申购|定投|转换转入|定期定额投资)业务[。;,]|'
                        r'(?:暂停|恢复)(?:接受|办理)?(?:本基金)?[AC]类份额|'
                        r'(?<!继续)暂停申购[。;,]|恢复申购[。;,]|起恢复|日起,?本基金暂停|'
                        r'日起,?(?:暂停|恢复)(?:办理)?大额|部分销售|仅适用|分别限额|仍有金额|另外|额外|另有金额|另行限制', body))
    check(not re.search('个人投资者|机构投资者|机构客户|直销|仅限|另设|同时暂停|另有|并非|限购|上限|不再限制', body))
    if title == '诺安全球黄金证券投资基金2026年境外主要市场节假日暂停申购、赎回及定投业务安排的公告':
        check(parent == '320013' and published.startswith('2025-12-') and shares == {'320013': 'A', '027784': 'C'}
              and '并自下列节假日的下一开放日恢复本基金的日常申购、赎回和定投申购业务:日期节假日名称' in body
              and body.count('暂停') == body.count('恢复') == 1 and not re.search('限额|限制|大额|累计|[0-9]元', body))
        days = [_day(d) for d in re.findall(_DAY, body.partition('日期节假日名称')[2].partition('若境外')[0])]
        check(days == ['2026-' + d for d in _LION_DAYS])
        # As with Bosera, the annual calendar is not a change to the standing rule.
        return 'IRRELEVANT', 'FOREIGN_HOLIDAY_CALENDAR_ONLY'
    if parent == '164701':
        check(shares == {'164701': 'A', '018543': 'C'})
    if parent == '160719':
        check(shares == {parent: 'BASE'})
    if '暂停申购、赎回' in title:
        events = _holiday(body, title, parent, shares, published)
    elif parent == '161116':
        events = _efund(body, title, parent, shares)
    elif parent == '164701':
        if 'T类份额暂停申购、定期定额投资' in title:
            check(not share_row(body, shares, '暂停上述业务', 'ACT', '--是')
                  and 'T暂停申购、定期定额投资业务期间' in body
                  and 'T恢复申购、定期定额投资业务的具体时间将另行公告' in body)
            same_day(body.split('公告基本信息')[-1].partition('注:')[0], count=2)
            historical = _one(rf'C自({_DAY})起\(含({_DAY})\)暂停申购、定期定额投资业务,详见({_DAY})的', body)
            check(same_day(historical[0]) < published)
            return 'IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE'
        if not title.endswith('(LOF)暂停申购、定期定额投资业务的公告'):
            return None
        codes = share_row(body, shares, '暂停上述业务')
        day = same_day(body.partition('公告基本信息')[2].partition('注:')[0], count=2)
        check(body.count('恢复') == 2 and body.count('申购') == 5)
        for kind in 'AC':
            check(f'{kind}暂停申购、定期定额投资业务期间,其他业务仍照常办理' in body
                  and f'{kind}恢复申购、定期定额投资业务的具体时间将另行公告' in body)
        events = _events(codes, PD, effect='SUSPENDED', day=day)
    elif parent == '160719' and title.endswith('暂停申购(含定期定额投资)业务的提示性公告'):
        history = _one(rf'于({_DAY})发布了《嘉实黄金证券投资基金\(LOF\)暂停申购\(含定期定额投资\)业务的公告》,'
                       rf'[^。;]{{1,100}}基金代码:160719\)自({_DAY})起暂停申购\(含定期定额投资\)业务。'
                       r'本基金继续暂停申购\(含定期定额投资\)业务。', body)
        day = same_day(history[0])
        check(day <= published and body.count('申购') == 5 and body.count('恢复') == 1
              and '恢复办理本基金的申购(含定期定额投资)业务的具体时间将另行公告' in body
              and not re.search('限额|限制|大额|[0-9]元', body))
        return 'PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', _events(shares, PD, effect='SUSPENDED', day=day)
    elif parent == '160719' and title.endswith('调整大额申购(含定期定额投资)业务的公告'):
        day = same_day(body.partition('公告基本信息')[2], count=3)
        cap = _one(r'本基金单个开放日每个基金账户的累计申购\(含定期定额投资\)金额不得超过([1-9]\d{0,8})元,如超过\1元,', body)[1]
        check('起对本基金的申购(含定期定额投资)业务限额调整为' in body and '恢复申购' not in body)
        check(f'限制申购金额{cap}起始日' in body and f'限制定期定额投资金额{cap}(单位:人民币元)' in body)
        events = _events(shares, PD, effect='LIMITED', day=day, capacity=Decimal(cap))
    elif parent == '320013' and title.endswith('大额申购(含定投)业务的公告'):
        check(shares == {'320013': 'A', '027784': 'C'} and '上述所称申购含定投' in body)
        day = same_day(body.partition('公告基本信息')[2].partition('特此公告')[0], count=2)
        term = '单日单个基金账户单笔或多笔申请的累计金额应等于或低于1万元'
        if '恢复' in title:
            check('恢复大额申购起始日' in body and '起,取消诺安全球黄金证券投资基金(以下简称“本基金”)'
                  + term + '的限制,恢复办理正常申购(含定投)业务。' in body)
            events = _events(shares, PD, effect='OPEN', day=day)
        else:
            check('限制大额' in title and '10,000.00' in body and '暂停大额申购起始日' in body
                  and '起对本基金的大额申购(含定投)业务进行限制,即' + term in body
                  and '申请的累计金额高于1万元的' in body)
            events = _events(shares, PD, effect='LIMITED', day=day, capacity=Decimal(10000))
    else:
        return None
    check(events and events[0]['effective_date'] >= published)
    reason = 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP' if events[0]['limit'] else 'EXPLICIT_OPERATION_RULE'
    return 'PARSED', reason, events
