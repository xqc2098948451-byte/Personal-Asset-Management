"""Synthetic PERSONAL round trip, no crypto, source collection or live database."""
import sqlite3

from tests.api.test_investment_settlement import baseline, purchase
from tests.account_fixtures import accept


def test_investment_receipt_and_cash_round_trip_with_native_guards(strategy_owner, strategy_browser, tmp_path):
    from pam.market.evidence import BodyStore
    from pam.backup.split_export import create_personal_backup
    from pam.backup.split_restore import restore_personal
    baseline(strategy_owner)
    accept(strategy_browser, purchase(), key='backup-investment')
    from pam.accounts.financial_state import save_financial_state
    from pam.core.transactions import read_generation
    from tests.unit.test_liabilities import state, debt
    save_financial_state(strategy_owner,state(liabilities=[debt()]),None,read_generation(),'backup-finance')
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.assessment import calculate
    from pam.calculation.publication import _prepare
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from datetime import date,datetime,timezone
    # Capture after the revision is written; a past cutoff correctly excludes it.
    captured_at = datetime.now(timezone.utc)
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=OwnerRegistry(),valuation_date=date(2026,11,8),valuation_at=captured_at,
        data_status='FRESH',calculation_closure_enabled=True,financial_state_enabled=True)
    calculated=calculate(capture)
    import json
    assert json.loads(calculated.financial_manifest)['state']=='UNKNOWN'
    assert json.loads(_prepare(calculated,capture)[2])['financial']['financial_state_id']
    from pam.accounts.investment_settlement import abandon_investment
    from uuid import uuid4
    abandon_investment(strategy_owner,str(uuid4()),'c'*64,read_generation())
    store = BodyStore(tmp_path / 'bodies')
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700); restores.mkdir(mode=0o700)
    backup = create_personal_backup(store, packages, owner=strategy_owner)
    receipt = restore_personal(backup, packages, restores, 'investment-personal', owner=strategy_owner)
    assert receipt.status == 'PASS'
    with sqlite3.connect(restores / 'investment-personal/database.sqlite3') as restored:
        restored.execute('PRAGMA recursive_triggers=ON')
        assert restored.execute('SELECT amount_minor,realized_pl_minor FROM accounts_investmentsettlement').fetchall() == [(100000, 0)]
        assert restored.execute("SELECT kind,amount_minor FROM accounts_cashflowevent ORDER BY published_generation").fetchall() == [('BASELINE', 1000000), ('INVESTMENT_BUY', 100000)]
        assert restored.execute('SELECT count(*) FROM accounts_financialstaterevision').fetchone()==(1,)
        assert restored.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='accounts_financialstaterevision_no_update'").fetchone()==(1,)
        assert restored.execute('SELECT count(*) FROM accounts_investmentresolution').fetchone()==(1,)
        assert restored.execute('PRAGMA foreign_key_check').fetchall() == []
        assert restored.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='accounts_cashflowevent_no_update'").fetchone() == (1,)
        assert restored.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='accounts_investmentsettlement_no_update'").fetchone() == (1,)
