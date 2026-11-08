"""Validate investment receipts against archive-local facts, never live ORM."""
from pam.accounts.errors import ConfirmationError
from pam.accounts.investment_settlement import CASH_KINDS, KINDS, settlement_effect
from .restore import RestoreInvalid


def _rows(tables, table):
    value = tables.get(table)
    return [dict(zip(value['columns'], row, strict=True)) for row in value['rows']] if value else []


def validate_investment_settlements(tables):
    try:
        cash = {row['id']: row for row in _rows(tables, 'accounts_cashflowevent')}
        confirmations = {row['id']: row for row in _rows(tables, 'accounts_accountconfirmation')}
        seen = set()
        for receipt in _rows(tables, 'accounts_investmentsettlement'):
            event = cash[receipt['cash_event_id']]
            confirmation = confirmations[receipt['confirmation_id']]
            bond = receipt['bond_revision_id'] is not None
            if bond == (receipt['fund_revision_id'] is not None):
                raise ValueError('Exactly one typed holding revision required')
            prefix = 'accounts_bondholding' if bond else 'accounts_holding'
            parents = {row['id']: row for row in _rows(tables, prefix)}
            revisions = {row['revision_id']: row for row in _rows(tables, prefix + 'revision')}
            revision_id = receipt['bond_revision_id'] if bond else receipt['fund_revision_id']
            revision = revisions[revision_id]
            if (event['id'] in seen or receipt['kind'] not in KINDS
                    or event['owner_id'] != receipt['owner_id'] or confirmation['owner_id'] != receipt['owner_id']
                    or parents[revision['holding_id']]['owner_id'] != receipt['owner_id']
                    or revision['confirmation_id'] != confirmation['id']
                    or event['actual_revision_id'] != revision_id or event['amount_minor'] != receipt['amount_minor']
                    or event['as_of_date'] != confirmation['as_of_date']
                    or event['published_generation'] != confirmation['published_generation']
                    or event['kind'] != CASH_KINDS[KINDS.index(receipt['kind'])]
                    or receipt['kind'] in ('COUPON', 'REDEMPTION') and not bond):
                raise ValueError('Investment receipt relation closure differs')
            seen.add(event['id'])
            def fact(row):
                return dict(quantity=row['face_amount_minor'] if bond else row['units_scaled'], cost=row['total_cost_minor'])
            previous = revisions[revision['previous_revision_id']] if revision['previous_revision_id'] else None
            if previous and previous['holding_id'] != revision['holding_id']:
                raise ValueError('Investment previous holding differs')
            effect = settlement_effect(fact(previous) if previous else None, fact(revision), receipt['kind'], receipt['amount_minor'])
            if any(receipt[key] != effect[key] for key in ('quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')):
                raise ValueError('Investment receipt financial effect differs')
        if seen != {row['id'] for row in cash.values() if row['kind'] in CASH_KINDS}:
            raise ValueError('Investment cash event lacks unique settlement receipt')
    except (KeyError, ValueError, TypeError, ConfirmationError) as exc:
        raise RestoreInvalid('PERSONAL investment settlement closure differs.') from exc
