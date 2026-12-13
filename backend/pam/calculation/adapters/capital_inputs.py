"""Translate strategy policy and captured FMSA observations for capital calculations."""
from datetime import date
from decimal import Decimal


def drawdown_policy(lower, upper):
    from pam.strategy.presets import DRAWDOWN_THRESHOLDS, equity_tier

    tier = equity_tier(lower, upper)
    return tier, DRAWDOWN_THRESHOLDS[tier]


def us_equity_cap():
    from pam.strategy.presets import US_EQUITY_CAP

    return US_EQUITY_CAP


def clean_fmsa(snapshot, evaluation_day, at):
    from pam.market.fmsa_sync import signal_dates
    signals = {}
    for key, item in snapshot.signals.items():
        if not isinstance(item, dict) or item.get('available') is False:
            continue
        try:
            day = date.fromisoformat(item.get('data_date', item.get('date')))
            if day > evaluation_day:
                continue
            dates = signal_dates(key, day, snapshot.fetched_at, at)
            loss = Decimal(str(item.get('drawdown')))
        except (ArithmeticError, KeyError, TypeError, ValueError):
            continue
        if loss.is_finite() and -1 <= loss <= 0 and loss.as_tuple().exponent >= -250:
            signals[key] = dict(date=day.isoformat(), drawdown=format(loss, 'f'), **dates)
    valuation = {k: str(v) if isinstance(v, float) else v for k, v in snapshot.valuation.items()
                 if type(v) in (int, float, str)}
    return dict(fetched_at=snapshot.fetched_at.isoformat(), signals=signals, valuation=valuation)
