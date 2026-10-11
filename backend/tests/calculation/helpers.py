"""Synthetic identities and dates; no personal account facts."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pam.core.references import EntityRef, RevisionRef, SourceRef

D = Decimal
DAY = date(2026, 1, 10)


def ref(kind, number):
    cls = RevisionRef if kind.endswith("_revision") else SourceRef if kind.endswith("_source") else EntityRef
    return cls(kind, UUID(int=number), 1)


STRATEGY = ref("strategy_version", 1)
ACCOUNT = ref("holding_revision", 2)
CASH = ref("cash_position_revision", 3)
NAV = ref("nav_observation", 4)
FX = ref("fx_observation", 5)
SOURCE = ref("market_source", 6)
SERIES = ref("nav_series", 7)


def context(**changes):
    from pam.calculation.context import CalculationContext, TechnicalConventions
    values = dict(strategy_version_ref=STRATEGY, account_revision_refs=(ACCOUNT, CASH),
                  market_observation_refs=(NAV, FX, SERIES), conventions=TechnicalConventions(),
                  valuation_date=DAY, valuation_at=None,
                  calculator_name="pam_simple_calculations", calculator_version="wu-008.v1")
    return CalculationContext(**(values | changes))
