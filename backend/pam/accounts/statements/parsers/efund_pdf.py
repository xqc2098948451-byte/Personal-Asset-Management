"""E Fund PDF coordinates, in PDF points (larger y first). No I/O."""
from bisect import bisect_left
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import re

from ..classifier import deduplicate_dividends_and_txs, pair_custody_transfers
from ..contracts import Dividend, Holding, ReportedTotals, SCHEMA_VERSION, StatementDraft, Transaction
from .base import DetectionResult, ParsedStatement, RawStatementDocument
from . import efund_contract as ef

BALANCE, TRADES, DISTRIBUTIONS = ef.TABLE_HEADERS
AGENCIES = {'易方达财富': 'AGENCY_EFUND_DIRECT', '易方达': 'AGENCY_EFUND', '中国建设银行': 'AGENCY_CCB'}
_DATE = r'[0-9]{4}-[0-9]{2}-[0-9]{2}'
_PERIOD = re.compile(rf'({_DATE})(?:至|到|~|—+|-+|–|/|起至)({_DATE})')
_NOISE = re.compile(r'专用章|电子印章|电子签章|业务章|红章|'
                    r'^第?\d+页[,，/]?(?:共\d+页)?$|^第?\d+/\d+页?$|^[-—]\d+[-—]$')
_PRIVATE = re.compile(r'姓名|客户|持有人|账号|帐号|账户|证件|身份证|电话|邮箱|地址|卡号|手机|先生|女士')


def _digest(text, length):
    return sha256(text.encode()).hexdigest()[:length].upper()


def _label(text, *, agency=False):
    # Only table cells with a product / institution shape can become display labels.
    text = ef.normalize_fund_name(text)
    if (_PRIVATE.search(text) or re.search(r'[0-9]{6}', text)
            or not re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9().&+\-]{2,96}', text)):
        raise ValueError('INVALID_LABEL')
    if agency:
        if text not in AGENCIES and not re.search(r'(银行|基金|证券|财富|销售|公司|金融|理财|机构|保险|信托)[A-Z]?$', text):
            raise ValueError('INVALID_AGENCY')
    elif not re.search(r'易方达|基金|指数|货币|混合|联接|债券|股票|黄金|理财|ETF|QDII', text):
        raise ValueError('INVALID_FUND_NAME')
    return text


def _number(value):
    if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?', value) or len(value) > 40:
        raise ValueError('INVALID_DECIMAL')
    return value.replace(',', '')


def _bands(page):
    bands = []
    for y, x, raw in sorted(page, key=lambda span: (-span[0], span[1])):
        text = ef.normalize_fund_name(raw)
        if not text or _NOISE.search(text):
            continue
        if not bands or bands[-1][0] - y > 2:
            bands.append((y, []))
        bands[-1][1].append((x, text))
    for y, spans in bands:
        spans.sort()
        yield y, spans, ''.join(s for _, s in spans)


def _header(spans, table):
    # Permit separately positioned glyphs within one header cell.
    expected = ef.TABLE_HEADERS[table]
    xs, part = [], ''
    for x, text in spans:
        if not part:
            xs.append(x)
        part += text
        if len(xs) > len(expected) or not expected[len(xs)-1].startswith(part):
            return None
        if part == expected[len(xs)-1]:
            part = ''
    if len(xs) == len(expected) and not part and all(a < b for a, b in zip(xs, xs[1:])):
        return xs


def _read_header(spans, table, remaining):
    """Headers may split long captions onto a second baseline."""
    xs = _header(spans, table)
    if xs:
        return xs
    _, lower, _ = next(remaining, (None, [], ''))
    if len(spans) == len(ef.TABLE_HEADERS[table]):
        combined = list(spans)
        for x, text in lower:
            i = min(range(len(spans)), key=lambda j: abs(spans[j][0] - x))
            left, prefix = combined[i]
            combined[i] = left, prefix + text
        xs = _header(combined, table)
        if xs:
            return xs
    raise ValueError('INVALID_HEADER')


def _rows(table, xs, bands):
    """Attach wrapped fragments above and below the date/code baseline to the nearest anchor."""
    if not bands:
        return
    boundaries = [(a + b) / 2 for a, b in zip(xs, xs[1:])]
    lines, anchors = [], []
    for y, spans in bands:
        cells = [''] * len(xs)
        for x, text in spans:
            cells[bisect_left(boundaries, x)] += text
        if re.fullmatch(r'[0-9]{6}' if table == BALANCE else _DATE, cells[1]):
            anchors.append(-y)
        elif cells[1] or any(cells[4:6]):
            raise ValueError('INVALID_ROW')
        lines.append((-y, cells))
    if not anchors:
        if lines:
            raise ValueError('INVALID_ROW')
        return
    rows = [[''] * len(xs) for _ in anchors]
    for y, cells in lines:
        i = bisect_left(anchors, y)
        if i and (i == len(anchors) or y - anchors[i-1] <= anchors[i] - y):
            i -= 1
        if abs(y - anchors[i]) > 20:
            continue
        for j, cell in enumerate(cells):
            if cell:
                rows[i][j] += ('\n' if rows[i][j] else '') + cell
    for row in rows:
        yield [ef.normalize_fund_name(cell) for cell in row]


def _tables(document):
    period = table = xs = totals = None
    tables = {name: [] for name in ef.TABLE_HEADERS}
    headers = []
    for page in document.positioned_pages:
        bands = []
        remaining = _bands(page)
        for y, spans, text in remaining:
            title = next((t for t in tables if t in text), None)
            if title:
                if table:
                    tables[table].extend(_rows(table, xs, bands))
                if title != table:
                    if len(headers) >= len(tables) or title != tuple(tables)[len(headers)]:
                        raise ValueError('INVALID_TABLE_ORDER')
                    xs = None
                table, bands = title, []
                continue
            if match := _PERIOD.search(text):
                if period and period != match.groups():
                    raise ValueError('INVALID_PERIOD')
                period = match.groups()
                continue
            if not table:
                continue
            if _PRIVATE.search(text):
                if xs and any(re.fullmatch(_DATE, s) for _, s in spans):
                    raise ValueError('INVALID_ROW')
                continue
            if text.startswith('基金名称') or text.startswith('基金') and '销售机构' in text:
                tables[table].extend(_rows(table, xs, bands))
                xs, bands = _read_header(spans, table, remaining), []
                if table not in headers:
                    headers.append(table)
                continue
            if table == BALANCE and re.match(r'^(?:总?合计|总计|参考市值合计)', text):
                amounts = [s for _, s in spans if re.fullmatch(r'[\d,.]+', s)]
                if amounts:
                    totals = ReportedTotals(market_value=_number(amounts[-1]),
                                            shares=_number(amounts[0]) if len(amounts) == 2 else None)
                continue
            if (not xs or re.match(r'^(?:注[:、]|说明[:、]|温馨提示|本期无|无交易|无分红|合计|小计|总计|打印日期)', text)
                    or len(spans) == 1 and text.isdigit() and len(text) <= 3):
                continue
            bands.append((y, spans))
        if table:
            tables[table].extend(_rows(table, xs, bands))
    if not period or headers != list(tables):
        raise ValueError('INCOMPLETE_STATEMENT')
    return period, tables, totals


class EFundPDFParser:
    company_id, parser_id, parser_version = ef.COMPANY_ID, ef.PARSER_ID, ef.PARSER_VERSION

    def detect(self, document: RawStatementDocument) -> DetectionResult:
        text = ''.join(ef.normalize_fund_name(s) for page in document.positioned_pages for _, _, s in page)
        matched = '易方达' in text and all(title in text for title in ef.TABLE_HEADERS)
        return DetectionResult(matched, 100 if matched else 0, 'EFUND_THREE_TABLES' if matched else 'LAYOUT_MISMATCH')

    def parse(self, document: RawStatementDocument) -> ParsedStatement:
        if not self.detect(document).matched:
            raise ValueError('UNSUPPORTED_FORMAT')
        (start, end), tables, totals = _tables(document)
        names, labels, codes = {}, {}, defaultdict(set)

        def position(name, agency, code=None):
            name = _label(name)
            agency = _label(agency, agency=True)
            key = AGENCIES.get(agency, 'AGENCY_EXT_' + _digest(agency, 8))
            if labels.setdefault(key, agency) != agency:
                raise ValueError('AGENCY_COLLISION')
            if code is not None:
                codes[name].add(code)
            elif len(codes[name]) == 1:
                code = next(iter(codes[name]))
            else:
                code = 'FUND_EXT_' + _digest(name, 16)
            if names.setdefault(code, name) != name:
                raise ValueError('FUND_NAME_CONFLICT')
            return dict(normalized_fund_key=code, sales_agency=key)

        holdings, trades, dividends = [], [], []
        for name, code, shares, agency, day, nav, value in tables[BALANCE]:
            holdings.append(Holding(**position(name, agency, code), shares=_number(shares),
                                    market_value=_number(value), nav_date=day, unit_nav=_number(nav)))
        for name, day, kind, nav, shares, amount, fee, unit, agency, result in tables[TRADES]:
            _check_scope(day, start, end, unit)
            amount = _number(amount)
            tx_type = ef.TX_TYPE_MAP.get(kind, 'UNSUPPORTED')
            basis = 'GROSS' if tx_type in ('PURCHASE', 'DCA_PURCHASE') else 'UNKNOWN'
            trades.append(Transaction(**position(name, agency), confirmation_date=day,
                confirm_status=ef.CONFIRM_STATUS_MAP.get(result, 'UNKNOWN'), tx_type=tx_type,
                unit_nav=None if nav in ('', '-', '--', '—') else _number(nav), fee=_number(fee),
                amount=amount, amount_basis=basis if Decimal(amount) else 'ZERO_AMOUNT',
                confirmed_shares=_number(shares)))
        for name, day, mode, nav, shares, amount, unit, agency in tables[DISTRIBUTIONS]:
            _check_scope(day, start, end, unit)
            dividends.append(Dividend(**position(name, agency), confirmation_date=day,
                mode=ef.DIVIDEND_MODE_MAP.get(mode, 'UNKNOWN'), confirm_status='CONFIRMED',
                confirmed_shares=_number(shares), amount=_number(amount)))
        trades, dividends = deduplicate_dividends_and_txs(pair_custody_transfers(trades), dividends)
        draft = StatementDraft(schema_version=SCHEMA_VERSION, company_id=self.company_id,
            parser_id=self.parser_id, parser_version=self.parser_version, channel=document.channel,
            source_digest=document.source_digest, account_alias='ACCT_' + document.source_digest[:16].upper(),
            period_start=start, period_end=end, holdings_snapshot=holdings, reported_totals=totals,
            transactions=trades, dividends=dividends)
        return ParsedStatement(draft, names, labels)


def _check_scope(day, start, end, unit):
    if not start <= day <= end or unit not in ('人民币', '人民币元', '元', 'CNY', 'RMB', '份'):
        raise ValueError('INVALID_STATEMENT_SCOPE')
