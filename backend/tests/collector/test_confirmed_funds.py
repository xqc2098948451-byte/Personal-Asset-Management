"""Closed confirmed EID scope, source semantics and durable source receipts."""
from datetime import date, datetime, timezone
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from tests.collector.test_retention_foundation import env, market_template

NOW = datetime(2026, 10, 30, 0, tzinfo=timezone.utc)


def api():
    assert importlib.util.find_spec('pam.market.confirmed_funds'), 'confirmed fund collectors missing'
    from pam.market import confirmed_funds
    return confirmed_funds


def test_default_confirmed_transport_uses_reviewed_public_eid_scheme_only(env):
    from pam.market.eid_transport import EIDHTTP
    collector = api().ConfirmedFundCollectors(env['store'], env['owners'],
        scope_checker=lambda *_: None, clock=lambda: NOW)
    assert collector.client.scheme == 'http'
    # The general transport remains TLS-first; only the confirmed collector opts in.
    assert EIDHTTP(clock=lambda: NOW).scheme == 'https'


def test_exact_26_scope_retains_original_six_and_excludes_optional_usd():
    from pam.market.funds import NAV_CONTRACTS
    codes = api().confirmed_nav_codes()
    assert len(codes) == len(set(codes)) == 26
    assert set(NAV_CONTRACTS) <= set(codes)
    assert not set(codes) & {'012751', '012753', '019174', '019175', '017642', '017643'}
    assert api().resolve_confirmed_nav_contract('000307') is NAV_CONTRACTS['000307']
    for code in codes:
        assert api().resolve_confirmed_nav_contract(code).currency == 'CNY'
    with pytest.raises(ValueError):
        api().resolve_confirmed_nav_contract('000055')


def test_request_builder_is_closed_and_query_round_trips_exact_code_dates():
    api()
    from pam.market.eid_transport import EIDRequest
    req = EIDRequest.nav('000834', date(2026, 10, 1), date(2026, 10, 30))
    values = {x['name']: x['value'] for x in json.loads(parse_qs(urlsplit(req.url).query)['aoData'][0])}
    assert values['fundCode'] == '000834' and values['startDate'] == '2026-10-01'
    assert values['endDate'] == '2026-10-30' and values['iDisplayLength'] == 20
    assert urlsplit(req.url).netloc == 'eid.csrc.gov.cn'
    for args in [('012751', date(2026, 10, 1), date(2026, 10, 30)),
                 ('000834', date(2026, 8, 1), date(2026, 10, 30))]:
        with pytest.raises(ValueError):
            EIDRequest.nav(*args)


def nav_body(code='000834', day='2026-10-29', unit='1.2', currency=None):
    c = api().catalog()['shares'][code]
    row = dict(code=code, shortName=currency or c['nav']['eid_raw_share_name'],
               classification={'code': c['nav']['eid_classification']},
               fund={'idStr': c['nav']['eid_fund_id']}, valuationDate=day,
               shareNetValue=unit, totalNetValue='2.3')
    return json.dumps({'aaData': [row], 'iTotalRecords': 1, 'iTotalDisplayRecords': 1}).encode()


def test_nav_parser_preserves_business_date_and_exact_value():
    parsed = api().parse_eid_nav('000834', nav_body(), start=date(2026, 10, 1), end=NOW.date(), observed_on=NOW.date())
    assert parsed.as_of_date == date(2026, 10, 29)
    assert parsed.unit_nav == Decimal('1.2') and parsed.cumulative_nav == Decimal('2.3')


@pytest.mark.parametrize('change', ['code', 'class', 'fund', 'future', 'nan', 'usd', 'conflict'])
def test_nav_rejects_cross_identity_currency_bad_dates_and_conflicts(change):
    data = json.loads(nav_body()); row = data['aaData'][0]
    if change == 'code': row['code'] = '999999'
    if change == 'class': row['classification']['code'] = 'unreviewed'
    if change == 'fund': row['fund']['idStr'] = '999999'
    if change == 'future': row['valuationDate'] = '2026-10-31'
    if change == 'nan': row['shareNetValue'] = 'NaN'
    if change == 'usd': row['shortName'] = '美元A'
    if change == 'conflict': data['aaData'].append({**row, 'shareNetValue': '9'})
    with pytest.raises(ValueError):
        api().parse_eid_nav('000834', json.dumps(data).encode(), start=date(2026, 10, 1), end=NOW.date(), observed_on=NOW.date())


def test_transport_rechecks_guard_after_shared_host_wait_and_refuses_redirect(env):
    api()
    from pam.market.eid_transport import EIDHTTP, EIDRequest
    state = {'mono': 0., 'allowed': True}; seen = []; waits = []
    def guard():
        if not state['allowed']: raise PermissionError('scope revoked')
    def sleep(delay):
        waits.append(delay); state['mono'] += delay; state['allowed'] = False
    def wire(request):
        seen.append(request)
        return httpx.Response(200, headers={'content-type': 'application/json'}, json={'aaData': []})
    client = EIDHTTP(transport=httpx.MockTransport(wire), resolve_host=lambda _: ['8.8.8.8'],
                     sleep=sleep, monotonic=lambda: state['mono'], clock=lambda: NOW)
    req = EIDRequest.nav('000834', date(2026, 10, 1), NOW.date())
    client.get(req, guard=guard)
    with pytest.raises(PermissionError): client.get(req, guard=guard)
    assert len(seen) == 1 and waits == [5.1]
    redirect = EIDHTTP(transport=httpx.MockTransport(lambda _: httpx.Response(302, headers={'location': 'https://example.com'})),
                       resolve_host=lambda _: ['8.8.8.8'], clock=lambda: NOW)
    with pytest.raises(ValueError): redirect.get(req, guard=lambda: None)


def test_separate_eid_clients_share_one_host_start_interval(env):
    api()
    from pam.market.eid_transport import EIDHTTP, EIDRequest
    state = {'mono': 0.}; waits = []
    def mono(): return state['mono']
    def sleep(delay): waits.append(delay); state['mono'] += delay
    kwargs = dict(transport=httpx.MockTransport(lambda _: httpx.Response(200, headers={'content-type': 'application/json'}, json={})),
        resolve_host=lambda _: ['8.8.8.8'], monotonic=mono, sleep=sleep, clock=lambda: NOW)
    first, second = EIDHTTP(**kwargs), EIDHTTP(**kwargs)
    req = EIDRequest.nav('000834', date(2026, 10, 1), NOW.date())
    first.get(req, guard=lambda: None); second.get(req, guard=lambda: None)
    assert waits == [5.1]


def test_eid_retry_after_is_durable_across_clients_and_longer_than_hourly_limit(env):
    api()
    from datetime import timedelta
    from pam.market.eid_transport import EIDHTTP, EIDRequest
    from pam.market.collection_reports import BudgetUnavailable
    clock = {'utc': NOW}; wire = []
    def response(request):
        wire.append(request)
        return httpx.Response(429, headers={'retry-after': '10800', 'content-type': 'application/json'}, json={})
    req = EIDRequest.nav('000834', date(2026, 10, 1), NOW.date())
    first = EIDHTTP(transport=httpx.MockTransport(response), resolve_host=lambda _: ['8.8.8.8'], clock=lambda: clock['utc'])
    with pytest.raises(httpx.HTTPStatusError): first.get(req, guard=lambda: None)
    clock['utc'] += timedelta(hours=1)
    second = EIDHTTP(transport=httpx.MockTransport(response), resolve_host=lambda _: ['8.8.8.8'], clock=lambda: clock['utc'])
    with pytest.raises(BudgetUnavailable): second.get(req, guard=lambda: None)
    assert len(wire) == 1


def test_new_announcement_is_pending_parse_and_not_relabelled_old_fact():
    api()
    with pytest.raises(ValueError, match='UNKNOWN_ANNOUNCEMENT'):
        api().validate_fc_catalog('000834', [{'fundCode': '000834', 'uploadInfoId': 99999999,
            'reportSendDate': '2026-10-29', 'reportName': 'new limit'}])


def test_detail_identity_signature_excludes_nav_values_but_preserves_legal_links():
    api()
    from pam.market.eid_transport import detail_signature
    template = '<td id="sp_fundCode">000834</td><a href="instance_show_pdf_id.do?instanceid={}">contract</a>'
    assert detail_signature(template.format('123').encode()) != detail_signature(template.format('124').encode())
    assert detail_signature(template.format('123').encode())['fields']['sp_fundCode'] == '000834'


def test_source_batch_ledger_counts_one_batch_not_26_codes_and_rejects_same_hour(env, tmp_path):
    api()
    from pam.market.collection_reports import claim_collection_batch
    profile = SimpleNamespace(data_root=tmp_path)
    claim_collection_batch(profile, 'SOURCE01', 'first', NOW)
    with pytest.raises(ValueError, match='SOURCE_BUDGET'):
        claim_collection_batch(profile, 'SOURCE01', 'second', NOW)
    with pytest.raises(ValueError, match='SOURCE_BUDGET'):
        claim_collection_batch(profile, 'SOURCE01', 'first', NOW)
    # Independent source; hourly opportunity is not consumed separately per fund.
    claim_collection_batch(profile, 'SOURCE02', 'first', NOW)


def test_source_batch_honors_lower_daily_budget_and_closed_window(env, tmp_path):
    api()
    from datetime import timedelta
    from pam.market.collection_reports import claim_collection_batch
    profile = SimpleNamespace(data_root=tmp_path)
    claim_collection_batch(profile, 'SOURCE06', 'first', NOW, max_per_day=1)
    with pytest.raises(ValueError, match='SOURCE_BUDGET'):
        claim_collection_batch(profile, 'SOURCE06', 'second', NOW+timedelta(hours=1), max_per_day=1)
    with pytest.raises(ValueError, match='SOURCE_BUDGET'):
        claim_collection_batch(profile, 'SOURCE01', 'late', NOW.replace(hour=12))
    for limit in (0, 13, True):
        with pytest.raises(ValueError): claim_collection_batch(profile, 'SOURCE01', 'bad', NOW, max_per_day=limit)


def test_pure_restore_parser_rejects_mutated_contract():
    from dataclasses import replace
    c = api().resolve_confirmed_nav_contract('000834')
    with pytest.raises(ValueError):
        api().parse_confirmed_nav(replace(c, currency='USD'), nav_body(), observed_on=NOW.date())


def test_report_refuses_success_without_real_database_publication(tmp_path):
    api()
    from pam.market.collection_reports import write_collection_report
    with pytest.raises(ValueError):
        write_collection_report(SimpleNamespace(data_root=tmp_path),
            SimpleNamespace(ref=SimpleNamespace(run_id='fake', attempt=1)),
            {'source_id': 'SOURCE01', 'status': 'PUBLISHED'})


def archived_eid_responses():
    root = Path(__file__).resolve().parents[3]
    rows = []
    for filename in ('FUND-EID-NAV-VALIDATION-20261018-request-manifest.jsonl',
                     'SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018-request-manifest.jsonl'):
        for line in (root/'docs/work-units'/filename).read_text(encoding='utf-8').splitlines():
            receipt = json.loads(line)
            if receipt.get('http_status') == 200 and receipt.get('raw_path'):
                rows.append((receipt, (root/receipt['raw_path']).read_bytes()))
    return rows


def test_research_fixtures_revalidate_all_twenty_net_new_nav_contracts_with_detail_labels():
    mod = api(); records = archived_eid_responses(); checked = set()
    from pam.market.funds import NAV_CONTRACTS
    details = {}
    for receipt, body in records:
        parsed = urlsplit(receipt['url'])
        if parsed.path.endswith('fund_detail.do'):
            details[parse_qs(parsed.query)['fundId'][0]] = body
    for receipt, body in records:
        parsed = urlsplit(receipt['url'])
        if not parsed.path.endswith('getPublicFundJZInfoMore.do'): continue
        params = {x['name']: x['value'] for x in json.loads(parse_qs(parsed.query)['aoData'][0])}
        code = params['fundCode']
        if code in NAV_CONTRACTS or code not in mod.confirmed_nav_codes() or code in checked: continue
        contract = mod.resolve_confirmed_nav_contract(code)
        nav = mod.parse_confirmed_nav(contract, body, observed_on=date(2026, 10, 18)).nav
        mod._detail_nav(code, details[contract.metadata['eid_fund_id']], nav)
        assert nav.as_of_date <= date(2026, 10, 18) and nav.currency == 'CNY'
        checked.add(code)
    assert checked == set(mod.confirmed_nav_codes()) - set(NAV_CONTRACTS)


def collection_context(env, key, config=None):
    from pam.jobs.market_refresh import register_market_jobs
    from pam.jobs.scheduler import set_setting, begin_run
    from pam.jobs.lease import acquire
    set_setting('confirmed-test', {'version': 1})
    definitions = register_market_jobs(start_at=NOW, version_bindings={'confirmed-test': 1})
    job = definitions[key]; job.enabled = True
    job.config = config or {}; job.config_version += 1
    job.save(update_fields=['enabled', 'config', 'config_version'])
    return begin_run(job.pk, NOW, acquire('confirmed-test', ttl_seconds=300))


class DetailFixtureClient:
    def __init__(self, *, changed=False):
        self.changed, self.calls, self.details = changed, [], {}
        for receipt, body in archived_eid_responses():
            parsed = urlsplit(receipt['url'])
            if parsed.path.endswith('fund_detail.do'):
                self.details[parse_qs(parsed.query)['fundId'][0]] = body

    def get(self, request, *, guard):
        from pam.market.http import PublicResponse
        from django.db import connection
        assert not connection.in_atomic_block
        guard(); self.calls.append(request)
        if request.kind == 'detail':
            body = self.details[api().catalog()['parents'][request.code]['fund_id']]
            if self.changed: body += b'<a href="instance_show_pdf_id.do?instanceid=99999999">unknown legal revision</a>'
        else:
            body = json.dumps(dict(aaData=[dict(fundCode=request.code, uploadInfoId=99999999,
                reportSendDate='2026-10-29', reportName='unknown')], iTotalRecords=1, iTotalDisplayRecords=1)).encode()
        return PublicResponse(body, {'content-type': 'text/html' if request.kind == 'detail' else 'application/json'}, request.url, NOW)


def test_metadata_real_check_uses_23_detail_requests_and_preserves_original_fact_date(env):
    mod = api()
    from pam.market.collection_reports import write_collection_report, read_collection_reports
    profile = SimpleNamespace(data_root=env['store'].root.parent)
    client = DetailFixtureClient(); operations = []
    context = collection_context(env, 'fund-universe-refresh')
    collector = mod.ConfirmedFundCollectors(env['store'], env['owners'], scope_checker=lambda ctx, op: operations.append(op),
        clock=lambda: NOW, client=client, reporter=lambda ctx, report: write_collection_report(profile, ctx, report))
    outcome = collector.universe(context)
    assert outcome.complete and len(client.calls) == 23
    report = read_collection_reports(profile)['SOURCE02']
    assert report['status'] == 'UNCHANGED_RECONFIRMED' and report['counts']['published'] == 0
    assert len(report['items']) == 79 and len(report['evidence_refs']) == 23
    assert report['schema_version'] == 2 and len(report['requests']) == 23
    wrong_query = json.loads(json.dumps(report)); wrong_query['requests'][0]['request_sha256'] = '0'*64
    with pytest.raises(ValueError, match='request'):
        write_collection_report(profile, context, wrong_query)
    assert report['business_dates'] == ['2026-10-18']
    assert report['checked_at'].startswith('2026-10-30')
    assert operations.count('wire') >= 23 and 'publication' in operations
    snapshot = collector.universe_store.current()
    assert snapshot.publication_version_date == date(2026, 10, 18)
    assert snapshot.members.count() == 79
    repaint = json.loads(json.dumps(report)); repaint['business_dates'] = ['2026-10-30']
    with pytest.raises(ValueError, match='business'):
        write_collection_report(profile, context, repaint)


def test_unknown_current_legal_document_keeps_archived_metadata_and_reports_failed(env):
    mod = api()
    from pam.market.collection_reports import write_collection_report, read_collection_reports
    from pam.jobs.market_refresh import MarketJobFailure
    profile = SimpleNamespace(data_root=env['store'].root.parent)
    context = collection_context(env, 'fund-universe-refresh')
    collector = mod.ConfirmedFundCollectors(env['store'], env['owners'], scope_checker=lambda ctx, op: None,
        clock=lambda: NOW, client=DetailFixtureClient(changed=True),
        reporter=lambda ctx, report: write_collection_report(profile, ctx, report))
    with pytest.raises(MarketJobFailure): collector.universe(context)
    report = read_collection_reports(profile)['SOURCE02']
    assert report['status'] == 'FAILED' and report['counts']['failed'] == 79
    assert report['counts']['published'] == 0 and collector.universe_store.current().members.count() == 79


def test_unknown_fc_announcement_keeps_original_constraint_checks_and_facts(env):
    mod = api()
    from pam.market.collection_reports import write_collection_report, read_collection_reports
    from pam.jobs.market_refresh import MarketJobFailure
    profile = SimpleNamespace(data_root=env['store'].root.parent)
    context = collection_context(env, 'purchase-constraint-refresh')
    collector = mod.ConfirmedFundCollectors(env['store'], env['owners'], scope_checker=lambda ctx, op: None,
        clock=lambda: NOW, client=DetailFixtureClient(),
        reporter=lambda ctx, report: write_collection_report(profile, ctx, report))
    with pytest.raises(MarketJobFailure): collector.constraints(context)
    report = read_collection_reports(profile)['SOURCE04']
    assert report['status'] == 'FAILED' and report['counts']['failed'] == 79
    assert report['counts']['published'] == 0 and len(report['evidence_refs']) == 23
    assert all(row.checked_at.date() == date(2026, 10, 19) for row in env['m'].PurchaseConstraintObservation.objects.all())


def test_candidate_nav_real_publication_is_generic_observation_with_old_six_admissions_unchanged(env, monkeypatch):
    mod = api()
    from pam.market.collection_reports import write_collection_report, read_collection_reports
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market.funds import NAV_CONTRACTS
    class CandidateClient(DetailFixtureClient):
        def __init__(self):
            super().__init__(); self.navs = {}
            for receipt, body in archived_eid_responses():
                u = urlsplit(receipt['url'])
                if u.path.endswith('getPublicFundJZInfoMore.do'):
                    values = {x['name']: x['value'] for x in json.loads(parse_qs(u.query)['aoData'][0])}
                    self.navs.setdefault(values['fundCode'], body)
        def get(self, request, *, guard):
            if request.kind != 'nav': return super().get(request, guard=guard)
            guard(); self.calls.append(request)
            from pam.market.http import PublicResponse
            data = json.loads(self.navs[request.code])
            data['aaData'] = [r for r in data['aaData'] if request.start.isoformat() <= r['valuationDate'] <= request.end.isoformat()]
            return PublicResponse(json.dumps(data).encode(), {'content-type': 'application/json'}, request.url, NOW)
    class NoManagerWire:
        def get(self, *args): raise ValueError('synthetic held manager unavailable')
    monkeypatch.setattr('pam.market.http.PublicHTTP', lambda *args, **kwargs: NoManagerWire())
    profile = SimpleNamespace(data_root=env['store'].root.parent)
    context = collection_context(env, 'fund-nav-refresh', {'codes': list(mod.confirmed_nav_codes())})
    collector = mod.ConfirmedFundCollectors(env['store'], env['owners'], scope_checker=lambda ctx, op: None,
        clock=lambda: NOW, client=CandidateClient(), reporter=lambda ctx, report: write_collection_report(profile, ctx, report))
    with pytest.raises(MarketJobFailure): collector.nav(context)
    report = read_collection_reports(profile)['SOURCE01']
    assert report['status'] == 'PARTIAL' and report['counts']['published'] == 20 and report['counts']['failed'] == 6
    rows = list(env['m'].Observation.objects.filter(kind='nav'))
    assert len(rows) == 20 and {r.payload['instrument'] for r in rows} == set(mod.confirmed_nav_codes())-set(NAV_CONTRACTS)
    assert env['m'].SourceAdmission.objects.count() == 6
    assert env['m'].FundMetadataRevision.objects.count() == 0
    assert {p.owner_id for p in env['m'].RetentionPin.objects.all()} == {'wu013-fund-nav'}
    for row in rows: row.clean(); row.evidence.clean()


def test_old_capture_cannot_be_presented_as_current_check(env):
    mod = api()
    from datetime import timedelta
    from dataclasses import replace
    class OldCapture(DetailFixtureClient):
        def get(self, request, *, guard):
            return replace(super().get(request, guard=guard), fetched_at=NOW-timedelta(days=1))
    collector = mod.ConfirmedFundCollectors(env['store'], env['owners'], scope_checker=lambda ctx, op: None,
        clock=lambda: NOW, client=OldCapture())
    context = collection_context(env, 'fund-universe-refresh')
    with pytest.raises(ValueError, match='capture'):
        collector._begin(context, 'SOURCE02')
        collector._fetch(context, __import__('pam.market.eid_transport', fromlist=['EIDRequest']).EIDRequest.detail('000834'), 'eid-detail-000834')


def test_eid_transport_does_not_expand_overlap_or_held_manager_routes():
    api()
    from pam.market.eid_transport import EIDRequest
    for code in ('000307', '016452', '017641', '019172'):
        with pytest.raises(ValueError): EIDRequest.nav(code, date(2026, 10, 1), NOW.date())


def test_source_backoff_survives_next_hour_and_only_19_is_last_slot(env, tmp_path):
    api()
    from datetime import timedelta
    from pam.market.collection_reports import claim_collection_batch, defer_collection_source
    defer_collection_source(tmp_path, 'SOURCE04', NOW+timedelta(hours=2))
    with pytest.raises(ValueError): claim_collection_batch(tmp_path, 'SOURCE04', 'wait', NOW+timedelta(hours=1))
    claim_collection_batch(tmp_path, 'SOURCE04', 'allowed', NOW+timedelta(hours=2))
    claim_collection_batch(tmp_path, 'SOURCE01', 'last', NOW.replace(hour=11))
    with pytest.raises(ValueError): claim_collection_batch(tmp_path, 'SOURCE01', 'closed', NOW.replace(hour=12))


def test_source_budget_is_only_sqlite_state_and_rejects_clock_rollback(env, tmp_path):
    api()
    from datetime import timedelta
    from pam.market.collection_reports import claim_collection_batch
    from pam.jobs.models import SystemSetting
    claim_collection_batch(tmp_path, 'SOURCE01', 'first', NOW)
    row = SystemSetting.objects.get(pk='source-collection-budget:SOURCE01')
    assert row.value['hours'] == [8] and not (tmp_path/'source-collection').exists()
    with pytest.raises(ValueError): claim_collection_batch(tmp_path, 'SOURCE01', 'rollback', NOW-timedelta(days=1))


def test_duplicate_source_budget_claims_are_atomic_across_connections(env, tmp_path):
    api()
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from pam.market.collection_reports import claim_collection_batch
    barrier = Barrier(2)
    def claim(identity):
        try:
            barrier.wait(timeout=10)
            try:
                claim_collection_batch(tmp_path, 'SOURCE02', identity, NOW)
                return 'claimed'
            except ValueError: return 'rejected'
        finally: connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, ('first', 'second')))
    assert sorted(results) == ['claimed', 'rejected']


def test_poisoned_budget_cannot_clear_spent_hours_by_omitting_its_day(env, tmp_path):
    api()
    from datetime import timedelta
    from pam.market.collection_reports import claim_collection_batch
    from pam.jobs.models import SystemSetting
    claim_collection_batch(tmp_path, 'SOURCE01', 'first', NOW)
    row = SystemSetting.objects.get(pk='source-collection-budget:SOURCE01')
    row.value['day'] = None
    SystemSetting.objects.filter(pk=row.pk).update(value=row.value, version=row.version+1)
    with pytest.raises(ValueError, match='STATE'):
        claim_collection_batch(tmp_path, 'SOURCE01', 'second', NOW+timedelta(hours=1))
