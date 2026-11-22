from datetime import date
import pytest
from pam.market.fund_return_parsers import (parse_report_catalogue,parse_domestic_report,
    parse_us_factsheet,parse_fx_endpoint,extract_report_pdf)


def table(name, value):
    return name+' 阶段 净值增长率① 标准差② 基准收益率③ 标准差④ ①－③ ②－④ '+value


def test_catalogue_binds_parent_period_publication_and_excludes_notice_summary():
    body='''<table><tr><td><a href="../disclose/instance_show_pdf_id.do?instanceid=1606923">摩根标普500指数（QDII）2026第三季度报告</a></td><td>2026-10-27</td></tr>
    <tr><td><a href="../disclose/instance_show_pdf_id.do?instanceid=1606924">2026第三季度报告提示性公告</a></td><td>2026-10-27</td></tr></table>'''.encode()
    rows=parse_report_catalogue('017641',body,date(2026,11,6))
    assert len(rows)==1 and rows[0]['period']=='2026Q3'
    assert rows[0]['publication_date']=='2026-10-27' and rows[0]['instance_id']=='1606923'


def test_cny_classes_separate_from_usd_and_issuer_benchmark():
    text='017641 019305 摩根标普500指数2026年第3季度报告 '+ '3.2.1基金份额净值增长率'
    text+=table('摩根标普500指数人民币A','过去三个月1.08%0.77%1.12%0.78%-0.04%-0.01%')
    text+=table('摩根标普500指数人民币C','过去三个月1.01%0.77%1.12%0.78%-0.11%-0.01%')
    text+=table('摩根标普500指数美元A','过去三个月2.20%0.77%2.25%0.78%-0.05%-0.01%')
    text+='3.2.2自基金合同生效以来'
    rows=parse_domestic_report('017641','2026Q3',text)
    assert {r['share_code']:r['nav_return_pct'] for r in rows}=={'017641':'1.08','019305':'1.01'}
    assert all(r['status']=='AVAILABLE' for r in rows)


def test_dividend_pdf_title_accepts_mixed_year_digits_without_accepting_wrong_year():
    scope = {
        '021243': dict(parent_code='021243', share_class='A', target_index='000825'),
        '021244': dict(parent_code='021243', share_class='C', target_index='000825'),
    }
    text = ('021243 021244 富国中证中央企业红利ETF联接\n二0 二六年第3 季度报告\n'
            '3.2.1基金份额净值增长率' +
            table('富国中证中央企业红利ETF联接A', '过去三个月15.11%0.95%13.40%0.95%1.71%0.00%') +
            table('富国中证中央企业红利ETF联接C', '过去三个月15.05%0.95%13.40%0.95%1.65%0.00%') +
            '3.2.2累计净值')
    rows = parse_domestic_report('021243', '2026Q3', text, shares=scope, include_benchmark=True)
    assert [(row['share_code'], row['nav_return_pct'], row['benchmark_return_pct']) for row in rows] == [
        ('021243', '15.11', '13.40'), ('021244', '15.05', '13.40')]
    with pytest.raises(ValueError, match='FUND_RETURN_BODY_PERIOD'):
        parse_domestic_report('021243', '2025Q3', text, shares=scope, include_benchmark=True)


def test_missing_full_year_is_not_inception_return():
    text='000834 008971 大成纳斯达克100ETF联接2025年年度报告 3.2.1基金份额净值增长率'
    text+=table('大成纳斯达克人民币A','过去三个月1.00%0.70%1.10%0.80%-0.10%-0.10%自基金合同生效起至今20.00%0.70%21.00%0.80%-1.00%-0.10%')
    text+='3.2.2累计净值'
    rows=parse_domestic_report('000834','2025Y',text)
    assert all(r['nav_return_pct'] is None for r in rows)
    assert {r['share_code']:r['reason'] for r in rows}=={'000834':'REPORT_PERIOD_NOT_COVERED','008971':'REPORT_TABLE_LAYOUT_UNSUPPORTED'}


def test_wrong_period_and_parent_are_rejected():
    for text in ['017641 2025年年度报告','019172 2026年第3季度报告']:
        with pytest.raises(ValueError):parse_domestic_report('017641','2026Q3',text)


def test_official_us_nav_does_not_use_market_price_or_ytd():
    text='VOO As of September 30, 2026 Quarter Year to date 1 year Net asset value (NAV) return 3 2.30% 12.72% 15.70% Market price return 4 2.31 12.74 15.78'
    assert parse_us_factsheet('VOO','2026Q3',text)['nav_return_pct']=='2.30'
    pending=parse_us_factsheet('QQQM','2026Q3','QQQM As of September 30, 2026 Performance (%) YTD 1Y ETF - NAV 20.87 23.79')
    assert pending['nav_return_pct'] is None and pending['status']=='PENDING'
    annual='QQQM Calendar year performance (%) 2025 2024 2023 ETF - NAV 20.85 25.70 54.92 Underlying index 21.02 25.88 55.13'
    assert parse_us_factsheet('QQQM','2025Y',annual)['nav_return_pct']=='20.85'


def test_fx_is_endpoint_direct_quote_not_average_or_future():
    body=b'<table><tr><th>Date</th><th>USD</th></tr><tr><td>2026-06-30</td><td>681.09</td></tr></table>'
    assert parse_fx_endpoint(body,'2026-06-30')==dict(date='2026-06-30',cny_per_usd='6.8109')
    with pytest.raises(ValueError):parse_fx_endpoint(body,'2026-06-29')
    with pytest.raises(ValueError):parse_fx_endpoint(body+body,'2026-06-30')


def test_pdf_rejects_non_pdf_and_bound_without_launching_parser():
    for body in [b'<html>not PDF</html>',b'%PDF-'+b'X'*(16*1024*1024)]:
        with pytest.raises(ValueError):extract_report_pdf(body)


def test_public_parser_scope_does_not_initialize_django_or_a_database():
    import subprocess,sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    script=f"import sys;sys.path.insert(0,{str(root)!r});from pam.market.fund_return_contracts import share_scope;assert len(share_scope())==55;assert 'django.db.models' not in sys.modules"
    result=subprocess.run([sys.executable,'-I','-c',script],capture_output=True,timeout=10)
    assert result.returncode==0,result.stderr.decode(errors='replace')[-1200:]
