"""Lower bounds from disclosed NAV fractions. No inference from product names."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import combinations

from .context import arithmetic

CST = timezone(timedelta(hours=8))


class Review(ValueError):
    pass


def normalize_zero(value):
    return Decimal(0) if value == 0 else value


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise Review('IDENTIFIER_MISSING')
    return value.strip().upper()


def security(item):
    return identifier(item.get('market')), identifier(item.get('security_id'))


def fraction(value, *, places=24):
    if type(value) not in (int, str, float, Decimal) or len(str(value)) > 64:
        raise Review('INVALID_WEIGHT')
    number = Decimal(str(value))
    if not number.is_finite() or not 0 <= number <= 1 or number.as_tuple().exponent < -places:
        raise Review('INVALID_WEIGHT')
    return normalize_zero(number)


def weights(items):
    if all('portfolio_weight' in i and 'market_value_minor' not in i for i in items):
        result = [fraction(i['portfolio_weight']) for i in items]
        if not 0 < sum(result) <= 1:
            raise Review('INVALID_PORTFOLIO_TOTAL')
        return result
    if all('market_value_minor' in i and 'portfolio_weight' not in i for i in items):
        values = [i['market_value_minor'] for i in items]
        if all(type(v) is int and 0 <= v < 10**24 for v in values) and sum(values):
            return [normalize_zero(Decimal(v) / sum(values)) for v in values]
    raise Review('WEIGHT_DENOMINATOR_UNKNOWN')


def check_parents(funds):
    parents = {}
    for fund in funds:
        code = identifier(fund.get('fund_code'))
        if code in parents:
            raise Review('CONFLICTING_REVISIONS')
        parent = fund.get('parent_fund_code')
        parents[code] = identifier(parent) if parent is not None else None
    for code in parents:
        seen = set()
        while code:
            if code in seen:
                raise Review('FOF_CYCLE')
            seen.add(code)
            code = parents.get(code)
    if any(parents.values()):
        # No parent NAV link/denominator is specified by this input contract.
        raise Review('FOF_ALLOCATION_UNVERIFIED')


def group(rows, direct, *, denominator=None):
    # Two validated 24-place fractions may produce 48 places in a projection.
    places = 48 if denominator is not None else 24
    exposure = defaultdict(Decimal)
    maps = {}
    coverage = []
    for fund, weight in rows:
        code = identifier(fund['fund_code'])
        positions = {}
        for item in fund['holdings']:
            key = security(item)
            if key in positions:
                raise Review('DUPLICATE_SECURITY')
            positions[key] = fraction(item.get('weight_of_nav'), places=places)
            exposure[key] += weight * positions[key]
        known = sum(positions.values(), Decimal(0))
        if fraction(fund.get('disclosed_coverage_ratio', known), places=places) != known:
            raise Review('COVERAGE_CONFLICT')
        if known:
            maps[code] = positions
        coverage.append(dict(fund_code=code, disclosed_coverage=known, unknown_weight=normalize_zero(1-known)))
    seen = set()
    for item, weight in direct:
        key = security(item)
        if key in seen:
            raise Review('DUPLICATE_DIRECT_SECURITY')
        seen.add(key)
        exposure[key] += weight
    pairs = []
    for (a, left), (b, right) in combinations(maps.items(), 2):
        common = left.keys() & right.keys()
        pairs.append(dict(fund_a=a, fund_b=b,
                          overlap_lower_bound=sum((min(left[k], right[k]) for k in common), Decimal(0))))
    total = sum(exposure.values(), Decimal(0))
    if denominator is not None:
        # Stored valuations can contain fractional cents. Divide only once,
        # after summing exact amounts, even for recurring portfolio fractions.
        total = normalize_zero(total / denominator)
        exposure = {key: normalize_zero(value / denominator) for key, value in exposure.items()}
    known = normalize_zero(min(Decimal(1), total))
    return dict(pairs=pairs, funds=coverage, disclosed_coverage=known, unknown_weight=normalize_zero(1-known),
                look_through=[dict(market=k[0], security_id=k[1], portfolio_weight=normalize_zero(v))
                              for k, v in sorted(exposure.items(), key=lambda item: (-item[1], item[0]))])


def calculate_overlap(funds, direct_holdings, as_of):
    def unavailable(status, reason):
        return dict(status=status, reason=reason, pairs=[], look_through=[], disclosed_coverage=None,
                    unknown_weight=None, proxy=None)

    if not funds:
        return unavailable('DISCLOSURES_MISSING', 'UNKNOWN')
    try:
        with arithmetic():
            if len(funds) > 128:
                raise Review('TOO_MANY_FUNDS')
            for fund in funds:
                published = datetime.fromisoformat(fund['published_at'])
                if published.tzinfo:
                    published = published.astimezone(CST)
                if published.date() > as_of:
                    return unavailable('REJECTED_FUTURE_DISCLOSURE', 'PUBLISHED_AFTER_VALUATION')
                if date.fromisoformat(fund['report_end_date']) > published.date():
                    raise Review('INVALID_REPORT_PERIOD')
                if type(fund.get('is_proxy', False)) is not bool or not isinstance(fund['holdings'], list):
                    raise Review('INVALID_DISCLOSURE')
                for field in ('evidence_id', 'evidence_hash'):
                    if field in fund:
                        identifier(fund[field])
            check_parents(funds)
            parts = weights(funds + direct_holdings)
            actual, proxy = [], []
            for fund, part in zip(funds, parts):
                (proxy if fund.get('is_proxy') else actual).append((fund, part))
            result = group(actual, zip(direct_holdings, parts[len(funds):]))
            result['proxy'] = group(proxy, []) if proxy else None
            if not any(f['disclosed_coverage'] for f in result['funds']):
                status = 'DISCLOSURES_MISSING'
            elif proxy or any(not f['disclosed_coverage'] for f in result['funds']):
                status = 'PARTIAL'
            else:
                status = 'PARTIAL' if result['unknown_weight'] else 'READY'
            return dict(result, status=status)
    except Review as exc:
        return unavailable('MANUAL_REVIEW_REQUIRED', str(exc))
    except (KeyError, ValueError, TypeError, AttributeError, ArithmeticError):
        return unavailable('MANUAL_REVIEW_REQUIRED', 'INVALID_DISCLOSURE')
