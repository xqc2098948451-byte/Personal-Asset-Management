"""Conservative code/channel-bound public purchase notices, never inferred OPEN."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
import re
import subprocess
import sys
from pathlib import Path
import unicodedata

from .contracts import canonical

PARSER_VERSION = 'EID_PURCHASE_BODY_CNY_V3'
DUAL_CHANNEL_PARSER_VERSION = 'EID_PURCHASE_BODY_CNY_V4'
SCOPE_PARSER_V5 = 'EID_PURCHASE_BODY_CNY_V5'
SCOPE_PARSER_V6 = 'EID_PURCHASE_BODY_CNY_V6'
CURRENT_PARSER_VERSION = 'EID_PURCHASE_BODY_CNY_V7'
SCOPE_PARSER_VERSIONS = (SCOPE_PARSER_V5, SCOPE_PARSER_V6, CURRENT_PARSER_VERSION)
SUPPORTED_PARSER_VERSIONS = (PARSER_VERSION, DUAL_CHANNEL_PARSER_VERSION, *SCOPE_PARSER_VERSIONS)
DOCUMENT_PATH = '/fund/disclose/instance_show_pdf_id.do'
DOCUMENT_URL_PREFIX = 'http://eid.csrc.gov.cn' + DOCUMENT_PATH + '?instanceid='
MAX_TEXT = 200_000
DATE = r'(20[0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日'
DUAL_CHANNELS = {'本公司直销渠道': 'MANAGER_OWN_DIRECT', '各代销机构': 'OTHER'}
DUAL_CHANNEL_CAP = re.compile(
    DATE + r'起,?投资人通过'
    r'(?P<channel>本公司直销渠道|各代销机构)(?:\([^。;)]{1,180}\))?'
    r'申购本基金(?P<classes>[ACDEFIY]类(?:或[ACDEFIY]类)*)份额'
    r'单日单个基金账户的申购及定期定额投资累计金额应不超过'
    r'(?P<amount>[0-9]+(?:\.[0-9]+)?)元人民币,各类基金份额的申请金额单独计算(?=[。;]|$)'
)


def compact(value):
    if type(value) is not str or len(value) > MAX_TEXT:
        raise ValueError('Bounded announcement text required.')
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))


def related_title(title):
    return bool(re.search(r'申购|定期定额|定投|暂停.*交易|恢复.*交易|限额|更正', compact(title)))


def t_share_title(title):
    return bool(re.search(r'T类(?:基金)?份额+(?:暂停|恢复|调整|开放日常申购|2026年境外主要(?:投资场所|市场)节假日暂停申购)',
                          compact(title)))


def extract_pdf(body):
    if type(body) is not bytes or not body.startswith(b'%PDF-') or len(body) > 16*1024*1024:
        raise ValueError('Bounded PDF body required.')
    from pam.jobs.collection_pdf_admission import pdf_admission
    # A PDF is untrusted structured input. The worker has no network and on
    # Linux also has explicit CPU/address-space limits inside the existing unit.
    with pdf_admission(20) as limits:
        try:
            process = subprocess.run([sys.executable, '-I', '-B', str(Path(__file__).with_name('fund_pdf_worker.py'))],
                input=body, capture_output=True, check=False, **limits)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('PDF extraction timed out.') from exc
        from .fund_pdf_worker import PDF_ERRORS
        if process.returncode in PDF_ERRORS:
            raise ValueError('EID_SUMMARY_PDF_' + PDF_ERRORS[process.returncode])
        if process.returncode or len(process.stdout) > MAX_TEXT*4:
            raise ValueError('PDF text unavailable or exceeds bound.')
        try: text = process.stdout.decode('utf-8')
        except UnicodeError: raise ValueError('Invalid extracted text.') from None
        if not text.strip() or len(text) > MAX_TEXT: raise ValueError('Missing/bounded PDF text required.')
        return text


def _day(match):
    return date(*map(int, match.groups())).isoformat()


def _dual_channel_caps(text, share_classes):
    clauses = list(DUAL_CHANNEL_CAP.finditer(text))
    if not clauses:
        return None
    if len(clauses) != len(DUAL_CHANNELS) or '美元' in text:
        raise ValueError('Both explicit CNY channel clauses are required.')
    limits, dates = {}, set()
    for clause in clauses:
        channel = DUAL_CHANNELS[clause['channel']]
        classes = set(re.findall(r'([ACDEFIY])类', clause['classes']))
        amount = Decimal(clause['amount'])
        if channel in limits or classes != share_classes or not 0 < amount < Decimal('1e15'):
            raise ValueError('Ambiguous channel, share or amount scope.')
        limits[channel] = format(amount, 'f')
        dates.add(date(*map(int, clause.groups()[:3])).isoformat())
    if len(dates) != 1:
        raise ValueError('Channel dates must agree.')
    return dates.pop(), limits


_T_TABLES = {
    '016055': ('030171',),
    '050025': ('031837',),
    '270042': ('270042', '006479', '021778', '030959', '000055', '006480'),
    '539001': ('012751', '539001', '012753', '012752', '023422', '031065'),
}
_CLASS = r'[ACDEFIY](?:类|人民币|美元|、)|(?:人民币|美元)[ACDEFIY]'
_HUATAI_T = (r'华泰柏瑞纳斯达克100(?:ETF|交易型开放式指数证券投资基金)'
             r'(?:发起式)?联接(?:基金)?(?:\(QDII\))?T类份额')


def _v6_dates(text, source_date):
    published = re.findall(r'公告送出日期:?' + DATE, text)
    if len(published) != text.count('公告送出日期') or any(
            f'{y}-{m.zfill(2)}-{d.zfill(2)}' != source_date for y, m, d in published):
        raise ValueError('Conflicting publication date.')
    table = (r'(?:(?:调整|暂停)(?:大额)?申购(?:\(含定期定额投资\))?起始日'
             r'|恢复(?:申购|定期定额投资|转换转入|定期定额和不定额投资)(?:日|(?:业务\(限制大额\))?起始日)):?')
    return ({_day(m) for m in re.finditer(table + DATE, text)}
            | {_day(m) for m in re.finditer(DATE + '起(?!暂停了本基金)', text)})


def _table_rows(text):
    """Move interleaved cells only when the remaining label is recognized."""
    codes = '下属分级基金的交易代码'
    for split in range(1, len(codes)):
        text = re.sub(codes[:split] + r'([0-9]{36})' + codes[split:], codes + r'\1', text)
    text = re.sub(r'下属分级基金的限制([-–—]{3}10,000\.00[-–—]{2})申购金额\(单位:元\)',
                  r'下属分级基金的限制申购金额(单位:元)\1', text)
    label = (r'(?:暂停|恢复)(?:(?:大额)?申购(?:、定期定额投资)?'
             r'|(?:(?:大额)?申购)?\(转换转入、定期定额和不定额投资\))')

    def reorder(match):
        heading = match[1] + match[3]
        if not re.fullmatch(label, heading):
            return match[0]
        return '该分级基金是否' + heading + match[2]

    return re.sub(r'该分级基金是否([^。;是否–—-]{1,32})([-–—是否]{6})([额申购、定期投资和不转换入()]{0,32})',
                  reorder, text)


def _v6_t_only(parent, title, text, source_date):
    body = text.removeprefix(title)
    main = re.findall(r'基金主代码:?([0-9]{6})(?![0-9])', body)
    if re.search(_CLASS, title) or (main and set(main) != {parent}):
        return False
    if parent == '040046':
        from .purchase_notices.huaan import holiday_only
        return text.startswith(title) and holiday_only(title, body, source_date)
    if parent == '019524':
        if not re.match(_HUATAI_T, title):
            return False
        codes = set(re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', body))
        if (re.search(_CLASS, body) or not codes <= {parent, '032048'}
                or re.search(r'全部份额|各类份额|所有份额|(?:暂停|恢复|调整)本基金的?人民币份额', body)):
            return False
        return ('T类份额2026年境外主要投资场所节假日暂停申购' in title
                and bool(re.search(r'T类份额\(基金代码:032048\)', body)))
    if parent not in _T_TABLES or main != [parent] or '暂停' not in title:
        return False
    expected = _T_TABLES[parent]
    # Layout extraction sometimes interleaves a wrapped row label and its cells.
    body = re.sub(r'下属分级基金的([^。;]{1,90}T(?:人民币|\(人民币\)))基金简称下属分级基金的([0-9]{6})交易代码'
                  r'该分级基金是否是暂停申购',
                  r'下属分级基金的基金简称\1下属分级基金的交易代码\2该分级基金是否暂停申购是', body)
    body = _table_rows(body)
    body = re.sub(r'是否暂停(?:申购)?\(转换转入、定期定额和不定额投资\)', '是否暂停申购', body)
    table = re.search(
        r'下属分级基(?P<names>[^。;]{1,650}?)下属分级基金的交易代码:?'
        r'(?P<codes>[0-9]+)(?P<cap>下属分级基金的限制申购金额\(单位:元\)[-–—]{3}10,000\.00[-–—]{2})?'
        r'该分级基金是否暂停(?P<large>大额)?申购'
        r'(?:\(转换转入、定期定额和不定额投资\)|、定期定额投资)?(?P<flags>[-–—否是]+)'
        r'(?P<cap_after>下属分级基金的限制申购金额\(单位:元\)[-–—]{3}10,000\.00[-–—]{2})?', body)
    if not table or re.search('申购|暂停|恢复|调整|开放日常|[ACDEFIY]类', table['names']):
        return False
    if table['codes'] != ''.join(expected):
        return False
    if (table['cap'] or table['cap_after']) and parent != '270042':
        return False
    flags = re.sub('[–—否]', '-', table['flags'])
    if flags != {'270042': '---是--', '539001': '-----是'}.get(parent, '是'):
        return False
    if parent == '270042':
        names = (table['names'][:-len('美元人民币A人民币C人民币F人民币T美元AC')] + '人民币A人民币C人民币F人民币T美元A美元C'
                 if table['names'].endswith('美元人民币A人民币C人民币F人民币T美元AC') else table['names'])
        if re.findall(r'(?:人民币|美元)[ACFT]', names) != [
                '人民币A', '人民币C', '人民币F', '人民币T', '美元A', '美元C']:
            return False
        if table['large'] or '暂停大额申购' in title or '下属分级基金的限制' in body:
            if (not (table['cap'] or table['cap_after']) or not table['large'] or '暂停大额申购' not in title
                    or body.count('下属分级基金的限制申购金额') != 1
                    or body.count('下属分级基金的限制') not in (1, 2)
                    or (body.count('下属分级基金的限制') == 2
                        and '下属分级基金的限制转换转入金额(单位:---10,000.00--元)' not in body)
                    or not re.search(r'T类基金份额+暂停[^。;]{0,160}10,000\.00元', body[table.end():])
                    or '不同份额的申请将单独计算限额' not in body
                    or set(re.findall(r'[0-9][0-9,.]*元', body)) != {'10,000.00元'}):
                return False
    elif parent == '539001':
        if re.findall(r'([ACDT])[美人]', table['names']) != list('AACCDT'):
            return False
    elif not table['names'].endswith(('T人民币', 'T(人民币)')) or re.search(_CLASS, table['names']):
        return False
    outside = body[:table.start()] + body[table.end():]
    # A historical state and a promise to announce a future date are not changes.
    outside = outside.replace('本基金A类、C类基金份额均已暂停申购(含转换转入、定期定额和不定额投资)业务,', '')
    outside = re.sub(r'恢复办理申购(?:\(含转换转入、定期定额和不定额投资\))?业务的(?:具体)?时间将另行公告', '', outside)
    t_code = expected[3] if parent == '270042' else expected[-1]
    if (re.search(_CLASS, outside) or '是否暂停' in outside
            or not set(re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', outside)) <= {parent, t_code}):
        return False
    outside = re.sub(
        r'暂停(?:大额)?申购(?:\((?:[^)]{1,32}|[^。;]{1,60}保护基金份额持有人利益[^。;]{0,20})\)|、定期定额投资)?(?:起始日|的原因说明)',
        '', outside)
    if parent == '270042':
        t_clause = re.compile(
            r'(?:决定)?自20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日起暂停([^。;]{0,90}?)T类(?:基金)?份额+的?申购'
            r'|T类(?:基金)?份额+暂停([^。;]{0,120}?)申购')
        for match in t_clause.finditer(outside):
            # The fund name contains (QDII), whose letters are not share classes.
            detail = (match[1] if match[1] is not None else match[2]).replace('(QDII)', '')
            if re.search(r'[ACDEFIY]|暂停|恢复|开放(?!式)|调整|停止|申购', detail):
                return False
        outside = t_clause.sub('', outside)
    outside = re.sub(r'T类(?:基金)?(?:人民币)?份额+的?暂停(?:大额)?申购', '', outside)
    if re.search(r'(?:恢复|开放|停止|暂停|调整)(?:办理|接受)?(?:本基金的?)?'
                 r'(?:全部|所有|各类|人民币)?(?:份额)?(?:大额)?申购', outside):
        return False
    return True


_AMOUNT = r'[0-9]{1,15}(?:\.[0-9]{1,8})?'


def _huatai_combined_cap(title, text):
    text = re.sub(r'该分级基金是否限制大额申([-–—否是]+)(购(?:\(定期定额投资\))?)',
                  r'该分级基金是否限制大额申\2\1', text)
    text = re.sub(r'下属分级基金的限制申购金([-–—]+[0-9.]+)额', r'下属分级基金的限制申购金额\1', text)
    scope = text.replace('中国证监会的要求或基金合同的规定公告暂停申购、赎回时除外', '')
    if (not re.match(_HUATAI_T + '开放日常申购', title) or '限制大额申购' not in title
            or not re.search(r'基金主代码:?019524(?![0-9])', text)
            or re.search(r'美元|不合并计算|单独计算|分别计算|仅限|仅对|仅适用|部分渠道|特定渠道'
                         r'|取消限额|不再限制|(?:暂停|停止)(?:办理|接受)?(?:本基金的?)?申购', title + scope)):
        raise ValueError('Unverified combined opening scope.')
    rule = re.search(r'自' + DATE + r'起,?本基金限制单日单个基金账户单笔或累计'
                     rf'超过({_AMOUNT})元\(不含\4元\)的申购\(含转换转入、定期定额投资\)申请'
                     r'\(A、C、I、T类份额合并计算\)', text)
    table = re.search(r'下属分级基金的限制申购金额(?:\(单位:(?:人民币)?元\))?[-–—]'
                      rf'({_AMOUNT})(?![0-9.,–—-])', text)
    if (not rule or not table or table.end() > rule.start()
            or text.count('合并计算') != 1 or text.count('下属分级基金的限制申购金额') != 1
            or text.count('该分级基金是否限制大额申购') != 1
            or not re.search(r'该分级基金是否限制大额申购\(定期定额投资\)[-–—]是(?![-–—是否])', text)
            or Decimal(table[1]) != Decimal(rule[4])):
        raise ValueError('Conflicting combined cap.')
    return dict.fromkeys('ACI', rule[4])


def _v6_caps(parent, title, text, classes):
    if set(re.findall(r'基金主?代码:?([0-9]{6})(?![0-9])', text)) != {parent}:
        raise ValueError('Unverified parent.')
    scope = text.replace('全渠道(本公司直销和代销渠道)', '') if parent == '019441' else text
    if parent == '019524':
        caps = _huatai_combined_cap(title, text)
        text = re.sub(r'最低(?:追加)?申购金额为人民币[0-9]+元', '', text)
    elif re.search(r'直销|代销|仅限|仅对|仅适用|部分(?:销售|渠道)|特定渠道|机构投资者|个人投资者|不再限制|取消限额'
                 r'|(?<!不)合并计算|(?:暂停|停止)(?:办理|接受)?(?:本基金的?)?申购|不含以上|不含本数',
                 title + scope):
        raise ValueError('Restricted channel or investor scope.')
    elif parent == '019441':
        match = re.search(r'A类份额和C类份额全渠道\(本公司直销和代销渠道\)单日单个基金账户单笔或多笔申购'
                          rf'\(含定期定额投资\)累计金额限制调整为({_AMOUNT})元\(不含\1元\)'
                          r'\(A类、C类份额不合并计算\)', text)
        if (not match or '调整大额申购' not in title or text.count('累计金额限制调整为') != 1
                or '美元' in text or re.search('[DEFIY]类', text)):
            raise ValueError('Unverified all-channel cap.')
        if '下属分级基金的交易代码' in text:
            table = text.split('下属分级基金的交易代码', 1)[1].split('注:', 1)[0]
            if (not table.startswith('019441019442031256')
                    or re.findall('[是否]', table.replace('该分级基金是否', '')) != ['是', '是', '否']
                    or 'T类份额暂未开放' not in text):
                raise ValueError('Conflicting class table.')
            cells = re.findall(r'[0-9.]+[-—–]', table)
            if ('人民币元)' in table or cells) and [cell[:-1] for cell in cells] != [match[1] * 2]:
                raise ValueError('Conflicting table cap.')
        caps = dict.fromkeys(('A', 'C'), match[1])
    elif parent == '160213':
        match = re.search(r'自' + DATE + r'起,?恢复接受单个基金账户对本基金单日累计金额'
                          rf'({_AMOUNT})元以下\(含\4元\)的申购及定期定额投资业务申请', text)
        if (not match or not re.search(r'恢复(?:日常)?申购及定期定额投资业务\(限制大额\)', title)
                or re.search(r'[ACDEFIYT]类|美元', text)):
            raise ValueError('Unverified resumption cap.')
        caps = dict.fromkeys(classes, match[4])
    else:
        if ('A类、C类及F类人民币份额恢复申购' not in title or text.count('业务限额为') != 2
                or re.search(r'[DEIYT]类|美元份额(?!暂不支持转换业务)', text)):
            raise ValueError('Missing class scope.')
        text = _table_rows(text)
        if '该分级基金是否恢复' in text and not re.search(
                '下属分级基金的交易代码:?' + ''.join(_T_TABLES[parent])
                + r'该分级基金是否恢复申购(?:\(转换转入、定期定额和不定额投资\))?是是是[-–—]{3}(?![-–—是否])', text):
            raise ValueError('Conflicting resumption table.')
        caps = {}
        clauses = []
        for label, kinds in [('A类人民币份额、C类人民币份额', 'AC'), ('F类人民币份额', 'F')]:
            match = re.search(label + r'调整投资者单日单个基金账户申购(?:\([^)]{1,30}\))?'
                              rf'(?:及转换转入)?本基金该类份额的业务限额为({_AMOUNT})元', text)
            if not match:
                raise ValueError('Unverified class cap.')
            clauses.append(match)
            caps.update(dict.fromkeys(kinds, match[1]))
        if clauses[0].end() > clauses[1].start():
            raise ValueError('Unverified threshold order.')
        for match, stop in zip(clauses, (clauses[1].start(), len(text))):
            if any(Decimal(value) != Decimal(match[1]) for value in
                   re.findall(rf'({_AMOUNT})元', text[match.start():stop])):
                raise ValueError('Conflicting class threshold.')
        ac_rule = text[clauses[0].end():clauses[1].start()]
        f_rule = text[clauses[1].end():]
        if ('多笔累计申购' not in text or '不同份额的申请将单独计算限额' not in text
                or f"超过{caps['A']}元(不含)金额的部分将有权确认失败" not in ac_rule
                or not (f_rule.startswith(',申请确认规则同上')
                        or f"超过{caps['F']}元(不含)金额的部分将有权确认失败" in f_rule)):
            raise ValueError('Unverified aggregate threshold.')
    if set(caps) != classes or any(not 0 < Decimal(v) < Decimal('1e15') for v in caps.values()):
        raise ValueError('Incomplete or invalid caps.')
    amounts = re.findall(rf'(?<![0-9.])({_AMOUNT})元', text)
    amounts.extend(re.findall(rf'限制(?:申购|定期定额投资)金额\(单位:(?:人民币)?元\):?({_AMOUNT})',
                              text.split('下属分级基金的交易代码', 1)[0]))
    if not set(map(Decimal, amounts)) <= set(map(Decimal, caps.values())):
        raise ValueError('Conflicting cap.')
    return caps


_HOLIDAY_TITLE = re.compile(
    r'2027年(?:境外主要市场节假日申购赎回安排|境外主要交易市场节假日暂停申购、?赎回等业务'
    r'|因境外主要交易市场休市暂停申购、?赎回等业务|境外主要投资场所节假日暂停申购\(含定期定额投资\)和赎回业务)的公告')
_RESTRICTION = re.compile(
    r'大额|限额|限购|限制|额度|金额|上限|超过|渠道|直销|代销|柜台|网上交易|仅限|单日|单笔|单个账户'
    r'|机构投资者|个人投资者|另行通知|继续暂停|延长暂停|暂停申购起始日|[A-Z]类(?:基金)?份额|\d[\d,.]*万?元'
    r'|更正|补充公告|暂停定投|暂停定期定额投资|暂停转换转入|暂停大额|不受理|合并计算|单独计算')
_DECEMBER_NOTICES = {
    '016452': ('1691788', ('2026-12-30',), '关于调整', '申购、定投及转换转入业务金额限制的公告'),
    '019736': ('1677460', ('2026-12-30',), '', '暂停申购、定期定额投资业务的公告'),
    '019524': ('1656273', ('2026-12-26', '2026-12-28'), '', 'I类份额暂停申购(含定期定额投资)业务的公告'),
    '018966': ('1639326', ('2026-12-01',), '关于', 'T类份额暂停申购、定期定额投资业务的公告'),
}


def _year_end_scope(parent, name, title, body, source, instance, codes):
    """Return a reviewed disposition and rules, or None for other layouts."""
    from .purchase_notices.us_equity import _rule, _EXCLUDED, _COMBINED

    holiday = '2027年' in title and '境外' in title and ('节假日' in title or '休市' in title)
    if holiday and parent not in ('016452', '270042', '539001', '019524'):
        return None
    if not holiday and parent not in _DECEMBER_NOTICES:
        return None
    name = compact(name)
    stamps = {_day(m) for m in re.finditer('公告送出日期:?' + DATE, body)}
    main = {a or b for a, b in re.findall(r'基金主(?:代码:?(\d{6})|(\d{6})代码)', body)}
    if holiday:
        prefix, sep, suffix = title.partition(name)
        footer = re.search(r'基金管理(?:股份有限公司|有限责任公司|有限公司)' + DATE + r'(?:第\d+页共\d+页)?$', body)
        if (not sep or prefix not in ('', '关于', '建信基金管理有限责任公司关于')
                or prefix.startswith('建信') and not name.startswith('建信')
                or not _HOLIDAY_TITLE.fullmatch(suffix) or title not in body
                or main - {parent} or stamps - {source} or (footer and _day(footer) != source)
                or not (footer or stamps) or _RESTRICTION.search(body)
                or not re.search(r'(?:休市|节假日)[^。;]{0,32}暂停[^。;]{0,90}申购[^。;]{0,20}赎回', body.replace(title, ''))):
            raise ValueError('Unverified overseas holiday scope')
        return 'FOREIGN_HOLIDAY_CALENDAR_ONLY', []

    document, sources, prefix, suffix = _DECEMBER_NOTICES[parent]
    if instance != document and (source not in sources or title != prefix + name + suffix):
        return None
    if (source not in sources or title != prefix + name + suffix or title not in body
            or main != {parent} or len(stamps) != 1 or not stamps.issubset(sources)
            or re.search(r'更正|补充公告|取消限制|另限额|仅限|渠道|直销|代销|柜台|不暂停|至20\d\d年'
                         r'|仅针对|不涉及本基金|不适用|不含定投|不含定期定额|暂不办理定投|份额合并计算', body)
            or _EXCLUDED.search(body) or _COMBINED.search(body)):
        raise ValueError('Ambiguous notice identity or scope')
    if parent == '018966':
        if (not re.search(r'(?<!\d)018966018967(?:018969018968)?021773030574(?!\d)', body)
                or not re.search(r'(?:人民币T|T类份额)暂停申购、定期定额投资业务期间', body)
                or re.search(r'(?:人民币[ACE]|[ACE]类(?:基金)?份额)(?:同时|也|将|仍)?(?:暂停|恢复|调整)'
                             r'|暂停(?:本基金)?[ACE]类|\d+元|限额', body)
                or not (re.findall('[是否]{3,}', body) in (['否否否是'], ['否否否否否是'])
                        or '是否暂停-----是' in body)):
            raise ValueError('Unverified T-only suspension')
        return 'OUTSIDE_CNY_QUERY_SCOPE', []

    day = '2027-01-04' if parent == '019524' else '2026-12-31'
    dates = {_day(m) for m in re.finditer(DATE, body)}
    if day not in dates or dates - set(sources) - {day}:
        raise ValueError('Conflicting effective dates')
    starts = {_day(m) for m in re.finditer(r'(?:起始日:?|自)' + DATE, body)}
    if starts != {day}:
        raise ValueError('Unverified purchase start')
    if parent == '016452':
        clause = '调整后本基金A类、C类、T类基金份额限额2元,I类基金份额限额40元'
        if (body.count(clause) != 1 or '各类基金份额的申请金额每类单独计算' not in body
                or not re.search(r'(?<!\d)016452016453032025021000(?!\d)', body)
                or not all(re.search(op + r'起始日:?2026年12月31日', body) for op in ('申购', '定投'))
                or re.search('暂停申购|取消限额|不单独计算|份额合并', body)
                or re.findall(r'限额(?:为|:)?(\d+)元', body) != ['2', '40']
                or set(re.findall(r'\d[\d,.]*万?元', body)) != {'2元', '40元'}
                or not all(f'不超过{n}元(含{n}元)' in body for n in (2, 40))
                or ('该基金份额的限制金额' in body and '该基金份额的限制金额2元2元2元40元' not in body)):
            raise ValueError('Unverified separate A/C/T and I caps')
        return None, [_rule(c, day, '40' if c == '021000' else '2') for c in ('016452', '016453', '021000')]

    if re.search(r'大额|限额|限购|上限|[0-9]万?元|[AC]类(?:基金)?份额暂停|暂停(?:本基金)?[AC]类|恢复申购起始日', body):
        raise ValueError('Mixed suspension')
    if parent == '019524':
        if (not re.search(r'(?<!\d)019524019525022664(?:032048)?(?!\d)', body)
                or re.findall('[是否]{3,}', body) != ['否否是否' if '032048' in body else '否否是']
                or not re.search(r'自2027年0?1月0?4日起暂停(?:' + re.escape(name) +
                                 r'|本基金)I类份额(?:\([^)]{1,30}\))?的?(?:基金)?申购\(含定期定额投资\)', body)):
            raise ValueError('Unverified I-only suspension')
        return None, [_rule('022664', day)]
    if (set(codes) != {'019736', '019737'} or not re.search(r'(?<!\d)019736019737(?!\d)', body)
            or re.findall('[是否]{2,}', body.replace('是否', '')) != ['是是']
            or not re.search(r'暂停申购起始日:?2026年12月31日', body)
            or not re.search(r'暂停定期定额投资(?:业务)?起始日:?2026年12月31日', body)):
        raise ValueError('Unverified A/C suspension')
    return None, [_rule(c, day) for c in codes]


def parse_announcement(parent, *, title, text, source_date, instance_id, body_sha256, observed_on,
                       parser_version=PARSER_VERSION):
    from .confirmed_funds import catalog
    data = catalog()
    if (parser_version not in SUPPORTED_PARSER_VERSIONS
            or parent not in data['parents'] or re.fullmatch(r'[1-9][0-9]{0,8}', instance_id) is None
            or re.fullmatch(r'[a-f0-9]{64}', body_sha256) is None or type(observed_on) is not date
            or date.fromisoformat(source_date) > observed_on):
        raise ValueError('Exact official announcement identity/date required.')
    if parser_version == CURRENT_PARSER_VERSION:
        from .purchase_notices.us_equity import announcement
        return announcement(parent, title, text, source_date, instance_id, body_sha256, observed_on)
    raw_text = text
    text, title = compact(text), compact(title)
    scope_parser = parser_version in SCOPE_PARSER_VERSIONS
    original_text = text
    if scope_parser and title:
        # PDF layout extraction may place the preceding footer and repeated
        # title inside one operative sentence. Strip only the exact title.
        text = re.sub(r'第[1-9][0-9]*页共[1-9][0-9]*页' + re.escape(title), '', text)
    codes = [c for c in data['parents'][parent]['share_codes'] if data['shares'][c]['currency'] == 'CNY']
    result = dict(schema_version=3, kind='PURCHASE_ANNOUNCEMENT', parent_code=parent,
        parser_version=parser_version, instance_id=instance_id, title=title, source_date=source_date,
        body_sha256=body_sha256, parse_status='PENDING', reason='UNSUPPORTED_OR_AMBIGUOUS_NOTICE', events=[])
    if not related_title(title):
        return dict(result, parse_status='IRRELEVANT', reason='NO_PURCHASE_RULE_CHANGE')
    current = parser_version == SCOPE_PARSER_V6
    if current and ('2027年' in title or parent in _DECEMBER_NOTICES):
        try:
            reviewed = _year_end_scope(parent, data['parents'][parent]['detail']['fields']['sp_fundName'],
                                       title, text, source_date, instance_id, codes)
        except ValueError:
            from .purchase_notices.us_equity import _rule
            reviewed = (None, [dict(_rule(c, source_date), status='UNKNOWN', scope='UNRESOLVED',
                                    effective_date_basis='UNPARSED_NOTICE_BLOCKS_OLD_CONFIRMATION') for c in codes])
        if reviewed is not None:
            reason, events = reviewed
            if reason:
                return dict(result, parse_status='IRRELEVANT', reason=reason)
            if events and events[0]['status'] != 'UNKNOWN':
                result.update(parse_status='PARSED', reason='EXPLICIT_CODE_CHANNEL_DATE_RULE')
            for event in events:
                event.update(share_class=data['shares'][event['share_code']]['share_class'], currency='CNY',
                             source_date=source_date, source_url=DOCUMENT_URL_PREFIX + instance_id,
                             body_sha256=body_sha256, parser_version=parser_version, supersedes=[])
                event['revision'] = sha256(canonical(event).encode()).hexdigest()
            return dict(result, events=events)
    combined_opening = current and parent == '019524' and 'T类份额开放日常申购' in title
    t_table = current and not combined_opening and t_share_title(title) and (
        parent in ('019524', '040046') or parent in _T_TABLES and '暂停' in title
        and ('下属分级基金' in text or '是否暂停' in text))
    reviewed_cap = current and (
        combined_opening or parent == '019441' and '全渠道' in text
        or parent == '160213' and '恢复' in title and '大额' in title
        or parent == '270042' and '恢复申购' in title and '人民币份额' in title)
    calendar = None
    if current:
        from .purchase_notices.calendars import CALENDARS
        from .purchase_notices.common import _normalized_heading, _without_repeated_page_headings
        from .purchase_notices.holidays import _bosera_holiday_only

        calendar = CALENDARS.get((parent, _normalized_heading(title)))
        if calendar:
            shares = {c: data['shares'][c]['share_class'] for c in codes}
            try:
                if _bosera_holiday_only(raw_text, _without_repeated_page_headings(raw_text, title),
                                        title, shares, source_date, calendar):
                    return dict(result, parse_status='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY')
            except ValueError:
                pass
    # Currency/class in an operative clause defines the scope. Codes in the
    # basic-information table merely identify the fund and all its classes.
    if not (t_table or reviewed_cap or calendar) and (('美元' in title and '人民币' not in title) or re.search(
            r'(?:本基金|下属)(?:的)?美元份额[^。；;]{0,100}(?:起暂停|起恢复|暂停申购)', text)):
        return dict(result, parse_status='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE')
    operative = re.search(r'(?:起[,，]?|决定继续)([^。；;]{0,600}(?:申购)[^。；;]{0,300})', text)
    scope_text = title + (operative[1] if operative else '')
    classes = set(re.findall(r'([ACDEFIY])类', scope_text))
    t_share = 'T类(?:基金)?份额+' if parser_version == SCOPE_PARSER_V6 else 'T类(?:基金)?份额'
    t_scope = rf'{t_share}(?:暂停|恢复|调整)'
    if scope_parser and not t_table and re.search(t_scope, title):
        explicit_t_scope = re.search(t_scope, text)
        parent_identified = parent in re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', text)
        if parser_version == SCOPE_PARSER_V6:
            body_scope = rf'(?:{t_scope}|(?:暂停|恢复|调整)(?:本基金的?)?{t_share}的?)(?:大额)?申购'
            action = r'(?:暂停|恢复|调整|停止|开放)(?:办理|接受)?(?:本基金的?)?[^,。;]{0,45}申购'
            body = re.sub(
                r'(?:暂停|恢复|调整)大额申购(?:起始日|恢复日|的原因说明)', '', text.removeprefix(title))
            parent_codes = re.findall(r'基金主?代码:?([0-9]{6})(?![0-9])', body)
            published_days = re.findall(r'公告送出日期:?' + DATE, body)
            parent_identified = set(parent_codes) == {parent} and all(
                '-'.join((year, month.zfill(2), day.zfill(2))) == source_date for year, month, day in published_days)
            clauses = re.split(r'[。;]', body)
            changes = [clause for clause in clauses if re.search(action, clause)]
            explicit_t_scope = bool(changes) and all(re.search(body_scope, clause)
                and not re.search(r'[ACDEFIY]类', clause)
                and not re.search(action, re.sub(body_scope, '', clause)) for clause in changes)
        if explicit_t_scope and parent_identified and not classes:
            classes = {'T'}
    if classes and not (t_table or reviewed_cap or calendar):
        codes = [c for c in codes if data['shares'][c]['share_class'] in classes]
        if not codes:
            return dict(result, parse_status='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE')
    status, limit, channel, scope, inclusive, aggregation = 'UNKNOWN', None, 'ALL_CHANNELS', 'UNRESOLVED', None, None
    effective, end, basis = source_date, None, 'UNPARSED_NOTICE_BLOCKS_OLD_CONFIRMATION'
    limits_by_channel = None
    limits_by_class = {}
    try:
        if calendar:
            raise ValueError('Unverified calendar.')
        if t_table:
            if parent != '040046' and len(_v6_dates(text, source_date)) > 1:
                raise ValueError('Conflicting T dates.')
            if _v6_t_only(parent, title, text, source_date):
                return dict(result, parse_status='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE')
            raise ValueError('Unverified T share scope.')
        if parent not in re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', text):
            raise ValueError('Body does not identify the exact parent.')
        published = re.search(r'公告送出日期[:：]?' + DATE, text)
        if published and _day(published) != source_date: raise ValueError('Body/catalog publication day differs.')
        is_limit = '大额' in title or '限额' in title or '金额限制' in title
        dual = None
        if is_limit and parser_version != PARSER_VERSION:
            dual = _dual_channel_caps(text, {data['shares'][c]['share_class'] for c in codes})
        starts = {_day(m) for m in re.finditer(r'(?:自|决定自)' + DATE + r'起', text)}
        if reviewed_cap:
            starts.update(_v6_dates(text, source_date))
        if dual:
            starts.add(dual[0])
            table = re.search(r'调整大额申购起始日[:：]?' + DATE, text)
            if table:
                starts.add(_day(table))
        if len(starts) == 1:
            effective, basis = starts.pop(), 'EXPLICIT_BODY_EFFECTIVE_DATE'
        elif '继续暂停' in title and '决定继续暂停本基金' in text:
            effective, basis = source_date, 'CONTINUED_STATUS_CONFIRMATION'
        else: raise ValueError('Unambiguous effective date is absent.')
        ends = {_day(m) for m in re.finditer(r'至' + DATE + r'(?:止|期间|\()', text)}
        if len(ends) > 1: raise ValueError('Ambiguous temporary end.')
        end = next(iter(ends), None)
        if end and end < effective: raise ValueError('Invalid temporary date range.')
        if reviewed_cap:
            if dual or end or not re.search(r'自' + DATE + '起', text):
                raise ValueError('Unverified duration or channel.')
            limits_by_class = _v6_caps(parent, title, text, {data['shares'][c]['share_class'] for c in codes})
            status, scope = 'LIMITED', 'DAILY_SINGLE_ACCOUNT_AGGREGATE'
            aggregation = 'COMBINED' if combined_opening else 'SEPARATE'
            inclusive = parent not in ('019441', '019524')
        elif dual:
            _, limits_by_channel = dual
            status, scope, inclusive, aggregation = 'LIMITED', 'DAILY_SINGLE_ACCOUNT_AGGREGATE', True, 'SEPARATE'
        elif is_limit:
            direct = re.findall(r'(?<!代)直销渠道([^。；;]{1,600})', text)
            if len(direct) != 1 or '美元' in text or not ('人民币元' in text or '人民币' in direct[0]):
                raise ValueError('Exact CNY manager-direct clause required.')
            clause = direct[0]
            if ('单日单个基金账户' not in clause or '累计金额限制' not in clause or '或' in clause.partition('限制')[2]
                    or '不合并计算' not in clause and '合并计算' not in clause):
                raise ValueError('Unknown aggregate or threshold semantics.')
            amounts = re.findall(r'(?:调整为|仍为|为)([0-9]+(?:\.[0-9]+)?)元\(不含([0-9]+(?:\.[0-9]+)?)元\)', clause)
            if len(amounts) != 1 or amounts[0][0] != amounts[0][1]: raise ValueError('Exact exclusive cap required.')
            value = Decimal(amounts[0][0])
            if not value.is_finite() or not 0 < value < Decimal('1e15'): raise ValueError('Invalid cap.')
            limit, status, channel, scope, inclusive = format(value, 'f'), 'LIMITED', 'MANAGER_OWN_DIRECT', 'DAILY_SINGLE_ACCOUNT_AGGREGATE', False
            aggregation = 'SEPARATE' if '不合并计算' in clause else 'COMBINED'
        elif '暂停申购' in title or '继续暂停申购' in title:
            if '部分销售' in text or '仅' in title or '部分' in title:
                raise ValueError('Partial suspension requires a supported explicit channel binding.')
            if not re.search(r'(?:起暂停(?:本基金的)?申购|决定继续暂停本基金的申购)', text):
                raise ValueError('Explicit complete suspension statement required.')
            status = 'SUSPENDED'
            scope = 'SUBSCRIPTION_ONLY'
            if (re.search(r'定期定额|定投', scope_text)
                    and not re.search(r'不(?:影响|暂停|涉及)[^。；;]{0,30}(?:定期定额|定投)', scope_text)):
                scope = 'SUBSCRIPTION_AND_DCA'
        elif '恢复申购' in title and re.search(r'不再限制申购金额|不设申购金额限制|取消申购金额限制', text):
            if any(t in text for t in ('其他限制', '部分销售', '代销渠道', '美元')):
                raise ValueError('Resumption has unresolved residual rules.')
            status, scope = 'OPEN', 'SUBSCRIPTION_ONLY'
            if re.search(r'定期定额|定投', scope_text): scope = 'SUBSCRIPTION_AND_DCA'
        else: raise ValueError('Related notice needs a supported rule.')
        result.update(parse_status='PARSED', reason='EXPLICIT_CODE_CHANNEL_DATE_RULE')
    except (ValueError, ArithmeticError):
        status, limit, channel, scope, inclusive, aggregation = 'UNKNOWN', None, 'ALL_CHANNELS', 'UNRESOLVED', None, None
        limits_by_channel = None
        # Unparsed new related notices are visible as unknown from their actual
        # publication; they do not re-date a historical accepted permission.
        effective, end, basis = source_date, None, 'UNPARSED_NOTICE_BLOCKS_OLD_CONFIRMATION'
    supersedes = {}
    if limits_by_channel or limits_by_class:
        # Rebuild only the old pending events for this exact original. Each
        # channel replaces its share's blocker once the parsed rule is effective.
        versions = SUPPORTED_PARSER_VERSIONS[:SUPPORTED_PARSER_VERSIONS.index(parser_version)]
        for version in versions:
            legacy = parse_announcement(parent, title=title, text=original_text, source_date=source_date,
                instance_id=instance_id, body_sha256=body_sha256, observed_on=observed_on, parser_version=version)
            if legacy['parse_status'] == 'PENDING':
                for event in legacy['events']:
                    supersedes.setdefault(event['share_code'], []).append(event['revision'])
    for code in codes:
        if limits_by_class:
            limit = limits_by_class[data['shares'][code]['share_class']]
        for event_channel, event_limit in (limits_by_channel or {channel: limit}).items():
            event = dict(share_code=code, share_class=data['shares'][code]['share_class'], currency='CNY',
                status=status, limit=event_limit, limit_unit='CURRENCY_AMOUNT' if event_limit else None,
                channel=event_channel, scope=scope, threshold_inclusive=inclusive,
                aggregation_codes=codes if aggregation == 'COMBINED' else [code],
                effective_date=effective, effective_date_basis=basis, end_date=end, source_date=source_date,
                source_url=DOCUMENT_URL_PREFIX + instance_id,
                body_sha256=body_sha256, parser_version=parser_version, supersedes=supersedes.get(code, []))
            event['revision'] = sha256(canonical(event).encode()).hexdigest()
            result['events'].append(event)
    return result
