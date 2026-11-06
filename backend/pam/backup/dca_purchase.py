"""Archive-local fee facts; no current source lookup or network on restore."""
import json
from decimal import Decimal

from .restore import RestoreInvalid


def validate_purchase_terms(tables):
    from .split_contract import table_columns
    from pam.accounts.dca_purchase import normalize_terms, purchase_quote
    def records(table):
        return [dict(zip(table_columns(tables,table),row,strict=True)) for row in tables[table]['rows']]
    try:
        plans={row['id']:row for row in records('accounts_dcaplan')}
        funds={row['id']:row for row in records('accounts_fundinstrument')}
        for row in records('accounts_dcaplanrevision'):
            if row.get('purchase_terms') is None: continue
            terms=json.loads(row['purchase_terms'])
            if normalize_terms(terms)!=terms: raise ValueError('Noncanonical fee terms.')
            purchase_quote(format(Decimal(row['amount_minor'])/100,'f'),terms)
            if terms['channel']=='OTHER' and terms['official_summary']['code']!=funds[plans[row['plan_id']]['fund_id']]['fund_code']:
                raise ValueError('Fee/share mismatch.')
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        raise RestoreInvalid('PERSONAL DCA purchase terms differ.') from exc
