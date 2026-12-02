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
CURRENT_PARSER_VERSION = 'EID_PURCHASE_BODY_CNY_V6'
SCOPE_PARSER_VERSIONS = (SCOPE_PARSER_V5, CURRENT_PARSER_VERSION)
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
    return bool(re.search(r'T类(?:基金)?份额+(?:暂停|恢复|调整)', compact(title)))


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


def parse_announcement(parent, *, title, text, source_date, instance_id, body_sha256, observed_on,
                       parser_version=PARSER_VERSION):
    from .confirmed_funds import catalog
    data = catalog()
    if (parser_version not in SUPPORTED_PARSER_VERSIONS
            or parent not in data['parents'] or re.fullmatch(r'[1-9][0-9]{0,8}', instance_id) is None
            or re.fullmatch(r'[a-f0-9]{64}', body_sha256) is None or type(observed_on) is not date
            or date.fromisoformat(source_date) > observed_on):
        raise ValueError('Exact official announcement identity/date required.')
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
    # Currency/class in an operative clause defines the scope. Codes in the
    # basic-information table merely identify the fund and all its classes.
    if ('美元' in title and '人民币' not in title) or re.search(
            r'(?:本基金|下属)(?:的)?美元份额[^。；;]{0,100}(?:起暂停|起恢复|暂停申购)', text):
        return dict(result, parse_status='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE')
    operative = re.search(r'(?:起[,，]?|决定继续)([^。；;]{0,600}(?:申购)[^。；;]{0,300})', text)
    scope_text = title + (operative[1] if operative else '')
    classes = set(re.findall(r'([ACDEFIY])类', scope_text))
    t_share = 'T类(?:基金)?份额+' if parser_version == CURRENT_PARSER_VERSION else 'T类(?:基金)?份额'
    t_scope = rf'{t_share}(?:暂停|恢复|调整)'
    if scope_parser and re.search(t_scope, title):
        explicit_t_scope = re.search(t_scope, text)
        parent_identified = parent in re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', text)
        if parser_version == CURRENT_PARSER_VERSION:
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
    if classes:
        codes = [c for c in codes if data['shares'][c]['share_class'] in classes]
        if not codes:
            return dict(result, parse_status='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE')
    status, limit, channel, scope, inclusive, aggregation = 'UNKNOWN', None, 'ALL_CHANNELS', 'UNRESOLVED', None, None
    effective, end, basis = source_date, None, 'UNPARSED_NOTICE_BLOCKS_OLD_CONFIRMATION'
    limits_by_channel = None
    try:
        if parent not in re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])', text):
            raise ValueError('Body does not identify the exact parent.')
        published = re.search(r'公告送出日期[:：]?' + DATE, text)
        if published and _day(published) != source_date: raise ValueError('Body/catalog publication day differs.')
        is_limit = '大额' in title or '限额' in title or '金额限制' in title
        dual = None
        if is_limit and parser_version != PARSER_VERSION:
            dual = _dual_channel_caps(text, {data['shares'][c]['share_class'] for c in codes})
        starts = {_day(m) for m in re.finditer(r'(?:自|决定自)' + DATE + r'起', text)}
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
        if dual:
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
    if limits_by_channel:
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
