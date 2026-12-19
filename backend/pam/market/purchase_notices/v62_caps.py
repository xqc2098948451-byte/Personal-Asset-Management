"""V6.2 limits. The operative unit, dates and printed cells must agree."""
import re
from decimal import Decimal

from .caps import _amount_wan
from .common import _day, _events, _one, _operations
from .patterns import _DAY, _NUMBER
from .v62_tables import ALL, PD, check, same_day, share_row, until


def _cells(table, cap, count, excluded=0):
    check(not re.search('单位:万|单位:人民币万|单位:美元', table))
    values = re.findall(r'[0-9,]{1,20}\.\d{2}-?', table)
    check(len(values) == count and sum(v.endswith('-') for v in values) == excluded)
    if excluded:
        check(all(v.endswith('-') == bool(i % 2) for i, v in enumerate(values)))
    check(all(v.rstrip('-') in (f'{cap:,.2f}', f'{cap:.2f}') for v in values))


def _wan(notes, count):
    amounts = re.findall(rf'(?<![0-9.,-])({_NUMBER}万元)', notes)
    check(len(amounts) == count and len(set(map(_amount_wan, amounts))) == 1)
    return _amount_wan(amounts[0])


def _htf(table, notes, day, gold):
    name = '汇添富黄金及贵金属(QDII-LOF-FOF)' if gold else '汇添富中证红利ETF发起式联接'
    ops = '申购、定期定额投资' if gold else '申购、转换转入、定期定额投资'
    large = '大额' + ops.replace('、', '、大额')
    action = '调整' + large + '业务限制金额' if gold else '暂停' + large + '业务'
    amounts, resumes = set(), set()
    for kind in 'AC':
        label = re.escape(name + kind)
        clause = _one(rf'自({_DAY})起\(含({_DAY})\),{label}{action},单日单个基金账户单笔或多笔累计{ops}'
                      rf'的金额不应超过([1-9]\d{{0,11}})人民币元\(含\3人民币元\)。'
                      rf'当单日某基金账户单笔或多笔累计{ops}该份额的金额超过\3人民币元,本公司将部分或全部拒绝。'
                      rf'该份额暂停上述大额业务期间,其他业务仍照常办理。'
                      rf'(?:自({_DAY})起,本基金{label}将恢复办理{large}业务,届时将不再另行公告。|'
                      rf'本基金{label}恢复{large}业务的具体时间将另行公告。)', notes)
        check(_day(clause[1]) == _day(clause[2]) == day)
        amounts.add(Decimal(clause[3]))
        resumes.add(_day(clause[4]) if clause[4] else None)
        notes = notes.replace(clause[0], '')
    if gold:
        history = _one(rf'C自({_DAY})起限制{large}业务,限制金额为(\d+)人民币元,详见本公司于{_DAY}发布的《[^》]+》', notes)
        check(_day(history[1]) < day)
        notes = notes.replace(history[0], '')
        correction = re.search(rf'根据本公司于{_DAY}发布的《[^》]+》,本基金将于{_DAY}暂停申购、赎回和定期定额投资业务,'
                               rf'自({_DAY})起将恢复办理前述业务。但该公告中“申购限额仍为(\d+)人民币元”的表述将不再适用。', notes)
        if correction:
            check(_day(correction[1]) == day and correction[2] == history[2])
            notes = notes.replace(correction[0], '')
    check(len(amounts) == len(resumes) == 1 and not re.search('申购|定投|转换转入|限额|恢复|暂停|人民币元', notes))
    cap, resume = amounts.pop(), resumes.pop()
    _cells(table, cap, 4 if gold else 6)
    return cap, until(day, resume) if resume else None


def _fullgoal(table, notes, day, resume, ac_only, published):
    unit = 'A、C类份额' if ac_only else '单个基金份额'
    if resume and not ac_only and '对本基金份额日累计' in notes:
        unit = '份额'
    term = (rf'单个基金账户对本基金{unit}日累计金额超过{_NUMBER}万元\(不含{_NUMBER}万元\)'
            r'的申购、转换转入及定期定额投资业务申请')
    if resume:
        old = _one(rf'原决定自({_DAY})起暂停接受{term}', notes)
        current = _one(rf'现决定自({_DAY})起恢复接受{term}。', notes)
        previous = _day(old[1])
        check(previous <= published and previous < day == _day(current[1]) and notes.count('申购') == 2)
        return _wan(notes, 4), previous
    check(_day(_one(rf'决定自({_DAY})起暂停接受{term},', notes)[1]) == day)
    allowed = _one(rf'本基金(?:A、C类份额单日单个基金账户|单日单个基金账户单个基金份额)累计金额'
                   rf'{_NUMBER}万元\(含{_NUMBER}万元\)以下的申购、转换转入及定期定额投资业务', notes)
    check(unit in allowed[0] and '另行公告' in notes)
    cap = _wan(notes, 5)
    _cells(table, cap, 6, 3 if ac_only else 0)
    return cap, None


def _china(body, parent, day, table):
    clause = _one(rf'单个投资人单日累计申购\(含定期定额申购\)及转换转入申请本基金A类或C类基金份额'
                  rf'的合计申请金额各类别均应不超过人民币({_NUMBER})万元,(?:如申请金额超过上述限制|投资者于)', body)
    if '视同' in body:
        check(_day(_one(rf'视同({_DAY})的申购', body)[1]) == day)
    cap = _wan(body, 1)
    if parent == '008701':
        check(_day(_one(rf'决定自({_DAY})起调整华夏黄金', body)[1]) == day
              and _day(_one(rf'具体情况如下:自({_DAY})起,', body)[1]) == day
              and '视同' in body)
    else:
        check('起对本基金的申购(含定期定额申购)及转换转入业务合并进行限制,即自该日起' in body
              and re.findall(r'\d+', table.rpartition('该基金份额类别')[2]) == [clause[1] * 2]
              and '单位:万元' in table)
    return cap


def _cap_table(body, parent, shares, action, ac):
    table, _, notes = re.split(r'(注:|2[.、]?其他需要提示的事项)', body.partition('公告基本信息')[2], maxsplit=1)
    check('申购' in table and '申购' in notes)
    if parent == '019911':
        table = table.replace('019911019912暂停大额申购', '019911019912该分级基金是否暂停大额申购')
    if parent == '021482' and action != '恢复':
        action = '限制'
    if parent == '161907' and 'T类份额暂未开放申购、赎回业务。' in notes:
        codes = share_row(table, shares, action, 'ACT', '是是否')
    elif ac:
        check(parent == '021707')
        codes = share_row(table, shares, action, 'ACT', '是是[否-]')
    else:
        codes = share_row(table, shares, action)
    check(len(codes) == 2 and {shares[code] for code in codes} == {'A', 'C'})
    if action == '恢复':
        check(not re.search(r'限制申购金额|[0-9]+\.00', table))
    day = same_day(re.sub(r'(\d{4})-(\d\d)-(\d\d)', r'\1年\2月\3日', table))
    return table, notes, codes, day


def cap_events(body, title, parent, shares, published):
    # Match families only after catalogue, heading and publication checks.
    if parent not in ('021243', '021707', '021388', '023162', '020115', '020195', '019911', '008701',
                      '021482', '016128', '164701', '022097', '161907', '012761', '020466', '021415', '024252', '023321', '023182'):
        return None
    gold = parent == '164701'
    if gold and not title.endswith('调整大额申购、定期定额投资业务限制金额的公告'):
        return None
    if not re.search('公告基本信息|A类基金份额代码:', body):
        return None
    ops = PD if gold else ALL
    normalized = title.replace('定期定额申购', '定期定额投资')
    check(not re.search('机构|美元|非个人|仅限|更正|补充|[A-Z]类', title.replace('(A、C类份额)', '')))
    check(('个人投资者' in title) == (parent == '024252'))
    check(_operations(normalized) == ops and not re.search('机构投资者|非个人|机构客户|直销渠道|部分销售|'
          '另设|(?<!除)另有|另将|同时暂停|同时恢复|并非|不适用|暂不|除外|美元|仅限|限购|不同渠道', body))
    check(not re.search(r'暂停(?:办理)?(?:本基金)?申购(?!起始日-|金额|[0-9]|、赎回)|(?<!大额)恢复申购(?!日|、转换)|'
                        r'仅涉及|不含[A-Z]类|另行调整|恢复后|仍受|另有限制|仅开放|限定渠道|'
                        r'取消限额|上限为|限额不同|暂停定投|不再办理', body))
    check(parent == '024252' or not re.search('个人投资者|个人客户|自然人|仅针对|仅适用', body))
    resume = '恢复' in title and '暂停' not in title
    action = '恢复' if resume else '暂停'
    ac = '(A、C类份额)' in title
    end = previous = cap = None
    if parent == '008701':
        check(not re.search('暂停|恢复|取消|限额', body))
        check(not resume and '调整申购、定期定额申购及转换转入业务上限' in title)
        day = _day(_one(rf'决定自({_DAY})起调整', body)[1])
        cap = _china(body, parent, day, '')
        codes = shares
    else:
        table, notes, codes, day = _cap_table(body, parent, shares, action, ac)
        changes = [_day(d) for d in re.findall(rf'({_DAY})(?:\(含\))?起(?!始)', notes)]
        if parent in ('020195', '164701'):
            check('调整大额' in title if gold else '暂停大额' in title)
            cap, end = _htf(table, notes, day, gold)
        elif parent in ('021243', '021707'):
            check(action + '大额申购' in title and len(changes) in (1, 2) and changes[-1] == day)
            cap, previous = _fullgoal(table, notes, day, resume, ac, published)
        elif parent in ('021388', '023162'):
            check('暂停大额申购' in title and len(changes) == 2 and changes[0] == day
                  and '单日单个基金账户对本基金A类、C类申购、转换转入、定期定额申请金额大于' in notes
                  and '如单日单个基金账户多笔累计申购金额大于' in notes
                  and '起,本基金将恢复办理大额申购、定期定额投资及转换转入业务,届时不再另行公告。' in notes)
            cap, end = _wan(notes, 5), until(day, changes[1])
            _cells(table, cap, 3)
        elif parent == '016128':
            heading = _one(r'(暂停|恢复)接受(伍佰|壹佰)万元以上申购', title)
            check(changes == [day] and heading[1] == action)
            if resume:
                check('起,取消对景顺长城' in notes and '在申购(含日常申购和定期定额投资,下同)、转换转入业务的大额交易限制,' in notes)
            else:
                check('投资人通过所有销售机构和本公司直销中心申购(含日常申购和定期定额投资,下同)或转换转入本基金' in notes
                      and '单日每个基金账户累计的申请金额在本基金任意一类基金份额上应小于或等于' in notes)
                cap = _wan(notes, 3)
                check(cap == {'伍佰': 5000000, '壹佰': 1000000}[heading[2]])
                _cells(table, cap, 9)
        elif parent == '020115':
            check('暂停及恢复大额申购' in title and len(changes) == 2 and changes[0] == day
                  and '单个投资人单日累计申购(含转换转入、定期定额投资)本基金A类或C类基金份额的合计申请金额各类别均不应超过' in notes
                  and '起,本基金恢复大额申购(含转换转入、定期定额投资)业务,届时本公司将不再另行公告' in notes)
            cap, end = _wan(notes, 1), until(day, changes[1])
            _cells(table, cap, 6)
        elif parent == '019911':
            check('暂停大额' in title and '本基金每一类基金份额单日每个基金账户的累计申购、转换转入及定期定额投资的金额应不超过' in notes
                  and not changes and '将另行公告' in notes)
            cap = _wan(notes, 2)
            _cells(table, cap, 9)
        elif parent == '021482':
            check(changes == [day])
            if resume:
                check('起取消华夏中证红利' in notes and '的申购、定期定额申购及转换转入业务上限。' in notes)
            else:
                check('限制申购' in title)
                cap = _china(notes, parent, day, table)
        elif parent == '021415':
            check(resume and len(changes) == 2 and changes[0] < changes[1] == day
                  and notes.count('本基金A类、C类基金份额申请金额分别计算') == 2
                  and '起,取消单日单个基金账户累计申购(含转换转入及定投)' in notes
                  and '恢复办理大额申购(含转换转入及定投)业务,大额申购(含转换转入及定投)金额不设上限。' in notes)
            cap, previous = _wan(notes, 2), changes[0]
        elif parent == '023182':
            check(resume and len(changes) == 2 and changes[0] < changes[1] == day
                  and '单日单个基金账户单笔或多笔累计申购、转换转入、定期定额投资金额应不超过' in notes
                  and '起取消上述限制,恢复办理本基金的正常大额申购、转换转入及定期定额投资业务。' in notes)
            cap, previous = _wan(notes, 1), changes[0]
        elif parent == '022097' and not resume:
            check('暂停' in title and '单日每个基金账户对本基金A类、C类单一基金份额的累计申购(含转换转入、定期定额投资)金额均不得超过' in notes)
            cap = _wan(notes, 1)
            _cells(table, cap, 4)
            if '及恢复' in title:
                check(len(changes) == 1 and '起,本基金将恢复办理大额申购、转换转入和定期定额投资业务' in notes)
                end = until(day, changes[0])
            else:
                check(not changes and '将另行公告' in notes)
        else:
            check(resume and changes and changes[-1] == day)
            _resume(parent, notes, changes)
    check(day >= published and (cap is not None or resume))
    if resume and not previous:
        check(not re.search(r'不超过|剩余限额|暂停办理|仍.{0,8}限制|金额上限为|暂未恢复', notes))
    check(previous is None or previous <= published)
    if '其他需要提示的事项' in body:
        check(body.count('其他需要提示的事项') == 1)
    effect = 'LIMIT_REMOVED' if previous else 'LIMITED' if cap else 'OPEN'
    events = _events(codes, ops, effect=effect, day=day, capacity=cap, previous=previous, end=end,
                     customer='PERSONAL' if parent == '024252' else 'ALL')
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP' if cap else 'EXPLICIT_OPERATION_RULE', events


def _resume(parent, notes, changes):
    clauses = {
        '161907': '起,取消对本基金单日单个基金账户单笔或多笔累计金额100万元以上的大额申购(含转换转入、定期定额投资)申请的限制。',
        '023321': '起取消本基金的申购(含定投及转换转入)金额上限,恢复办理本基金的大额申购(含定投及转换转入)业务。',
        '024252': '起恢复办理本基金A类、C类基金份额个人投资者的申购、转换转入和定期定额投资业务。',
        '022097': '起恢复上述业务。',
        '012761': '起恢复接受本基金的正常申购(含转换转入、定期定额投资)业务。',
        '020466': '起恢复接受本基金的正常申购(含转换转入、定期定额投资)业务。',
    }
    check(parent in clauses and clauses[parent] in notes and len(changes) == (2 if parent in ('022097', '012761', '020466') else 1))
    if len(changes) == 2:
        check(changes[0] < changes[1] and ('起限制接受本基金的大额申购' in notes or '起暂停大额申购' in notes))
    check(not re.search('仍限|仍有|另行公告|限额|不得超过|暂停|上限|限制|申购', notes.split(clauses[parent])[1].replace(
        '本公告仅对本基金恢复办理个人投资者申购等业务相关事项予以说明。', '')))
