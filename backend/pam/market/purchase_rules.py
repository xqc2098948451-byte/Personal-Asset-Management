"""Pure same-day CNY purchase rules shared by capture replay and execution."""
from decimal import Decimal

from .fund_disclosures import select_constraint_events

DIRECT = 'MANAGER_OWN_DIRECT'


def purchase_channel(terms):
    return DIRECT if (terms or {}).get('channel') == DIRECT else 'OTHER'


def spent_minor(spent, codes, scope):
    channels = (scope,) if scope in (DIRECT, 'OTHER') else (DIRECT, 'OTHER')
    return sum(spent.get(channel, {}).get(code, 0) for channel in channels for code in set(codes))


def resolve_purchase(code, channel, day, events, notices, spent, *, amount_minor=0, allow_untracked=False):
    notices = [n for n in notices if n.get('channel', 'ALL') in ('ALL', 'ALL_CHANNELS', channel)
               and n.get('operation', 'DCA') == 'DCA' and n.get('share_code', code) == code]
    events = [e for e in events if e.get('scope') != 'SUBSCRIPTION_ONLY']
    fact = select_constraint_events(events, code=code, currency='CNY', on_date=day, channel=channel)
    if fact.get('notes', {}).get('dca_status') == 'SUSPENDED':
        fact = dict(fact, status='SUSPENDED', limit=None, limit_unit=None)
    suspended = fact['status'] == 'SUSPENDED' or any(n['effect'] == 'SUSPENDED' for n in notices)
    conflict = fact.get('reason') == 'CONFLICTING_DISCLOSURES' or any(n['effect'] == 'CONFLICT' for n in notices)
    limits = [(n['limit'], n.get('inclusive'), n.get('aggregation_codes') or [code], n.get('channel', 'ALL'))
              for n in notices if n['effect'] == 'LIMITED']
    codes = sorted(set(fact.get('aggregation_codes') or [code]) | {code})
    if fact['status'] == 'LIMITED':
        if fact.get('limit_unit', 'CURRENCY_AMOUNT') != 'CURRENCY_AMOUNT':
            conflict = True
        else:
            limits.append((fact.get('limit'), fact.get('threshold_inclusive'), codes, fact.get('channel')))
    boundaries = []
    for value, inclusive, members, scope in limits:
        try:
            limit = Decimal(value)
            if not limit.is_finite() or not 0 < limit < Decimal('1e15'):
                conflict = True
                continue
            exact = limit * 100
            cap = int(exact)
        except (ArithmeticError, TypeError, ValueError, OverflowError):
            conflict = True
            continue
        if inclusive is False and exact == cap:
            cap -= 1
        used = spent_minor(spent, members, scope)
        boundaries.append(dict(codes=members, channel=scope, cap_minor=cap, spent_minor=used,
                               remaining_minor=max(0, cap - used)))
    reason = ''
    if suspended:
        reason = 'DCA_PURCHASE_SUSPENDED'
    elif any(amount_minor > item['remaining_minor'] for item in boundaries):
        reason = 'DCA_PURCHASE_LIMIT_EXCEEDED'
    elif conflict or any(n['effect'] == 'UNKNOWN' for n in notices):
        reason = 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    elif fact['status'] == 'UNKNOWN' and (
            fact.get('reason') != 'NO_KNOWN_EFFECTIVE_CONSTRAINT' or events
            or not allow_untracked and not any(n['effect'] in ('OPEN', 'LIMITED') for n in notices)):
        reason = 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    return dict(fact=fact, channel=channel, boundaries=boundaries, reason=reason,
                codes=sorted(set(codes).union(*(b['codes'] for b in boundaries))))
