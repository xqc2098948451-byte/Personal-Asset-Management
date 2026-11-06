from datetime import datetime, timezone
from pathlib import Path
import json
import pytest

from pam.market.intraday_reference_contracts import session, bucket
from pam.market.intraday_reference_parsers import parse_quote

FIXTURES = Path(__file__).parents[1] / 'fixtures' / 'intraday'


def at(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def test_actual_eastmoney_scale_identity_and_source_time():
    value = parse_quote('SP500', (FIXTURES/'sp500-quote.txt').read_bytes(), captured_at=at('2026-11-06T02:47:31Z'))
    assert value['price'] == '7353.73'
    assert value['previous_close'] == '7688.62'
    assert value['change'] == '-334.89'
    assert value['source_at'] == '2026-11-05T20:59:46+00:00'
    with pytest.raises(ValueError):
        parse_quote('NASDAQ100', (FIXTURES/'sp500-quote.txt').read_bytes(), captured_at=at('2026-11-06T02:47:31Z'))


def test_actual_sina_cfd_timestamp_is_beijing_and_change_uses_yesterday():
    value = parse_quote('XAU_CFD', (FIXTURES/'xau-quote.txt').read_bytes(), captured_at=at('2026-11-06T02:47:31Z'))
    assert value['price'] == '4060.82'
    assert value['source_at'] == '2026-11-06T02:47:00+00:00'
    assert value['change'] == '-27.98'


def test_actual_sge_preserves_date_only_and_unknown_change():
    value = parse_quote('SGE_AU9999', (FIXTURES/'sge-live.html').read_bytes(), captured_at=at('2026-11-06T02:45:34Z'))
    assert value['price'] == '871.8'
    assert value['source_date'] == '2026-11-06'
    assert value['source_at'] is None
    assert value['change'] is None and value['change_percent'] is None
    assert value['precision'] == 'DAY' and value['delayed'] is True


@pytest.mark.parametrize('key,instant,opened', [
    ('SP500','2026-11-06T14:29:59Z',False),('SP500','2026-11-06T14:30:05Z',True),
    ('SP500','2026-10-30T13:30:05Z',True),('SP500','2026-11-07T14:30:05Z',False),
    ('SP500','2026-11-26T14:30:05Z',False),('NASDAQ100','2026-11-27T18:00:05Z',True),
    ('NASDAQ100','2026-11-27T18:05:00Z',False),
    ('SGE_AU9999','2026-11-06T12:00:05Z',True),('SGE_AU9999','2026-11-06T18:00:05Z',True),
    ('SGE_AU9999','2026-11-07T12:00:05Z',False),('SGE_AU9999','2026-11-08T12:00:05Z',False),
    ('SGE_AU9999','2026-09-30T12:00:05Z',False),
    ('XAU_CFD','2026-11-08T21:59:59Z',False),('XAU_CFD','2026-11-08T22:15:05Z',True),
    ('XAU_CFD','2026-11-06T21:55:00Z',False),('XAU_CFD','2026-11-06T21:54:59Z',True),
])
def test_market_sessions(key,instant,opened):
    assert (session(key, at(instant)) is not None) is opened


def test_bucket_is_utc_and_never_ambiguous_at_dst():
    assert bucket(at('2026-11-06T02:47:31Z')) == at('2026-11-06T02:30:00Z')


def test_future_time_script_and_duplicate_json_are_rejected():
    raw = (FIXTURES/'sp500-quote.txt').read_bytes()
    with pytest.raises(ValueError):
        parse_quote('SP500', raw, captured_at=at('2026-11-05T20:00:00Z'))
    with pytest.raises(ValueError):
        parse_quote('SP500', raw.replace(b'"rc":0',b'"rc":0,"rc":0'), captured_at=at('2026-11-06T02:47:31Z'))
    with pytest.raises(ValueError):
        parse_quote('XAU_CFD', b'eval("hello")', captured_at=at('2026-11-06T02:47:31Z'))


def test_independent_monitor_expects_timer_but_not_an_always_running_oneshot(monkeypatch):
    from types import SimpleNamespace
    from pam.market import intraday_reference_scope
    from pam.config.trial_monitor import _units
    monkeypatch.setattr(intraday_reference_scope,'_sealed','active')
    assert 'pam-intraday-reference.timer' in _units(SimpleNamespace(schema_version=2))
    assert 'pam-intraday-reference.service' not in _units(SimpleNamespace(schema_version=2))


def test_monitor_public_filter_and_persisted_result_keep_only_reviewed_timer(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from pam.config import trial_monitor as monitor
    monkeypatch.setattr(monitor,'_report_root',lambda profile:tmp_path)
    value=dict(kind='TrialRuntimeStatusV1',status='UNKNOWN',units={
        'pam-intraday-reference.timer':dict(active=True,failed=False,restarts=0),
        'unreviewed.service':dict(active=True,secret='must be dropped')})
    public=monitor._public_status(value)
    assert public['units']=={'pam-intraday-reference.timer':dict(active=True,failed=False,restarts=0)}
    monitor.append_status(SimpleNamespace(),value)
    persisted=json.loads((tmp_path/'latest.json').read_text())
    assert persisted==public
    assert 'unreviewed' not in (tmp_path/'samples.jsonl').read_text()
