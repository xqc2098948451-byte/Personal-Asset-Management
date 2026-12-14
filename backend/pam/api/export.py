"""Allowlisted ledger facts only. Never serialize raw manifests or model dictionaries."""
import json

from pam.accounts.models import (BondHoldingRevision, CashPositionRevision, CashflowEvent,
                                 HoldingRevision, InvestmentSettlement)
from pam.core.values import utc_now
from pam.history.models import MonthlySnapshot
from pam.history.period_review import metric_value
from .common import AssetReadError, owner_get
from .metrics import public_value
from .performance import performance_body


def _rows(query, *fields):
    # Preserve 64-bit fixed-point amounts through browser JSON.parse.
    return [{k: str(v) if type(v) is int else v for k, v in row.items()}
            for row in query.values(*fields)]


def _revisions(model, owner_id, entity, *fields):
    query = model.objects.filter(confirmation__owner_id=owner_id, **{entity + '__owner_id': owner_id})
    return _rows(query.order_by('created_at', 'pk'), entity + '_id', 'revision_id',
                 'previous_revision_id', 'operation', 'as_of_date', 'created_at', *fields)


def _snapshots(owner_id):
    rows = MonthlySnapshot.objects.filter(owner_id=owner_id).order_by('period', 'pk').values(
        'id', 'period', 'period_end', 'captured_at', 'snapshot_kind', 'coverage_status', 'payload')
    for row in rows:
        publication = json.loads(row.pop('payload')).get('publication')
        for key in ('personal_total', 'equity', 'bond', 'gold', 'cash_total'):
            row[key] = metric_value(publication, 'allocation.' + key)
        yield row


@owner_get(selectors=('scope',))
def export_ledger(owner_id, query):
    scope = query.get('scope', 'all')
    if scope not in ('all', 'cashflow', 'holdings', 'settlements', 'snapshots'):
        raise AssetReadError('INVALID_REQUEST')
    body = dict(schema_version='ledger-export-v1', exported_at=utc_now(), currency='CNY', scope=scope)
    if scope in ('all', 'cashflow'):
        body['cash_positions'] = _revisions(CashPositionRevision, owner_id, 'position',
            'cash_kind', 'amount_minor', 'currency', 'storage_label', 'intended_asset_class')
        events = CashflowEvent.objects.filter(owner_id=owner_id).order_by('as_of_date', 'created_at', 'pk')
        body['cashflow_events'] = _rows(events, 'id', 'kind', 'as_of_date', 'amount_minor', 'label', 'created_at')
    if scope in ('all', 'holdings'):
        body['holdings'] = _revisions(HoldingRevision, owner_id, 'holding',
            'holding__fund__fund_code', 'holding__module', 'holding__bucket', 'units_scaled',
            'total_cost_minor', 'pending_kind', 'pending_amount_minor', 'pending_units_scaled')
        body['bond_holdings'] = _revisions(BondHoldingRevision, owner_id, 'holding',
            'holding__instrument__bond_code', 'holding__bank_code', 'face_amount_minor',
            'quantity_basis', 'original_units_scaled', 'face_value_per_unit_minor', 'total_cost_minor')
    if scope in ('all', 'settlements'):
        settlements = InvestmentSettlement.objects.filter(owner_id=owner_id, cash_event__owner_id=owner_id)
        body['investment_settlements'] = _rows(settlements.order_by('created_at', 'pk'),
            'id', 'cash_event_id', 'cash_position_revision_id', 'fund_revision_id', 'bond_revision_id',
            'kind', 'amount_minor', 'quantity_delta', 'removed_cost_minor', 'realized_pl_minor',
            'interest_minor', 'created_at')
    if scope in ('all', 'snapshots'):
        body['monthly_snapshots'] = list(_snapshots(owner_id))
    if scope == 'all':
        summary = performance_body(owner_id, 'ALL')['data']
        summary.pop('curve')
        body['performance_summary'] = summary
    return public_value(body)
