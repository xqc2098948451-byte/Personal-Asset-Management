"""Catalog-bound supplementary layouts for dividend and gold notices."""
import re
from datetime import date
from decimal import Decimal

from .common import _compact, _day, _events, _matching_heading, _normalized_heading, _one, _operations
from .patterns import _DAY, _PUBLICATION_DAY
from .us_equity import monitor as replay_v9
from .v62 import _identity
from .v62_tables import ALL, PD, check, until
from .v8 import _FOOTER
from .v8_caps import _T_CODES, printed_cap

_T = r'T类(?:基金)?份额|联接(?:基金)?T(?![A-Z])'
_INSTITUTION = r'(?:机构|非个人)(?:投资者|投资人|客户)|非自然人'
_DIRECT = 'MANAGER_OWN_DIRECT'
_DASH = str.maketrans('—–−－‐_', '------')


def _fund_name(parent):
    from ..dividend_live_nav import catalog as dividend
    from ..gold_catalog import catalog as gold
    name = (dividend()['parents'][parent]['fund_name'] if parent in dividend()['parents']
            else gold()['parents'][parent]['name'])
    return _normalized_heading(_compact(name))


def _page_layout(parent, title, body):
    """Handle page numbers extracted before the page, including inside wrapped words."""
    if parent in ('023321', '028257') and body.startswith('1' + title):
        body = body[1:]
        if parent == '023321':
            body = body.replace('确认失2败', '确认失败')
    if parent == '161907' and body.startswith('-1-' + title):
        body = body[3:].replace('事项-2-(1)', '事项(1)').replace('万元--2-资)金额', '万元-资)金额')
        body = body.replace('万元-2-2.其他需要提示的事项', '万元2.其他需要提示的事项', 1)
    if parent not in ('007466', '012761', '020466', '008163', '012643', '020456', '021388'):
        return body
    pages = re.findall(r'第(\d{1,2})页,?共(\d{1,2})页', body)
    if not pages:
        return body
    first, total = map(int, pages[0])
    check(first in (1, 2) and first <= total <= 12 and len(pages) <= total - first + 1)
    check(pages == [(str(i + first), str(total)) for i in range(len(pages))])
    # Some extracted IPO notices end in the fee schedules, after the opening clauses.
    check('开放日常申购' in title or pages[-1][0] == str(total))
    if parent == '008163':
        check(total == 2 and first == 1 and body.startswith('第1页共2页' + title))
        return body.removeprefix('第1页共2页').replace('第2页共2页1公告基本信息', '1公告基本信息', 1)
    check(body.startswith(title))
    repeat = re.escape(title)
    if parent == '012761' and title.endswith('业务的公告'):
        repeat = re.escape(title[:-3]) + '(?:金额限制)?的公告'
    content = re.sub(repeat + r'第\d{1,2}页,?共\d{1,2}页', '', body[len(title):])
    content = re.sub(rf'^第1页,?共{total}页', '', content)
    if parent == '020466' and '调整大额申购' in title:
        # The merged caption can precede all three dates. Put it after the dates
        # so the existing interleaved-row verifier still checks every label.
        caption = '调整相关业务的起始日、金额及原因说明'
        dates = ''.join(rf'限制{op}起始日{_DAY}' for op in ('大额申购', '大额转换转入', '定期定额投资'))
        content = re.sub(rf'{caption}({dates})(?=限制申购金额)', r'\1' + caption, content, count=1)
    return title + content.removeprefix(title)


def _t_opening(parent, shares, body, stamp):
    """Only T has a printed code. The preceding dashes represent the tracked classes."""
    row = _one(r'基金简称[^。:]{1,65}联接T下属分级基金的交易代码(03\d{4})'
               r'该分级基金是否开放申购、赎回\(定期定额投资\)(-+)是(?![是否-])', body)
    check(row[1] == _T_CODES[parent] and row[1] not in shares and len(row[2]) == len(shares))
    check(body.count('交易代码') == 1 and not re.search(r'[ACIY]类(?:基金)?份额(?:自[^。;]{1,15}起)?(?:暂停|开放|恢复)', body))
    day = _start(body)
    check(day >= stamp and day == _day(_one(rf'本基金T类基金份额自({_DAY})起开放日常申购', body)[1]))
    check(all(_start(body, op) == day for op in ('赎回', '转换转入', '转换转出', '定期定额投资')))
    return _outside('OUTSIDE_CNY_QUERY_SCOPE')


def _cmf_cap(body, title, shares, stamp):
    """The A/C/E rows print separate ceilings. The DCA amount follows the table."""
    fund = '招商中证红利交易型开放式指数证券投资基金联接基金'
    ops = '大额申购(含定期定额投资)和转换转入业务'
    check(title == '关于暂停' + fund + ops + '的公告')
    table, sep, notes = body.partition('2、其他需要提示的事项')
    check(sep and '基金名称' + fund + '基金简称' in table)
    codes, label = _columns(table, shares)
    check(codes == ['012643', '012644', '016363'] and label.startswith('暂停/恢复(大额)申购'))
    check(not re.search('机构投资|非个人|个人投资|直销|代销|另有|仅限|合并|合计|除外|美元', body))
    day = _start(table, '暂停大额申购')
    check(day >= stamp and all(_start(table, '暂停大额' + op) == day for op in ('转换转入', '定期定额投资')))
    for op in ('申购', '转换转入'):
        key = '限制' + op + '金额(单位:人民币元)'
        check(table.count(key) == 2 and '下属分级基金的' + key + '100,000.00' * 3 in table)
        check(key + '100,000.00' in table.partition('下属')[0])
    check(table.endswith('限制定期定额投资金额:100,000.00元') and table.count('100,000.00') == 9)
    check(not re.search(r'\d[\d,.]*元|\d[,.]\d', table.replace('100,000.00', '')))
    rule = _one(rf'招商基金管理有限公司决定自({_DAY})起暂停{fund}\(以下简称“本基金”\)的{re.escape(ops)},'
                rf'如单日单个基金账户单笔或累计申请金额超过10万元,本基金有权部分或全部拒绝。'
                rf'({_DAY})起恢复本基金的{re.escape(ops)},届时将不再另行公告。', notes)
    check(_day(rule[1]) == day and not re.search('申购|定投|转换转入|限额|暂停|恢复|上限', notes.replace(rule[0], '')))
    return _events(codes, ALL, effect='LIMITED', day=day, end=until(day, _day(rule[2])), capacity=Decimal(100000))


def _columns(body, shares):
    """Reconcile wrapped code and yes/no rows before dropping untracked T columns."""
    row = _one(r'交易代码:?((?:\d{6}-?){1,40})(?!\d)|((?:\d{6}-?){1,40})(?:别的)?交易代码', body)
    codes = re.findall(r'\d{6}', row[1] or row[2])
    check(len(set(codes)) == len(codes))
    names = re.split('基金简称|份额简称|基金份额类别简称|下属基金份额的简称', body[:row.start()])[-1]
    labels = re.findall('[ACEITY]', re.sub('ETF|QDII|A500|A股|LOF|CNY', '', names))
    if labels:
        check(len(labels) == len(codes) and len(set(labels)) == len(labels))
    elif '基金简称' in body[:row.start()]:
        check(not re.search(r'[A-Z]类', names))
    for i, code in enumerate(codes):
        if code in shares:
            check(not labels or labels[i] == shares[code])
        else:
            check(code.startswith('03') and labels and labels[i] == 'T')
    approval = _one(r'是否([^。;:]{1,80})', body[row.end():].split('注:')[0].split('其他需要提示')[0])
    flags = _one(r'[是否-]+', approval[1])[0]
    check(len(flags) == len(codes) and '是' in flags)
    return [c for c, f in zip(codes, flags) if c in shares and f == '是'], approval[1]


def _start(body, op='申购'):
    return _day(_one(rf'{op}(?:业务)?起始日:?({_DAY})', body)[1])


def _channel_pause(body, title, shares, stamp):
    # A direct-only suspension does not by itself establish agency availability.
    check('C类' in title and '暂停' in title and '大额' not in title + body)
    check(not re.search('A类|另有|限额|机构投资者|仅限|除外|恢复', body))
    clause = _one(rf'自({_DAY})起,?(?:本公司)?直销(?:机构|渠道|中心)暂停(?:办理|接受)?'
                  r'(?:本基金)?C类(?:基金)?份额的?(申购(?:[、及和](?:定投|定期定额投资))?)(?:业务)?[,。;]', body)
    agent = _one(r'(?:代销机构|非直销渠道)(?:正常办理|继续办理|开放)(?:本基金)?C类(?:基金)?份额的?'
                 r'(申购(?:[、及和](?:定投|定期定额投资))?)(?:业务)?[。;]', body)
    day, ops = _day(clause[1]), _operations(clause[2])
    check(day >= stamp and ops == _operations(agent[1]) == _operations(title))
    check(body.count('暂停') == 1 and '不办理' not in body)
    codes = [c for c in shares if shares[c] == 'C']
    return (_events(codes, ops, effect='SUSPENDED', day=day, channel=_DIRECT)
            + _events(codes, ops, effect='OPEN', day=day, channel='OTHER'))


def _conversion_identity(body):
    """Exclude only verified transfer-counterparty rows from the parent-code check."""
    start = '5.2.1适用基金本基金可以与本管理人旗下已开通转换业务的基金转换,包括:'
    before, marker, rest = body.partition(start)
    if not marker:
        return body
    rows, end, after = rest.partition('等。参加基金转换的具体基金以各销售机构的规定为准')
    check(end and rows.startswith('1.平安') and '5.2.2办理机构' in after)
    # Page numbers may be attached to the next ordinal. Every code must still
    # belong to an entire named row. Retain all text for the other scope checks.
    leftover, count = re.subn(r'\d{1,5}\.平安[\u4e00-\u9fffA-Za-z0-9().-]{1,75}?\((?:[A-Z]类,)?基金代码\d{6}\)', '', rows)
    check(not leftover and count == rows.count('基金代码') and '基金主代码' not in rows)
    return before + marker + end + after


def _pingan_conditions(body):
    """Recognize contingent clauses without discarding any later operative rule."""
    risk = '拒绝或暂停申购的情形发生下列情况时,基金管理人可拒绝或暂停接受投资人的申购申请:'
    before, marker, rest = body.partition(risk)
    if marker:
        for clause in (
            '目标ETF暂停基金资产估值', '目标ETF暂停申购或二级市场交易停牌', '基金管理人认为有必要暂停本基金申购的情形',
            '发生基金合同规定的暂停基金资产估值情况时,基金管理人可暂停接受投资人的申购申请',
            '经与基金托管人协商确认后,基金管理人应当暂停接受基金申购申请',
            '某笔或某些申购申请超过基金管理人设定的基金总规模、单日净申购比例上限、单个投资人单日或单笔申购金额上限的',
            '发生上述第(6)、(10)项以外的暂停申购情形之一且基金管理人决定暂停接受投资人申购申请时,'
            '基金管理人应当根据有关规定在规定媒介上刊登暂停申购公告',
            '在暂停申购的情况消除时,基金管理人应及时恢复申购业务的办理',
        ):
            rest = rest.replace(clause, '', 1)
        body = before + rest
    # Redemption delays and underlying ETF trading halts do not suspend purchases.
    return re.sub(r'暂停(?:接受(?:投资人|基金份额持有人)的?|本基金)?赎回|暂停接受基金赎回申请|'
                  r'暂停基金资产估值|目标ETF暂停交易或赎回', '', body)


def _direct_exclusions(body, parent):
    """Distinguish a current outlet restriction from conditional prospectus clauses."""
    note = r'(?:本基金)?C类(?:基金)?份额(?:目前)?暂不(?:通过|在)(?:本公司|基金管理人)?直销(?:机构|渠道|中心)(?:办理申购|销售|发售)'
    if parent == '028257':
        note += (r'|本基金C类基金份额暂不开通直销机构\(含直销中心、线上直销系统\)申购、定期定额投资和转换业务,'
                 r'后续在直销机构开通相关业务的具体情况将另行公告。')
    remainder, count = re.subn(note, '', body)
    remainder = remainder.replace('但基金管理人根据法律法规、中国证监会的要求或基金合同的规定公告暂停申购、赎回时除外。', '')
    if parent == '028257':
        remainder = remainder.replace('对单个投资者的累计持有份额暂不设上限限制。', '')
        remainder = remainder.replace('当接受申购申请对存量基金份额持有人利益构成潜在重大不利影响时,基金管理人应当采取设定单一投资者'
                                      '申购金额上限或基金单日净申购比例上限、拒绝大额申购、暂停基金申购等措施,切实保护存量基金份额持有人的合法权益。', '')
        remainder = _pingan_conditions(remainder)
    else:
        remainder = remainder.replace('因此暂停基金转换的情形适用于该基金基金合同关于暂停或拒绝申购、暂停赎回和巨额赎回的有关规定。', '')
        remainder = remainder.replace('其他销售机构另有规定高于本公司最低转换限额的,从其规定', '')
        remainder = remainder.replace('法律法规、中国证监会另有规定的除外。', '').replace('代销机构另有规定的,从其规定', '')
    check(not re.search(r'(?<!本公告)仅(?:向|对|面向|接受)|不接受|不适用|不再办理|停止办理|'
                        r'暂停赎回(?:及|和|、)(?:申购|定投|定期定额投资)', body))
    check(not re.search(r'(?<!不设)申购金额上限|单日[^。;]{0,24}限额|拒绝大额申购', remainder))
    check(not re.search('暂不|暂停|不开放|仅限|除外|申购限额为|不得超过|不办理|不受理|不超过|另有|上限为', remainder))
    return count


def _open(body, title, shares, parent, stamp):
    codes, label = _columns(body, shares)
    check(set(codes) == set(shares) and '开放' in label and '不开放' not in label)
    check(not re.search('暂停|恢复|调整|大额|[A-Z]类份额', title))
    day = _start(body)
    check(day >= stamp)
    check(all(_day(d) == day for d in re.findall(rf'(?:赎回|转换转出)起始日:?({_DAY})', body)))
    ops = list(_operations(title))
    for name, op in (('定期定额投资', 'DCA'), ('转换转入', 'TRANSFER_IN')):
        if op in ops or name + '起始日' in body:
            check(_start(body, name) == day)
            if op not in ops:
                ops.append(op)
    count = _direct_exclusions(body, parent)
    if parent == '029088' and '9.其他需要提示的事项' in body:
        check(count == 1 and set(ops) == set(ALL))
    if parent == '028257' and '基金名称平安中证A500' in body:
        check(count == 1 and set(ops) == set(ALL))
    if count:
        check(count == 1)
        if parent == '029088':
            check('本基金C类基金份额暂不通过直销机构发售,C类基金份额后续在直销机构上线的具体情况将另行公告。' in body)
            check(_day(_one(rf'本基金自({_DAY})起开通转换及定期定额投资业务', body)[1]) == day)
        a, c = [k for k in codes if shares[k] == 'A'], [k for k in codes if shares[k] == 'C']
        return (_events(a, ops, effect='OPEN', day=day)
                + _events(c, ops, effect='SUSPENDED', day=day, channel=_DIRECT)
                + _events(c, ops, effect='OPEN', day=day, channel='OTHER'))
    return _events(codes, ops, effect='OPEN', day=day)


def _gold(parent, shares, title, body, stamp):
    if parent == '000218' and '国泰黄金' in title and 'E类' in title and '大额申购' in title:
        check(shares.get('022502') == 'E' and '定期定额投资' in title)
        check(not re.search('恢复|取消|除外|合并|直销|代销|机构|仅限|美元|[AC]类|不含|截至', title + body))
        day = _start(body)
        check(day >= stamp and all(_day(d) == day for d in re.findall(rf'(?:自|起始日):?({_DAY})', body)))
        cap = _one(r'E类(?:基金)?份额\(基金代码:?022502\)单个开放日每个基金账户的累计申购'
                   r'\(含定期定额投资\)金额不得超过([1-9]\d{0,7})(万?)元', body)
        amount = Decimal(cap[1]) * (10000 if cap[2] else 1)
        for op in ('申购', '定期定额投资'):
            printed = _one(rf'限制{op}金额(?:\(单位:人民币元\))?([\d,]+(?:\.\d+)?)', body)
            check(Decimal(printed[1].replace(',', '')) == amount)
        check(body.count('不得超过') == 1)
        return _events(['022502'], PD, effect='LIMITED', day=day, capacity=amount)
    if parent == '160719' and '嘉实黄金' in title:
        if '提示' in title and '暂停申购' in title:
            check(re.search(r'(?:继续|仍然|仍)暂停(?:办理)?(?:本基金的?)?申购', body))
            check(not re.search(r'大额|限额|[0-9]元|恢复[^。;]{0,40}(?:自|起|起始日)', body))
            day = _day(_one(rf'自({_DAY})起(?:\(含[^)]{{1,15}}\))?,?暂停(?:办理)?(?:本基金的?)?申购'
                            r'\(含(?:定期定额投资|定投)\)', body)[1])
            check(day <= stamp and '另行公告' in body)
            return _events(shares, PD, effect='SUSPENDED', day=day)
        if '大额申购' in title and '调整' in title:
            day = _start(body)
            remaining = body.replace('恢复办理本基金的正常申购(含定期定额投资)的具体时间将另行公告。', '', 1)
            check(day >= stamp and '恢复' not in remaining and '定期定额投资' in body)
            amount = _one(r'单个开放日每个基金账户的累计申购\(含定期定额投资\)金额不得超过([1-9]\d{0,8})(?:\.00)?元', body)[1]
            check(all(Decimal(v) == Decimal(amount) for v in re.findall(r'([\d.]{1,18})元', body)))
            check(all(_day(d) == day for d in re.findall(rf'(?:自|起始日)({_DAY})', body)))
            for name in ('申购', '定期定额投资'):
                check(re.search(rf'限制{name}金额(?:\(单位:人民币元\))?{amount}(?:\.00)?(?![\d.])', body))
            return _events(shares, PD, effect='LIMITED', day=day, capacity=Decimal(amount))
    if parent not in ('161116', '164701') or '暂停申购' not in title or '赎回' in title:
        return None
    codes, label = _columns(body, shares)
    check('暂停' in label and '大额' not in body and '美元' not in body and '限额' not in body)
    day = _start(body)
    check(day >= stamp and set(_operations(title)) == set(PD))
    if '定期定额投资起始日' in body:
        check(_start(body, '定期定额投资') == day)
    if parent == '161116':
        check('易方达黄金主题' in title and 'A类人民币份额' in title and codes == [parent])
        check(re.search(rf'自{_DAY}起,?暂停(?:办理)?本基金A类人民币份额的?申购', body))
        check(_day(_one(rf'自({_DAY})起,?暂停', body)[1]) == day)
    else:
        check('汇添富黄金' in title and set(codes) == set(shares) and '定期定额投资起始日' in body)
    check(not re.search(r'恢复[^。;]{0,35}(?:起始日|20\d\d年)|自[^。;]{0,20}起恢复', body))
    return _events(codes, PD, effect='SUSPENDED', day=day)


def _outside(reason):
    return dict(disposition='IRRELEVANT', reason=reason, events=[])


def _printed_rules(parent, shares, title, heading, body, stamp, layout_changed):
    # Resolve the publication and heading before retrying the legacy table grammar.
    if parent == '008163' and 'T类份额暂不涉及' in body:
        check('A类、C类、I类基金份额' in title and '非个人投资者' in body)
        check('仅涉及A类、C类和I类份额,T类份额暂不涉及。' in body)
        check('下属基金份额的代码008163008164021056031971该基金份额是否' in body)
        check(re.search(r'该基金份额是否(?:恢复|暂停)是是是-注:', body))
    if parent == '161907' and '大额申购' in title and '联接T' in body:
        check('交易代码161907015558031607该分级基金是否' in body)
    if parent == '012643' and title.startswith('关于暂停招商') and not re.search(_INSTITUTION, title + body):
        events = _cmf_cap(body, title, shares, stamp)
        return dict(disposition='PARSED', reason='EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events=events)
    if layout_changed and not re.search('开放(?:日常)?申购', title):
        check(_fund_name(parent) in _normalized_heading(heading))
        replay = replay_v9(parent, shares, title, heading + body, stamp)
        if replay['disposition'] != 'PENDING':
            return replay
    if parent in ('007466', '020466') and '暂停大额申购' in title and '联接T' in body:
        check(_fund_name(parent) in _normalized_heading(heading))
        footer = _FOOTER.search(body)
        if footer:
            check(_day(footer[1]) == stamp)
            body = body[:footer.start(1)]
        disposition, reason, events = printed_cap(body, title, parent, shares, stamp, linear=True)
        return dict(disposition=disposition, reason=reason, events=events)
    return None


def _extension(parent, shares, title, text, published, previous):
    body = _compact(text).translate(_DASH)
    title = _compact(title).translate(_DASH).replace('T类份额类份额开放', 'T类份额开放')
    original = body
    body = _page_layout(parent, title, body)
    heading = _matching_heading(body, title)
    check(heading and '申购' in title and not re.search('更正|补充|延期', title))
    body = body.removeprefix(heading)
    label = re.search(rf'公告送出日期:?({_PUBLICATION_DAY})', body)
    stamp = _day(label[1]) if label else published
    if stamp != published:
        check(abs((date.fromisoformat(stamp) - date.fromisoformat(published)).days) == 1)
        check(re.findall(r'基金主代码:?(\d{6})(?!\d)', body) == [parent])
        check(_fund_name(parent) in _normalized_heading(heading + body)
              or parent == '161116' and '易方达黄金主题' in heading
              and '易方达基金管理有限公司' + label[1] in body)
    identity = body
    if parent == '028257' and '开放申购' in title and '5.2.1适用基金' in body:
        check(_fund_name(parent) in _normalized_heading(heading))
        identity = _conversion_identity(body)
    if re.search(_T, title) and re.search(rf'基金主代码:?{parent}(?!\d)', body):
        identity = re.sub(rf'(?:{_T})\(基金代码:?03\d{{4}}\)', 'T类份额', body)
    if parent == '000218' and shares.get('022502') == 'E':
        identity = re.sub(r'E类(?:基金)?份额\(基金代码:?022502\)', 'E类份额(022502)', identity)
    _identity(text, identity, heading, parent, shares, stamp, v8=True)
    printed = _printed_rules(parent, shares, title, heading, body, stamp, heading + body != original)
    if printed is not None:
        return printed
    for day in re.findall(_DAY, body):
        _day(day)
    if re.search(_T, title) and not re.search(r'[ACEIY](?:类|、)|联接[ACEIY]', title):
        if parent in ('007466', '012761', '020466') and 'T类份额开放日常申购' in title:
            return _t_opening(parent, shares, body, stamp)
        if '交易代码' in body:
            codes, _ = _columns(body, shares)
            check(not codes and re.search(r'03\d{4}', body))
            check(not re.search(r'[ACEIY]类(?:基金)?份额(?:自[^。;]{1,15}起)?(?:暂停|开放|恢复)', body))
        else:
            check(re.search(_T, body) and not re.search(r'[ACEIY]类|联接[ACEIY]', body))
        return _outside('OUTSIDE_CNY_QUERY_SCOPE')
    if re.search(_INSTITUTION, body) and re.search('暂停|调整|恢复|限制|取消', title):
        residual = re.sub(_INSTITUTION, '', title + body)
        residual = re.sub(r'个人(?:投资者|投资人|客户)[^。;]{0,24}不受(?:上述限制|影响)', '', residual)
        check(not re.search('个人|自然人|全体投资者|所有投资者|除外|不包括|并非|另有|另将|同时', residual))
        for sentence in re.split('[。;]', body):
            cancelled, resume, restored = sentence.partition('恢复')
            if resume and '取消' in cancelled:
                check(_operations(cancelled) == _operations(restored) == _operations(title))
            if re.search(r'(?:起,?|决定|将)(?:暂停|调整|限制|恢复|取消)|'
                         r'^(?:本基金)?(?:暂停|调整|限制|恢复|取消)(?!原因)|单日[^。;]{0,45}不得超过', sentence):
                check(re.search(_INSTITUTION, sentence))
        check(re.search(rf'(?:{_INSTITUTION})[^。;]{{0,60}}(?:申购|限额|定投)|'
                        rf'(?:暂停|限制|调整|恢复|取消)[^。;]{{0,40}}(?:{_INSTITUTION})', body))
        return _outside('OUTSIDE_PERSONAL_INVESTOR_SCOPE')
    normalized = re.sub(r'(?<![零壹贰叁肆伍陆柒捌玖拾佰仟万亿\d])([壹伍])佰万(?=(?:人民币)?元)',
                        lambda m: '100万' if m[1] == '壹' else '500万', text)
    normalized = re.sub(r'交易代码:?([0-9]{6}(?:[-—–‐][0-9]{6}){1,39})(?!\d)',
                        lambda m: '交易代码' + re.sub(r'\D', '', m[1]), normalized)
    if (normalized != text or stamp != published) and not (parent == '028257' and '直销' in body):
        replay = replay_v9(parent, shares, title, normalized, stamp)
        if replay['disposition'] != 'PENDING':
            return replay
    if re.search(r'机构客户|非个人|机构投资者|仅限|部分渠道', body) and not re.search('开放(?:日常)?申购', title):
        return previous
    if parent == '028257' and '暂停' in title and '直销' in body:
        events = _channel_pause(body, title, shares, stamp)
    elif re.search('开放(?:日常)?申购', title) and parent in ('028257', '029088'):
        events = _open(body, title, shares, parent, stamp)
    else:
        events = _gold(parent, shares, title, body, stamp)
    if not events:
        return previous
    reason = 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP' if events[0]['limit'] else 'EXPLICIT_OPERATION_RULE'
    return dict(disposition='PARSED', reason=reason, events=events)


def monitor(parent, shares, title, text, published, parser_version):
    from ..purchase_monitor_scope import universe

    previous = replay_v9(parent, shares, title, text, published, parser_version)
    entry = universe().get(parent)
    if not entry or entry['pool'] == 'US_EQUITY' or shares != entry['shares']:
        return previous
    if previous['disposition'] == 'PENDING' and re.search('旗下|部分基金|下列基金|以下基金', title):
        from .us_equity import _umbrella_rules, _monitor_rows, umbrella_shares
        heading, body = _compact(title), _compact(text)
        dates = re.findall(rf'公告送出日期:?({_PUBLICATION_DAY})', body)
        if (body.startswith(heading) and '申购' in heading and dates
                and not re.search(r'更正|补充|延期|机构投资者|非个人|仅限', body)):
            try:
                codes = umbrella_shares(parent, body.removeprefix(heading))
                rules = _umbrella_rules(parent, heading, body, sorted(codes)) if codes else None
                if (rules and all(_day(d) == published for d in dates)
                        and all(rule['effective_date'] >= published for rule in rules)):
                    return dict(disposition='PARSED', reason='EXPLICIT_OPERATION_RULE',
                                events=[event for rule in rules for event in _monitor_rows(rule)])
            except ValueError:
                return previous
    split = parent in ('028257', '029088') and re.search(
        r'C类(?:基金)?份额(?:目前)?暂不(?:通过|在)[^。;]{0,8}直销|'
        r'C类基金份额暂不开通直销机构|直销(?:机构|渠道|中心)暂停', _compact(text))
    if previous['disposition'] != 'PENDING' and not split:
        return previous
    if split:
        previous = dict(disposition='PENDING', reason='UNRESOLVED_CUSTOMER_SCOPE', events=[])
    try:
        return _extension(parent, shares, title, text, published, previous)
    except (ValueError, ArithmeticError):
        return previous
