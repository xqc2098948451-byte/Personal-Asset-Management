"""Archive-local receipt closure; no source, ORM lookup or encryption."""
from copy import deepcopy

import pytest


def tables():
    def table(rows):
        return {'columns': list(rows[0]), 'rows': [list(row.values()) for row in rows]}
    return {
        'accounts_investmentsettlement': table([dict(id='s', owner_id=1, confirmation_id='c', cash_event_id='e', fund_revision_id='r', bond_revision_id=None,
            kind='SELL', amount_minor=60000, quantity_delta=-50, removed_cost_minor=50000, realized_pl_minor=10000, interest_minor=0)]),
        'accounts_cashflowevent': table([dict(id='e', owner_id=1, actual_revision_id='r', kind='INVESTMENT_SELL', amount_minor=60000,
            as_of_date='2026-11-03', published_generation=2)]),
        'accounts_accountconfirmation': table([dict(id='c', owner_id=1, module='equity', as_of_date='2026-11-03', published_generation=2)]),
        'accounts_holding': table([dict(id='h', owner_id=1, module='equity')]),
        'accounts_holdingrevision': table([dict(revision_id='old', holding_id='h', confirmation_id='old-c', previous_revision_id=None, units_scaled=100,
            total_cost_minor=100000), dict(revision_id='r', holding_id='h', confirmation_id='c', previous_revision_id='old', units_scaled=50, total_cost_minor=50000)]),
    }


def test_valid_archive_receipt_has_pure_closure():
    from pam.backup.investment_settlements import validate_investment_settlements
    validate_investment_settlements(tables())


@pytest.mark.parametrize('column,value', [('owner_id', 2), ('amount_minor', 60001), ('realized_pl_minor', 60000), ('fund_revision_id', 'missing')])
def test_tampered_receipt_cannot_pass_restore(column, value):
    from pam.backup.investment_settlements import validate_investment_settlements
    from pam.backup.restore import RestoreInvalid
    value_tables = tables()
    receipt = value_tables['accounts_investmentsettlement']
    receipt['rows'][0][receipt['columns'].index(column)] = value
    with pytest.raises(RestoreInvalid):
        validate_investment_settlements(value_tables)


def test_investment_cash_without_receipt_is_rejected_but_legacy_is_allowed():
    from pam.backup.investment_settlements import validate_investment_settlements
    from pam.backup.restore import RestoreInvalid
    value = tables()
    del value['accounts_investmentsettlement']
    with pytest.raises(RestoreInvalid):
        validate_investment_settlements(value)
    del value['accounts_cashflowevent']
    validate_investment_settlements(value)
