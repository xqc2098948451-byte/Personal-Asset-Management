"""Explicit nonproduction omission of unavailable per-fund NAV deadlines.

This is not a disclosure calendar or source-admission assertion. Real observation
dates and missing/future/conflicting input checks remain the caller's concern.
"""

NOT_ASSESSED = 'nav-disclosure-not-assessed-v1'
REASON = 'NAV_DISCLOSURE_NOT_ASSESSED'


def active():
    """Only the sealed nonproduction CNY launcher enables the display policy."""
    from . import fund_live_scope
    return fund_live_scope._sealed is not None
