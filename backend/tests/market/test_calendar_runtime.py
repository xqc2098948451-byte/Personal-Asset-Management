from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from pam.market import trading_calendars as calendars


def revision(identifier, year, closed=(), opens=(), early=None):
    return SimpleNamespace(calendar_id=identifier, year=year, payload_hash=identifier+str(year),
        payload=dict(timezone='America/New_York' if identifier.startswith('us_') else 'Asia/Shanghai',
            coverage_start=f'{year}-01-01',coverage_end=f'{year}-12-31',
            closed_dates=list(closed),open_dates=list(opens),early_closes=early or {}),
        observed_at=datetime(2026,11,7,tzinfo=timezone.utc))


def activate(monkeypatch, rows):
    from pam.market import calendar_runtime
    monkeypatch.setattr(calendar_runtime,'enabled',lambda:True)
    monkeypatch.setattr(calendar_runtime,'read_revisions',lambda at:rows)
    calendar_runtime.invalidate()
    return calendar_runtime


def test_published_next_year_can_be_used_without_extending_other_market(monkeypatch):
    activate(monkeypatch,[revision('us_nyse',2027,closed=['2027-01-01'])])
    assert calendars.evaluate_calendar('us_nyse',date(2027,1,4)).status=='OPEN'
    assert calendars.evaluate_calendar('us_nyse',date(2027,1,1)).status=='CLOSED'
    assert calendars.evaluate_calendar('us_nasdaq',date(2027,1,4)).status=='UNKNOWN'


def test_temporary_closure_and_reopening_replace_only_current_version(monkeypatch):
    rows=[revision('cn_sse',2026,closed=['2026-11-09'])]
    runtime=activate(monkeypatch,rows)
    assert calendars.evaluate_calendar('cn_sse_fund_subscription',date(2026,11,9)).status=='CLOSED'
    old=calendars.get_calendar('cn_sse')
    rows[:]=[revision('cn_sse',2026)]
    runtime.invalidate()
    assert calendars.evaluate_calendar('cn_sse_fund_subscription',date(2026,11,9)).status=='OPEN'
    assert calendars.evaluate_calendar(old,date(2026,11,9)).status=='CLOSED'


def test_official_half_day_used_for_later_year_not_2026_literal(monkeypatch):
    activate(monkeypatch,[revision('us_nyse',2027,early={'2027-11-26':'13:00'})])
    from pam.market.intraday_reference_contracts import session
    assert session('SP500',datetime(2027,11,26,17,30,tzinfo=timezone.utc))==date(2027,11,26)
    assert session('SP500',datetime(2027,11,26,18,30,tzinfo=timezone.utc)) is None


def test_revision_cache_expiration_reloads_other_process_publication(monkeypatch):
    rows=[revision('cn_sse',2026)]
    runtime=activate(monkeypatch,rows)
    clock=[0.0]
    monkeypatch.setattr(runtime,'monotonic',lambda:clock[0])
    calls=[]
    monkeypatch.setattr(runtime,'read_revisions',lambda at:calls.append(at) or list(rows))
    assert calendars.evaluate_calendar('cn_sse',date(2026,11,9)).status=='OPEN'
    rows[:]=[revision('cn_sse',2026,closed=['2026-11-09'])]
    clock[0]=29
    assert calendars.evaluate_calendar('cn_sse',date(2026,11,9)).status=='OPEN'
    clock[0]=31
    assert calendars.evaluate_calendar('cn_sse',date(2026,11,9)).status=='CLOSED'
    assert len(calls)==2


def test_calendar_uncertainty_is_not_converted_to_guessed_weekdays(monkeypatch):
    activate(monkeypatch,[])
    assert calendars.evaluate_calendar('cn_sse',date(2027,1,4)).status=='UNKNOWN'


def test_unresolved_official_notice_blocks_forward_open_decisions(monkeypatch):
    class Snapshot(list):pass
    rows=Snapshot([revision('cn_sse',2026)])
    rows.unresolved={'cn_sse':date(2026,11,7)}
    activate(monkeypatch,rows)
    assert calendars.evaluate_calendar('cn_sse_fund_subscription',date(2026,11,9)).status=='UNKNOWN'
    assert calendars.evaluate_calendar('cn_sse',date(2026,11,6)).status=='OPEN'


def test_archived_notice_attempt_does_not_resolve_an_earlier_failure():
    from pam.market import calendar_runtime as runtime
    failed_at = datetime(2026, 11, 24, 14, 15, tzinfo=timezone.utc)
    retry_at = failed_at + timedelta(hours=2)
    success_at = retry_at + timedelta(seconds=1)
    source = dict(source_key='nasdaq', request_url='https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-73', request_key='')
    rows = runtime.Snapshot()
    rows.checks = [
        SimpleNamespace(**source, pk='failure', status='FAILED', reason='CALENDAR_NOTICE_UNRESOLVED', checked_at=failed_at),
        SimpleNamespace(**source, pk='attempt', status='ATTEMPT', reason='CALENDAR_ARCHIVED_NOTICE_IRRELEVANT', checked_at=retry_at),
        SimpleNamespace(**source, pk='reviewed', status='SUCCESS', reason='CALENDAR_ARCHIVED_NOTICE_IRRELEVANT', checked_at=success_at),
    ]
    assert runtime._select(rows, retry_at).unresolved == {'us_nasdaq': date(2026, 11, 24)}
    assert runtime._select(rows, success_at).unresolved == {}


def test_future_year_quote_and_broker_weekly_session_have_no_literal_2026_limit(monkeypatch):
    import json
    from pathlib import Path
    from pam.market.intraday_reference_parsers import parse_quote
    from pam.market.intraday_reference_contracts import session
    activate(monkeypatch,[revision('us_nyse',2027)])
    at=datetime(2027,1,4,15,tzinfo=timezone.utc)
    fixture=Path(__file__).parents[1]/'fixtures/intraday/sp500-quote.txt'
    value=json.loads(fixture.read_bytes());value['data']['f86']=int(at.timestamp())
    assert parse_quote('SP500',json.dumps(value).encode(),captured_at=at)['source_date']=='2027-01-04'
    assert session('SP500',at)==date(2027,1,4)
    assert session('XAU_CFD',at)==date(2027,1,4)


def test_historical_sge_night_payload_replays_after_later_emergency_closure(monkeypatch):
    from pathlib import Path
    from pam.market.intraday_reference_store import build_payload,validate_snapshot,digest
    original=Path(__file__).parents[1]/'fixtures/intraday/sge-live.html'
    body=original.read_bytes().replace('2026年11月06日'.encode(),'2026年11月09日'.encode())
    # Match the source's actual zero-padded HTML spelling.
    if body==original.read_bytes():
        body=original.read_bytes().replace(b'2026\xe5\xb9\xb4' + b'11\xe6\x9c\x88' + b'06\xe6\x97\xa5',
            b'2026\xe5\xb9\xb4' + b'11\xe6\x9c\x88' + b'09\xe6\x97\xa5')
    captured=datetime(2026,11,6,12,tzinfo=timezone.utc)
    runtime=activate(monkeypatch,[])
    from pam.market.intraday_reference_contracts import request_url
    payload=build_payload('SGE_AU9999',request_url('SGE_AU9999'),body,captured_at=captured)
    monkeypatch.setattr(runtime,'read_revisions',lambda at:[revision('cn_sge',2026,closed=['2026-11-09'])])
    runtime.invalidate()
    validate_snapshot(SimpleNamespace(feed_key='SGE_AU9999',captured_at=captured,payload=payload,payload_hash=digest(payload)))
    monkeypatch.setattr(runtime,'read_revisions',lambda at:(_ for _ in()).throw(AssertionError('LIVE_ORM_FORBIDDEN')))
    with runtime.archive_context({'market_calendarrevision':{},'market_calendardocument':{},'market_calendarcheck':{}}):
        validate_snapshot(SimpleNamespace(feed_key='SGE_AU9999',captured_at=captured,payload=payload,payload_hash=digest(payload)))

def test_snapshot_context_keeps_later_calendar_notice_out_of_historical_budget(monkeypatch):
    old=revision('cn_sse',2026)
    newer=revision('cn_sse',2026,closed=['2026-11-09'])
    newer.observed_at=datetime(2026,11,9,tzinfo=timezone.utc)
    runtime=activate(monkeypatch,[newer,old])
    with runtime.snapshot_context(datetime(2026,11,8,tzinfo=timezone.utc)):
        assert calendars.evaluate_calendar('cn_sse_fund_subscription',date(2026,11,9)).status=='OPEN'
    assert calendars.evaluate_calendar('cn_sse_fund_subscription',date(2026,11,9)).status=='CLOSED'
