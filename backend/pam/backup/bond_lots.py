"""Validate archive-local purchase facts without looking up current contracts."""
import json

from .restore import RestoreInvalid


def validate_bond_lots(tables):
    from .split_contract import table_columns
    from pam.accounts.bonds import purchase_lots
    from pam.accounts.errors import ConfirmationError
    table = 'accounts_bondholdingrevision'
    records = [dict(zip(table_columns(tables, table), row, strict=True)) for row in tables[table]['rows']]
    by_id = {row['revision_id']: row for row in records}
    try:
        for row in records:
            value = row.get('purchase_lots')
            if value is None:
                previous = by_id.get(row['previous_revision_id'])
                if previous and previous.get('purchase_lots') is not None:
                    raise ValueError('Known lots discarded.')
                continue
            lots = json.loads(value)
            if lots != purchase_lots(lots, row['face_amount_minor'], row['total_cost_minor'], as_of=row['as_of_date']):
                raise ValueError('Noncanonical purchase lots.')
    except (ConfirmationError, ValueError, TypeError, KeyError, ArithmeticError) as exc:
        raise RestoreInvalid('PERSONAL Bond purchase lots differ.') from exc
