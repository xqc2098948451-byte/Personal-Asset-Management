from datetime import date, datetime, timezone

import pytest

from tests.integration.test_wu017_bond_quotes import env
from tests.collector.test_retention_foundation import isolated_market_database, market_template


def test_calendar_listing_rejects_unrelated_navigation():
    from pam.market.calendar_sources import parse_document

    with pytest.raises(ValueError, match='CALENDAR_LIST_SHAPE'):
        parse_document('sse', 'https://www.sse.com.cn/disclosure/announcement/general/',
            b'<html><a href="/login">Continue</a></html>', at=date(2026, 11, 7))


def test_calendar_listing_with_official_nonholiday_notice_can_be_empty():
    from pam.market.calendar_sources import CalendarRequest, discover_documents, parse_document

    request = CalendarRequest('sse', 'https://www.sse.com.cn/disclosure/announcement/general/')
    body = b'<a href="/disclosure/announcement/general/c/c_20261106_12345678.shtml">Operational report</a>'
    day = date(2026, 11, 7)
    assert parse_document(request.source_key, request.url, body, at=day) == []
    assert discover_documents(request, body, day) == ()


def test_fund_report_catalogue_rejects_a_challenge_page():
    from pam.market.fund_return_parsers import parse_report_catalogue

    with pytest.raises(ValueError, match='FUND_RETURN_CATALOG_STRUCTURE'):
        parse_report_catalogue('017641', b'<html><a href="/login">Continue</a></html>', date(2026, 11, 7))


def test_fund_report_catalogue_accepts_explicit_empty_tables():
    from pam.market.fund_return_parsers import parse_report_catalogue

    sections = ['<table class="table_width"><tr><td>'
                f'<a href="advanced_search.html?queryType=1&amp;reportType={kind}&amp;fundCode=017641">{label}</a>'
                '<table class="m-table3"><tr><td>暂无相关数据</td></tr></table></td></tr></table>'
                for kind, label in (('FB030', '季度报告'), ('FB010', '中期/年度报告'))]
    assert parse_report_catalogue('017641', ''.join(sections).encode(), date(2026, 11, 7)) == []


def test_mature_bond_leaves_current_quotes_at_business_day_boundary(env, monkeypatch):
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.bond_conventions import DOCUMENTS
    from pam.market.bond_quote_store import BondQuoteStore, accepted_quote
    from pam.market.models import BondQuoteCurrent
    from tests.collector.test_bond_contracts import body
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    from tests.integration.test_wu017_bond_quotes import NOW

    contract = next(item for item in DOCUMENTS.values() if item.category == 'TREASURY')
    BondContractAdapter(env['store'], env['owners']).publish(
        contract, body(contract, day='2026-10-11'), fetched_at=NOW)
    publication = quote_metadata_fixture(env, code=contract.code)
    store = BondQuoteStore(env['store'], env['owners'])
    before = datetime(2029, 1, 1, 15, 59, tzinfo=timezone.utc)
    mature = datetime(2029, 1, 1, 16, tzinfo=timezone.utc)
    assert store.view(contract.code, now=before)['CLIENT_BUY']['availability'] == 'CURRENT'
    assert store.view(contract.code, now=mature)['CLIENT_BUY']['availability'] == 'MISSING'
    monkeypatch.setattr('pam.market.models.utc_now', lambda: mature)
    assert not BondQuoteCurrent.objects.filter(instrument_code=contract.code).exists()
    identity = publication.snapshot.sides.get(side='CLIENT_BUY').pk
    assert BondQuoteCurrent._base_manager.filter(quote_id=identity).exists()
    assert accepted_quote(identity).maturity_date == date(2029, 1, 2)
