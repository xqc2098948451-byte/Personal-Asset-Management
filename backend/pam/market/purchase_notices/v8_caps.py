"""V8 daily caps. Reconcile the table with the operative unit before emitting any rows."""
import re
from datetime import date
from decimal import Decimal

from .common import _day, _events, _one, _operations
from .contracts import COMBINED_AGGREGATION
from .patterns import _DAY, _NUMBER
from .v62_tables import ALL, PD, check, same_day, share_row, until

# Reviewed classes, ceiling in CNY, and permitted trailing T column.
JOINT = {
    '007466': ('ACIY', 10_000_000, '-'),
    '012761': ('AC', 10_000_000, '-'),
    '020466': ('AC', 10_000_000, 'T'),
    '019853': ('AC', 5_000_000, ''),
    '021550': ('AC', 5_000_000, ''),
    '020156': ('AC', 1_000_000, '_'),
    '020456': ('ACE', 5_000_000, ''),
    '021701': ('AC', 10_000_000, ''),
    '022342': ('AC', 500_000, ''),
    '023321': ('AC', 10_000_000, ''),
    '161907': ('AC', 1_000_000, '-'),
}
_ACTION = r'暂停及恢复|暂停|限制|调整'
_AMOUNT = rf'(?<![0-9.,\-])(?:人民币)?({_NUMBER}(?:\.0{{1,2}})?)(万)?(?:人民币)?元'
_DATE = rf'({_DAY})(?:\(含\))?起(?!始)'
_SCOPE = (r'另设|另有|另将|另行(?:调整|限制|暂停)|同时|仍然|仍受|除外|不适用|并非|不予恢复|暂不恢复|'
          r'仅|渠道|直销|代销|部分销售|部分投资|客户(?!服务(?:热线|电话))|个人|自然人|美元|欧元|场内|场外|特定|'
          r'另(?:对|向|按|就|加|定)|不受|不适用|排除|不参加|调整为|不限制|不接受|[不未]暂停|追加|'
          r'网上交易|柜台|互联网|线上|线下|银行销售|销售网点|单一份额|不计入|不参与|分别|例外|新增|'
          r'不限|不合并|不予合计|无需|分别计算|分开计算|单独计算|独立计算|各自|各类别|每类|每一类|'
          r'限购|补充|更正|取消|停止|暂停定投|暂停申购业务|不再办理|不再接受|延长|提前恢复|不含[A-Z]')
_CLASSES = r'[A-Z](?:类(?:基金)?份额|类)?(?:[、和及与][A-Z](?:类(?:基金)?份额|类)?){1,4}'
_JOINT = r'(?:合并计算|予以合计|多笔合计)'
_DCA = r'(?:定期定额投资|定投)'
_JOIN = r'(?:、|及|和)(?:大额)?'
_LIST = rf'(?:转换转入{_JOIN}{_DCA}|{_DCA}(?:{_JOIN}转换转入)?)'
_OPS = rf'申购(?:\(含?{_LIST}\)|{_JOIN}{_LIST})'


def _amounts(notes, cap):
    def money(match):
        value = Decimal(match[1].replace(',', '')) * (10000 if match[2] else 1)
        check(value == cap)
        return '#'

    check('#' not in notes)
    normalized, count = re.subn(_AMOUNT, money, notes)
    check(count and not re.search(r'[0-9.,]{1,22}(?:万|元|人民币)|[百千万亿]元', normalized))
    return normalized


def _columns(table, shares, action, kinds, t):
    check(len(shares) == len(kinds) and set(shares.values()) == set(kinds))
    row = _one(r'交易代码:?(\d{12,36})|(\d{12,36})(?:别的)?交易代码', table)
    codes = row[1] or row[2]
    check(codes.startswith(''.join(next(c for c in shares if shares[c] == k) for k in kinds)))
    extra = codes[len(kinds) * 6:]
    if extra:
        check(t and re.fullmatch(r'0[0-9]{5}', extra) and extra not in shares)
    else:
        check(t != '_' and kinds != 'ACIY')
    flags = '是' * len(kinds)
    if extra:
        flags += '是' if t == 'T' else '[否-]'
    table = table.replace('交易代码:', '交易代码')
    if extra and t == '_':
        table = table.replace('是是_', '是是-')
    codes = share_row(table, shares, action, kinds + ('T' if extra else ''), flags)
    check(set(codes) == set(shares))
    return bool(extra)


def _cells(table, cap, width, excluded, operations):
    # Amounts may be interleaved in a wrapped label. Read each row independently
    # so that a missing value cannot be supplied by a second row or the notes.
    check(not re.search(r'单位:?(?:人民币)?万|美元|百分比|负数', table))
    main, _, section = table.partition('是否')
    formatted = re.escape(format(cap, ','))
    price = rf'(?:{formatted}|{cap})(?:\.00)?'
    group = re.compile(r'[0-9][0-9,.]{0,110}[-_]*')
    totals = re.findall(r'(?:[0-9,]{1,20}\.[0-9]{2}){1,6}[-_]*', main)
    check(len(totals) <= len(operations) and all(re.fullmatch(price, value) for value in totals))
    check(not re.search(r'限制(?:申购|定投|转换转入|定期定额投资)金额(?:\(单位:(?:人民币)?元\))?\d',
                        re.sub(rf'{price}(?![0-9,.])', '', main)))
    # Never let a truncated class row count as a main-table singleton.
    cells = rf'(?:{price}){{{width}}}' + re.escape(excluded)
    groups = group.findall(section)
    check(1 <= len(groups) <= len(operations) and all(re.fullmatch(cells, value) for value in groups))
    tail = group.sub('', section)
    labels = re.findall(r'限制(?:大额)?(?:申购|定期定额投资|转换转入|定投)金额', tail)
    check(len(labels) == len(groups))
    approval = re.split(r'下属|该基金份额类别限制|限制(?:大额)?申购金额', tail, maxsplit=1)[0]
    approval = re.sub('[是否_-]+', '', approval)
    check(_operations(approval) in (('PURCHASE',), operations) or '上述业务' in approval)
    check(not re.search(r'暂停.*暂停|限制.*限制|取消|恢复|调整|不办理|不接受', approval))
    if excluded == '_':
        tail = tail.replace('是是_', '是是-')
    check(not re.search(r'[0-9_]|(?<!是)-|限额|恢复|取消|暂停(?:办理|接受)', tail))


def _dates(table, notes, published, title):
    table = re.sub(r'(20\d\d)-(\d\d)-(\d\d)', r'\1年\2月\3日', table)
    check(re.search(rf'起始日:?{_DAY}', table))
    check(not re.search(r'恢复|取消|停止|另行|同时|[A-Z]类(?:基金)?份额(?:暂停|限制)|'
                        r'暂停办理|暂停接受|(?:暂停|限制)申购[。;]|暂停转换转入业务|申购上限', table))
    check(not re.search(r'20\d\d[-./]\d|日起(?!始)', table))
    start = same_day(table)
    check(start >= published)
    check(not re.search(r'日(?:至|到)|(?:仅|限)当日', notes))
    dated = list(re.finditer(_DATE, notes))
    check(dated and _day(dated[0][1]) == start)
    check(len(dated) == len(re.findall(_DAY, notes)) and not re.search(r'20\d\d[-./]\d|[翌次]日|另自', notes))
    end = None
    for change in dated[1:]:
        day = _day(change[1])
        if day == start:
            check(end is None and notes[change.end():].startswith(('限制', '暂停', ',限制', ',暂停')))
            continue
        check(end is None and change == dated[-1])
        clause = notes[change.end():]
        check(re.match(r',?(?:本公司|本基金)?将?恢复(?:办理|接受)?(?:本基金的?)?(?:正常|大额)?申购', clause))
        check(_operations(clause.split('。')[0]) == _operations(title))
        end = until(start, day)
    check('及恢复' not in title or end)
    check(notes.count('恢复') == int(bool(end or '另行公告' in notes)))
    return start, end


def _heading(title):
    match = _one(rf'({_ACTION})(?:接受|办理)?(?:机构投资者)?(?:大额)?({_OPS})(?:业务)?(?:的)?公告$', title)
    prefix = title[:match.start()]
    check(prefix and not re.search(r'申购|定投|转换|暂停|恢复|调整|限制|[A-Z]类|机构|个人|渠道|仅|更正|补充', prefix))
    ops = _operations(match[2])
    check(ops in (ALL, PD))
    return match[1].split('及')[0], ops


_THRESHOLD = re.compile(
    r'(?P<op>不应超过|不得超过|应不超过|不能超过|不超过|不高于|应不高于|'
    r'超过|高于|大于|达到|大于等于|应低于|低于)?#(?P<above>以上)?(?:\((?P<edge>不含|含)#?\))?'
)
_ACCOUNT = r'(?:单个|每个|同一)(?:基金账[户号]|投资者|投资人)'
_DAILY = rf'(?:单日{_ACCOUNT}|{_ACCOUNT}(?:在)?(?:单日|每日|一日内|日))'
_TOTAL = r'(?:单笔或多笔累计|单笔或累计|单笔或多笔合计|多笔合计|累计)'
_START = rf'(?:本基金管理人|本公司|本基金)?(?:现)?(?:决定)?自{_DATE},?(?:本公司|本基金)?将?'
_ACTION_WORD = r'(?:暂停|限制)(?:接受|办理)?'
_SHARE = r'(?:本基金)?§'
_SUM = rf'{_SHARE}(?:的)?(?:申购金额|申请金额|金额|限额)?(?:将|进行|需|应|均)?{_JOINT}'


def _threshold(match):
    # "超过" rejects the excess only. "以上(含)" also rejects equality.
    op, edge = match['op'], match['edge']
    if match['above']:
        check(not op and edge)
        return edge == '不含'
    check(op)
    if op in ('超过', '高于', '大于'):
        check(edge != '含')
        return True
    if op in ('达到', '大于等于'):
        check(edge != '不含')
        return False
    inclusive = op not in ('低于', '应低于')
    check(not edge or (edge == '含') == inclusive)
    return inclusive


def _rule(notes, kinds, ops, institution):
    """Consume the entire governing sentence, not just a threshold keyword."""
    check('~' not in notes and '§' not in notes)
    named = re.findall(_CLASSES, notes)
    check(named and all(''.join(re.findall('[A-Z]', part)) == kinds for part in named))
    notes = re.sub(_CLASSES + r'(?:基金份额|份额)?', '§', notes)
    check(not re.search(r'[A-Z]类|[A-Z]份额|[A-Z]、', notes))
    notes = notes.replace('):如单日', ')。如单日')
    rule, _, rest = notes.partition('。')
    intro = re.fullmatch(rf'({_START})(?:限制接受|暂停办理|暂停)本基金的?大额({_OPS})(?:业务|申请)', rule)
    if intro:
        check(_operations(intro[2]) == ops)
        sentence, _, rest = rest.partition('。')
        rule = intro[1] + sentence
    # Some issuers put the pooling sentence immediately after the limit.
    if re.fullmatch(_SUM, rest.partition('。')[0]):
        statement, _, rest = rest.partition('。')
        rule += '(' + statement + ')'
    check(_operations(rule) == ops)
    threshold = _one(_THRESHOLD, rule)
    inclusive = _threshold(threshold)
    rule = rule[:threshold.start()] + '~' + rule[threshold.end():]
    check(len(re.findall(_JOINT, rule)) == 1)
    who = '机构投资者' if institution else ''
    # An explicit cross-class sum must either modify the entire application or
    # name the participating shares immediately before the summed transactions.
    suffix = rf'(?:\({_SUM}\)|,{_SUM})'
    ordered = rf'{_ACTION_WORD}{who}{_DAILY}的?{_TOTAL}(?:金额)?~的?(?:大额)?{_OPS}(?:业务)?(?:申请)?'
    amount = rf'{who}{_DAILY}的?(?:{_TOTAL})?(?:{_SHARE}的?)?{_OPS}(?:本基金)?(?:§)?(?:的)?(?:累计)?(?:申请)?(?:金额)?~'
    pooled = rf'{_ACTION_WORD}{who}{_DAILY}(?:对)?{_SHARE}的?(?:单笔或)?多笔合计(?:金额)?~的?{_OPS}(?:业务)?(?:申请)?'
    refused = rf'{_ACTION_WORD}{who}{_DAILY}的?{_TOTAL}{_OPS}(?:本基金)?的?(?:申请)?金额~的?(?:申请|业务)'
    check(re.fullmatch(rf'{_START}(?:(?:{ordered}|{amount}|{refused}){suffix}|{pooled})', rule))
    # A positive ceiling statement cannot be interpreted as a rejection.
    if not re.search(_ACTION_WORD, rule):
        check(threshold['op'] in ('不得超过', '不应超过', '应不超过', '不超过', '不能超过',
                                  '不高于', '应不高于', '应低于'))
    return inclusive, rest


def _residual(notes, end, ops, inclusive):
    # Only recognized follow-up sentences may mention a second operation.
    for sentence in re.split('[。;]', notes):
        if not re.search(r'#|§|暂|恢复|定投|定期定额|转换|申购|限额|限制|上限|业务|合并|合计|调整|即日|另行|'
                         r'不再|不予|变更|适用|豁免|终止|延长|截止|截至|[0-9]月[0-9]{1,2}日', sentence):
            continue
        if _operations(sentence):
            check(_operations(sentence) == ops)
        if end and re.fullmatch(rf'(?:自)?{_DATE},?(?:本公司|本基金)?将?恢复(?:办理|接受)?(?:本基金的?)?'
                                rf'(?:正常|大额)?{_OPS}(?:业务|申请)?(?:,届时(?:本公司)?将?不再另行公告)?', sentence):
            continue
        if not end and re.fullmatch(rf'(?:本基金)?恢复(?:办理)?(?:正常|大额)?(?:{_OPS})?(?:业务)?的?'
                                    r'(?:具体)?时间(?:本公司)?将?另行公告', sentence):
            continue
        if re.fullmatch(rf'(?:在本基金限制大额{_OPS}期间,)?(?:本基金)?(?:的)?(?:其他|赎回等)业务(?:仍|均)?(?:照常|正常)办理', sentence):
            continue
        check(inclusive and re.fullmatch(
            rf'如单日单个基金账户(?:单笔|多笔累计){_OPS}(?:本基金)?的?金额超过#(?:\(不含#\))?,'
            rf'(?:对于该笔|对超过限额的该笔或多笔){_OPS}申请,本公司有权拒绝', sentence))


def cap_events(body, title, parent, shares, published):
    check(body.count('公告基本信息') == 1)
    cover = body.partition('公告基本信息')[0]
    check(not re.search(r'申购|恢复|暂停|调整|限额|限制|转换|定期定额|定投', cover))
    kinds, cap, t = JOINT[parent]
    excluded = None
    if t in ('-', '_'):
        excluded = re.search(r'本次限额(?:和恢复)?相关业务安排仅涉及(A类、C类(?:、I类及Y类)?)份额,T类份额暂不涉及。', body)
        if excluded:
            check(''.join(re.findall('[ACIY]', excluded[1])) == kinds)
            body = body.replace(excluded[0], '', 1)
    check(not re.search(_SCOPE, body + title))
    table, _, notes = re.split(r'(注:|2[.、]?其他需要提示的事项)', body.partition('公告基本信息')[2], maxsplit=1)
    notes = notes.replace('2.其他需要提示的事项', '').replace('2其他需要提示的事项', '')
    action, ops = _heading(title)
    if action == '调整':
        action = '限制'
    check(re.search(rf'{action}(?:大额)?申购', table))
    check(not re.search(r'(?<!销售)机构(?:投资人|专户)|合并|合计|分别|另行|例外', table))
    institution = '机构投资者' in title
    if institution:
        check(parent == '023321' and '机构投资者' in notes.split('。')[0] and '全体投资者' not in body)
        cap = 5_000_000
    else:
        check('机构投资者' not in body)
    extra = _columns(table, shares, action, kinds, t)
    check(not excluded or extra)
    _cells(table, cap, len(kinds) + int(extra and t == 'T'), t if extra and t != 'T' else '', ops)
    start, end = _dates(table, notes, published, title)
    notes = _amounts(notes, cap)
    inclusive, rest = _rule(notes, kinds + ('T' if extra and t == 'T' else ''), ops, institution)
    _residual(rest, end, ops, inclusive)
    if institution:
        return 'IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    events = _events(shares, ops, effect='LIMITED', day=start, end=end, capacity=Decimal(cap))
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP', [
        dict(e, aggregation=COMBINED_AGGREGATION, aggregation_codes=sorted(shares), inclusive=inclusive) for e in events]


# In the long forms a vertically merged caption can interrupt any row label.
# Both strings must survive in order; never delete arbitrary text between cells.
def _interleaved(value, labels, caption):
    if len(value) != len(labels) + len(caption):
        return False
    positions = {0}
    for i, char in enumerate(value):
        positions = ({j for j in positions if labels[i-j:i-j+1] == char}
                     | {j + 1 for j in positions if caption[j:j+1] == char})
        if not positions:
            return False
    return len(caption) in positions


def _main_rows(main, parent, cap, action):
    # Reconcile the three effective dates before removing them from split labels.
    day = same_day(main, count=3)
    check(not re.search(rf'{_DAY}[^暂停限制]{{0,15}}{_DAY}', main))
    main = re.sub(_DAY, '', main)
    start = re.search(r'暂停|限制', main)
    check(start and not re.search(r'申购|调整|定投|转换|定期定额|[0-9]\.00', main[:start.start()]))
    rows = main[start.start():]
    label = '限制' if action == '调整' else '暂停'
    check(rows.startswith(label))
    price = format(cap, ',') + ('' if parent == '020156' else '.00')
    count = 0 if parent == '022342' else 2 if parent == '020115' else 3
    check(re.findall(r'[0-9][0-9,.]*', rows)[:count] == [price] * count)
    check(rows.count(price) == count)
    # Adjustment tables also use 限制 on three date labels and the reason row.
    parts = rows.split('限制')[1:]
    if action == '调整':
        check(len(parts) == count + 4)
        parts = parts[3:-1]
    check(len(parts) == count and all(part.count(price) == 1 for part in parts))
    rows = rows.replace(price, '')
    if parent == '020115':
        check(rows.count('暂停') == 9 and rows.count('申购') == 4)
        check(rows.startswith('暂停申购起始日-暂停大额申购起始日暂停转换转入起始日-暂停大额转换转入起始日'
                              '暂停相关暂停赎回起始日-业务的起暂停转换转出起始日-始日、金额暂停大额定期定额投资起始'
                              '及原因说日明限制申购金额(单位:人民币元)限制转换转入金额(单位:人民币元)暂停大额申购'))
        return day
    # Keep 大额 on the date labels: losing it can change a cap into a
    # suspension. Only the reviewed operations can omit that qualifier.
    if parent in ('019853', '021550'):
        rows = rows.replace('申购投资金', '申购金').replace('转换转入投资金', '转换转入金')
    ops = ['申购', '转换转入', '定期定额投资']
    if parent in ('021701', '023321'):
        ops[1:] = reversed(ops[1:])
    dated_ops = ['大额' + op for op in ops]
    if parent in ('007466', '012761', '020466', '023182'):
        dated_ops[2] = '定期定额投资'
    if parent in ('020456', '022342') and '暂停大额定期' not in rows:
        dated_ops[2] = '定期定额投资'
        if parent == '020456' and '暂停转换转入起始日' in rows:
            dated_ops[1] = '转换转入'
    suffix = '业务起始日' if parent == '021701' else '起始日'
    dates = ''.join(label + op + suffix for op in dated_ops)
    if parent in ('020156', '020456'):
        rows = rows.replace('限制大额', '限制')
    caption = action + '相关业务的起始日、金额及原因说明'
    if parent == '022342' and '平稳运原因说明转入' in rows:
        # The final caption fragment wraps into the explanation below the dates.
        rows = rows.replace('平稳运原因说明转入', '平稳运转入', 1)
        caption = caption.removesuffix('原因说明')
    for unit in ('人民币元', '元'):
        amounts = ''.join(f'限制{op}金额(单位:{unit})' for op in ops[:count])
        size = len(dates + amounts + caption)
        if _interleaved(rows[:size], dates + amounts, caption):
            reason = rows[size:]
            check(reason.startswith(label) and not re.search(
                r'限制|暂停|恢复|调整|[0-9]元|[0-9]\.[0-9]|[0-9]万|不超过|拒绝|起始日', reason[len(label):]))
            return day
    raise ValueError('Unverified date or amount rows')


_T_CODES = {'007466': '032123', '012761': '032061', '020156': '031725',
            '020466': '031894', '161907': '031607'}


def _printed_columns(table, parent, shares, kinds, action, cap, *, linear=False):
    check(len(shares) == len(kinds) and set(shares.values()) == set(kinds))
    check(table.count('是否') >= 1 and not re.search(
        r'恢复(?!大额申购\(含)|另行|合计|合并|分别|暂停办理|暂停接受|不办理|限制申购业务|上限|限额|'
        r'(?<![A-Z])类份额暂停|不适用|调整为|部分|负数|美元', table))
    names, sep, rest = table.partition('下属')
    check(sep)
    # The last two columns of a wrapped name may precede the first suffix.
    name_row, codes_row = rest.split('下属', 1)
    base = ''.join(next(c for c in shares if shares[c] == k) for k in kinds)
    row = _one(r'(\d{12,30})(?!\d)', codes_row)
    numbers = row[1]
    extra = numbers != base
    flags = '是' * len(kinds)
    cell = format(cap, ',.2f')
    cells = cell * len(kinds)
    printed = kinds
    if extra:
        check(parent in _T_CODES)
        t_code = _T_CODES[parent]
        if parent == '007466':
            check(numbers == base[:18] + t_code + base[18:])
            printed, flags, cells = ('ACITY' if linear else 'TACIY'), '是是是-是', cell * 3 + '-' + cell
        else:
            check(numbers == base + t_code)
            printed = 'ATC' if parent == '020466' and not linear else kinds + 'T'
            flags += {'020466': '是', '020156': '_', '161907': '否'}.get(parent, '-')
            cells += cell if parent == '020466' else '-'
    check(''.join(re.findall('[A-Z]', name_row.replace('ETF', ''))) == printed)
    prefix, marker, lower = codes_row.replace(numbers, '', 1).partition('是否')
    check(marker and re.fullmatch(r'(?:分级基金|分类基金|基金份额|基金)的交易代码该(?:分级基金|分类基金|类基金份额|基金)', prefix))
    approval = re.split('下属|该分级基金暂停', lower)[0]
    check(_one('[是否_-]+', approval)[0] == flags)
    approval = approval.replace(flags, '')
    verb = '限制' if action == '调整' else '暂停'
    if parent == '020456' and approval.startswith('调整'):
        verb = '调整'
    if parent == '020115':
        verb = '暂停/恢复'
    check(_operations(approval) == ALL and re.fullmatch(verb + r'(?:大额|\(大额\))' + _OPS + r'(?:业务)?', approval))
    if parent == '161907':
        ops = '申购(含转换转入、定期定额投资)'
        amounts = '100万元100万元' + ('-' if extra else '')
        check(lower.count(amounts) == 1 and lower.replace(amounts, '').replace(flags, '', 1) ==
              approval + '该分级基金暂停大额' + ops + '金额')
        check(names.count('100万元') == 1 and not re.search(r'\d+万?元', names.replace('100万元', '')))
        day = same_day(names, count=1)
        check(('暂停大额' + ops + '起始日暂停大额' + ops + '金额') in re.sub(_DAY, '', names.replace('100万元', '')))
        return day, extra
    count = {'007466': 3, '012761': 3, '020466': 3, '022342': 3, '020115': 2}.get(parent, 0)
    groups = re.findall(r'[0-9][0-9,._-]*', lower)
    check(groups == [cells] * count)
    expected = ''.join('下属' + ('分类' if parent == '020115' else '分级') +
                       '基金的限制' + op + '金额(单位:人民币元)' for op in ('申购', '转换转入', '定期定额投资')[:count])
    check(lower.replace(cells, '').replace(flags, '', 1) == approval + expected)
    return _main_rows(names, parent, cap, action), extra


_WITH_TRANSFER_OPS = r'申购\(含转换转入、定期定额投资\)'
_BOSERA_OPS = '申购、转换转入、定期定额投资'
_JIAOYIN_OPS = r'申购\(转换转入、定期定额投资\)'
_GUOTAI_OPS = '申购、定期定额投资及转换转入'
_PINGAN_OPS = r'申购\(含定期定额投资和转换转入\)'
_TAIKANG_OPS = r'申购\(含转换转入及定投\)'
_HUABAO_OPS = r'申购\(含定投及转换转入\)'
_TAIPING_OPS = '大额申购、大额转换转入、定期定额投资'


def _governing(pattern, notes):
    """Match from the start; the trailing contact/risk notice cannot change the rule."""
    match = re.match(pattern, notes)
    check(match)
    tail = notes[match.end():].replace('基金定期定额投资并不等于零存整取等储蓄方式', '')
    check(not re.search(_SCOPE + r'|机构投资|#|[A-Z]类|申购|赎回|转换|定投|定期定额|限额|限制|上限|'
                        r'适用|业务|恢复|暂停|合计|合并|另行|调整|生效|变更|拒绝|不予|确认失败|[0-9]月|20\d\d[-./年]', tail))
    return match


def _huatai(notes, title, parent, start, extra, cap):
    names = 'A、C、I、Y' if parent == '007466' else 'A、C、T' if extra and parent == '020466' else 'A、C'
    rule = rf'单日单个基金账户单笔或累计超过#\(不含#\)的{_WITH_TRANSFER_OPS}申请\({names}类份额合并计算\):'
    reject = (rf'如单日单个基金账户单笔{_WITH_TRANSFER_OPS}本基金的金额超过#\(不含#\),对[于]?该笔{_WITH_TRANSFER_OPS}申请,本公司有权拒绝;'
              rf'如单日单个基金账户多笔累计{_WITH_TRANSFER_OPS}本基金的金额超过#\(不含#\),对超过限额的该笔或多笔{_WITH_TRANSFER_OPS}申请,本公司有权拒绝。')
    normal = rf'大额{_WITH_TRANSFER_OPS}期间,本基金的赎回、转换转出等业务正常办理。'
    if '调整' in title:
        check(parent == '020466' and not extra and cap == 10_000_000)
        fund = re.escape(title.partition('调整')[0])
        pattern = (rf'自({_DAY})起,{fund}大额{_WITH_TRANSFER_OPS}业务限制金额由10万元调整为#,即自({_DAY})起限制'
                   + rule.replace('类份额', '份额') + reject +
                   rf'在本基金限制{normal}本基金恢复办理正常{_WITH_TRANSFER_OPS}的具体时间将另行公告。')
        m = _governing(pattern, notes)
        check(_day(m[1]) == _day(m[2]) == start)
        return None
    sort = ('如单个基金账户日累计申请金额超过#,按申请金额从大到小进行排序,若存在单笔金额超过#的申请,'
            r'则对该笔申请不超过#\(含#\)的部分予以确认,其余申请\(若有\)不予确认;'
            '若单笔金额均未超过#,则逐笔累加至符合不超过#限额的申请给予确认,其余不予确认。')
    pattern = rf'本基金于({_DAY})起暂停{rule}{sort}在本基金暂停{normal}本基金'
    continued = '日起限制' in notes
    if continued:
        check(parent in ('012761', '020466') and not extra)
        pattern += rf'于({_DAY})起限制{rule}{reject}'
    else:
        pattern += rf'将于({_DAY})起恢复办理正常{_WITH_TRANSFER_OPS}业务,届时将不再另行公告,敬请投资者留意。'
    if parent == '007466':
        pattern += '本基金Y类份额暂未开通转换业务。'
    if extra and parent != '020466':
        pattern += ('本基金于2026年11月30日新增T类基金份额,T类基金份额开放日常申购赎回日期将另行安排'
                    '并依照《公开募集证券投资基金信息披露管理办法》的有关规定在规定媒介公告。')
    m = _governing(pattern, notes)
    check(start == _day(m[1]) < _day(m[2]))
    return None if continued else until(start, _day(m[2]))


def _huabao_limit(notes, title, institution):
    name = re.escape(title.partition('暂停')[0])
    who = r'机构投资者\(包括机构和产品户,下同\)的' if institution else ''
    pattern = (rf'\(1\)为保护基金份额持有人利益,华宝基金管理有限公司\(以下简称“本基金管理人”\)决定自({_DAY})起将'
               rf'{name}\(以下简称“本基金”\)的{who}单日单个基金账户累计{_HUABAO_OPS}金额上限设置为#\(含\),'
               rf'本基金两类基金份额{_HUABAO_OPS}金额予以合并计算。如单日单个基金账户单笔{_HUABAO_OPS}')
    if '超过该基金' in notes:
        threshold = rf'超过该基金的{_HUABAO_OPS}金额上限\(不含\)'
        pattern += (rf'金额{threshold},本基金管理人将该笔申购不超过上限\(含上限\)金额的部分确认申购成功,'
                    rf'超过上限\(不含\)金额的部分将确认失败;如单日单个基金账户多笔累计{_HUABAO_OPS}合计金额{threshold},')
        ceiling = ''
    else:
        check(not institution)
        pattern += (r'本基金的金额超过#,本基金管理人将该笔申购不超过#\(含\)的部分确认申购成功,超过#的部分将确认失败;'
                    rf'如单日单个基金账户多笔累计{_HUABAO_OPS}本基金的合计金额超过#,')
        ceiling = r'#\(含\)'
    pattern += rf'则对{_HUABAO_OPS}申请按照申请金额从大到小排序,逐笔累加至符合不超过{ceiling}限额的申请确认成功,其余申请本基金管理人有权确认失败。'
    normal = rf'在本基金暂停大额{_HUABAO_OPS}业务期间,本基金的其他业务仍正常办理。'
    if '届时将另行公告' in notes:
        pattern += rf'\(2\){normal}恢复办理本基金的?大额{_HUABAO_OPS}业务的日期届时将另行公告。'
    else:
        check(not institution)
        pattern += rf'{normal}\(2\)({_DAY})起,本基金恢复办理大额{_HUABAO_OPS}业务,届时不再另行公告。'
    return _governing(pattern, notes)


def _dated_limit(parent, notes, title, start, extra, institution):
    if parent in ('019853', '021550'):
        daily = rf'单日每个基金账户的{_BOSERA_OPS}累计金额'
        m = _governing(
            rf'\(1\)({_DAY})至({_DAY}),本基金{daily}应不超过#\(本基金A,C两类基金份额申请金额予以合计\)。'
            rf'如{daily}超过#,本基金管理人有权拒绝。如投资者于({_DAY})15点之后申购、转换转入或定期定额投资上述基金,'
            rf'将适用上述限制安排,敬请投资者注意。\(2\)在本基金暂停大额{_BOSERA_OPS}业务期间,其它业务正常办理。'
            rf'本基金将于({_DAY})恢复办理大额{_BOSERA_OPS}业务。', notes)
        before, first, last, resume = map(date.fromisoformat, map(_day, (m[3], m[1], m[2], m[4])))
        check(first.isoformat() == start and before < first <= last < resume)
        check((first - before).days == 1 and (resume - last).days in (1, 3)
              and ((resume - last).days == 1 or last.weekday() == 4))
        return last.isoformat()
    if parent == '022342':
        period = rf'({_DAY})\(含\)期间暂停大额{_BOSERA_OPS}业务,'
        resume = rf'于({_DAY})\(含\)起恢复上述业务,届时将不再另行公告'
        m = _governing(
            rf'本基金于({_DAY})\(含\)至{period}{resume}。2\.其他需要提示的事项\(1\)为保护份额持有人的利益,'
            rf'保障基金平稳运作,本基金自({_DAY})\(含\)起至{period}对长盛中证红利低波动100指数'
            r'\(A类基金代码:022342,C类基金代码:022343\)单日单个基金账户单笔或多笔合计高于#的申购、转换转入及定期定额投资'
            r'业务进行限制,如单日单个基金账户A类、C类单笔或多笔合计申购、转换转入及定期定额投资的金额高于#的,'
            rf'本基金管理人有权拒绝。{resume}[。,]\(2\)暂停大额申购、转换转入及定期定额投资业务期间,本基金的其他业务正常办理。', notes)
        check(start == _day(m[1]) == _day(m[4]) and _day(m[3]) == _day(m[6]))
        check(_day(m[2]) == _day(m[5]) == until(start, _day(m[3])))
        return _day(m[2])
    if parent == '020156':
        m = _governing(
            r'对于当日单个基金账户单笔或多笔累计申购、转换转入及定期定额投资的金额\(本基金各类基金份额的申请金额予以合计\)'
            rf'超过#\(不含\)的申请,本基金管理人有权拒绝。2其他需要提示的事项1、在本基金上述暂停大额{_JIAOYIN_OPS}业务期间,'
            rf'本基金的赎回\(转换转出\)业务正常进行。2、自({_DAY})起,本基金将恢复办理大额{_JIAOYIN_OPS}业务,届时不再另行公告。', notes)
        return until(start, _day(m[1]))
    if parent == '161907':
        pool = r'\(A类及C类份额(?:合并计算|单日申购金额合并计算不超过#)\)'
        check(notes.count('合并计算') == 1)
        prefix = r'本基金T类份额暂未开放申购、赎回业务。2\.其他需要提示的事项' if extra else ''
        _governing(
            rf'{prefix}\(1\)自({_DAY})起,投资者在本基金所有销售机构\(包括代销及直销渠道\)办理本基金(?:{pool})?的{_WITH_TRANSFER_OPS}业务时,'
            rf'单日单个基金账户单笔或多笔累计金额日{_WITH_TRANSFER_OPS}限额为#\(不含#\)。对超过#(?:{pool})?部分的申请基金管理人有权拒绝。'
            rf'\(2\)在暂停本基金的大额{_WITH_TRANSFER_OPS}期间,本基金的赎回及转换转出等业务正常办理。本基金恢复大额{_WITH_TRANSFER_OPS}业务的具体时间将另行公告。', notes)
        check(_day(_one(_DAY, notes)[0]) == start)
        return None
    if parent == '020456':
        ceiling = rf'累计{_PINGAN_OPS}的最高金额为#\(含\)'
        m = _governing(
            rf'根据法律法规和基金合同的相关规定,平安基金管理有限公司\(以下简称“本公司”\)决定从({_DAY})\(含\)起暂停'
            rf'平安上证红利低波动指数型证券投资基金\(以下简称“本基金”\)的大额申购、定期定额投资和转换转入业务,'
            rf'本基金单日单个基金账户{ceiling}\(本基金A类、C类、E类基金份额申请金额予以合并计算\)。'
            rf'如单日每个基金账户单笔或累计{_PINGAN_OPS}本基金的金额超过#,本基金管理人有权将部分或全部予以拒绝,'
            rf'但本基金管理人认为相关申请不会影响基金平稳运作的除外。本基金自({_DAY})\(含\)起,将恢复大额申购、定期定额投资和转换转入业务,'
            rf'即取消对“单日每个基金账户{ceiling}”的限制。', notes)
    elif parent == '021701':
        daily = rf'单日每个基金账户的累计{_GUOTAI_OPS}业务的金额'
        m = _governing(
            rf'自({_DAY})起,对本基金的{_GUOTAI_OPS}业务的金额进行限制。{daily}不应超过#\(不同份额类别{_GUOTAI_OPS}业务的申请金额合并计算\),'
            rf'如{daily}超过#,本基金管理人将有权部分或全部确认失败。二、其他需要提示的事项在本基金限制大额{_GUOTAI_OPS}业务期间,'
            rf'本基金的赎回等业务正常办理。本基金管理人自({_DAY})起,恢复接受单个基金账户对本基金的单日累计申购金额#以上的{_GUOTAI_OPS}'
            '业务申请,届时本基金管理人不再另行公告。', notes)
    elif parent == '020115':
        m = _governing(
            rf'\(1\)本基金暂停大额{_WITH_TRANSFER_OPS}业务期间,除大额{_WITH_TRANSFER_OPS}外的其他业务仍照常办理;\(2\)自({_DAY})\(含\)起,'
            rf'单个投资人单日累计{_WITH_TRANSFER_OPS}本基金A类和C类基金份额的申请金额合计不应超过#\(申购、转换转入和定期定额投资的申请合并计算\),'
            rf'如申请金额超过上述限制,本公司有权部分或全部拒绝;\(3\)自({_DAY})\(含\)起,本基金恢复大额{_WITH_TRANSFER_OPS}业务,届时本公司将不再另行公告;', notes)
    elif parent == '023321':
        m = _huabao_limit(notes, title, institution)
    elif parent == '021415':
        total = rf'如投资者单日单个基金账户累计{_TAIKANG_OPS}本基金A类或C类基金份额金额合计'
        m = _governing(
            rf'1\)自({_DAY})起,本基金将对大额{_TAIKANG_OPS}业务进行限制,单日单个基金账户的累计{_TAIKANG_OPS}本基金A类或C类基金份额总金额均应不高于#'
            rf'\(本基金A类、C类基金份额申请金额分别计算\)。{total}小于或等于#,本基金注册登记人将予以确认成功;'
            rf'{total}大于#,本基金注册登记人将有权确认失败。如投资者单日单个基金账户多笔{_TAIKANG_OPS}本基金,则本基金注册登记人有权按金额'
            rf'从大到小逐笔排序,先剔除超过#\(不含#\)的某笔申请,再逐笔累加至符合本基金A类或C类基金份额均不高于#限额的申请给予确认。'
            rf'2\)本基金限制大额{_TAIKANG_OPS}业务期间,其他业务仍正常办理。3\)本基金(?:将于({_DAY})起恢复办理正常{_TAIKANG_OPS}业务,届时将不再另行公告'
            rf'|恢复大额{_TAIKANG_OPS}业务公告的具体时间将另行公告),敬请投资者留意。', notes)
    else:
        check(parent == '023182')
        daily = r'单日(单个)?基金账户单笔或多笔累计'
        m = _governing(
            rf'\(1\)为保护基金份额持有人利益,自({_DAY})起,本基金管理人对太平中证红利指数型证券投资基金的{daily}高于#的{_TAIPING_OPS}业务进行限制;'
            rf'如{daily}申请金额高于#的,本基金管理人有权拒绝。\(2\)在暂停{_TAIPING_OPS}业务期间,本基金赎回等其他业务仍照常办理。'
            rf'\(3\)恢复办理本基金的{_TAIPING_OPS}业务的日期,本基金管理人届时将另行公告。', notes)
        check(_day(m[1]) == start and m[2] == m[3])
        return None
    check(_day(m[1]) == start)
    return until(start, _day(m[2])) if m.lastindex == 2 else None


def printed_cap(body, title, parent, shares, published, *, linear=False):
    cover, sep, content = body.partition('公告基本信息')
    check(sep and re.fullmatch(rf'(?:公告送出日期:?{_DAY})?(?:1[.、]?|一、)', cover))
    table, _, notes = re.split(r'(注:|[二2][.、]?其他需要提示的事项)', content, maxsplit=1)
    fund = _one(r'^基金名称([^。;:]{1,90}?)基金简称', table)[1]
    prefix = title.split('暂停')[0].split('调整')[0]
    check(prefix in (fund, '关于' + fund) or parent == '020156' and prefix == '交银施罗德基金管理有限公司关于' + fund
          or parent == '023182' and prefix == fund + '基金')
    check(body.count('基金主代码') == 1 and body.count('基金代码') == (2 if parent == '022342' else 0))
    check(not re.search(_SCOPE + '|机构投资|非个人|[A-Z]类(?:基金)?份额', table))
    check(not re.search(_SCOPE, title) and re.search(r'(?:大额|\(大额\))申购', title))
    if parent == '022342':
        title = title.replace('大额申购转换转入定期定额投资', '大额申购、转换转入、定期定额投资')
    if parent == '023182':
        title = title.replace('暂停(大额)申购', '暂停大额申购')
    action, ops = _heading(title)
    check(ops == ALL and (action == '暂停' or action == '调整' and parent == '020466'))
    check(('及恢复' in title) == (parent in ('020115', '020156')))
    institution = '机构投资者' in title
    check(not institution or parent == '023321')
    if parent in JOINT:
        kinds, cap, _ = JOINT[parent]
    else:
        kinds, cap = 'AC', 500_000 if parent == '023182' else 100_000
    if institution:
        cap = 5_000_000
    if parent in ('012761', '020466') and action == '暂停':
        # Both stages and every printed cell must carry the same reviewed cap.
        first = re.search(r'单笔或累计超过(10|100|1000)万元', notes)
        check(first and (parent == '020466' or first[1] != '10'))
        cap = int(first[1]) * 10000
    start, extra = _printed_columns(table, parent, shares, kinds, action, cap, linear=linear)
    check(start >= published)
    check('旧额' not in notes)
    if action == '调整':
        check(notes.count('由10万元调整为1000万元') == 1)
        notes = notes.replace('由10万元调整为', '由旧额调整为')
    notes = re.sub(r'(?<=若存在单笔金额超过)([0-9]+)万的申请', r'\1万元的申请', notes)
    notes = _amounts(notes, cap).replace('由旧额调整为', '由10万元调整为')
    if parent in ('007466', '012761', '020466'):
        end = _huatai(notes, title, parent, start, extra, cap)
    else:
        end = _dated_limit(parent, notes, title, start, extra, institution)
    if institution:
        return 'IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    events = _events(shares, ALL, effect='LIMITED', day=start, end=end, capacity=Decimal(cap))
    if parent in ('021415', '023182'):
        return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP', [
        dict(e, aggregation=COMBINED_AGGREGATION, aggregation_codes=sorted(shares),
             inclusive=parent != '161907') for e in events]
