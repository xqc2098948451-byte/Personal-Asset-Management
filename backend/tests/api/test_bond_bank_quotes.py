from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from pam.api import bonds
from pam.api.common import AssetReadError
from pam.market import bond_metric_store
from pam.market.official_profiles import BANK_PROFILES


def test_bank_quotes_keep_same_instrument_and_fallback_separate(monkeypatch):
    stamp = datetime(2026, 11, 6, 1, tzinfo=timezone.utc)
    abc, boc = (BANK_PROFILES[code].source_id for code in ('ABC', 'BOC'))
    def quote(source, side, price):
        snapshot = SimpleNamespace(source_id=source, quote_date=date(2026, 11, 6),
            source=SimpleNamespace(identifier=source, version='2'), raw_evidence=SimpleNamespace(fetched_at=stamp))
        quote_id = uuid4()
        return SimpleNamespace(pk=quote_id, quote_id=quote_id, instrument_code='999000', side=side, price=Decimal(price),
            snapshot=snapshot, snapshot_id=uuid4(), bond_name='Bond', category='TREASURY',
            coupon=None, maturity_date=None, maturity_revision_id=None, remaining_maturity='3.2',
            quote_timestamp=stamp, ytm_origin='SYSTEM_CALCULATED')
    rows = [quote(abc, 'CLIENT_BUY', '101.25'), quote(abc, 'CLIENT_SELL', '99'), quote(boc, 'CLIENT_BUY', '100.50')]

    class Pointers:
        def filter(self, *, source__identifier__in, **kwargs):
            self.rows = [row for row in rows if row.snapshot.source_id in source__identifier__in]
            return self

        def select_related(self, *fields):
            return self

        def order_by(self, *fields):
            return self.rows

    refresh = SimpleNamespace(source_id=abc, snapshot_id=None, attempted_at=stamp, outcome='FETCH_FAILED_NO_NEW_QUOTE')
    monkeypatch.setattr(bonds, 'BondQuoteCurrent', SimpleNamespace(objects=Pointers()))
    monkeypatch.setattr(bonds, 'BondQuoteRefreshState', SimpleNamespace(objects=SimpleNamespace(
        filter=lambda **kwargs: [refresh] if abc in kwargs['source__identifier__in'] else [])))
    monkeypatch.setattr(bonds, '_current_quote_rows', iter)
    monkeypatch.setattr(bond_metric_store, 'current_metrics', lambda ids: {})
    ctx = SimpleNamespace(run_id='bank-quote-read', used=lambda *args: False)
    def read(**query):
        return bonds.quotes.__wrapped__(ctx, {'limit': 10, 'offset': 0, **query})

    legacy, _ = read()
    assert [row['bank_code'] for row in legacy] == ['ABC']
    all_banks, position = read(bank_code='ALL')
    assert position['count'] == 2
    abc_row, boc_row = all_banks
    assert abc_row['bank_name'] == BANK_PROFILES['ABC'].bank_names[0]
    assert abc_row['client_buy_price']['availability'] == 'FALLBACK'
    assert boc_row['bank_code'] == 'BOC'
    assert boc_row['client_buy_price']['value'] == '100.5'
    assert boc_row['client_buy_price']['quote_timestamp'] == stamp
    assert boc_row['client_buy_price']['availability'] == 'CURRENT'
    assert boc_row['client_sell_price']['availability'] == 'MISSING'
    assert read(bank_code='BOC')[0] == [boc_row]
    with pytest.raises(AssetReadError, match='INVALID_REQUEST'):
        read(bank_code='UNKNOWN')
