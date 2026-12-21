import pytest
from tests.account_fixtures import candidate as holding_candidate, accept


@pytest.fixture(autouse=True)
def historical_cash_anchor(strategy_owner):
    from pam.accounts.cashflow import record_cashflow
    from tests.database.test_cashflow_book import command

    record_cashflow(owner=strategy_owner, value=command(as_of_date='2026-11-03'))


def candidate(*args, **kwargs):
    # These fixtures import historical holdings. No simulated cash debit.
    return dict(holding_candidate(*args, **kwargs), funding_source={'kind': 'HISTORICAL'})


@pytest.mark.parametrize('module,code',[('equity','017641'),('gold','000307')])
def test_purchase_terms_roundtrip_and_existing_unknown(strategy_browser,module,code):
    from pam.accounts.models import DCAPlanRevision
    value=candidate(module,code=code)
    value['dca_changes'][0]['purchase_terms']=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    saved,_=accept(strategy_browser,value)
    assert saved['dca_plans'][0]['purchase_terms']==value['dca_changes'][0]['purchase_terms']
    assert DCAPlanRevision.objects.get().purchase_terms==value['dca_changes'][0]['purchase_terms']
    context=strategy_browser.get(f'/api/v1/manual-confirmations/context/?module={module}&period=2026-10').json()['data']
    assert context['dca_plans'][0]['purchase_terms']==value['dca_changes'][0]['purchase_terms']


def test_official_summary_api_has_explicit_coverage(strategy_browser):
    response=strategy_browser.get('/api/v1/fund-product-summary/?code=017641')
    assert response.status_code==200
    assert response.json()['data']['summary']['subscription'][0]['value']=='0.012'
    response=strategy_browser.get('/api/v1/fund-product-summary/?code=019305')
    assert response.status_code==200
    if response.json()['data']['summary'] is None:
        assert response.json()['data']['issue'] is not None
    assert strategy_browser.get('/api/v1/fund-product-summary/?code=999999').status_code==400


def test_revising_without_fee_fields_preserves_known_terms_and_old_revision(strategy_browser):
    from tests.account_fixtures import revise
    from pam.accounts.models import DCAPlanRevision
    first=candidate(code='017641')
    terms=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    first['dca_changes'][0]['purchase_terms']=terms
    saved,_=accept(strategy_browser,first)
    old=DCAPlanRevision.objects.get()
    changed,bases=revise(saved)
    changed['dca_changes']=[dict(operation='REVISE',holding_id=saved['holdings'][0]['holding_id'],
        amount=dict(value='60',unit='CNY',scale=2),frequency=dict(schema_version=1,kind='MONTHLY'),
        active=True,effective_date='2026-10-01')]
    updated,_=accept(strategy_browser,changed,bases,key='purchase-preserve')
    assert updated['dca_plans'][0]['purchase_terms']==terms
    old.refresh_from_db()
    assert old.purchase_terms==terms


def test_fee_json_is_immutable_and_backup_validated_without_live_lookup(strategy_browser,strategy_disk):
    import json,sqlite3
    from pam.backup.split_contract import projection,validate_tables
    from pam.backup.restore import RestoreInvalid
    from pam.accounts.models import DCAPlanRevision
    value=candidate(code='017641')
    value['dca_changes'][0]['purchase_terms']=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    accept(strategy_browser,value)
    with sqlite3.connect(strategy_disk) as db:
        with pytest.raises(sqlite3.IntegrityError,match='IMMUTABLE_RECORD'):
            db.execute('UPDATE accounts_dcaplanrevision SET purchase_terms=NULL')
        tables=projection(db)
    assert DCAPlanRevision.objects.get().purchase_terms is not None
    table=tables['accounts_dcaplanrevision'];column=table['columns'].index('purchase_terms')
    assert json.loads(table['rows'][0][column])==value['dca_changes'][0]['purchase_terms']
    table['rows'][0][column]='{}'
    with pytest.raises(RestoreInvalid,match='DCA purchase terms'):
        validate_tables(tables)


def test_signed_preview_keeps_exact_verified_history_when_same_pdf_is_checked_again(strategy_browser):
    from copy import deepcopy
    from datetime import datetime, timedelta, timezone
    from pam.market.eid_product_summaries import verified_summary
    from pam.market.fund_product_summary_models import (
        FundProductSummaryAttempt as Attempt, FundProductSummaryEvidence as Evidence,
        FundProductSummarySnapshot as Snapshot, FundProductSummaryResult as Result)
    from pam.market.fund_product_summary_store import digest
    from pam.market.models import RawBody
    from tests.account_fixtures import preview, post, commit_body

    at=datetime(2026,11,7,1,tzinfo=timezone.utc)
    summary=deepcopy(verified_summary('017641'))
    summary.update(verified_on=at.date().isoformat(),captured_at=at.isoformat())
    body=RawBody.objects.create(content_hash=summary['body_sha256'],size=1)
    first=Attempt.objects.create(code='017641',local_date=at.date(),claimed_at=at)
    document=Evidence.objects.create(attempt=first,kind='document',request_url=summary['source_url'],
        body=body,mime_type='application/pdf',captured_at=at)

    def publish(at,payload,attempt):
        snapshot=Snapshot.objects.create(code='017641',payload=payload,payload_hash=digest(payload),
            document=document,observed_at=at)
        Result.objects.create(attempt=attempt,status='SUCCEEDED',reason='EID_SUMMARY_PUBLISHED',
            completed_at=at,snapshot=snapshot)

    publish(at,summary,first)
    value=candidate(code='017641')
    value['dca_changes'][0]['purchase_terms']=dict(schema_version=1,channel='OTHER',channel_name='合成测试渠道',
        discount='1',official_summary=summary)
    response=preview(strategy_browser,value)
    assert response.status_code==200,response.content
    binding=response.json()['data']
    next_at=at+timedelta(days=1)
    next_summary={**summary,'verified_on':next_at.date().isoformat()}
    next_attempt=Attempt.objects.create(code='017641',local_date=next_at.date(),claimed_at=next_at)
    publish(next_at,next_summary,next_attempt)
    response=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'unchanged-pdf')
    assert response.status_code==201,response.content
    assert response.json()['data']['dca_plans'][0]['purchase_terms']['official_summary']==summary


def test_latest_fee_standard_can_price_earlier_applications_as_owner_requested(strategy_browser,monkeypatch):
    from copy import deepcopy
    from datetime import date,timedelta
    from pam.accounts.models import FundCalculationCheck
    from pam.market.eid_product_summaries import verified_summary
    from tests.account_fixtures import money,revise

    baseline=candidate(code='020602',bucket='nasdaq100',dca=False)
    baseline.update(period='2026-10',as_of='2026-10-27')
    saved,_=accept(strategy_browser,baseline)
    summary=deepcopy(verified_summary('020602'))
    assert summary['publication_date']=='2026-10-30'
    plan={**baseline,'as_of':'2026-10-28','changes':[], 'dca_changes':[dict(operation='CREATE',
        holding_id=saved['holdings'][0]['holding_id'],amount=money('100'),
        frequency=dict(schema_version=1,kind='WORKDAY'),active=True,effective_date='2026-10-28',
        purchase_terms=dict(schema_version=1,channel='OTHER',channel_name='合成测试渠道',discount='1',official_summary=summary))]}
    bases={saved['holdings'][0]['holding_id']:dict(holding_revision=saved['holdings'][0]['revision_id'],dca_revision=None)}
    scheduled,_=accept(strategy_browser,plan,bases,key='backdated-fee-plan')
    # Isolate the fee-evidence boundary from this share's currently unknown
    # subscription-calendar coverage; the synthetic calendar excludes weekends.
    from types import SimpleNamespace
    calendar=lambda module,code,bucket,day:SimpleNamespace(status='OPEN' if day.weekday()<5 else 'CLOSED',
        calendar_id='synthetic-subscription',calendar_version='synthetic-v1')
    monkeypatch.setattr('pam.market.trading_calendars.evaluate_dca_subscription',calendar)
    monkeypatch.setattr('pam.accounts.dca_confirmation.evaluate_dca_subscription',calendar)
    navs={(date(2026,10,27)+timedelta(days=offset)).isoformat():{'value':'2'} for offset in range(8)}
    monkeypatch.setattr('pam.accounts.fund_reconciliation._captured_navs',lambda *args:navs)
    changed,bases=revise(saved)
    changed.update(period='2026-11',as_of='2026-11-03')
    bases[saved['holdings'][0]['holding_id']]['dca_revision']=scheduled['dca_plans'][0]['revision_id']
    accepted,_=accept(strategy_browser,changed,bases,key='check-fee-evidence-date')
    check=FundCalculationCheck.objects.get(holding_revision_id=accepted['holdings'][0]['revision_id'])
    prediction=check.payload['prediction']
    applications={row['date']:row for row in prediction['applications']}
    for day in ('2026-10-28','2026-10-29'):
        assert applications[day]['fee']=={'kind':'RATE','value':'0.0012'}
        assert 'fee_reason' not in applications[day]
        assert applications[day]['purchase_terms']['official_summary']==summary
    assert applications['2026-10-30']['fee']=={'kind':'RATE','value':'0.0012'}
    assert 'FEE_UNCONFIRMED' not in prediction['reasons']
    assert prediction['expected']['units'] is not None
    assert prediction['expected']['total_cost'] is not None
    assert check.payload['comparison']['units']['status']=='DIFFERENCE'
