from datetime import datetime, timezone
import pytest
from django.db import connection, transaction, DatabaseError
from django.core.exceptions import ValidationError

from pam.market.fund_return_store import accept_input, archive_evidence, publish_comparison, read_comparisons
from tests.collector.test_retention_foundation import env, market_template

AT=datetime(2026,11,6,12,tzinfo=timezone.utc)


def test_comparison_is_persisted_deduplicated_and_missing_is_not_zero(env):
    from pam.market.fund_return_models import FundReturnComparison
    store=env['store']
    proof=archive_evidence(body=b'%PDF-test',url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1471330',
        captured_at=AT,store=store,write_guard=lambda:None)
    domestic=accept_input('DOMESTIC','017641','2026Q3',dict(nav_return_pct='1.08',publication_date='2026-10-26'),proof,observed_at=AT)
    first=publish_comparison('SP500','2026Q3',at=AT)
    assert first.payload['rows'][0]['deviation_pp'] is None
    assert first.payload['rows'][0]['status']=='PENDING'
    assert publish_comparison('SP500','2026Q3',at=AT).pk==first.pk
    assert read_comparisons('SP500','2026Q3',at=AT)['rows']==first.payload['rows']
    assert FundReturnComparison.objects.count()==1
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('UPDATE market_fundreturncomparison SET period=%s',['2025Y'])
    assert domestic.payload['nav_return_pct']=='1.08'


def test_wrong_identity_and_unproven_value_rejected(env):
    evidence=archive_evidence(body=b'test',url='https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do',
        captured_at=AT,store=env['store'],write_guard=lambda:None)
    with pytest.raises(ValidationError):
        accept_input('DOMESTIC','000055','2026Q3',dict(nav_return_pct='0',publication_date='2026-10-26'),evidence,observed_at=AT)
    with pytest.raises(ValidationError):
        accept_input('BENCHMARK','QQQM','2026Q3',dict(nav_return_pct='0.52',publication_date='2026-10-20'),evidence,observed_at=AT)


def test_ready_return_and_correction_are_reproducible(env):
    from datetime import timedelta
    from pam.market.fund_return_store import US_URLS,validate_comparison
    def proof(body,url):return archive_evidence(body=body,url=url,captured_at=AT,store=env['store'],write_guard=lambda:None)
    domestic=proof(b'quarter1','http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123')
    accept_input('DOMESTIC','017641','2026Q3',dict(nav_return_pct='1.08',publication_date='2026-10-26'),domestic,observed_at=AT)
    us=proof(b'voo',next(u for u in US_URLS if 'F0968' in u))
    accept_input('BENCHMARK','VOO','2026Q3',dict(nav_return_pct='2.30',as_of_date='2026-09-30',reason=None),us,observed_at=AT)
    fx=proof(b'fx','https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do')
    for day,value in [('2026-06-30','6.8109'),('2026-09-30','6.7351')]:
        accept_input('FX',day,'2026Q3',dict(date=day,cny_per_usd=value),fx,observed_at=AT)
    original=publish_comparison('SP500','2026Q3',at=AT)
    value=next(r for r in original.payload['rows'] if r['code']=='017641')
    assert value['status']=='AVAILABLE' and value['deviation_pp'].startswith('-0.08148086156')
    correction=proof(b'quarter2','http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=124')
    accept_input('DOMESTIC','017641','2026Q3',dict(nav_return_pct='0',publication_date='2026-10-27'),correction,observed_at=AT+timedelta(seconds=1))
    corrected=publish_comparison('SP500','2026Q3',at=AT+timedelta(seconds=1))
    assert corrected.pk!=original.pk
    assert read_comparisons('SP500','2026Q3',at=AT)['snapshot_id']==str(original.pk)
    corrected.payload['rows'][0]['deviation_pp']='0'
    with pytest.raises(ValueError):validate_comparison(corrected)
