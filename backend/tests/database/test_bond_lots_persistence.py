import json
import sqlite3
import pytest
from tests.account_fixtures import accept
from tests.bond_fixtures import candidate
from tests.unit.test_bond_purchase_lots import lot


def test_purchase_lots_immutable_and_backup_projection_validated(strategy_browser, strategy_disk):
    from pam.backup.split_contract import projection, validate_tables
    from pam.backup.restore import RestoreInvalid
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot()]
    accept(strategy_browser, value)
    with sqlite3.connect(strategy_disk) as db:
        with pytest.raises(sqlite3.IntegrityError, match='IMMUTABLE_RECORD'):
            db.execute('UPDATE accounts_bondholdingrevision SET purchase_lots=NULL')
        tables = projection(db)
    table = tables['accounts_bondholdingrevision']
    index = table['columns'].index('purchase_lots')
    assert json.loads(table['rows'][0][index]) == [lot()]
    table['rows'][0][index] = json.dumps([lot(cost='99')])
    with pytest.raises(RestoreInvalid, match='Bond purchase lots'):
        validate_tables(tables)


def test_model_validation_rejects_mismatch_and_missing_known_history(strategy_browser):
    from django.core.exceptions import ValidationError
    from pam.accounts.models import BondHoldingRevision
    value = candidate()
    value['changes'][0]['purchase_lots'] = [lot()]
    accept(strategy_browser, value)
    original = BondHoldingRevision.objects.get()
    original.purchase_lots = [lot(face='1')]
    with pytest.raises(ValidationError):
        original.clean()


@pytest.mark.parametrize('known', [False, True])
def test_raw_restored_revision_matches_frozen_capture(strategy_browser, strategy_disk, known):
    from pam.accounts.models import BondHoldingRevision
    from pam.calculation.inputs import row_data
    from pam.backup.restore import _sqlite_revision_data
    value = candidate()
    if known:
        value['changes'][0]['purchase_lots'] = [lot()]
    accept(strategy_browser, value)
    with sqlite3.connect(strategy_disk) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM accounts_bondholdingrevision').fetchone()
    assert _sqlite_revision_data(BondHoldingRevision, row) == row_data(BondHoldingRevision.objects.get())
