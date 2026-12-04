"""Add daily comparisons to live and persisted asset responses."""
from datetime import date
from decimal import DecimalException

from django.db import DatabaseError

from pam.history.daily_assets import (
    daily_series, debt_principal, previous_delta, upsert_daily_snapshot,
)

from .metrics import public_value


OVERVIEW_FIELDS = dict(total_assets='personal_total', net_worth='net_assets',
    equity='equity', bond='bond', gold='gold', cash='cash_total')
ASSET_FIELDS = dict(equity='market_value', bond='market_value', gold='market_value', cash='total_cash')


def add_daily_assets(body, owner_id, scope):
    data = body['data']
    data['previous_day_delta'] = None
    if scope == 'overview':
        data['daily_series'] = []
    try:
        valuation_date = date.fromisoformat(body.get('valuation_date'))
    except (TypeError, ValueError):
        return

    fields = OVERVIEW_FIELDS if scope == 'overview' else {scope: ASSET_FIELDS[scope]}
    amounts = {}
    for key, field in fields.items():
        metric = data.get(field) or {}
        amounts[key] = metric['value'] if metric.get('state') == 'EVALUATED' and metric.get('unit') == 'CNY' else None
    if scope == 'overview':
        run_id = body.get('run_id')
        amounts['debt_principal'] = debt_principal(owner_id, run_id, valuation_date)
        upsert_daily_snapshot(owner_id, run_id, valuation_date, amounts)
        data['daily_series'] = public_value(daily_series(owner_id, valuation_date))
    try:
        data['previous_day_delta'] = public_value(previous_delta(owner_id, valuation_date, amounts))
    except (DatabaseError, DecimalException):
        pass
