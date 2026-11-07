from datetime import datetime, timezone
from decimal import Decimal
import pytest

from tests.collector.test_retention_foundation import env, market_template
from tests.unit.test_dividend_benchmarks import official_quarter_body

AT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)


def test_common_total_return_does_not_use_report_mixed_benchmark(env):
    from pam.market import dividend_return_store as returns
    from pam.market.dividend_benchmarks import parse_history, history_url
    from pam.market.dividend_data_store import publish_revision
    from pam.market.fund_return_store import archive_evidence
    evidence = archive_evidence(body=b'%PDF-report-table',
        url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1608323',
        captured_at=AT, store=env['store'], write_guard=lambda: None)
    returns.publish(dict(share_code='009051', parent_code='009051', share_class='A', currency='CNY',
        index='000922', period='2026Q3', status='AVAILABLE', reason=None,
        nav_return_pct='10.36', benchmark_return_pct='8.91'), '2026-10-27', evidence, observed_at=AT)
    body = official_quarter_body()
    evidence = archive_evidence(body=body, url=history_url('H00922', '2026Q3'),
        captured_at=AT, store=env['store'], write_guard=lambda: None)
    payload = parse_history(body, code='H00922', period='2026Q3', observed_on=AT.date())
    publish_revision('BENCHMARK', 'H00922:2026Q3', payload, evidence, observed_at=AT)
    value = returns.build_comparisons('2026Q3', 'COMMON_TOTAL_RETURN', at=AT)
    row = next(r for r in value['rows'] if r['share_code'] == '009051')
    assert row['status'] == 'AVAILABLE'
    assert row['report_deviation_pp'] == '1.45'
    assert row['report_benchmark_return_pct'] == '8.91'
    assert row['benchmark_code'] == 'H00922'
    assert Decimal(row['deviation_pp']) < 0
    assert row['benchmark_base_date'] == '2026-06-30'
    assert row['benchmark_end_date'] == '2026-09-30'
    assert len(value['rows']) == 149
    tracked = returns.build_comparisons('2026Q3', 'TRACKED_TOTAL_RETURN', at=AT)
    different = next(r for r in tracked['rows'] if r['index_code'] == 'H30269')
    assert different['status'] == 'PENDING' and different['deviation_pp'] is None
    with pytest.raises(ValueError):
        returns.build_comparisons('2026Q3', 'US_ETF', at=AT)
