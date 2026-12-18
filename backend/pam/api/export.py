"""Allowlisted ledger facts only. Never serialize raw manifests or model dictionaries."""

from pam.accounts.models import (BondHoldingRevision, CashPositionRevision, CashflowEvent,
                                 DCADeductionRecord, HoldingRevision, InvestmentSettlement)
from pam.core.values import utc_now
from pam.history.amendments import effective_artifact
from pam.history.models import HistoricalReport, MonthlySnapshot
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


def _effective_rows(owner_id, kind):
    snapshots = kind == 'SNAPSHOT'
    model = MonthlySnapshot if snapshots else HistoricalReport
    fields = ('period', 'period_end', 'captured_at', 'snapshot_kind') if snapshots else (
        'report_kind', 'report_start_period', 'report_end_period', 'created_at')
    for row in model.objects.filter(owner_id=owner_id).order_by(fields[1], 'pk').values('id', 'coverage_status', *fields):
        _, latest, payload = effective_artifact(kind, row['id'], owner_id)
        row.update(amendment_status='AMENDED' if latest else 'ORIGINAL',
                   amended_at=latest.corrected_at if latest else None,
                   coverage_status=payload.get('coverage_status', row['coverage_status']))
        closing = payload if snapshots else payload['periods'].get(row['report_end_period'], {}).get('frozen_payload')
        for key in ('personal_total', 'equity', 'bond', 'gold', 'cash_total'):
            row[key] = metric_value((closing or {}).get('publication'), 'allocation.' + key)
        yield row


@owner_get(selectors=('scope',))
def export_ledger(owner_id, query):
    scope = query.get('scope', 'all')
    if scope not in ('all', 'cashflow', 'holdings', 'settlements', 'snapshots', 'dca_deductions'):
        raise AssetReadError('INVALID_REQUEST')
    body = dict(schema_version='ledger-export-v1', exported_at=utc_now(), currency='CNY', scope=scope,
                unit_notes={'*_minor': '人民币分', '*_units_scaled / units_scaled': '百万分之一份',
                            'confirmed_units_micro': '百万分之一份',
                            'quantity_delta': '基金为百万分之一份，债券为面值分',
                            'snapshots': '人民币元，报告取期末有效值', 'performance': '收益率与回撤为小数比率，现金变动为元'})
    if scope in ('all', 'cashflow'):
        body['cash_positions'] = _revisions(CashPositionRevision, owner_id, 'position',
            'cash_kind', 'amount_minor', 'currency', 'intended_asset_class')
        events = CashflowEvent.objects.filter(owner_id=owner_id).order_by('as_of_date', 'created_at', 'pk')
        body['cashflow_events'] = _rows(events, 'id', 'kind', 'as_of_date', 'amount_minor', 'created_at')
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
        body['monthly_snapshots'] = list(_effective_rows(owner_id, 'SNAPSHOT'))
        body['historical_reports'] = list(_effective_rows(owner_id, 'REPORT'))
    if scope in ('all', 'dca_deductions'):
        records = DCADeductionRecord.objects.filter(plan__owner_id=owner_id, cash_position__owner_id=owner_id)
        body['dca_deductions'] = _rows(records.order_by('deduction_date', 'created_at', 'pk'),
            'id', 'plan_id', 'plan__fund__fund_code', 'cash_position_id', 'deduction_date', 'amount_minor',
            'status', 'skip_reason', 'confirmation_nav_date', 'confirmed_units_micro', 'net_amount_minor',
            'fee_minor', 'created_at', 'reversed_at')
        for record in body['dca_deductions']:
            record['fund_code'] = record.pop('plan__fund__fund_code')
    if scope == 'all':
        summary = performance_body(owner_id, 'ALL')['data']
        summary.pop('curve')
        body['performance_summary'] = summary
    return public_value(body)
