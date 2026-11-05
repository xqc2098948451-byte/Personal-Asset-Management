"""Validate archived reconciliation records without reading the live database."""
from datetime import date, datetime, timezone
import json
from types import SimpleNamespace
from uuid import UUID

from django.core.exceptions import ValidationError

from .restore import RestoreInvalid


def validate_fund_checks(tables):
    from pam.accounts.reconciliation_models import FundCalculationCheck
    from .split_contract import table_columns

    def records(table):
        return [dict(zip(table_columns(tables, table), row, strict=True))
            for row in tables.get(table, {}).get('rows', [])]

    try:
        rows = records('accounts_fundcalculationcheck')
        if not rows:
            return
        holdings = {r['id']: r for r in records('accounts_holding')}
        funds = {r['id']: r for r in records('accounts_fundinstrument')}
        revisions = {r['revision_id']: r for r in records('accounts_holdingrevision')}
        confirmations = {r['id']: r for r in records('accounts_accountconfirmation')}
        seen = set()
        for row in rows:
            source = revisions[row['holding_revision_id']]
            holding = holdings[source['holding_id']]
            created_at = datetime.fromisoformat(source['created_at']).replace(tzinfo=timezone.utc)
            revision = SimpleNamespace(pk=UUID(source['revision_id']), as_of_date=date.fromisoformat(source['as_of_date']),
                units_scaled=source['units_scaled'], total_cost_minor=source['total_cost_minor'], created_at=created_at,
                previous_revision_id=UUID(source['previous_revision_id']) if source['previous_revision_id'] else None,
                confirmation=SimpleNamespace(period=confirmations[source['confirmation_id']]['period']),
                holding=SimpleNamespace(module=holding['module'], fund=SimpleNamespace(fund_code=funds[holding['fund_id']]['fund_code'])))
            if source['revision_id'] in seen:
                raise ValueError('Duplicate check')
            seen.add(source['revision_id'])
            obj = FundCalculationCheck(id=UUID(row['id']), payload=json.loads(row['payload']), payload_hash=row['payload_hash'],
                created_at=datetime.fromisoformat(row['created_at']).replace(tzinfo=timezone.utc))
            FundCalculationCheck._meta.get_field('holding_revision').set_cached_value(obj, revision)
            obj.clean()
    except (KeyError, TypeError, ValueError, AttributeError, ValidationError) as exc:
        raise RestoreInvalid('PERSONAL fund check binding or comparison differs.') from exc
