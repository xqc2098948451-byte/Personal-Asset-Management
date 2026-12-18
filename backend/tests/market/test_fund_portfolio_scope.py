from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from pam.market import fund_portfolio_scope as scope
from tests.account_fixtures import accept, candidate as base_candidate, money, quantity, revise

AT = datetime(2030, 1, 1, tzinfo=UTC)


def candidate(*args, **kwargs):
    return dict(base_candidate(*args, **kwargs), funding_source={'kind': 'HISTORICAL'})


def test_live_books(strategy_browser, strategy_owner, monkeypatch):
    from pam.accounts.models import FundInstrument
    from tests.api.test_investment_settlement import baseline
    baseline(strategy_owner)
    owner = strategy_owner.pk

    def read():
        return scope.held_equity_share_codes(owner_ids=(owner,), at=AT)

    FundInstrument.objects.create(fund_code='000001')
    accept(strategy_browser, candidate('gold', code='000307', dca=False), key='gold')
    transit = base_candidate(code='020603', dca=False)
    transit['changes'][0].update(units=quantity('0'), total_cost=money('0'),
        in_transit=dict(kind='UNITS', value=quantity('1'), attribution='HOLDING',
                        included_in_total_cost='NO', included_in_cash='NO'))
    accept(strategy_browser, transit, key='pending')
    assert read() == []
    first, _ = accept(strategy_browser, candidate(code='016453', dca=False), key='first')
    accept(strategy_browser, candidate(code='021707', dca=False), key='second')
    assert read() == ['016453', '021707']
    assert scope.held_equity_share_codes(owner_ids=(owner + 1,), at=AT) == []
    accept(strategy_browser, *revise(first, units='0', cost='0'), key='closed')
    assert read() == ['021707']

    from tests.account_fixtures import commit_body, post, preview
    from tests.database.test_account_atomicity import archive_input
    cleared = base_candidate(code='159547', dca=False)
    cleared['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    empty, _ = accept(strategy_browser, cleared, key='empty')
    identity, value, bases = archive_input(empty)
    route = f'/api/v1/holdings/{identity}/archive/'
    binding = preview(strategy_browser, value, bases, route=route + 'preview/').json()['data']
    assert post(strategy_browser, route + 'commit/', commit_body(binding), 'archive').status_code == 201
    assert read() == ['021707']

    def capture(pk, accounts, day, at):
        assert pk == owner and len(accounts) == 4 and at == AT
        def effect(code, module='equity', units=1, manual=False, ref=True):
            return dict(module=module, fund_code=code, manual_holding=manual,
                        units_micro=units, confirmed_ref=ref)
        return dict(funds=dict(confirmed=effect('007721'), pending=effect('000002', units=0),
                               foreign=dict(effect('000007'), currency='USD'),
                               simulation=effect('000003', ref=None), bound=effect('016453', manual=True),
                               gold=effect('000004', 'gold'), bond=effect('000005', 'bond'),
                               cash=effect('000006', 'cash'), invalid=effect('SYNTH')))
    monkeypatch.setattr('pam.accounts.dca_effects.capture_effects', capture)
    assert read() == ['007721', '021707']


@pytest.mark.parametrize('owners', [(True,), (0,), [-1], ('1',)])
def test_invalid_owners(owners):
    with pytest.raises(ValueError):
        scope.held_equity_share_codes(owner_ids=owners, at=AT)


def test_pending_one_hop(monkeypatch):
    monkeypatch.setattr(scope, 'held_equity_share_codes', lambda **kw: ['016453', '021707'])
    assert scope.pending_portfolio_codes(owner_ids=(1,), at=AT,
        parents={'016453': '016452'}, targets={'021707': '159525', '159525': '000001'},
        is_current=lambda c, at: c == '021707' and at == AT) == ['016452', '016453', '159525']


@pytest.mark.parametrize('attached', [False, True])
def test_dca_as_of_confirmation_and_reversal(strategy_owner, strategy_browser, attached):
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision
    from tests.cash_fixtures import candidate as cash_candidate

    plan = base_candidate(code='021707')
    if attached:
        plan['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    else:
        plan['changes'] = []
        change = plan['dca_changes'][0]
        del change['holding_id']
        change.update(plan_id=str(uuid4()), fund_code='021707')
    accept(strategy_browser, plan, key='plan')
    cash, _ = accept(strategy_browser, cash_candidate(amount='100'), key='cash')
    revision = DCAPlanRevision.objects.get()
    DCADeductionRecord.objects.create(plan=revision.plan, plan_revision=revision,
        cash_position_id=cash['cash_positions'][0]['position_id'], amount_minor=5025,
        deduction_date=AT.date(), status='REVERSED', confirmed_at=AT, confirmed_units_micro=100,
        reversed_at=AT + timedelta(hours=1), created_at=AT - timedelta(hours=1))

    def read(delta):
        return scope.held_equity_share_codes(owner_ids=(strategy_owner.pk,), at=AT + timedelta(minutes=delta))
    assert read(-1) == []
    assert read(0) == ['021707']
    assert read(60) == []
