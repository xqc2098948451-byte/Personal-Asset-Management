"""Exact-share EID product summaries; unknown layouts never imply free purchase.

Legal document fees are separate from the old sales-platform reference feed.
Only the ordinary-investor, front-end CNY purchase schedule is executable here.
"""
from datetime import date
from decimal import Decimal
import json
import re
import unicodedata

from .fund_fee_contracts import fee_codes, fee_identity

VERSION = 'EID_PRODUCT_SUMMARY_V1'
INDEX_URL = 'http://eid.csrc.gov.cn/fund/disclose/index.html'
REPORT_TYPE = 'FA010080'
PROFILES = {'017641': 'MORGAN', '019172': 'MORGAN', '021707': 'FULLGOAL', '000307': 'EFUND'}
PROFILES.update(dict.fromkeys(('000834','007721','015299','016055','016452','016532','017028',
    '018043','018064','019524','019547','040046','050025','160213','270042','539001'), 'SIMPLE'))
PROFILES.update({'018966':'NON_SPECIFIC', '019736':'BAOYING'})
PROFILES.update({'161125':'EFUND_BLOCK','161130':'EFUND_BLOCK','019441':'WANJIA_OTHER','020602':'EFUND_OTHER'})


def compact(text):
    if type(text) is not str or not 0 < len(text) <= 200_000:
        raise ValueError('EID_SUMMARY_TEXT_BOUND')
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def document_url(instance_id):
    if type(instance_id) is not str or re.fullmatch(r'[1-9][0-9]{0,8}', instance_id) is None:
        raise ValueError('EID_SUMMARY_DOCUMENT_ID')
    return 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=' + instance_id


def catalog_page(code, body, *, observed_on, report_types=None):
    if code not in fee_codes() or type(body) is not bytes or len(body) > 2*1024*1024 or type(observed_on) is not date:
        raise ValueError('EID_SUMMARY_CATALOG_BOUND')
    payload = json.loads(body)
    total, rows = payload.get('iTotalRecords'), payload.get('aaData')
    if type(total) is not int or not 0 <= total <= 400 or type(rows) is not list or len(rows) > 20:
        raise ValueError('EID_SUMMARY_CATALOG_SHAPE')
    identities = set()
    allowed={REPORT_TYPE} if report_types is None else report_types
    if allowed not in ({REPORT_TYPE},{'FA010010','FA010020','FA010030','FA010040'}):raise ValueError('EID_SUMMARY_CATALOG_IDENTITY')
    for row in rows:
        if (type(row) is not dict or row.get('fundCode') != code or row.get('reportCode') not in allowed
                or row.get('tableName') != 'PDF' or ('产品资料概要' if report_types is None else '招募说明书') not in row.get('reportName', '')
                or type(row.get('uploadInfoId')) is not int):
            raise ValueError('EID_SUMMARY_CATALOG_IDENTITY')
        document_url(str(row['uploadInfoId']))
        if date.fromisoformat(row['reportSendDate']) > observed_on or row['uploadInfoId'] in identities:
            raise ValueError('EID_SUMMARY_CATALOG_DATE_OR_DUPLICATE')
        identities.add(row['uploadInfoId'])
    return total, rows


def _wrapped_identities(text, shares):
    from .fund_return_contracts import catalog_data
    if shares is None:
        shares = catalog_data()['shares']
    header = re.split(r'二\s*、', unicodedata.normalize('NFKC', text), maxsplit=1)[0]
    parents = re.findall(r'(?m)(?<!下属)基金主?代码[ \t]+([0-9]{6})[ \t]*\r?$', header)
    rows = re.findall(r'(?m)^[ \t]*下属基金份额类[ \t]+([^\n]+?)[ \t]+下属基金份额类[ \t]+'
                      r'([0-9]{6})[ \t]*\r?\n[ \t]*别[ \t]+([^\n]+?)[ \t]+别代码[ \t]*\r?$', header)
    normalized = compact(header)
    codes = [code for _, code, _ in rows]
    # Dividend documents have their own versioned replay of this layout.
    if (len(parents) != 1 or not 1 <= len(rows) <= 8 or len(set(codes)) != len(rows)
            or normalized.count('下属基金份额类') != 2 * len(rows)
            or normalized.count('代码') != len(rows) + 1
            or normalized.count('交易币种') != 1 or '交易币种人民币' not in normalized):
        raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
    for start, code, end in rows:
        share = shares.get(code, {})
        name = share.get('share_name') or share.get('nav', {}).get('eid_raw_share_name')
        if (code not in fee_codes() or share.get('parent_code') != parents[0]
                or share.get('currency', 'CNY') != 'CNY' or not name
                or share.get('share_class') != fee_identity(code)['share_class']
                or compact(start + end) != compact(name)):
            raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
    return [(code, 'CNY') for code in codes]


def summary_identities(text, *, shares=None):
    """Read explicit subordinate codes; combined CNY summaries retain each code."""
    header = compact(text).split('二、', 1)[0]
    if '基金产品资料概要' not in header:
        raise ValueError('EID_SUMMARY_HEADER_MISSING')
    if '下属基金份额类' in header and not re.search(r'下属基金(?:交易)?代码|份额代码', header):
        return _wrapped_identities(text, shares)
    labels = r'(?:下属基金交易代码|下属基金代码|份额代码)'
    codes = re.findall(labels + r'([0-9]{6})(?![0-9])', header)
    if not re.search(labels, header):
        # Reviewed Tianhong template explicitly suffixes its share field with
        # the class, while the plain 基金代码 remains the parent. Require the
        # same class in the document's own title; never choose the parent.
        suffixed = re.findall(r'基金代码([ACDEFI])([0-9]{6})(?![0-9])', header)
        if shares is not None and suffixed:
            if (len({code for _, code in suffixed}) != len(suffixed)
                    or any(code not in shares or shares[code]['share_class'] != share_class for share_class, code in suffixed)):
                raise ValueError('EID_SUMMARY_EXACT_CLASS_MISMATCH')
            codes = [code for _, code in suffixed]
        elif len(suffixed) == 1 and '(' + suffixed[0][0] + '类份额)' in header:
            codes = [suffixed[0][1]]
        elif not suffixed:
            # Reviewed Nanfang PDFs contain one class-specific code rather
            # than a separate parent row. Both the explicit title class and
            # admitted exact code's class must agree.
            single = re.findall(r'(?<!下属)基金代码([0-9]{6})(?![0-9])', header)
            classes = set(re.findall(r'\(([ACDEFI])类份额\)', header))
            if (shares is not None and len(single) == 1 and single[0] in shares
                    and (shares[single[0]]['share_class'] in classes
                         or shares[single[0]]['share_class'] == 'BASE' and not classes)):
                codes = single
            elif (len(single) == 1 and single[0] in fee_codes() and len(classes) == 1
                    and fee_identity(single[0])['share_class'] in classes):
                codes = single
            elif (single == ['160213'] and not classes and
                  fee_identity(single[0])['share_class'] == 'UNLETTERED_SINGLE_CLASS'):
                # The reviewed, unlettered single-class Guotai 160213 PDF has
                # no parent/subordinate distinction. This is an exact exception.
                codes = single
    # A neighbouring second code without a new field is ambiguous.
    if re.search(labels + r'[0-9]{12}', header) or not 1 <= len(codes) <= 8 or len(set(codes)) != len(codes):
        raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
    currencies = re.findall(r'交易币种(人民币|美元|港币|欧元)', header)
    if '基金主代码' in header:
        from .fund_return_contracts import catalog_data
        members = shares if shares is not None else catalog_data()['shares']
        parents = re.findall(r'基金主代码([0-9]{6})(?![0-9])', header)
        if (len(parents) != 1 or header.count('基金主代码') != 1
                or any(members.get(code, {}).get('parent_code') != parents[0] for code in codes)):
            raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
        classes = set(re.findall(r'\(([ACDEFI])类份额\)', header))
        if classes and classes != {members[code].get('share_class') for code in codes}:
            raise ValueError('EID_SUMMARY_EXACT_CLASS_MISMATCH')
    if len(currencies) != 1 or header.count('交易币种') != 1:
        raise ValueError('EID_SUMMARY_CURRENCY_MISSING')
    currency = {'人民币': 'CNY', '美元': 'USD', '港币': 'HKD', '欧元': 'EUR'}[currencies[0]]
    if '基金主代码' in header and any(members[code].get('currency') != currency for code in codes):
        raise ValueError('EID_SUMMARY_CURRENCY_MISSING')
    return [(code, currency) for code in codes]


def summary_identity(text):
    identities = summary_identities(text)
    if len(identities) != 1:
        raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
    return identities[0]


def catalog_summary_identities(text, *, row, shares):
    """Read candidate shares after validating any explicit advisory T-share scope."""
    from .eid_fee_document import advisory_fee_scope

    advisory = advisory_fee_scope(text, row=row, shares=shares)
    if advisory is not None:
        admitted, _ = advisory
        return admitted
    return summary_identities(text)


def _document_publication(text):
    header = compact(text).split('本概要', 1)[0]
    day = r'([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日'
    send = re.findall(r'送出日期:?' + day, header)
    if len(send) == 1:
        return dict(document_publication_date=date(*map(int,send[0])).isoformat(),
                    document_publication_date_basis='PDF_SEND_DATE', information_as_of=None)
    # Fullgoal prints the publication date immediately under its title, followed
    # by a distinct information cutoff. These two dates must never be conflated.
    title = re.findall(r'产品资料概要(?:更新|\(更新\))' + day + r'\(信息截至:?' + day + r'\)', header)
    if not send and len(title) == 1:
        published = date(*map(int,title[0][:3]))
        cutoff = date(*map(int,title[0][3:]))
        if cutoff <= published:
            return dict(document_publication_date=published.isoformat(),
                        document_publication_date_basis='PDF_TITLE_DATE', information_as_of=cutoff.isoformat())
    raise ValueError('EID_SUMMARY_PUBLICATION_DATE_MISSING_OR_AMBIGUOUS')


def _amount(text):
    text = text.replace('元', '')
    multiplier = Decimal(10000) if text.endswith('万') else Decimal(1)
    value = Decimal(text.removesuffix('万')) * multiplier
    if value < 0 or value != value.to_integral_value():
        raise ValueError('EID_SUMMARY_TIER_AMOUNT')
    return format(value, 'f')


def _bounds(text):
    number = r'[0-9]+(?:\.[0-9]+)?(?:万)?(?:元)?'
    bounded = re.fullmatch('(' + number + r')≤M<(' + number + ')', text)
    less = re.fullmatch(r'M<(' + number + ')', text)
    above = re.fullmatch(r'M≥(' + number + ')', text)
    above_left = re.fullmatch('(' + number + r')≤M', text)
    if bounded: return _amount(bounded[1]), _amount(bounded[2])
    if less: return '0', _amount(less[1])
    if above: return _amount(above[1]), None
    if above_left: return _amount(above_left[1]), None
    raise ValueError('EID_SUMMARY_TIER_BOUNDS')


def _simple_subscription(sales, *, profile):
    sales = re.sub(r'(?<=[0-9]),(?=[0-9])', '', sales).replace('<=','≤').replace('>=','≥')
    table = re.split(r'(?m)^[ \t]*注[ \t]*:', sales, maxsplit=1)[0]
    physical = [line for line in table.splitlines() if line.strip()]
    lines = [compact(line) for line in physical]
    number = r'[0-9]+(?:\.[0-9]+)?(?:\s*万)?(?:\s*元)?'
    pattern = re.compile(r'(?:(?:' + number + r'\s*≤\s*)?M\s*[<≥]\s*' + number + r'|' + number + r'\s*≤\s*M)')
    rows = [(i,line,pattern.search(line)) for i,line in enumerate(physical) if pattern.search(line)]
    if profile == 'NON_SPECIFIC':
        if not rows or any('非特定投资群体' not in line for _,line,_ in rows):
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    elif profile == 'OTHER_ROWS':
        if len(rows) != 4 or any('其他投资者' not in line for _,line,_ in rows):
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    elif profile == 'OTHER_BLOCK':
        if (len(rows) != 3 or '其他投资者' not in rows[0][1]
                or any('同上' not in line for _,line,_ in rows[1:])):
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    elif profile == 'EXPLICIT_ORDINARY_BLOCK':
        if len(rows) != 4:
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    elif profile == 'BAOYING':
        # The first four rows are initial offering fees, the next four daily
        # purchase fees. Both named blocks and repeated bounds are mandatory.
        if (len(rows) != 8 or not any('认购费' in line for _,line,_ in rows[:4])
                or not any('申购费' in line for _,line,_ in rows[4:])
                or [compact(r[2][0]) for r in rows[:4]] != [compact(r[2][0]) for r in rows[4:]]):
            raise ValueError('EID_SUMMARY_OFFERING_PURCHASE_BLOCK')
        rows = rows[4:]
    elif any('特定' in line for _,line,_ in rows) or '认购费' in compact(table):
        raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    result = []
    for index,line,match in rows:
        bounds, tail = compact(match[0]), compact(line[match.end():])
        if index+1 < len(lines):
            spill = re.fullmatch(r'(?:申购费\(前收费\))?(万元|万|元)',lines[index+1])
            if spill:
                bounds += spill[1]
        rates = re.findall(r'([0-9]+(?:\.[0-9]+)?)%',tail)
        fixed = re.findall(r'([0-9]+(?:\.[0-9]+)?)元/笔|每笔([0-9]+(?:\.[0-9]+)?)元',tail)
        fixed = [next(value for value in pair if value) for pair in fixed]
        if not rates and not fixed and profile in ('EXPLICIT_ORDINARY_BLOCK','OTHER_BLOCK'):
            # These two reviewed E Fund templates wrap the ordinary fixed-fee
            # value and 元/笔 onto adjacent rows. Stop before any new tier/rate.
            continuation = []
            for following in lines[index+1:index+3]:
                if '%' in following or re.search(r'M[<≥]|≤M|N[<≥≤]',following):
                    break
                continuation.append(following)
            joined = tail + ''.join(continuation)
            fixed = re.findall(r'取[,，]([0-9]+)[^0-9%]{0,80}元/笔',joined)
            if not fixed:
                fixed = re.findall(r'([0-9]+)(?:同上)?元/笔',joined)
        if (rates and fixed or len(rates or fixed) != 1):
            raise ValueError('EID_SUMMARY_FEE_COLUMN')
        lower, upper = _bounds(bounds)
        value = Decimal(rates[0])/100 if rates else Decimal(fixed[0])
        if not 0 <= value <= (Decimal(1) if rates else Decimal(1000000)):
            raise ValueError('EID_SUMMARY_FEE_BOUND')
        result.append(dict(lower=lower, upper=upper, kind='RATE' if rates else 'FIXED', value=format(value.normalize(),'f')))
    return _validated_tiers(result)


def _ordinary_subscription_block(code, sales):
    lines = sales.splitlines()
    if code in ('161125','161130'):
        special = [i for i,line in enumerate(lines) if '特定投资群体' in line and '非特定投资群体' not in line]
        if not special:
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
        ordinary = lines[:special[0]]
        if sum('非特定投资群体' in line for line in ordinary) != 4:
            raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
        return _simple_subscription('\n'.join(ordinary),profile='EXPLICIT_ORDINARY_BLOCK')
    other = [i for i,line in enumerate(lines) if '其他投资者' in line]
    if not other:
        raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    ordinary = lines[other[0]:]
    if code == '019441':
        marker = '万家纳斯达克100指数发起式(QDII)C'
        stop = next((i for i,line in enumerate(ordinary) if line.strip() and marker in compact(line)),None)
        if stop is None:
            raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
        return _simple_subscription('\n'.join(ordinary[:stop]),profile='OTHER_ROWS')
    return _simple_subscription('\n'.join(ordinary),profile='OTHER_BLOCK')


def _validated_tiers(result):
    if not 1 <= len(result) <= 16 or result[0]['lower'] != '0' or result[-1]['upper'] is not None:
        raise ValueError('EID_SUMMARY_INCOMPLETE_TIERS')
    for index, tier in enumerate(result):
        if tier['upper'] is not None and Decimal(tier['upper']) <= Decimal(tier['lower']):
            raise ValueError('EID_SUMMARY_EMPTY_TIER')
        if index and result[index-1]['upper'] != tier['lower']:
            raise ValueError('EID_SUMMARY_TIER_GAP_OR_OVERLAP')
    return result


def subscription_tiers(code, text):
    profile = PROFILES.get(code)
    normalized = unicodedata.normalize('NFKC', text).replace('＜', '<')
    if '基金销售相关费用' not in normalized or '基金运作相关费用' not in normalized:
        raise ValueError('EID_SUMMARY_LAYOUT_UNSUPPORTED')
    sales = normalized.split('基金销售相关费用', 1)[1].split('基金运作相关费用', 1)[0]
    if '基金销售相关费用' in sales:
        raise ValueError('EID_SUMMARY_LAYOUT_UNSUPPORTED')
    # Remove only standalone page counters before indexing physical rows.
    # Keep the original text and page boundaries for the evidence fields.
    sales = '\n'.join(line for line in sales.splitlines()
                      if not line.strip() or not re.fullmatch(r'[0-9]+/[0-9]+', compact(line)))
    if code == '019442':
        # The shared Wanjia report names the C table separately from A's fees.
        marker = '万家纳斯达克100指数发起式(QDII)C'
        if compact(sales).count(marker) != 1:
            raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
        source_lines = sales.splitlines()
        start = next((i for i,line in enumerate(source_lines) if line.strip() and marker in compact(line)),None)
        if start is None:
            raise ValueError('EID_SUMMARY_EXACT_SHARE_MISSING')
        sales = '\n'.join(source_lines[start:])
    if profile in ('EFUND_BLOCK','WANJIA_OTHER','EFUND_OTHER'):
        return _ordinary_subscription_block(code,sales)
    if profile is None and code in fee_codes():
        zero = compact(sales)
        clazz = fee_identity(code)['share_class']
        if clazz != 'A' and not re.search(r'M[<≥]|≤M',zero):
            if re.search(r'特定|养老金|养老|优惠|折扣',zero):
                raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
            for line in sales.splitlines():
                if '申购费' in line and any(Decimal(rate) > 0 for rate in re.findall(r'([0-9]+(?:\.[0-9]+)?)%',line)):
                    raise ValueError('EID_SUMMARY_FEE_AMBIGUOUS')
            explicit = (re.search(r'不收取(?:认购费/)?申购费用?',zero)
                        or '份额无申购费' in zero
                        or re.search(r'认/申购费率为0(?:\.0+)?(?:%|。|$)',zero))
            if (explicit and clazz in zero) or (code == '017030' and '申购费(前收费)-0.00%' in zero):
                return [dict(lower='0',upper=None,kind='RATE',value='0')]
        raise ValueError('EID_SUMMARY_PURCHASE_NOT_EXPLICIT')
    if profile in ('SIMPLE','NON_SPECIFIC','BAOYING'):
        return _simple_subscription(sales,profile=profile)
    if profile is None:
        raise ValueError('EID_SUMMARY_LAYOUT_UNSUPPORTED')
    if profile == 'FULLGOAL' and '费率(普通客户)' not in compact(sales):
        raise ValueError('EID_SUMMARY_CUSTOMER_COLUMN')
    # Keep physical rows: this prevents columns or redemption rates from being
    # flattened into the purchase fee. EFUND's fixed-fee cell spans three rows.
    lines = [compact(line) for line in sales.splitlines() if line.strip()]
    pattern = re.compile(r'((?:[0-9.]+万?元?≤)?M[<≥][0-9.]+万?元?)')
    result = []
    for index, line in enumerate(lines):
        match = pattern.search(line)
        if not match: continue
        tail = line[match.end():]
        if profile == 'EFUND':
            tail += ''.join(lines[index+1:index+3]) if '非特定投资群体' not in tail and '特定投资群体' not in tail else ''
            if '非特定投资群体' not in tail: continue
        rates = re.findall(r'([0-9]+(?:\.[0-9]+)?)%', tail)
        fixed = re.findall(r'([0-9]+(?:\.[0-9]+)?)元/笔', tail)
        if profile == 'EFUND' and not rates and not fixed:
            # This one reviewed cell prints “按笔收 / 取,1000 / 元/笔”.
            joined = ''.join(lines[index:index+3])
            fixed = re.findall(r'取[,，]([0-9]+)非特定投资群体元/笔|取[,，]([0-9]+)元/笔', joined)
            fixed = [next(v for v in pair if v) for pair in fixed]
        if rates and fixed or not rates and not fixed:
            raise ValueError('EID_SUMMARY_FEE_AMBIGUOUS')
        if profile == 'MORGAN' and len(rates or fixed) != 1:
            raise ValueError('EID_SUMMARY_FEE_COLUMN')
        lower, upper = _bounds(match[1])
        value = Decimal(rates[0])/100 if rates else Decimal(fixed[0])
        if not 0 <= value <= (Decimal(1) if rates else Decimal(1000000)):
            raise ValueError('EID_SUMMARY_FEE_BOUND')
        result.append(dict(lower=lower, upper=upper, kind='RATE' if rates else 'FIXED', value=format(value.normalize(), 'f')))
    return _validated_tiers(result)


def comprehensive_fee(text, *, code=None, shares=None):
    """Read only the printed annual comprehensive rate, including its caveat.

    Percent strings are display values (``0.66`` means 0.66%), never purchase
    fee fractions. No annual-report measurement means an unknown display value
    even when an adjacent table prints a provisional number.
    """
    compact(text)  # Enforce the shared complete-document text bound first.
    # CMER's reviewed template has a separate left-hand '-' placeholder cell.
    # Preserve an adjacent numeric minus sign so it cannot become a positive fee.
    table_text = re.sub(r'(?m)^([ \t]*)-([ \t]{2,})(?=[0-9])', r'\1\2', text)
    pages = [compact(page) if page.strip() else '' for page in table_text.split('\f')]
    normalized = '\f'.join(pages)
    label = '基金运作综合费率(年化)'
    result = dict(comprehensive_rate=None, disclosed_comprehensive_rate=None,
                  comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_DISCLOSED',
                  comprehensive_rate_page=None, comprehensive_rate_excerpt=None)
    measure = normalized.find('基金运作综合费用测算')
    measure = max(0, measure)
    before_note = normalized[measure:].split('注', 1)[0]
    tables = before_note.count(label)
    combined = code is not None and len(summary_identities(text, shares=shares)) > 1
    if tables == 1 and not combined:
        start = normalized.index(label, measure) + len(label)
    elif (code in ('019441', '019442') and tables == 2
          and set(summary_identities(text)) == {('019441','CNY'), ('019442','CNY')}):
        # Wanjia's combined PDF names A and C immediately above their own
        # annual tables. An unlabelled multi-value table remains unknown.
        title = '万家纳斯达克100指数发起式(QDII)' + fee_identity(code)['share_class']
        linked = title + label
        if normalized.count(linked) != 1:
            result['comprehensive_rate_reason'] = 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
            return result
        start = normalized.index(linked) + len(linked)
    else:
        return result
    section = re.split(r'四[、.]|\(四\)', normalized[start:], maxsplit=1)[0]
    section = section.split('万家纳斯达克100指数发起式(QDII)', 1)[0]
    table = section.split('注', 1)[0]
    result['comprehensive_rate_excerpt'] = (label + section)[:2000]
    rates = list(re.finditer(r'([-−]?[0-9]+(?:\.[0-9]+)?)%', table))
    if len(rates) != 1 or rates[0][1].startswith(('-', '−')) or Decimal(rates[0][1]) > 100:
        result['comprehensive_rate_reason'] = 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
        return result
    result['disclosed_comprehensive_rate'] = rates[0][1]
    result['comprehensive_rate_page'] = normalized[:start+rates[0].start()].count('\f') + 1
    if re.search(r'暂无[^。]{0,30}综合费率测算|暂未[^。]{0,40}综合费率测算', section):
        result['comprehensive_rate_reason'] = 'EID_COMPREHENSIVE_NOT_MEASURED'
        return result
    result['comprehensive_rate'] = rates[0][1]
    result['comprehensive_rate_reason'] = None
    return result


def parse_summary(code, text, *, row, body_sha256):
    if (code, 'CNY') not in summary_identities(text) or re.fullmatch('[0-9a-f]{64}', body_sha256) is None:
        raise ValueError('EID_SUMMARY_SHARE_CURRENCY_MISMATCH')
    publication = _document_publication(text)
    if publication['document_publication_date'] != row['reportSendDate']:
        raise ValueError('EID_SUMMARY_PUBLICATION_DATE_MISMATCH')
    # The table extraction is profile-specific; the full original remains the
    # authority. Operating costs are deliberately never used as purchase fees.
    try:
        subscription, subscription_reason = subscription_tiers(code, text), None
    except ValueError as exc:
        subscription, subscription_reason = [], str(exc)
    parsed = dict(version=VERSION, code=code, currency='CNY', customer='ORDINARY',
        source_name='中国证监会基金电子披露网站', source_url=document_url(str(row['uploadInfoId'])),
        publication_date=row['reportSendDate'], title=row['reportName'], body_sha256=body_sha256,
        subscription=subscription, subscription_reason=subscription_reason, operating_included_in_nav=True)
    parsed.update(comprehensive_fee(text, code=code))
    parsed.update(publication)
    pages = text.split('\f')
    parsed['fee_pages'] = [i+1 for i, page in enumerate(pages) if page.strip() and '基金销售相关费用' in compact(page)]
    fee_start = re.search(r'基金销售相关费用', text)
    parsed['legal_fee_excerpt'] = (re.split(r'四\s*[、.]', text[fee_start.start():], maxsplit=1)[0][:20000]
                                    if fee_start else None)
    origin = dict(source_url=parsed['source_url'], publication_date=parsed['publication_date'], body_sha256=body_sha256)
    parsed['field_evidence'] = dict(
        comprehensive_rate=dict(origin, pages=([parsed['comprehensive_rate_page']]
                                               if parsed['comprehensive_rate_page'] is not None else [])),
        subscription=dict(origin, pages=parsed['fee_pages']))
    return parsed


def verified_summaries():
    """All reviewed historical payloads; persisted purchase snapshots remain valid."""
    from pathlib import Path
    from hashlib import sha256
    # A sealed base package may keep its original resource loader while this
    # verified module is supplied by a newer manifest-bound runtime overlay.
    raw = (Path(__file__).parent / 'data/eid-product-summaries-v1.json').read_bytes()
    if sha256(raw.replace(b'\r\n',b'\n')).hexdigest() != 'b61acc25d95827dfb3bd83761763ce0bdd912f28ccbec5d187a07e432ea8866f':
        raise ValueError('EID_SUMMARY_REVIEWED_SEED_CHANGED')
    return json.loads(raw)['records']


def verified_summary(code):
    rows = [(index, row) for index, row in enumerate(verified_summaries()) if row['code'] == code]
    return max(rows, key=lambda item: (item[1]['publication_date'], item[0]))[1] if rows else None
