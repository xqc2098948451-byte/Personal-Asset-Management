"""Pure reconciliation over a single statement scope, preserving source order."""
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from .contracts import CUSTODY, Dividend, Transaction, _rows, exact_sum, validate_decimal_string


def _match_leg(start, candidates, rows, days, gap, partners):
    """Find the shortest augmenting path, preferring a free incoming leg over reassignment."""
    queue = deque([start])
    via = {}
    while queue:
        outgoing = queue.popleft()
        for incoming in candidates:
            distance = (days[incoming] - days[outgoing]).days
            if distance > gap:
                break
            if distance < 0 or incoming in via or rows[incoming].sales_agency == rows[outgoing].sales_agency:
                continue
            via[incoming] = outgoing
            if incoming in partners:
                queue.append(partners[incoming])
                continue
            # Walk the alternating path back to the previously unmatched start.
            while incoming is not None:
                outgoing = via[incoming]
                previous = partners.get(outgoing)
                partners[outgoing] = incoming
                partners[incoming] = outgoing
                incoming = previous
            return


def pair_custody_transfers(transactions, max_day_gap=3) -> tuple[Transaction, ...]:
    """Maximum one-to-one pairing. Search in confirmation-date and source-row order."""
    if type(max_day_gap) is not int or max_day_gap < 0:
        raise ValueError('INVALID_DAY_GAP')
    rows = list(_rows(Transaction, transactions))
    days = {}
    incoming = defaultdict(list)
    outgoing = []
    for i in sorted(range(len(rows)), key=lambda i: rows[i].confirmation_date):
        row = rows[i]
        if row.tx_type not in CUSTODY:
            continue
        rows[i] = replace(row, pairing_status='PENDING_PAIRING', pair_id=None)
        if row.confirm_status != 'CONFIRMED' or not Decimal(row.confirmed_shares):
            continue
        key = (row.normalized_fund_key, Decimal(row.confirmed_shares))
        days[i] = date.fromisoformat(row.confirmation_date)
        if row.tx_type == 'CUSTODY_TRANSFER_IN':
            incoming[key].append(i)
        else:
            outgoing.append((key, i))

    partners = {}
    for key, i in outgoing:
        _match_leg(i, incoming[key], rows, days, max_day_gap, partners)
    for _, i in outgoing:
        if i in partners:
            for index in (i, partners[i]):
                rows[index] = replace(rows[index], pairing_status='PAIRED', pair_id=i + 1)
    return tuple(rows)


def _distribution_key(row):
    return (row.normalized_fund_key, row.confirmation_date, Decimal(row.confirmed_shares), row.sales_agency)


def deduplicate_dividends_and_txs(transactions, dividends) -> tuple[tuple[Transaction, ...], tuple[Dividend, ...]]:
    """Keep the transaction as evidence. Each confirmed reinvestment covers one dividend row."""
    trades = _rows(Transaction, transactions)
    available = Counter(_distribution_key(row) for row in trades
                        if row.tx_type == 'DIVIDEND_REINVEST' and row.confirm_status == 'CONFIRMED')
    remaining = []
    for row in _rows(Dividend, dividends):
        key = _distribution_key(row)
        if row.mode == 'REINVEST' and row.confirm_status == 'CONFIRMED' and available[key]:
            available[key] -= 1
        else:
            remaining.append(row)
    return trades, tuple(remaining)


@dataclass(frozen=True, slots=True)
class BridgeResult:
    expected_closing: Decimal
    delta: Decimal
    status: str


def _number(value, *, signed=False):
    if type(value) is int:
        value = Decimal(value)
    if type(value) is not Decimal:
        value = validate_decimal_string(value)
    if not value.is_finite() or (not signed and value < 0):
        raise ValueError('INVALID_BRIDGE_VALUE')
    return value


def _bridge(components, closing):
    expected = exact_sum(components)
    delta = exact_sum((closing, expected.copy_negate()))
    return BridgeResult(expected, delta, 'MISMATCH' if delta else 'BALANCED')


def compute_period_share_bridge(opening_shares, transactions, dividends, closing_shares) -> BridgeResult:
    """One fund across agencies. Pending pairing does not erase a confirmed change in shares."""
    trades, distributions = deduplicate_dividends_and_txs(transactions, dividends)
    if len({row.normalized_fund_key for row in (*trades, *distributions)}) > 1:
        raise ValueError('MIXED_FUNDS')
    components = [_number(opening_shares)]
    for row in trades:
        if row.confirm_status != 'CONFIRMED':
            continue
        shares = Decimal(row.confirmed_shares)
        if row.tx_type in ('PURCHASE', 'DCA_PURCHASE', 'CUSTODY_TRANSFER_IN', 'DIVIDEND_REINVEST'):
            components.append(shares)
        elif row.tx_type in ('REDEMPTION', 'CUSTODY_TRANSFER_OUT'):
            components.append(shares.copy_negate())
    components.extend(Decimal(row.confirmed_shares) for row in distributions
                      if row.confirm_status == 'CONFIRMED' and row.mode == 'REINVEST')
    return _bridge(components, _number(closing_shares))


def verify_wealth_bridge_identity(opening_net_worth, closing_net_worth, net_external_inflow,
                                  principal_repaid, interest_paid, verified_investment_pl,
                                  closing_debt_change) -> BridgeResult:
    """Debt change is closing minus opening. External inflow excludes debt service."""
    return _bridge((
        _number(opening_net_worth, signed=True), _number(net_external_inflow, signed=True),
        _number(principal_repaid).copy_negate(), _number(interest_paid).copy_negate(),
        _number(verified_investment_pl, signed=True), _number(closing_debt_change, signed=True).copy_negate(),
    ), _number(closing_net_worth, signed=True))
