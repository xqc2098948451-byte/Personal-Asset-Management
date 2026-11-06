"""Retired writes stay separate from immutable historical reads."""
import pytest
from tests.strategy_fixtures import candidate
from pam.strategy.errors import StrategyError
from pam.strategy.schema import normalize_candidate
from pam.strategy.service import _candidate


def test_retired_mode_is_readable_but_not_accepted_for_preview_or_create():
    value = candidate()
    value['parameters']['bond.ytm.mode']['value'] = 'MARKET_MEDIAN'
    before = normalize_candidate(value)
    with pytest.raises(StrategyError) as error:
        _candidate(value)
    assert error.value.code == 'YTM_MODE_RETIRED'
    assert normalize_candidate(value) == before


def test_retired_reference_cannot_be_filled_in_a_new_candidate():
    value = candidate()
    value['parameters']['bond.ytm.reference.currency']['value'] = 'CNY'
    with pytest.raises(StrategyError) as error:
        _candidate(value)
    assert error.value.code == 'YTM_REFERENCE_RETIRED'


@pytest.mark.parametrize('mode', [None, 'DISABLED', 'WEIGHTED_BENCHMARK', 'FIXED_RANGE'])
def test_supported_modes_remain_available_without_legacy_fields(mode):
    value = candidate()
    value['parameters']['bond.ytm.mode']['value'] = mode
    if mode == 'FIXED_RANGE':
        value['parameters']['bond.ytm.lower']['value'] = '0.01'
        value['parameters']['bond.ytm.upper']['value'] = '0.03'
    assert _candidate(value)['parameters']['bond.ytm.mode']['value'] == mode
