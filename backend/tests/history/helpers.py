"""Synthetic historical facts; confirmation timestamps deliberately follow cutoff."""
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest

from tests.collector.test_retention_foundation import env

END = date(2026, 10, 31)
CONFIRMED = datetime(2026, 11, 3, 4, tzinfo=timezone.utc)
CAPTURED = datetime(2026, 11, 5, 16, tzinfo=timezone.utc)


@pytest.fixture(scope='session')
def market_template(tmp_path_factory, django_db_blocker):
    """Only the scratch DB seed clock is fixed; production seed remains untouched."""
    import importlib
    from django.core.management import call_command
    from django.db import connection, connections
    class SeedTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 1, tzinfo=timezone.utc)
    original = connection.settings_dict['NAME']
    path = tmp_path_factory.mktemp('wu022-template') / 'main.scratch.sqlite3'
    connection.close()
    connection.settings_dict['NAME'] = str(path)
    with django_db_blocker.unblock(), pytest.MonkeyPatch.context() as patch:
        patch.setattr(importlib.import_module('pam.strategy.migrations.0002_product_baseline_seed'), 'datetime', SeedTime)
        try:
            call_command('migrate', verbosity=0, interactive=False)
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = original
    return path


def confirmations(e, *, day=END, when=CONFIRMED, modules=('bond', 'cash', 'equity', 'gold')):
    from pam.accounts.models import AccountConfirmation
    from pam.core.transactions import bump_generation, run_short_write
    def write():
        return [AccountConfirmation.objects.create(owner=e['owner'], module=module,
            period=day.strftime('%Y-%m'), as_of_date=day, confirmed_at=when, source_kind='USER_MANUAL',
            content_hash='1'*64, preview_id=uuid4(), idempotency_key=str(uuid4()), request_hash='2'*64,
            published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1') for module in modules]
    return run_short_write(write)


@pytest.fixture
def history_env(env):
    from django.contrib.auth import get_user_model
    from pam.strategy.models import StrategyVersion
    from pam.calculation.inputs import register_owners
    e = dict(env, owner=get_user_model().objects.create(username='wu022-synthetic-owner'),
        strategy=StrategyVersion.objects.get(source='INITIAL'))
    register_owners(e['owners'])
    e['confirmations'] = confirmations(e)
    return e


def cash(e, confirmation=None, previous=None, amount=100000):
    from pam.accounts.models import CashPosition, CashPositionRevision
    from pam.core.transactions import run_short_write
    confirmation = confirmation or next(c for c in e['confirmations'] if c.module == 'cash')
    def write():
        position = previous.position if previous else CashPosition.objects.create(owner=e['owner'], cash_kind='PENDING_ALLOCATION')
        return CashPositionRevision.objects.create(position=position, confirmation=confirmation,
            logical_entity_type='cash_position', logical_entity_id=position.pk, previous_revision=previous,
            created_at=confirmation.confirmed_at, as_of_date=confirmation.as_of_date, source_timezone='Asia/Shanghai',
            amount_minor=amount, currency='CNY', cash_kind='PENDING_ALLOCATION', intended_asset_class='bond', operation='REVISE' if previous else 'CREATE')
    return run_short_write(write)


def historical_run(e, **changes):
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate, publish
    from pam.calculation.models import ValuationRun
    args = dict(owner_id=e['owner'].pk, strategy_version_id=e['strategy'].pk, valuation_date=END,
        valuation_at=CONFIRMED, data_status='MISSING', owners=e['owners'])
    capture = capture_inputs(**(args | changes))
    with pytest.MonkeyPatch.context() as patch:
        created_at = ValuationRun._meta.get_field('created_at')
        patch.setattr(created_at, '_get_default', lambda: capture.valuation_at)
        result = publish(calculate(capture), owners=e['owners'])
    return ValuationRun.objects.get(pk=result.run_id)


def snapshot(e, **changes):
    from pam.history.snapshots import capture_snapshot
    return capture_snapshot(**(dict(owner_id=e['owner'].pk, period='2026-10', owners=e['owners'], clock=lambda: CAPTURED) | changes))
