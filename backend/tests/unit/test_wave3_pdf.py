import io
import re
import subprocess
import sys

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from pam.jobs.collection_diagnostics import error_code
from pam.market import fund_return_pdf_worker
from pam.market.eid_product_summaries import summary_identities
from pam.market.fund_announcements import extract_pdf
from pam.market.fund_prospectus_pdf import extract_prospectus
from pam.market.fund_return_contracts import catalog_data
from pam.market.fund_return_parsers import extract_report_pdf, parse_domestic_report


def pdf(count=1, *, lines=None, encrypted=False):
    writer = PdfWriter()
    font = DictionaryObject({NameObject(k): NameObject(v) for k, v in (
        ('/Type', '/Font'), ('/Subtype', '/Type0'), ('/BaseFont', '/SimSun'), ('/Encoding', '/Identity-H'))})
    ref = writer._add_object(font)
    for index in range(1, count+1):
        page = writer.add_blank_page(600, 800)
        if not lines or index not in lines:
            continue
        page[NameObject('/Resources')] = DictionaryObject({
            NameObject('/Font'): DictionaryObject({NameObject('/F1'): ref})})
        stream = DecodedStreamObject()
        stream.set_data('\n'.join(f'BT /F1 10 Tf 20 {700-i*20} Td <{line.encode("utf-16-be").hex()}> Tj ET'
                                  for i, line in enumerate(lines[index])).encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    if encrypted:
        writer.encrypt('fixture')
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.parametrize('extract', [extract_pdf, extract_report_pdf, extract_prospectus])
def test_wave3_repair_real_xref(extract):
    body = pdf(lines={1: ['verified']})
    broken = re.sub(rb'startxref\n(\d+)', lambda m: b'startxref\n'+str(int(m[1])+1).encode(), body)
    with pytest.raises(PdfReadError):
        PdfReader(io.BytesIO(broken), strict=True)
    assert 'verified' in extract(broken)


@pytest.mark.parametrize('extract', [extract_pdf, extract_report_pdf, extract_prospectus])
@pytest.mark.parametrize('kind', ['ENCRYPTED', 'EMPTY_TEXT', 'CORRUPT', 'PAGE_LIMIT'])
def test_wave3_worker_failure(extract, kind):
    if kind == 'PAGE_LIMIT':
        body = pdf(17 if extract == extract_pdf else 513)
    else:
        body = b'%PDF-invalid' if kind == 'CORRUPT' else pdf(encrypted=kind == 'ENCRYPTED')
    with pytest.raises(ValueError, match='_PDF_' + kind + '$') as exc:
        extract(body)
    assert error_code(exc.value) == 'PDF_' + kind


def test_wave3_short_protocol():
    output = subprocess.check_output([sys.executable, '-I', '-B', fund_return_pdf_worker.__file__, '--layout'],
                                     input=pdf(lines={1: ['verified']}), timeout=20)
    assert output == b'PAM-PDF/1\n{"version":1,"text":"verified\\n\\f\\n","pages":[[["verified"]]]}'


def test_wave3_late_table():
    body = pdf(35, lines={1: ['017641 019305 2026年第3季度报告'], 29: ['3.2.1基金份额净值增长率'],
                          30: ['人民币A阶段', '过去三个月 1.08% 0.77% 1.12% 0.78% -0.04% -0.01%'],
                          31: ['3.2.2走势图']})
    text = extract_report_pdf(body)
    assert len(text.pages) == text.count('\f') == 24
    assert parse_domestic_report('017641', '2026Q3', text)[0]['nav_return_pct'] == '1.08'


@pytest.mark.parametrize('label', ['基金代码', '基金主代码'])
def test_wave3_wrapped_header(label):
    shares = catalog_data()['shares']
    name = shares['019442']['nav']['eid_raw_share_name']
    header = (f'基金产品资料概要\n{label} 019441\n下属基金份额类 {name[:-1]} 下属基金份额类 019442\n'
              f'别 {name[-1]} 别代码\n交易币种 人民币\n二、投资')
    assert summary_identities(header) == [('019442', 'CNY')]
    for altered in (header.replace('019441', '019442'), header.replace('别 C', '别 A'),
                    header.replace('人民币', '美元'), header.replace('019442', '019441019442')):
        with pytest.raises(ValueError):
            summary_identities(altered)


def test_wave3_text_limit():
    with pytest.raises(ValueError, match='EID_SUMMARY_PDF_TEXT_LIMIT'):
        extract_pdf(pdf(lines={1: ['x' * 1001] * 200}))


def test_wave3_main_code_requires_exact_subordinate():
    header = '基金产品资料概要(C类份额) 基金主代码019441 下属基金代码019442 交易币种人民币'
    assert summary_identities(header) == [('019442', 'CNY')]
    for altered in (header.replace('C类', 'A类'), header.replace('人民币', '美元'),
                    header.replace('下属基金代码019442', ''), header.replace('019441', '017641')):
        with pytest.raises(ValueError):
            summary_identities(altered)
