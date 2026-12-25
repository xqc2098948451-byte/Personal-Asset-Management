"""WU024 synthetic disk publications; no personal DB or live source calls."""
from time import time

import pytest
from django.test import Client

from tests.collector.test_retention_foundation import env, market_template, add, NOW
from tests.collector.test_retention_foundation import market_template as strategy_template
from tests.calculation.test_publication import publication_env, calculate_publish


@pytest.fixture
def asset_env(publication_env, settings, monkeypatch):
    import socket
    from pam.core.transactions import run_short_write, bump_generation
    from pam.accounts.models import (FundInstrument, Holding, HoldingRevision, BondInstrument,
        BondHolding, BondHoldingRevision, CashPosition, CashPositionRevision, AccountConfirmation,
        DCAPlan, DCAPlanRevision)
    from tests.assessment_fixtures import fund

    def forbidden(*args, **kwargs):
        raise AssertionError('No network in asset read tests')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    settings.ALLOWED_HOSTS = ['testserver', 'localhost']
    e = publication_env
    e['owner'].username = 'owner'
    e['owner'].save(update_fields=['username'])
    equity = fund(e)

    def seed():
        confirmations = {r.module: r for r in AccountConfirmation.objects.filter(owner=e['owner'])}
        holding = Holding.objects.create(owner=e['owner'], module='gold', bucket=None,
            fund=FundInstrument.objects.create(fund_code='GOLD-HELD'))
        gold = HoldingRevision.objects.create(holding=holding, confirmation=confirmations['gold'],
            logical_entity_type='holding', logical_entity_id=holding.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', units_scaled=1000000, total_cost_minor=200,
            pending_kind='NONE', conflict_status='CLEAR', operation='CREATE')
        bond = BondHolding.objects.create(owner=e['owner'],
            instrument=BondInstrument.objects.create(bond_code='999000'))
        bond_revision = BondHoldingRevision.objects.create(holding=bond, confirmation=confirmations['bond'],
            logical_entity_type='bond_holding', logical_entity_id=bond.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', face_amount_minor=100000, total_cost_minor=99000,
            quantity_basis='DIRECT_FACE_AMOUNT', operation='CREATE')
        position = CashPosition.objects.create(owner=e['owner'], cash_kind='EMERGENCY')
        CashPositionRevision.objects.create(position=position, confirmation=confirmations['cash'],
            logical_entity_type='cash_position', logical_entity_id=position.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', amount_minor=300000, currency='CNY', cash_kind='EMERGENCY', operation='CREATE')
        plan = DCAPlan.objects.create(holding=equity.holding, owner=e['owner'],
            module='equity', fund=equity.holding.fund)
        DCAPlanRevision.objects.create(plan=plan, confirmation=confirmations['equity'],
            logical_entity_type='dca_plan', logical_entity_id=plan.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', amount_minor=5025, frequency_kind='MONTHLY',
            active=True, effective_date=NOW.date())
        bump_generation()
        return gold, bond_revision
    gold, bond = run_short_write(seed)
    nav = add(e, NOW.date(), '10')
    return dict(e, equity=equity, gold=gold, bond=bond, nav=nav)


@pytest.fixture
def asset_publication(asset_env):
    capture, calculated, result = calculate_publish(asset_env, observation_ids=(asset_env['nav'].pk,))
    return dict(asset_env, capture=capture, calculated=calculated, result=result)


@pytest.fixture
def asset_browser(asset_env):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(asset_env['owner'])
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    browser.get('/auth/csrf/')
    return browser
