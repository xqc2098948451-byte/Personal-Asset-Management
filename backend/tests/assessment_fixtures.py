"""Synthetic accepted account/strategy factories for WU021's isolated SQLite."""
from copy import deepcopy
from uuid import uuid4

from pam.core.transactions import bump_generation, run_short_write
from tests.collector.test_retention_foundation import NOW


def controlled_strategy(e, *, equity=('0.4', '0.6'), cash=('0.4', '0.6')):
    from pam.strategy.models import StrategyVersion
    from pam.strategy.schema import normalize_candidate, content_hash
    from pam.strategy.service import _write_parameters_and_goal
    from tests.strategy_fixtures import candidate
    value = candidate()
    for prefix, bounds in (('allocation.equity', equity), ('allocation.investment_cash', cash),
            ('allocation.bond', ('0', '0')), ('allocation.gold', ('0', '0')),
            ('equity.sp500', ('1', '1')), ('equity.nasdaq100', ('0', '0')),
            ('equity.china_low_vol_dividend', ('0', '0'))):
        for name, number in zip(('lower', 'upper', 'lower_tolerance', 'upper_tolerance'), (*bounds, '0', '0')):
            value['parameters'][prefix + '.' + name]['value'] = number
    normalized = normalize_candidate(value)
    def save():
        version = StrategyVersion.objects.create(parent_version=e['strategy'], schema_version=normalized['schema_version'],
            content_hash=content_hash(normalized),
            effective_at=NOW, source='USER_CHANGE', preview_id=uuid4(), idempotency_key='synthetic-' + str(uuid4()),
            request_hash='3'*64, published_generation=bump_generation(), created_by=e['owner'],
            change_summary={'kind': 'USER_CHANGE', 'changes': []})
        _write_parameters_and_goal(version, normalized)
        return version
    return run_short_write(save)


def fund(e, *, code='X', units=100000000):
    from pam.accounts.models import Holding, HoldingRevision, FundInstrument, AccountConfirmation
    def save():
        instrument = FundInstrument.objects.create(fund_code=code)
        holding = Holding.objects.create(owner=e['owner'], fund=instrument, module='equity', bucket='sp500')
        confirmation = AccountConfirmation.objects.filter(owner=e['owner'], module='equity').first()
        revision = HoldingRevision.objects.create(holding=holding, confirmation=confirmation,
            logical_entity_type='holding', logical_entity_id=holding.pk, as_of_date=NOW.date(), created_at=NOW,
            source_timezone='Asia/Shanghai', units_scaled=units, total_cost_minor=100000,
            pending_kind='NONE', conflict_status='CLEAR', operation='CREATE')
        bump_generation()
        return revision
    return run_short_write(save)


def revise_fund(e, previous, units):
    from pam.accounts.models import HoldingRevision, AccountConfirmation
    def save():
        confirmation = AccountConfirmation.objects.create(owner=e['owner'], module='equity', period='2026-10',
            as_of_date=NOW.date(), confirmed_at=NOW, source_kind='USER_MANUAL', content_hash='4'*64,
            preview_id=uuid4(), idempotency_key='rev-' + str(uuid4()), request_hash='5'*64,
            published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
        return HoldingRevision.objects.create(holding=previous.holding, confirmation=confirmation,
            previous_revision=previous, logical_entity_type='holding', logical_entity_id=previous.holding_id,
            as_of_date=NOW.date(), created_at=NOW, source_timezone='Asia/Shanghai', units_scaled=units, total_cost_minor=100000,
            pending_kind='NONE', conflict_status='CLEAR', operation='REVISE')
    return run_short_write(save)
