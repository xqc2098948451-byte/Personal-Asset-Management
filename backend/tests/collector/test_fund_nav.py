"""WU-013 contracts and disk-SQLite publication; synthetic public payloads only."""
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import importlib.util
import sqlite3

import httpx
import pytest
from django.db import connection, IntegrityError

from tests.collector.test_retention_foundation import env, market_template

NOW = datetime(2026, 10, 13, 12, tzinfo=timezone.utc)

def api():
    assert importlib.util.find_spec('pam.market.adapters.fund_nav'), 'WU-013 NAV adapter missing'
    from pam.market.adapters import fund_nav
    return fund_nav

def contract(code='000307'):
    from pam.market.funds import NAV_CONTRACTS
    return NAV_CONTRACTS[code]

def html(code='000307', day='2026-10-12', unit='1.2', cumulative='2.3'):
    return (f'<title>{code}</title><script>var fundCode = "{code}";</script>'
        f'<td class="baseinfo-table-right fundcode" data-fundCode="{code}"> {code} </td>单位净值(元) 累计净值(元)'
        f'<div id="net-today">{unit}</div><div id="net-totsl">{cumulative}</div>'
        f'<span class="nav-update">{day}</span><tbody id="navTBody"><tr>'
        f'<td>{day}</td><td>{unit}</td><td>0</td><td>{cumulative}</td><td>0</td>'
        '</tr></tbody>').encode()

class Client:
    def __init__(self, body=None, failure=None, fetched_at=NOW):
        self.body, self.failure, self.fetched_at = body or html(), failure, fetched_at
        self.calls = []
    def get(self, identifier, path):
        self.calls.append((identifier, path))
        if self.failure:
            raise self.failure
        from pam.market.http import PublicResponse
        spec = next(c.spec for c in __import__('pam.market.funds', fromlist=['NAV_CONTRACTS']).NAV_CONTRACTS.values()
                    if c.spec.identifier == identifier)
        return PublicResponse(self.body, {'content-type': 'text/html'},
                              f'https://{spec.host}{path}', self.fetched_at)

def adapter(env, client=None):
    return api().FundNAVAdapter(env['store'], env['owners'], client=client or Client())

def test_exact_admitted_contracts_do_not_admit_optional_feeds():
    from pam.market.funds import NAV_CONTRACTS
    assert set(NAV_CONTRACTS) == {'016452', '000307', '020602', '021707', '019172', '017641'}
    assert all(c.share_class == 'A' and c.currency == 'CNY' for c in NAV_CONTRACTS.values())
    assert all(c.metadata['unit'] == 'CNY_PER_SHARE' for c in NAV_CONTRACTS.values())
    assert contract('019172').spec.min_interval_seconds == 30
    assert contract().spec.min_interval_seconds == 5
    from pam.market.adapters.references import ADMITTED_INPUT_SOURCES, ADMITTED_CALENDARS
    assert not ADMITTED_INPUT_SOURCES and not ADMITTED_CALENDARS

@pytest.mark.parametrize('code', ['000307', '020602'])
def test_html_unit_cumulative_and_date_are_separate(code):
    parsed = api().parse_nav(contract(code), html(code), observed_on=NOW.date())
    assert parsed.nav.unit_nav == Decimal('1.2') and parsed.nav.cumulative_nav == Decimal('2.3')
    assert parsed.nav.as_of_date == date(2026, 10, 12) and parsed.locator

@pytest.mark.parametrize('body', [html('999999'), html(day='2026-10-14'), html(unit='NaN'),
    html(unit='-1'), html()+b'<div id="net-today">9</div>',
    html().replace(b'<td>1.2</td>', b'<td>1.3</td>'),
    html().replace('单位净值(元)'.encode(), b'USD'), html(day='2026-02-30')])
def test_ambiguous_bad_identity_unit_decimal_or_date_rejected(body):
    with pytest.raises(ValueError):
        api().parse_nav(contract(), body, observed_on=NOW.date())

def test_forged_contract_share_currency_source_or_metadata_rejected():
    for changed in (replace(contract(), share_class='C'), replace(contract(), currency='USD'),
                    replace(contract(), code='999999'), replace(contract(), metadata={'unit': 'USD'})):
        with pytest.raises(ValueError):
            api().parse_nav(changed, html(), observed_on=NOW.date())

def test_morgan_exact_code_field_mapping_and_duplicate_date_fail_closed():
    body = '<Funds><Fund FundCode="019172" FundName="摩根纳斯达克100人民币A" FundType="QDII" FundDate="20261012" NetValue="1.1" TotalNetValue="2.2"/>'.encode() + \
           b'<Fund FundCode="017641" FundDate="20261012" NetValue="7" TotalNetValue="8"/></Funds>'
    parsed = api().parse_nav(contract('019172'), body, observed_on=NOW.date())
    assert parsed.nav.unit_nav == Decimal('1.1') and parsed.nav.cumulative_nav == Decimal('2.2')
    with pytest.raises(ValueError):
        api().parse_nav(contract('019172'), body.replace(b'</Funds>', body[7:body.index(b'<Fund FundCode="017641"')]+b'</Funds>'), observed_on=NOW.date())
    with pytest.raises(ValueError):
        api().parse_nav(contract('019172'), b'<!DOCTYPE Funds [<!ENTITY x "1">]>'+body, observed_on=NOW.date())

def test_fullgoal_requires_dated_panel_and_matching_history_row():
    body = b'<td id="fundCode">021707</td><div class="pd_intro_data"><p>\xe5\x8d\x95\xe4\xbd\x8d\xe5\x87\x80\xe5\x80\xbc(2026-10-12)</p><div><strong>1.1</strong></div>' \
           b'<p>\xe7\xb4\xaf\xe8\xae\xa1\xe5\x87\x80\xe5\x80\xbc</p><div><strong>2.2</strong></div><div class="tit_flex_box">' \
           b'<table><tr><td>2026-10-12</td><td>1.1</td><td>2.2</td></tr></table>'
    assert api().parse_nav(contract('021707'), body, observed_on=NOW.date()).nav.unit_nav == Decimal('1.1')
    with pytest.raises(ValueError):
        api().parse_nav(contract('021707'), body.replace(b'<td>1.1</td>', b'<td>9</td>'), observed_on=NOW.date())

def test_publication_admission_metadata_and_durable_validation_pins(env):
    result = adapter(env).refresh('000307', now=NOW)
    assert result.status == 'STALE' and result.reason == 'CALENDAR_UNKNOWN'
    assert result.nav.unit_nav == Decimal('1.2') and result.nav.as_of_date == date(2026, 10, 12)
    assert result.changed is True
    from pam.market.models import SourceAdmission, FundMetadataRevision
    assert SourceAdmission.objects.count() == 1 and FundMetadataRevision.objects.count() == 1
    assert result.rows[0].source.validation_status == 'NOT_VALIDATED'
    admission = SourceAdmission.objects.get()
    assert admission.status == 'PASS' and admission.review_sha256 == '30008cc7a5448d7d3c01ca109c52f7ba26b65fc504c8b99b58c60d12e80980df'
    pins = env['m'].RetentionPin.objects.filter(owner_id='wu013-fund-nav', pin_class='SOURCE_VALIDATION')
    assert {p.target_kind for p in pins} == {'observation', 'body'}
    assert all(p.durable and p.expires_at is None for p in pins)
    assert env['m'].ActiveScope.objects.filter(source=result.rows[0].source).exists()

@pytest.mark.parametrize('failure', [ValueError('DNS unsafe'), httpx.TimeoutException('timeout')])
def test_failed_refresh_preserves_real_old_date_and_value(env, failure):
    nav = adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(failure=failure)
    result = nav.refresh('000307', now=NOW+timedelta(days=1))
    assert result.status == 'STALE' and result.reason == 'REFRESH_FAILED'
    assert result.nav == old.nav and result.nav.as_of_date != (NOW+timedelta(days=1)).date()
    assert env['m'].SourceValidationRecord.objects.filter(access_success=False).count() == 1

def test_bad_response_is_not_accepted_and_existing_nav_survives(env):
    nav = adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(body=html(unit='NaN'))
    result = nav.refresh('000307', now=NOW)
    assert result.nav == old.nav and result.reason == 'REFRESH_FAILED'
    assert env['m'].Observation.objects.count() == 1

def test_same_date_conflicts_preserve_both_and_explicit_correction_is_separate(env):
    nav = adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(body=html(unit='1.3'))
    conflict = nav.refresh('000307', now=NOW)
    assert conflict.status == 'CONFLICT' and conflict.nav is None and len(conflict.rows) == 2
    assert env['m'].RetentionPin.objects.filter(pin_class='UNRESOLVED_CONFLICT').count() >= 2
    nav.client = Client(body=html(unit='1.4'))
    corrected = nav.refresh('000307', now=NOW, correction_of=old.rows[0].pk)
    assert corrected.status == 'CONFLICT'  # Still retains the unrelated 1.3 branch.
    assert env['m'].Observation.objects.count() == 3

def test_correction_cannot_cross_share_currency_source_or_date(env):
    nav = adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(body=html('020602', unit='1.3'))
    with pytest.raises(ValueError):
        nav.refresh('020602', now=NOW, correction_of=old.rows[0].pk)
    assert env['m'].Observation.objects.count() == 1

def test_unchanged_body_deduplicates_value_but_keeps_collection_evidence(env):
    nav = adapter(env)
    first = nav.refresh('000307', now=NOW)
    second = nav.refresh('000307', now=NOW)
    assert second.changed is False and second.rows[0].pk == first.rows[0].pk
    assert env['m'].RawMarketEvidence.objects.count() == 2
    assert env['m'].SourceValidationRecord.objects.count() == 2

def test_500_day_fallback_and_validation_body_survive_gc_and_failure(env):
    nav = adapter(env, Client(body=html(day='2025-05-31'), fetched_at=NOW-timedelta(days=500)))
    old = nav.refresh('000307', now=NOW)
    env['r'].configure_policy(env['r'].Policy('WU013-short-test', observation_days=1, raw_body_days=1))
    assert not env['service'].candidate(old.rows[0].pk, NOW).eligible
    assert not env['service'].body_candidate(old.rows[0].evidence.body_id, NOW).eligible
    nav.client = Client(failure=ValueError('refresh failed'))
    assert nav.refresh('000307', now=NOW).nav.as_of_date == date(2025, 5, 31)

def test_pruned_metadata_only_current_still_has_exact_source_and_date(env):
    nav = adapter(env, Client(body=html(day='2025-05-31'), fetched_at=NOW-timedelta(days=500)))
    old = nav.refresh('000307', now=NOW)
    # Explicitly retire only this scratch validation window; current NAV stays protected.
    nav.validation_active = False
    groups = set(env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').values_list('group', flat=True))
    for group in groups:
        env['r'].release_pin_group(group, 'wu013-fund-nav', 'Scratch validation retired', env['owners'])
    decision = env['service'].body_candidate(old.rows[0].evidence.body_id, NOW)
    assert decision.eligible and env['service'].prune_body(decision)
    result = nav.current('000307', now=NOW)
    assert result.nav == old.nav and result.rows[0].evidence.body.availability == 'PRUNED'

def test_publication_rolls_back_when_required_body_pin_fails(env, monkeypatch):
    nav = adapter(env)
    def fail(*args, **kwargs):
        raise ValueError('pin failure')
    monkeypatch.setattr(api(), '_pin_rows', fail)
    with pytest.raises(ValueError):
        nav.refresh('000307', now=NOW)
    from pam.market.models import FundMetadataRevision
    assert not env['m'].Observation.objects.exists() and not FundMetadataRevision.objects.exists()
    assert not env['m'].ActiveScope.objects.exists()

def test_admission_and_metadata_are_immutable_in_model_and_sql(env):
    nav = adapter(env)
    nav.refresh('000307', now=NOW)
    from pam.market.models import SourceAdmission, FundMetadataRevision
    from pam.core.errors import ImmutableRecord
    for model in (SourceAdmission, FundMetadataRevision):
        with pytest.raises(ImmutableRecord):
            model.objects.get().delete()
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(f'DELETE FROM {model._meta.db_table}')

def test_unreviewed_calendar_does_not_fabricate_freshness(env):
    nav = adapter(env)
    nav.refresh('000307', now=NOW)
    from pam.market.freshness import Calendar
    cal = Calendar(contract().spec.calendar_id, 'unreviewed', 'Asia/Shanghai', frozenset(),
                   date(2026, 1, 1), date(2026, 12, 31), time(16))
    assert nav.current('000307', now=NOW, calendar=cal).status == 'STALE'

@pytest.mark.parametrize('dates,lag,expected', [
    (('2026-10-09',), 1, 'FRESH'),  # Weekend and foreign holiday are explicit non-trading dates.
    (('2026-10-09','2026-10-12'), 1, 'FRESH'),
    (('2026-10-09','2026-10-12','2026-10-13'), 1, 'STALE')])
def test_disclosure_lag_uses_only_reviewed_exact_calendar(env, dates, lag, expected, monkeypatch):
    nav = adapter(env, Client(body=html(day='2026-10-09')))
    nav.refresh('000307', now=NOW)
    # Per-date reviewed deadlines avoid treating next natural day as next trading day.
    deadlines = {'2026-10-09':datetime(2026,10,10,12,tzinfo=timezone.utc),
                 '2026-10-12':datetime(2026,10,13,13,tzinfo=timezone.utc),
                 '2026-10-13':datetime(2026,10,13,11,tzinfo=timezone.utc)}
    cal = api().DisclosureSchedule(contract().spec.calendar_id,'synthetic-reviewed','Asia/Shanghai',
        contract().digest,date(2026,10,1),date(2026,10,31),
        tuple((date.fromisoformat(day),deadlines[day]) for day in dates))
    monkeypatch.setattr(api(), 'ADMITTED_NAV_CALENDARS', frozenset({api().schedule_digest(cal)}))
    assert nav.current('000307', now=NOW, calendar=cal).status == expected
    assert nav.current('000307', now=NOW, calendar=replace(cal, deadlines=())).status == 'STALE'

def test_default_client_shares_host_budget_and_contains_only_reviewed_targets(env):
    nav = adapter(env)
    default = api().FundNAVAdapter(env['store'], env['owners'])
    assert default.client.registry.specs[contract().spec.identifier] == contract().spec
    assert len(default.client.registry.specs) == 6 and default.client.max_attempts == 1
    assert default.client is api().FundNAVAdapter(env['store'],env['owners']).client
    with pytest.raises((ValueError, KeyError)):
        default.current('999999', now=NOW)

def test_other_fund_body_cannot_use_incidental_requested_code(env):
    with pytest.raises(ValueError):
        api().parse_nav(contract(),html('020602')+b'<footer>000307</footer>',observed_on=NOW.date())

def test_normal_http_finish_after_refresh_start_is_not_a_failed_refresh(env):
    result = adapter(env,Client(fetched_at=NOW+timedelta(seconds=1))).refresh('000307',now=NOW)
    assert result.nav is not None and result.reason == 'CALENDAR_UNKNOWN'

@pytest.mark.parametrize('change', ['header','duplicate','future','negative'])
def test_south_biff_header_dates_and_values_are_fail_closed(change, monkeypatch):
    rows = [['截止时间','份额净值(元)','份额累计净值(元)','日涨跌幅(%)'],
            ['20261012','1.1','2.2','0']]
    if change == 'header': rows[0][1] = '累计净值'
    if change == 'duplicate': rows.append(rows[1])
    if change == 'future': rows[1][0] = '20261014'
    if change == 'negative': rows[1][1] = '-1'
    class Sheet:
        nrows = len(rows)
        def cell_value(self,row,column): return rows[row][column]
    class Book:
        biff_version,nsheets = 80,1
        def sheet_by_index(self,index): return Sheet()
    monkeypatch.setattr(api().xlrd,'open_workbook',lambda **kwargs:Book())
    with pytest.raises(ValueError):
        api().parse_nav(contract('016452'),b'synthetic-BIFF-provider',observed_on=NOW.date())

def test_same_manager_sources_do_not_mix_navs(env):
    nav = adapter(env)
    nav.refresh('000307',now=NOW)
    assert nav.current('020602',now=NOW).status == 'MISSING'
    nav.client = Client(body=html('020602',unit='7'))
    nav.refresh('020602',now=NOW)
    assert nav.current('000307',now=NOW).nav.unit_nav == Decimal('1.2')
    assert nav.current('020602',now=NOW).nav.unit_nav == Decimal('7')

def test_same_date_normal_explicit_correction_replaces_only_named_lineage(env):
    nav = adapter(env)
    old = nav.refresh('000307',now=NOW)
    nav.client = Client(body=html(unit='1.3'))
    corrected = nav.refresh('000307',now=NOW,correction_of=old.rows[0].pk)
    assert corrected.status == 'STALE' and corrected.nav.unit_nav == Decimal('1.3')
    assert corrected.rows[0].previous_identity == old.rows[0].pk
    assert env['m'].Observation.objects.filter(pk=old.rows[0].pk).exists()

def test_shared_host_budget_is_observed_across_two_codes(env):
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    specs = [contract('000307').spec,contract('020602').spec]
    sleeps,requests = [],[]
    def handle(request):
        requests.append(str(request.url))
        code = '000307' if '000307' in str(request.url) else '020602'
        return httpx.Response(200,headers={'content-type':'text/html'},content=html(code))
    client = PublicHTTP(SourceRegistry(specs),transport=httpx.MockTransport(handle),
        resolve_host=lambda host:['1.1.1.1'],clock=lambda:100,sleep=sleeps.append,max_attempts=1)
    client.get(specs[0].identifier,specs[0].paths[0])
    client.get(specs[1].identifier,specs[1].paths[0])
    assert sleeps == [5] and len(requests) == 2

def test_edited_disclosure_contract_binding_cannot_create_fresh_nav(env, monkeypatch):
    nav = adapter(env)
    nav.refresh('000307',now=NOW)
    schedule = api().DisclosureSchedule(contract().spec.calendar_id,'fixture','Asia/Shanghai','f'*64,
        date(2026,10,1),date(2026,10,31),((date(2026,10,12),NOW),))
    monkeypatch.setattr(api(),'ADMITTED_NAV_CALENDARS',frozenset({api().schedule_digest(schedule)}))
    assert nav.current('000307',now=NOW,calendar=schedule).reason == 'CALENDAR_UNKNOWN'
