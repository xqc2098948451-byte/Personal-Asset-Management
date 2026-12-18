"""Standard statement CSV, validated entirely in memory."""
import csv
from hashlib import sha256
from io import StringIO
import re
from unicodedata import normalize

from ..classifier import deduplicate_dividends_and_txs, pair_custody_transfers
from ..contracts import (Dividend, Holding, SCHEMA_VERSION, StatementDraft, Transaction,
                         validate_date, validate_decimal_string)
from .base import DetectionResult, ParsedStatement, RawStatementDocument
from .efund_contract import CONFIRM_STATUS_MAP, DIVIDEND_MODE_MAP, TX_TYPE_MAP

_FIELDS = ('record_type', 'fund_code', 'fund_name', 'sales_agency', 'confirm_date', 'tx_type',
           'confirm_status', 'amount', 'fee', 'shares', 'unit_nav', 'market_value')
_ALIASES = dict(zip('业务分类 基金代码 基金名称 销售机构 确认日期 业务类型 确认结果 确认金额 手续费 确认份额 单位净值 参考市值'.split(), _FIELDS))
_TYPES = {'持仓': 'HOLDING', '交易': 'TRANSACTION', '分红': 'DIVIDEND', 'TX': 'TRANSACTION'}
_PRIVATE = re.compile(r'姓名|客户|持有人|账号|帐号|账户|证件|身份证|电话|邮箱|地址|卡号|手机|先生|女士|'
                      r'phone|email|address|passport|customer|account|idcard|fullname|mobile|identity|'
                      r'bankcard|cardnumber|ssn|持卡人|银行卡|联系人|投资者|[0-9]{6}', re.I)


def _table(document):
    if document.positioned_pages or len(document.text_pages) != 1:
        raise ValueError('UNSUPPORTED_FORMAT')
    rows = csv.reader(StringIO(document.text_pages[0], newline=''), strict=True)
    meta = {}
    for row in rows:
        if not row:
            continue
        if row[0].strip().startswith('#'):
            key, sep, value = ','.join(row).strip()[1:].partition(':')
            key = key.strip()
            if not sep or key not in ('account_alias', 'period') or key in meta:
                raise ValueError('INVALID_METADATA')
            meta[key] = value.strip()
            continue
        fields = [_ALIASES.get(cell.strip(), cell.strip().lower()) for cell in row]
        if len(fields) == len(_FIELDS) and set(fields) == set(_FIELDS):
            return meta, fields, rows
        break
    raise ValueError('UNSUPPORTED_FORMAT')


def _label(value):
    value = normalize('NFKC', value)
    compact = re.sub(r'[\W_]+', '', value)
    allowed = r'[\u3400-\u9fffA-Za-z0-9(][\u3400-\u9fffA-Za-z0-9().&+ _-]{0,95}'
    if _PRIVATE.search(compact) or not re.fullmatch(allowed, value):
        raise ValueError('INVALID_LABEL')
    return value


class GenericCSVStatementParser:
    company_id, parser_id, parser_version = 'generic_csv', 'generic_csv_v1', '1'

    def detect(self, document: RawStatementDocument) -> DetectionResult:
        try:
            _table(document)
        except (csv.Error, ValueError):
            return DetectionResult(False, 0, 'HEADER_MISMATCH')
        return DetectionResult(True, 100, 'STANDARD_CSV')

    def parse(self, document: RawStatementDocument) -> ParsedStatement:
        meta, fields, rows = _table(document)
        alias = meta.get('account_alias', 'ACCT_' + document.source_digest[:16].upper())
        if 'account_alias' in meta and _PRIVATE.search(alias.replace('_', '')):
            raise ValueError('INVALID_ACCOUNT_ALIAS')
        names, labels = {}, {}
        holdings, trades, dividends, dates = [], [], [], []
        for cells in rows:
            if not cells:
                continue
            if len(cells) != len(fields) or any(c.strip().startswith(('=', '+', '-', '@')) for c in cells):
                raise ValueError('INVALID_ROW')
            row = dict(zip(fields, (cell.strip() for cell in cells)))
            amount = validate_decimal_string(row['amount']) if row['amount'] else None
            for field in ('fee', 'shares', 'unit_nav', 'market_value'):
                if row[field]:
                    validate_decimal_string(row[field])
            code = row['fund_code']
            if not re.fullmatch(r'[0-9]{6}', code) and _PRIVATE.search(code.replace('_', '')):
                raise ValueError('INVALID_FUND')
            name = _label(row['fund_name'])
            agency = _label(row['sales_agency'])
            key = agency if agency.startswith('AGENCY_') else (
                'AGENCY_EXT_' + sha256(agency.encode()).hexdigest()[:16].upper())
            if names.setdefault(code, name) != name or labels.setdefault(key, agency) != agency:
                raise ValueError('CONFLICTING_LABELS')
            position = dict(normalized_fund_key=code, sales_agency=key)
            day = row['confirm_date']
            if day:
                validate_date(day)
                dates.append(day)
            kind = row['record_type'].upper()
            kind = _TYPES.get(kind, kind)
            nav = row['unit_nav'] or None
            if kind == 'HOLDING':
                if _PRIVATE.search(row['tx_type'] + row['confirm_status']):
                    raise ValueError('INVALID_HOLDING')
                holdings.append(Holding(**position, shares=row['shares'], market_value=row['market_value'],
                                        nav_date=day or None, unit_nav=nav))
                continue
            status = row['confirm_status'].upper()
            movement = dict(**position, confirmation_date=day, confirm_status=CONFIRM_STATUS_MAP.get(status, status),
                            confirmed_shares=row['shares'], amount=row['amount'])
            tx = row['tx_type'].upper()
            if kind == 'TRANSACTION':
                tx = TX_TYPE_MAP.get(tx, tx)
                basis = 'GROSS' if tx in ('PURCHASE', 'DCA_PURCHASE') else 'UNKNOWN'
                trades.append(Transaction(**movement, tx_type=tx, fee=row['fee'], unit_nav=nav,
                                          amount_basis=basis if amount else 'ZERO_AMOUNT'))
            elif kind == 'DIVIDEND':
                mode = {'DIVIDEND_REINVEST': 'REINVEST', 'CASH_DIVIDEND': 'CASH'}.get(tx, tx)
                dividends.append(Dividend(**movement, mode=DIVIDEND_MODE_MAP.get(mode, mode)))
            else:
                raise ValueError('INVALID_RECORD_TYPE')
        if not names:
            raise ValueError('EMPTY_STATEMENT')
        if 'period' in meta:
            start, end = re.split(r'\s*(?:\.\.|/|至|~|,|\bto\b| - )\s*', meta['period'])
            if any(not start <= day <= end for day in dates):
                raise ValueError('INVALID_PERIOD')
        elif dates:
            start, end = min(dates), max(dates)
        else:
            raise ValueError('MISSING_PERIOD')
        trades, dividends = deduplicate_dividends_and_txs(pair_custody_transfers(trades), dividends)
        draft = StatementDraft(schema_version=SCHEMA_VERSION, company_id=self.company_id,
            parser_id=self.parser_id, parser_version=self.parser_version, channel=document.channel,
            source_digest=document.source_digest, account_alias=alias, period_start=start, period_end=end,
            holdings_snapshot=holdings, reported_totals=None, transactions=trades, dividends=dividends)
        return ParsedStatement(draft, names, labels)
