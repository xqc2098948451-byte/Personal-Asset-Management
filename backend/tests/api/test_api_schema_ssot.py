"""Check published HTTP responses and the two generated contract artifacts."""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest


ROUTES = ('overview', 'equity', 'bonds', 'gold', 'cash', 'bonds/quotes')
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def populated_reader(asset_publication, asset_browser):
    from pam.history.models import DailyAssetSnapshot

    today = asset_publication['capture'].valuation_date
    DailyAssetSnapshot.objects.create(owner=asset_publication['owner'],
        business_date=today - timedelta(days=3), equity=900)
    return asset_browser


@pytest.mark.parametrize('route', ROUTES)
def test_real_asset_response_matches_schema(populated_reader, route):
    from pam.api.schemas import ENDPOINTS, validate

    path = f'/api/v1/{route}/'
    query = '?limit=1' if route == 'bonds/quotes' else ''
    response = populated_reader.get(path + query)
    assert response.status_code == 200, response.content
    payload = response.json()
    if route != 'bonds/quotes':
        assert payload['data']['previous_day_delta'] is not None
    validate(ENDPOINTS[path], payload)


def test_materialized_asset_response_matches_schema(asset_publication, populated_reader, settings):
    from pam.api.display_snapshot_registry import get_spec
    from pam.api.display_snapshots import refresh_one
    from pam.api.schemas import ENDPOINTS, validate

    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    path = '/api/v1/overview/'
    assert refresh_one(get_spec(path), asset_publication['owner'].pk, {}) == 'PUBLISHED'
    response = populated_reader.get(path)
    assert response.status_code == 200, response.content
    payload = response.json()
    assert payload['display_snapshot']['scope'] == 'ACCOUNT'
    assert payload['data']['previous_day_delta'] is not None
    validate(ENDPOINTS[path], payload)


def test_serialized_quote_row_matches_schema(asset_publication, asset_browser, monkeypatch, settings):
    from pam.api import bonds
    from pam.api.schemas import ENDPOINTS, validate

    # Physical SOURCE05 publication is Linux-only. Supply an accepted read row
    # while exercising the real HTTP view, serialization and pagination.
    settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = True
    stamp = asset_publication['capture'].valuation_at
    source = SimpleNamespace(identifier='SOURCE05', version='2')
    snapshot = SimpleNamespace(quote_date=stamp.date(), source_id=uuid4(), source=source,
        raw_evidence=SimpleNamespace(fetched_at=stamp))
    quote = SimpleNamespace(instrument_code='999000', bond_name='Synthetic bond', category='TREASURY',
        coupon=Decimal('2.8'), maturity_date=None, maturity_revision_id=None, remaining_maturity='3.2',
        side='CLIENT_BUY', price=Decimal('101.25'), pk=uuid4(), snapshot_id=uuid4(), snapshot=snapshot,
        ytm_origin='SYSTEM_CALCULATED')
    monkeypatch.setattr(bonds, '_current_quote_rows', lambda pointers: [quote])
    path = '/api/v1/bonds/quotes/'
    response = asset_browser.get(path + '?limit=1')
    assert response.status_code == 200, response.content
    payload = response.json()
    row, = payload['data']
    assert row['client_buy_price']['value'] == '101.25'
    assert row['client_sell_price']['availability'] == 'MISSING'
    validate(ENDPOINTS[path], payload)


@pytest.mark.parametrize(('field', 'value'), [('value', 10.5), ('as_of_date', '2026-02-30')])
def test_schema_rejects_invalid_nested_metric(populated_reader, field, value):
    from pam.api.schemas import ENDPOINTS, validate

    path = '/api/v1/equity/'
    payload = populated_reader.get(path).json()
    payload['data']['market_value'][field] = value
    with pytest.raises(ValueError, match=rf'\$\.data\.market_value\.{field}:'):
        validate(ENDPOINTS[path], payload)


def test_quote_schema_requires_pagination(populated_reader):
    from pam.api.schemas import ENDPOINTS, validate

    path = '/api/v1/bonds/quotes/'
    payload = populated_reader.get(path).json()
    del payload['pagination']
    with pytest.raises(ValueError, match=r'\$\.pagination:'):
        validate(ENDPOINTS[path], payload)


def test_generated_contracts_match_exporter():
    from pam.api.schemas import to_json_schema, to_ts_dts

    for relative, expected in (
        ('docs/api-schema.json', to_json_schema()),
        ('frontend/src/api/generated.d.ts', to_ts_dts()),
    ):
        assert (ROOT / relative).read_text(encoding='utf-8') == expected, (
            f'{relative} is stale. Run python backend/manage.py export_api_schema.'
        )
