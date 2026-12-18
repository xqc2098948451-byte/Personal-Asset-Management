"""Full session middleware, real worker, and isolated synthetic owner databases."""
import base64
from dataclasses import replace
from types import SimpleNamespace
from datetime import date, datetime, timezone
from decimal import Decimal
from time import time

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve

from pam.accounts.models import DCADeductionRecord, DCAPlanRevision
from pam.accounts.statements.reconciler import _transactions, reconcile
from pam.core.transactions import read_generation
from tests.account_fixtures import accept, candidate, money, quantity
from tests.cash_fixtures import candidate as cash_candidate
from tests.accounts.statements.test_efund_pdf_parser import document, layout, parse, pdf, trade, NAME
from tests.accounts.test_dca_deduction import _capture_nav
from tests.jobs.test_formal_account_runtime import managed_users, _holding  # noqa: F401

URL = '/api/v1/fund-statements/preview/'


def upload(client, body, kind='application/pdf', url=URL, **headers):
    if kind:
        headers['content_type'] = kind
    return client.post(url, body, HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value, **headers)


def writes(queries):
    return [q['sql'] for q in queries if q['sql'].lstrip().split()[0].upper() in
            ('INSERT', 'UPDATE', 'DELETE', 'REPLACE', 'ALTER', 'CREATE', 'DROP')]


def test_large_pdf_transports_and_closed_errors(asset_browser, settings):
    assert resolve(URL).url_name == 'fund-statement-preview'
    assert settings.DATA_UPLOAD_MAX_MEMORY_SIZE == 32768
    raw = pdf(layout(), padding=70000)
    assert len(raw) > 65536
    browser = asset_browser
    assert browser.post(URL, raw, content_type='application/pdf').status_code == 403
    assert browser.get(URL).status_code == 405
    for kind, body, suffix, headers, channel in [
        ('application/pdf', raw, '', {}, 'PDF_UPLOAD'),
        ('application/x-pam-pdf-base64', base64.b64encode(raw), '',
         dict(HTTP_X_PAM_STATEMENT_CHANNEL='WECHAT_DOWNLOAD'), 'WECHAT_DOWNLOAD'),
        (None, dict(file=SimpleUploadedFile('SYNTH_PRIVATE.pdf', raw, 'application/pdf')),
         '?channel=EML_ATTACHMENT', {}, 'EML_ATTACHMENT'),
    ]:
        with CaptureQueriesContext(connection) as queries:
            response = upload(browser, body, kind, URL + suffix, **headers)
        assert all('django_session' in sql for sql in writes(queries))
        assert response.status_code == 200, response.content
        assert response['Cache-Control'] == 'no-store'
        result = response.json()
        assert set(result) == {'schema_version', 'request_id', 'data_generation', 'data'}
        assert result['schema_version'] == 'fund-statement-preview-v1'
        assert result['request_id'] and result['data_generation'] == read_generation()
        data = result['data']
        assert data['channel'] == channel and len(data['agency_groups']) == 3
        assert data['summary']['custody_pairs'] == data['summary']['dividends'] == 1
        assert data['summary']['money_market_count'] == 2
        assert data['dividend_diffs'][0]['already_reflected_note']
        assert data['warnings'][0]['code'] == 'UNMAPPED_FUND_CODE'
        for private in (b'SYNTH_PRIVATE', b'000000000000', b'.pdf'):
            assert private not in response.content
    for body, kind, status, code in [
        (b'%PDF-SYNTH_PRIVATE', 'application/pdf', 400, 'INVALID_PDF'),
        (b'***', 'application/x-pam-pdf-base64', 400, 'INVALID_PDF'),
        (b'{}', 'application/json', 415, 'INVALID_CONTENT_TYPE'),
        (b'%PDF-' + bytes(10 * 1024 * 1024), 'application/pdf', 413, 'STATEMENT_TOO_LARGE'),
        (pdf([[]]), 'application/pdf', 400, 'SCANNED_OR_EMPTY_PDF'),
        (pdf([[]], password='synthetic'), 'application/pdf', 400, 'ENCRYPTED_PDF'),
    ]:
        response = upload(browser, body, kind)
        assert response.status_code == status and response.json()['code'] == code
        assert response['Cache-Control'] == 'no-store' and b'SYNTH_PRIVATE' not in response.content
    assert upload(browser, raw, url=URL + '?channel=unknown').status_code == 400


def _client(user):
    client = Client(enforce_csrf_checks=True, HTTP_X_PAM_ACCOUNT_ID=str(user.pk))
    client.force_login(user)
    session = client.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    client.get('/auth/csrf/')
    return client


def test_investor_isolation_csrf_and_admin_denial(managed_users):
    admin = managed_users('statement-admin', role='ACCOUNT_ADMIN')
    first = managed_users('statement-first')
    second = managed_users('statement-second')
    holding, _ = _holding(first, '000307')
    raw = pdf(layout(), padding=70000)
    assert upload(_client(admin), raw).status_code == 403
    browser = _client(first)
    assert browser.post(URL, raw, content_type='application/pdf').status_code == 403
    assert upload(browser, raw, HTTP_X_PAM_ACCOUNT_ID=str(second.pk)).status_code == 409
    response = upload(browser, raw)
    assert response.status_code == 200, response.content
    row = response.json()['data']['holding_comparison'][0]
    assert row['holding_id'] == str(holding.pk)
    assert row['statement_units'] == '30' and row['status'] == 'DIFFERENCE'
    assert row['cost_basis_flag'] == 'COST_BASIS_NOT_IN_STATEMENT'
    response = upload(_client(second), raw)
    assert response.status_code == 200 and str(holding.pk).encode() not in response.content
    assert response.json()['data']['holding_comparison'][0]['status'] == 'STATEMENT_ONLY'


def test_same_record_competition_is_independent_of_statement_order():
    tx = next(t for t in parse(document(layout())).draft.transactions if t.tx_type == 'DCA_PURCHASE')
    day = date.fromisoformat(tx.confirmation_date)
    record = SimpleNamespace(deduction_date=day, plan_revision=SimpleNamespace(purchase_terms={}))
    pam = dict(fund_key=tx.normalized_fund_key, confirm_date=tx.confirmation_date, amount=tx.amount,
               fee=tx.fee, shares=tx.confirmed_shares, nav=tx.unit_nav)

    def compare(*trades):
        return _transactions(trades, [(record, pam)], day, day, {})

    a, b = replace(tx, amount='11'), replace(tx, amount='12')
    for rows in (compare(a, b), compare(b, a)):
        assert [(row['status'], row['pam']) for row in rows] == [('AMBIGUOUS', None)] * 2

    purchase = replace(tx, tx_type='PURCHASE')
    for rows in (compare(tx, purchase), compare(purchase, tx)):
        assert {row['statement']['tx_type']: row['status'] for row in rows} == {
            'DCA_PURCHASE': 'MATCHED', 'PURCHASE': 'STATEMENT_ONLY'}


def test_period_dca_exact_before_difference_and_zero_writes(strategy_browser, strategy_owner, tmp_path):
    value = candidate(code='000307')
    value['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    fund, _ = accept(strategy_browser, value)
    cash, _ = accept(strategy_browser, cash_candidate(), key='preview-cash')
    plan = DCAPlanRevision.objects.get(plan_id=fund['dca_plans'][0]['plan_id'])
    at = datetime(2026, 9, 30, 17, tzinfo=timezone.utc)
    nav = _capture_nav(tmp_path, at.date(), at, code='000307')

    def record(day, confirmed, **extra):
        return DCADeductionRecord.objects.create(plan=plan.plan, plan_revision=plan,
            cash_position_id=cash['cash_positions'][0]['position_id'], status='CONFIRMED',
            deduction_date=day, confirmed_at=confirmed, confirmation_observation_id=nav.pk,
            confirmation_nav_date=nav.as_of_date, **extra)

    exact = record(at.date(), at, amount_minor=1000, fee_minor=0, confirmed_units_micro=5_000_000)
    other = record(date(2026, 10, 1), datetime(2026, 10, 2, tzinfo=timezone.utc),
                   amount_minor=1234, fee_minor=10, confirmed_units_micro=6_000_000)
    unmatched = record(date(2026, 11, 29), datetime(2026, 11, 30, tzinfo=timezone.utc),
                       amount_minor=1100, fee_minor=0, confirmed_units_micro=5_500_000)
    record(date(2026, 9, 23), at, amount_minor=1000, fee_minor=0, confirmed_units_micro=5_000_000)
    pages = layout()
    pages[0] = [(y, x, '2.00' if y == 500 and s == '1.0000' else '5' if y == 500 and s == '10' else s)
                for y, x, s in pages[0]]
    pages[0] += trade(520, NAME, '申购', amount='11')
    parsed = parse(document(pages))
    with CaptureQueriesContext(connection) as queries:
        result = reconcile(parsed.draft, owner_id=strategy_owner.pk, fund_names=parsed.fund_names,
                           agency_labels=parsed.agency_labels)
    assert not writes(queries)
    rows = result['tx_diffs']
    assert rows[1]['status'] == 'MATCHED' and rows[1]['pam']['deduction_id'] == str(exact.pk)
    # Both ordinary purchases tie for the remaining deduction after the exact DCA match.
    assert [(rows[i]['status'], rows[i]['pam']) for i in (0, 2)] == [('AMBIGUOUS', None)] * 2
    assert rows[-1]['status'] == 'PAM_ONLY' and rows[-1]['pam']['deduction_id'] == str(unmatched.pk)
    assert result['summary']['matched'] == result['summary']['pam_only'] == 1
    assert result['summary']['ambiguous'] == 2 and result['summary']['differences'] == 0
    assert all(not row['pam'] or row['pam']['deduction_id'] != str(other.pk) for row in rows)

    trades = parsed.draft.transactions
    unique = replace(parsed.draft, transactions=trades[:2] + trades[3:], warnings=())
    resolved = reconcile(unique, owner_id=strategy_owner.pk, fund_names=parsed.fund_names,
                         agency_labels=parsed.agency_labels)
    difference = resolved['tx_diffs'][0]
    assert difference['status'] == 'DIFFERENCE' and difference['pam']['deduction_id'] == str(other.pk)
    assert set(difference['differences']) == {'amount', 'fee', 'nav', 'shares', 'confirm_date'}
    assert resolved['summary']['differences'] == 1
    assert result['agency_groups'][0]['dca_plans'][0]['amount'] == '50.25'
    response = upload(strategy_browser, pdf(pages))
    assert response.status_code == 200
    assert response.json()['data']['tx_diffs'] == rows


def test_published_valuation_and_overlapping_dividends(asset_publication):
    pages = layout()
    pages[1] += [(y - 35, x, s) for y, x, s in pages[1] if y in (500, 493)]
    draft = parse(document(pages)).draft
    assert len(draft.dividends) == 1
    # The asset fixture uses X for its published fund and has no gold NAV.
    with CaptureQueriesContext(connection) as queries:
        result = reconcile(draft, owner_id=asset_publication['owner'].pk)
    assert not writes(queries)
    assert result['summary']['dividends'] == 2
    by_code = {row['fund_key']: row for row in result['holding_comparison']}
    assert by_code['X']['status'] == 'PAM_ONLY'
    assert Decimal(by_code['X']['pam_market_value']) == 1000
    assert Decimal(by_code['X']['pam_units']) == 100
    assert by_code['GOLD-HELD']['pam_module'] == 'gold'
    assert by_code['GOLD-HELD']['pam_market_value'] is None


def test_standard_csv_preview(asset_browser):
    raw = ('业务分类,基金代码,基金名称,销售机构,确认日期,业务类型,确认结果,确认金额,手续费,确认份额,单位净值,参考市值\n'
           '持仓,000001,测试基金,测试银行,2026-01-31,,,,,10,1,10\n'
           '交易,000001,测试基金,测试银行,2026-01-02,申购,确认成功,10.00,0,10,1,\n').encode()
    for kind in ('text/csv', 'application/csv', 'text/plain', None):
        body = raw if kind else dict(file=SimpleUploadedFile('private.csv', raw, 'text/csv'))
        with CaptureQueriesContext(connection) as queries:
            response = upload(asset_browser, body, kind)
        assert all('django_session' in sql for sql in writes(queries))
        assert response.status_code == 200 and response['Cache-Control'] == 'no-store'
        result = response.json()
        assert set(result) == {'schema_version', 'request_id', 'data_generation', 'data'}
        assert result['schema_version'] == 'fund-statement-preview-v1'
        data = result['data']
        assert data['parser_id'] == 'generic_csv_v1' and b'private.csv' not in response.content
        assert (data['period_start'], data['period_end']) == ('2026-01-02', '2026-01-31')
    for bad in ('身份证123', '=PRIVATE', '1e2'):
        target = '10.00' if bad == '1e2' else '测试基金'
        response = upload(asset_browser, raw.replace(target.encode(), bad.encode()), 'text/csv')
        assert response.status_code == 400 and bad not in response.content.decode()
