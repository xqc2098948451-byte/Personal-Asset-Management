"""HuaAn's five-column holiday table also lists previously suspended shares."""
import re
from decimal import Decimal

from .common import _day, _events, _one
from .patterns import _DAY
from .v62_tables import PD, check, same_day

TITLE = ('关于华安纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
         'T类份额2026年境外主要市场节假日暂停申购、赎回及定期定额投资的公告')
CNY = {'040046': 'A', '014978': 'C'}
_LABELS = {'A类人民币': '040046', 'A类美元现钞': '040047', 'C类人民币': '014978',
           'A类美元现汇': '040048', 'T类': '030911', 'A类': '040046', 'C类': '014978'}
_OPS = r'申购(?:、赎回)?(?:(?:、|及|和)定期定额投资)?(?:业务)?'


def subsidiary_codes(body):
    # Keep the code for subsequent share checks. Only suppress a verified label
    # in the copy passed to the generic parent-code check.
    for kind, code in _LABELS.items():
        body = re.sub(rf'{kind}(?:基金)?份额(?:\(基金代码:?{code}\)|的?基金代码为{code}(?!\d))',
                      kind + '份额(' + code + ')', body)
    return body


def _label(code):
    kind = next(key for key, value in _LABELS.items() if value == code)
    return rf'(?:{kind}(?:基金)?份额)?(?:\((?:代码:)?{code}\)|{code})'


_FUND = '华安纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
_CONDITIONAL = ('若境外主要市场节假日安排或者其他状况发生变化,或根据法律法规和基金合同的约定,'
                '本基金需要调整申购、赎回及定期定额投资业务安排的,本公司将另行公告。')


def _holiday_table(body, published):
    # The reason column interrupts the operative sentence. Rejoin it only for
    # the T-share row and require both pre-existing suspensions in the note.
    change = ('为了保障基金平稳运作,方便投资者办理基金申购、赎回等业务,华安基金管理有限公司决定对处于'
              '上海证券交易所和深圳证券交易所交易日且同时处于2026年境外主要市场节假日情形'
              '暂停申购、赎回及定期定额投资的原因说明的' + _FUND +
              'T类份额(030911)暂停申购、赎回及定期定额投资业务,并自下一开放日恢复本基金上述业务,届时不再另行公告。')
    check(body.count(change) == body.count(_CONDITIONAL) == 1)
    row = ('交易代码040046040047014978040048030911该分级基金是否暂停申购、赎回、定期定额投资是是是是是'
           '注:A类美元现钞份额(040047),A类美元现汇份额(040048)已暂停申购等业务的办理,'
           '详情请查阅本公司于2025年3月5日发布的相关公告,A类份额(040046),C类份额(014978)'
           '已暂停申购及定期定额投资业务的办理,详情请查阅本公司于2026年10月20日发布的相关公告。'
           '2.本基金2026年境外节假日提示如下日期市场2026/12/25美国')
    check(body.count(row + _CONDITIONAL) == 1 and body.index(change) < body.index(row))
    stamp = _one(rf'华安基金管理有限公司({_DAY})$', body)
    check(_day(stamp[1]) == published and published == '2026-12-21')
    rest = body.replace(change, '').replace(row + _CONDITIONAL, '').replace('基金主代码040046', '')
    check(not re.search(r'申购|赎回|定期定额|定投|开通|转换|暂停|恢复|限制|调整|取消|大额|限额|上限|'
                        r'另行|仅限|个人|机构投资|渠道|除外|[A-Z]类|交易代码|(?<!\d)\d{6}(?!\d)|20\d\d[/.-]', rest))
    check([_day(d) for d in re.findall(_DAY, rest)] == [published, published])
    return True


def holiday_only(title, body, published):
    check(title == TITLE and '2026-10-20' < published <= '2026-12-25')
    body = subsidiary_codes(body.removeprefix(title))
    body = body.replace('第1页共2页', '').removesuffix('第2页共2页')
    check(re.findall(r'基金主代码:?(\d{6})(?!\d)', body) == ['040046']
          and body.count('基金主代码') == 1 and '基金代码' not in body)
    check(_day(_one(rf'公告送出日期:?({_DAY})', body)[1]) == published and body.count('公告送出日期') == 1)
    if '已暂停申购等业务的办理' in body:
        return _holiday_table(body, published)
    check(not re.search('限额|大额|限购|上限|调整|取消|全部份额|各类份额|所有份额|个人|机构投资者|渠道|直销|代销|'
                        '不再暂停|不暂停|仅限|另行暂停|除外|同时|停止|开放申购|拒绝|暂不', body))
    row = _one(r'交易代码:?040046040047014978040048030911该(?:下属)?(?:分级|分类)?基金(?:份额)?是否'
               r'(?P<left>[^。;是否]{0,28})是是是是是(?![是否])(?P<right>[申购暂停、赎回及和定期额投资业务]{0,25})', body)
    check(re.fullmatch('暂停' + _OPS, row['left'] + row['right']) and body.count('交易代码') == 1)
    check(re.findall(r'20\d\d/\d+/\d+', body) == ['2026/12/25'] and '2026/12/25美国' in body)
    table, notes = body[:row.start()], body[row.end():]
    table = re.sub(r'暂停(?:申购|赎回|定期定额投资)起始日:?2026年12月25日', '', table)
    table = re.sub(r'暂停(?:申购、赎回及定期定额投资|相关业务|申购)(?:的)?原因说明', '', table)
    check(not re.search('暂停|申购|恢复|定投|转换转入', table))
    # Remove only the two dated historical suspensions, each tied to its
    # original pair. In particular no new CNY clause may ride on the T notice.
    for stamp, first, second in (('2025-03-05', '040047', '040048'), ('2026-10-20', '040046', '014978')):
        # A date must qualify exactly one suspension of this pair, not an
        # unrestricted run of text containing the same two numbers.
        pair = rf'(?:本基金的?)?{_label(first)}(?:、|和|及|,|/)(?:本基金)?{_label(second)}的?'
        history = _one(rf'({_DAY})起,?(?:已|开始)?(?:暂停(?:了|办理|接受)?{pair}|{pair}(?:已)?暂停(?:办理)?)'
                       + _OPS, notes)
        check(_day(history[1]) == stamp)
        notes = notes.replace(history[0], '', 1)
    t = r'(?:本基金的?)?T类(?:基金)?份额(?:\(030911\)|\(代码:030911\))'
    change = _one(rf'(?:暂停(?:办理|接受)?{t}的?|{t}(?:将)?暂停(?:办理)?){_OPS}', notes)
    rest = notes.replace(change[0], '', 1)
    check(not re.search(r'暂停|恢复|申购|定投|定期定额|转换转入|[AC]类|人民币份额|(?<!\d)\d{6}(?!\d)', rest))
    check(all(_day(day) == published for day in re.findall(_DAY, table + rest)))
    return True

_USD = 'A类美元现钞份额(040047)和A类美元现汇份额(040048)'
_RMB = 'A类人民币份额(040046)和C类人民币份额(014978)'
_FOUR = '下属分级基金的交易代码040046040047014978040048该分级基金是否'
_PURCHASE = '申购及定期定额投资'
_LARGE = '大额申购及大额定期定额投资'
_CALENDAR = TITLE.replace('T类份额', '')
_LIMIT = '关于' + _FUND + '暂停大额申购、大额定期定额投资的公告'
_STOP = '关于' + _FUND + '暂停申购及定期定额投资的公告'
FOUR_CLASS_TITLES = (_CALENDAR, _LIMIT, _STOP)


def _annual(body, published):
    check(published == '2026-01-14')
    change = ('为了保障基金平稳运作,方便投资者办理基金申购、赎回等业务,华安基金管理有限公司决定对处于上海证券交易所和深圳证券'
              '暂停申购、赎回及定期定交易所交易日且同时处于2026年境外主要市场节假日情形的华额投资的原因说明安'
              + _FUND[2:] + '(基金代码:040046)暂停申购、赎回及定期定额投资业务,并自下一开放日恢复本基金上述业务,届时不再另行公告。')
    days = ('1/19马丁路德金纪念日', '4/3耶稣受难节', '5/25阵亡将士纪念日', '7/3国庆日',
            '9/7劳动节', '11/26感恩节', '12/25圣诞节')
    calendar = ''.join(f'2026/{day}美国' for day in days)
    row = (_FOUR + '暂停申是是是是购、赎回、定期定额投资注:' + _USD.replace('和', ',') +
           '已暂停申购等业务的办理,详情请查阅本公司于2025年3月5日发布的相关公告。'
           '2.本基金2026年境外节假日提示如下日期节假日市场' + calendar + _CONDITIONAL)
    check(change in body and row in body and body.index(change) < body.index(row))
    rest = body.replace(change, '', 1).replace(row, '', 1)
    check(not re.search(r'申购|赎回|定投|定期定额|转换|恢复|暂停|限制|调整|取消|限额|上限|另行|交易代码|基金代码|[A-Z]类|20\d\d[/.-]', rest))
    same_day(rest, published, 2)
    return 'IRRELEVANT', 'FOREIGN_HOLIDAY_CALENDAR_ONLY'


def four_class_notice(title, body, published):
    body = subsidiary_codes(body)
    check(body.count('基金主代码') == 1 and '基金主代码040046' in body)
    check(_day(_one(rf'^公告送出日期:?({_DAY})', body)[1]) == published)
    check(_day(_one(rf'华安基金管理有限公司({_DAY})$', body)[1]) == published)
    if title == _CALENDAR:
        return _annual(body, published)
    check('基金代码' not in body and body.count('交易代码') == 1)
    cover, _, body = body.partition('公告基本信息')
    check(re.fullmatch(rf'公告送出日期:?{_DAY}1\.', cover) and body.startswith('基金名称' + _FUND))
    table, flags = body.split(_FOUR)
    flags, notes = flags.split('注:')
    classes = (_FUND + '(以下简称“本基金”)共有4类份额,分别为' +
               (_RMB + '和' + _USD).replace('和', ',') + '。2.其他需要提示的事项')
    check(notes.startswith(classes))
    notes, contact, tail = notes[len(classes):].partition('投资者可登录本基金管理人网站')
    check(contact and not re.search(r'申购|定投|定期定额|转换|恢复|暂停|限额|上限|调整|[A-Z]类|\d+元|限制', tail))
    same_day(tail, published, 1)
    check(not re.search(r'仅|渠道|直销|代销|个人|机构投资|不暂停|恢复|另行|另设|同时|合并|合计|除外|取消|定投|转换', table))
    day = same_day(table, count=3)
    check(day >= published)
    first = table.index('暂停')
    check(not re.search(r'申购|限制|定期定额|[0-9]元', table[:first]))
    rows = re.sub(_DAY, '', table[first:])
    if title == _STOP:
        check(flags == '暂停申购及定期定额投是是是是资')
        check(rows.startswith('暂停申购起始日暂停相关业务的起暂停定期定额投资始日、金额及原因起始日说明暂停申购及定期定'))
        check('金管理人决定自起暂停本基金的申购及定期定额投资业务。' in rows
              and rows.count('暂停') == 5 and rows.count('申购') == 3 and not re.search(r'限制|上限|大额|\d+元', rows))
        m = _one(rf'^\(1\)本基金自({_DAY})起暂停{_PURCHASE}业务。在暂停上述业务期间,投资者提交的开户、赎回及其他业务仍正常办理。'
                 rf'恢复办理本基金的{_PURCHASE}业务的日期,本公司将另行公告。\(2\)$', notes)
        check(_day(m[1]) == day)
        return 'PARSED', 'EXPLICIT_OPERATION_RULE', _events(CNY, PD, effect='SUSPENDED', day=day)
    check(title == _LIMIT)
    # ALL and MANAGER_OWN_DIRECT stack in the monitor. A higher direct-channel
    # override cannot be represented as a second independent ceiling.
    limits = re.findall(r'应不超过(\d+)元', notes)
    if len(limits) == 2 and limits[0] != limits[1]:
        return 'PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE'
    check(limits == ['5', '5'])
    cap = limits[0]
    price = cap + '.00'
    check(flags == ('暂停大额申购及定期定是否是否额投资下属分级基金的限制申购金额(单位:人' + (price + '-') * 2 +
                    '民币元)下属分级基金的限制定期定额投资金额' + (price + '-') * 2 + '(单位:人民币元)'))
    check(rows.startswith('暂停大额申购起始日暂停大额定期定额投资起始日限制申购金额(单' + price +
                          '暂停相关业务的起位:人民币元)始日、金额及原因限制定期定额投资说明金额(单位:人民币' + price + '元)'))
    check('本基金管理人决定自起暂停本原因说明基金A类、C类人民币基金份额的' + _LARGE + '业务。' in rows
          and rows.count('暂停') == 5 and rows.count('申购') == 4 and rows.count('限制') == 2)
    daily = '基金份额单日每个基金账户的累计' + _PURCHASE + '的金额'
    term = f'本基金每一类{daily}应不超过{cap}元,如本基金某一类{daily}超过{cap}元,本基金'
    period = '在暂停' + _LARGE + '业务期间,'
    rule = ('(1)' + period + term + '将有权拒绝。(2)' + period + '投资者提交的开户、申购、赎回等其他业务仍照常办理。'
            '恢复办理本基金的' + _LARGE + '业务的日期,本公司将另行公告。(3)本次暂停相关业务仅针对' + _RMB + ',' +
            _USD + '暂停申购等相关业务请查阅本公司于2025年3月5日发布的相关公告。(4)自')
    check(notes.startswith(rule))
    direct = _one(rf'^({_DAY})起,投资者通过本公司直销机构申购本基金,{term}有权拒绝。$', notes[len(rule):])
    check(_day(direct[1]) == day)
    return 'PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', _events(CNY, PD, effect='LIMITED', day=day, capacity=Decimal(cap))
