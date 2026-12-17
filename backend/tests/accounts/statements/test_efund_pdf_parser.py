"""Synthetic coordinates and in-memory Type 0 PDFs. No customer documents."""
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import subprocess
import sys

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from pam.accounts.statements import RawStatementDocument, validate_statement_draft
from pam.accounts.statements import pdf_worker
from pam.accounts.statements.extract import ExtractionError, MAX_BYTES, extract_pdf
from pam.accounts.statements.parsers.efund_contract import TABLE_HEADERS
from pam.accounts.statements.registry import DEFAULT_REGISTRY, RegistryError

NAME = '易方达模拟指数基金A'
CASH = '模拟货币基金B'
DIRECT, BANK = '易方达财富', '中国建设银行'
FIRST, SECOND, THIRD = TABLE_HEADERS
DAY = '2026-10-01'


def line(y, *cells):
    return [(y, 25 + 90 * i, s) for i, s in enumerate(cells) if s]


def trade(y, name, kind, agency=DIRECT, amount='10.00', shares='10', fee='0.00', day=DAY):
    return line(y, name, day, kind, '1.0000', shares, amount, fee, '元', agency, '确认成功')


def layout():
    return [
        line(780, '易方达基金对账单') + line(750, '客户姓名:SYNTH_PRIVATE', '基金账号:000000000000')
        + line(730, '对账期间:2026-10-01至2026-11-30')
        + line(700, FIRST) + line(680, *TABLE_HEADERS[FIRST])
        + line(650, NAME, '000307', '20', DIRECT, DAY, '1.000', '20.00')
        + line(630, NAME, '000307', '10', BANK, DAY, '1.000', '10.00')
        + line(600, '合计', '30', '30.00')
        + line(550, SECOND) + line(530, *TABLE_HEADERS[SECOND])
        + line(507, '易方达模拟指-') + trade(500, '数基金Ａ', '定期定额申购')
        + trade(475, NAME, '申购', BANK, fee='0.07', shares='9.93')
        + [(475, 266, '业务专用章')] + line(30, '第1页共2页'),
        trade(760, CASH, '申购', '模拟销售公司') + trade(730, CASH, '赎回', '模拟销售公司')
        + trade(690, NAME, '转托管转出', amount='0.00')
        + trade(660, NAME, '转托管转入', BANK, amount='0')
        + trade(625, NAME, '红利再投', day='2026-11-02')
        + line(560, THIRD) + line(535, *TABLE_HEADERS[THIRD])
        + line(500, '易方达模拟指数', '2026-11-02', '红利再投', '1', '10.00', '10.00', '元', DIRECT)
        + line(493, '基金A') + line(20, '第2页共2页'),
    ]


def pdf(pages, *, password=None, padding=0):
    writer = PdfWriter()
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type0'),
                             NameObject('/BaseFont'): NameObject('/STSong-Light'),
                             NameObject('/Encoding'): NameObject('/UniGB-UTF16-H')})
    for spans in pages:
        page = writer.add_blank_page(1000, 800)
        if spans:
            page['/Resources'][NameObject('/Font')] = DictionaryObject({NameObject('/F'): font})
            stream = DecodedStreamObject()
            stream.set_data(b'%' + b' ' * padding + b'\n' + ''.join(
                f'BT /F 7 Tf 1 0 0 1 {x} {y} Tm <{s.encode("utf-16-be").hex()}> Tj ET\n'
                for y, x, s in spans).encode())
            page[NameObject('/Contents')] = stream
    if password:
        writer.encrypt(password)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def document(pages):
    return RawStatementDocument(channel='PDF_UPLOAD', positioned_pages=pages, source_digest='a' * 64)


def parse(doc):
    return DEFAULT_REGISTRY.select(doc).parse(doc)


def test_worker_real_positioned_pdf():
    raw = pdf([line(123, '模拟基金A')])
    doc = extract_pdf(raw)
    assert doc.source_digest == sha256(raw).hexdigest()
    assert doc.positioned_pages == (((123, 25, '模拟基金A'),),)
    assert '模拟基金' not in repr(doc)


@pytest.mark.parametrize('source,code', [
    (lambda: pdf([[]]), 'SCANNED_OR_EMPTY_PDF'),
    (lambda: pdf([[]], password='synthetic'), 'ENCRYPTED_PDF'),
    (lambda: pdf([[]] * 201), 'STATEMENT_TOO_LARGE'),
    (lambda: b'%PDF-' + bytes(MAX_BYTES), 'STATEMENT_TOO_LARGE'),
    (lambda: b'%PDF-1.7\nSYNTH_PRIVATE', 'INVALID_PDF'),
    (lambda: b'SYNTH_PRIVATE', 'INVALID_PDF'),
])
def test_safe_worker_errors(source, code):
    with pytest.raises(ExtractionError) as caught:
        extract_pdf(source())
    assert str(caught.value) == caught.value.code == code


def test_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        assert kwargs['timeout'] == 15
        raise subprocess.TimeoutExpired('SYNTH_PRIVATE', 15)
    monkeypatch.setattr(subprocess, 'run', timeout)
    with pytest.raises(ExtractionError, match='^EXTRACTION_TIMEOUT$'):
        extract_pdf(b'%PDF-')


def test_worker_guards_and_json_limit_in_disposable_process():
    assert pdf_worker.MAX_OUTPUT == 4 * 1024 * 1024
    probe = """
import os, socket, sys, runpy
worker = runpy.run_path(sys.argv[1])
worker['_isolate']()
for blocked in (socket.socket, socket.create_connection):
    try:
        blocked()
    except PermissionError:
        continue
    raise AssertionError
if os.name == 'posix':
    import resource
    assert resource.getrlimit(resource.RLIMIT_CPU)[0] <= 15
    assert resource.getrlimit(resource.RLIMIT_AS)[0] <= 256 * 1024 * 1024
worker['main'].__globals__['MAX_OUTPUT'] = 512
try:
    sys.exit(worker['main']())
except MemoryError:
    sys.exit(worker['TOO_LARGE'])
"""
    result = subprocess.run([sys.executable, '-I', '-B', '-c', probe, pdf_worker.__file__],
                            input=pdf(layout()), capture_output=True, timeout=15)
    assert result.returncode == pdf_worker.TOO_LARGE
    assert result.stdout == result.stderr == b''


@pytest.mark.parametrize('real_pdf', [False, True])
def test_three_tables_anchored_across_pages(real_pdf):
    pages = layout()
    parsed = parse(extract_pdf(pdf(pages)) if real_pdf else document(pages))
    draft = parsed.draft
    assert draft.account_alias.startswith('ACCT_')
    assert draft.holdings_snapshot[0].unit_nav == '1.000'
    assert draft.reported_totals.market_value == '30.00'
    assert validate_statement_draft(asdict(draft)) == draft
    assert draft.parser_id == 'efund_pdf_v1'
    assert len(draft.transactions) == 7
    a, b, buy, sell, out, incoming, reinvest = draft.transactions
    assert (a.normalized_fund_key, a.fee, b.fee) == ('000307', '0.00', '0.07')
    assert a.sales_agency == 'AGENCY_EFUND_DIRECT' and b.sales_agency == 'AGENCY_CCB'
    assert buy.tx_type == 'PURCHASE' and sell.tx_type == 'REDEMPTION'
    assert buy.sales_agency.startswith('AGENCY_EXT_') and parsed.agency_labels[buy.sales_agency] == '模拟销售公司'
    assert buy.normalized_fund_key == sell.normalized_fund_key == draft.warnings[0].field
    assert [w.code for w in draft.warnings] == ['UNMAPPED_FUND_CODE']
    assert out.pair_id == incoming.pair_id and out.pairing_status == 'PAIRED'
    assert not out.external_cashflow_effect and not incoming.external_cashflow_effect
    assert not draft.dividends and reinvest.tx_type == 'DIVIDEND_REINVEST'
    assert not reinvest.external_cashflow_effect
    for private in ('SYNTH_PRIVATE', '000000000000'):
        assert private not in str(asdict(parsed))


def test_unknown_layout_and_ambiguous_names():
    with pytest.raises(RegistryError, match='UNSUPPORTED_FORMAT'):
        parse(document([line(1, '易方达')]))
    pages = layout()
    pages[0].append((620, 250, '电子印章'))
    pages[0].extend(line(610, NAME, '000308', '0', '易方达', DAY, '1', '0'))
    result = parse(document(pages))
    assert result.draft.holdings_snapshot[-1].sales_agency == 'AGENCY_EFUND'
    assert result.draft.transactions[0].normalized_fund_key.startswith('FUND_EXT_')
    assert len(result.draft.warnings) == 2


def test_split_header_and_non_duplicate_dividend():
    pages = layout()
    pages[0] = [(y, x, '当前余额' if text == '当前余额(份)' else text) for y, x, text in pages[0]]
    pages[0].append((673, 205, '(份)'))
    pages[1] = [span for span in pages[1] if span[0] != 625]
    draft = parse(document(pages)).draft
    assert draft.dividends[0].normalized_fund_key == '000307'
    assert draft.dividends[0].mode == 'REINVEST'


@pytest.mark.parametrize('bad', ['客户姓名:模拟', '模拟账号0000000', 'SYNTH_PRIVATE', '模拟银行0000000'])
def test_private_or_invalid_cell_never_becomes_label(bad):
    pages = layout()
    pages[1] = [(y, x, bad if s == '模拟销售公司' else s) for y, x, s in pages[1]]
    with pytest.raises(ValueError) as caught:
        parse(document(pages))
    assert bad not in str(caught.value)
