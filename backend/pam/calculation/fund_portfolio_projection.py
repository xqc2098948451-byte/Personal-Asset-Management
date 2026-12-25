"""Point-in-time projection of verified public holdings. No ORM or retrieval."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from itertools import combinations

from pam.market.fund_index_identity import resolve_fund_index
from pam.market.fund_portfolio_parsers import clean_security_name

from .context import arithmetic
from .fund_overlap import CST, Review, fraction, group, normalize_zero, security


def _day(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if isinstance(value, datetime):
        return (value.astimezone(CST) if value.tzinfo else value).date()
    return value


def select_disclosure(rows, valuation_date, *, report_end_date=None):
    eligible = [r for r in rows if
                _day(r['report_end_date']) <= _day(r['published_at']) <= valuation_date
                and (report_end_date is None or _day(r['report_end_date']) == report_end_date)]
    superseded = {(r['parent_code'], r['report_end_date'], r['report_type'], r['payload']['supersedes_id'])
                  for r in eligible if r['payload'].get('supersedes_id')}
    return max(eligible, default=None, key=lambda r: (
        _day(r['report_end_date']), r['report_type'] == 'FB010',
        (r['parent_code'], r['report_end_date'], r['report_type'], str(r.get('id'))) not in superseded,
        r['observed_at'], str(r.get('id'))))


def _stocks(row):
    stocks = {}
    if row:
        for item in row['payload']['holdings']:
            if item['instrument_kind'] == 'EQUITY':
                key = security(item)
                if key in stocks:
                    raise Review('DUPLICATE_SECURITY')
                name = str(item.get('security_name') or item.get('name') or '')
                stocks[key] = (fraction(item['weight_of_nav']), clean_security_name(name))
    return stocks


def _evidence(row):
    if row:
        return dict(parent_code=row['parent_code'], report_type=row['report_type'],
                    report_end_date=row['report_end_date'], published_at=row['published_at'],
                    document_id=row.get('document_id'), evidence_hash=row['payload']['body_sha256'],
                    payload_hash=row['payload_hash'])


def project_share(code, disclosures, valuation_date, parents):
    """parents maps share codes to candidate parent codes from verified bindings."""
    candidates = (r for parent in parents.get(code, (code,)) for r in disclosures.get(parent, ())
                  if r['parent_code'] == parent and code in r['payload']['share_codes'])
    root = select_disclosure(candidates, valuation_date)
    detail = dict(fund_code=code, share_code=code, parent_code=None, target_etf_code=None,
                  disclosure=_evidence(root), target_disclosure=None, fund_holdings=[],
                  coverage_kind='DISCLOSURES_MISSING', disclosed_coverage=Decimal(0),
                  unknown_weight=Decimal(1), holdings=[])
    if not root:
        return detail
    payload = root['payload']
    target = payload.get('target_etf')
    child = None
    t = Decimal(0)
    detail.update(parent_code=root['parent_code'], coverage_kind='DIRECT',
                  fund_holdings=[i for i in payload['holdings'] if i['instrument_kind'] == 'FUND'])
    if bool(target) != bool(root.get('target_etf_code')):
        raise Review('INVALID_TARGET_BINDING')
    if target:
        etf = root['target_etf_code']
        if (target not in detail['fund_holdings'] or security(target) != ('CN', etf)
                or etf in payload['share_codes']):
            raise Review('INVALID_TARGET_BINDING')
        t = fraction(target['weight_of_nav'])
        child = select_disclosure((r for r in disclosures.get(etf, ()) if r['parent_code'] == etf
                                   and etf in r['payload']['share_codes']
                                   and r['report_type'] == root['report_type']),
                                  valuation_date, report_end_date=_day(root['report_end_date']))
        if child and (child.get('target_etf_code') or child['payload'].get('target_etf')):
            child = None  # No recursive feeders.
        detail.update(target_etf_code=etf, target_disclosure=_evidence(child),
                      coverage_kind='ETF_FEEDER' if child else 'TARGET_UNAVAILABLE')
    direct, indirect = _stocks(root), _stocks(child)
    with arithmetic():
        if sum((w for w, _ in indirect.values()), Decimal(0)) > 1 or sum((w for w, _ in direct.values()), Decimal(0)) + t > 1:
            raise Review('COVERAGE_CONFLICT')
        for key in sorted(direct.keys() | indirect.keys()):
            d, d_name = direct.get(key, (Decimal(0), ''))
            e, e_name = indirect.get(key, (Decimal(0), ''))
            detail['holdings'].append(dict(market=key[0], security_id=key[1],
                                           security_name=d_name or e_name,
                                           direct_weight=d, target_weight=t, target_equity_weight=e,
                                           weight_of_nav=normalize_zero(d + t * e)))
        known = sum((h['weight_of_nav'] for h in detail['holdings']), Decimal(0))
        detail.update(disclosed_coverage=known, unknown_weight=normalize_zero(1-known))
    return detail


def _index_view(rows, pairs, denominator):
    members = defaultdict(list)
    by_code = {}
    ungrouped = []
    for fund, amount in rows:
        identity = fund.get('index_identity') or {}
        index = identity.get('index_id')
        code = fund['share_code']
        if identity.get('verification_status') != 'VERIFIED' or not isinstance(index, str) or not index:
            ungrouped.append(dict(share_code=code, parent_code=fund['parent_code'], **identity))
            continue
        members[index].append((fund, Decimal(amount)))
        by_code[code] = index

    bounds = defaultdict(list)
    for pair in pairs:
        a, b = by_code.get(pair['fund_a']), by_code.get(pair['fund_b'])
        if a and b and a != b:
            bounds[tuple(sorted((a, b)))].append(pair['overlap_lower_bound'])

    groups, exposures = [], {}
    for index in sorted(members):
        rows_in_group = members[index]
        # Every valued member contributes to the denominator, even without a report.
        value = sum((amount for _, amount in rows_in_group), Decimal(0))
        amounts = defaultdict(Decimal)
        for fund, amount in rows_in_group:
            for item in fund['holdings']:
                exposure = amount * item['weight_of_nav']
                if exposure:
                    amounts[security(item)] += exposure
        coverage = normalize_zero(sum(amounts.values(), Decimal(0)) / value) if value else Decimal(0)
        weights = {key: normalize_zero(amount / value) for key, amount in amounts.items()}
        if value:
            exposures[index] = (amounts, weights)
        groups.append(dict(index_id=index, index_name=rows_in_group[0][0]['index_identity']['index_name'],
                           member_codes=[fund['share_code'] for fund, _ in rows_in_group],
                           market_value_minor=value, portfolio_weight=normalize_zero(value / denominator),
                           disclosed_coverage=coverage, unknown_weight=normalize_zero(Decimal(1) - coverage),
                           holdings=[dict(market=k[0], security_id=k[1], weight_of_nav=weights[k])
                                     for k in sorted(weights)]))

    index_pairs = []
    for a, b in combinations(exposures, 2):
        left, left_weights = exposures[a]
        right, right_weights = exposures[b]
        common = sorted(left.keys() & right.keys())
        stats = bounds[a, b]
        # Use original exposure amounts for I to avoid rounding V * (amount / V).
        if not left or not right:
            overlap = None
            portfolio_common = None
        else:
            shared = sum((min(left[k], right[k]) for k in common), Decimal(0))
            overlap = sum((min(left_weights[k], right_weights[k]) for k in common), Decimal(0))
            portfolio_common = normalize_zero(shared / denominator)
        index_pairs.append(dict(index_a=a, index_b=b, overlap_lower_bound=overlap,
                                portfolio_common_exposure_lower_bound=portfolio_common,
                                common_securities=[dict(market=k[0], security_id=k[1]) for k in common],
                                member_pair_count=len(stats), member_pair_min=min(stats, default=None),
                                member_pair_max=max(stats, default=None)))
    return dict(index_groups=groups, index_pairs=index_pairs, ungrouped_funds=ungrouped)


def _issuer_groups(look_through):
    weights = {security(item): item['portfolio_weight'] for item in look_through}
    groups = []
    for identity, name, symbols in (
        ('alphabet', 'Alphabet (GOOGL/GOOG)', ('GOOGL', 'GOOG')),
        ('berkshire_hathaway', 'Berkshire Hathaway', ('BRK.A', 'BRK.B')),
    ):
        classes = [symbol for symbol in symbols if ('US', symbol) in weights]
        if len(classes) >= 2:
            groups.append(dict(issuer_id=identity, issuer_name=name, share_classes=classes,
                               portfolio_weight=sum(weights['US', symbol] for symbol in classes)))
    return groups


def _aggregate(rows, denominator):
    result = group(rows, (), denominator=denominator)
    parents = {}
    contributions = defaultdict(list)
    for summary, (fund, amount) in zip(result['funds'], rows):
        summary.update(fund)
        parents[fund['fund_code']] = fund['parent_code']
        for item in fund['holdings']:
            contributions[security(item)].append(dict(
                item, share_code=fund['share_code'], parent_code=fund['parent_code'],
                holding_id=fund.get('holding_id'), ref_id=fund.get('ref_id'),
                target_etf_code=fund['target_etf_code'], evidence_hash=fund['disclosure']['evidence_hash'],
                target_evidence_hash=(fund['target_disclosure'] or {}).get('evidence_hash'),
                market_value_minor=amount, portfolio_weight=normalize_zero(amount * item['weight_of_nav'] / denominator)))
    for item in result['look_through']:
        contribs = contributions[security(item)]
        item['contributions'] = contribs
        sec_name = next((c['security_name'] for c in contribs if c.get('security_name')), '')
        if sec_name:
            item['security_name'] = clean_security_name(sec_name)
    result['issuer_groups'] = _issuer_groups(result['look_through'])
    for pair in result['pairs']:
        pair['same_parent'] = parents[pair['fund_a']] == parents[pair['fund_b']]
    result.update(_index_view(rows, result['pairs'], denominator))
    return result


def project_portfolio(positions, disclosures, valuation_date, *, parents=None):
    """Use only stored, single-layer projected weights. Client JSON uses calculate_overlap."""
    details = project_details((p['share_code'] for p in positions), disclosures, valuation_date, parents or {})
    return aggregate_positions(positions, details)


def project_details(codes, disclosures, valuation_date, parents):
    details = {}
    for code in codes:
        detail = project_share(code, disclosures, valuation_date, parents)
        detail['index_identity'] = resolve_fund_index(code, detail['parent_code'])
        details[code] = detail
    return details


def aggregate_positions(positions, details):
    """Aggregate project_share results, sharing the same selection with the coverage view."""
    with arithmetic() as context:
        context.prec = 100
        actual, proxy = [], []
        seen = set()
        total = Decimal(0)
        for position in positions:
            code = position['share_code']
            amount = position['market_value_minor']
            if code in seen or type(amount) not in (Decimal, int) or not 0 <= amount < 10**24:
                raise Review('INVALID_POSITION')
            seen.add(code)
            fund = dict(position, **details[code])
            (proxy if position.get('is_proxy') else actual).append((fund, amount))
            total += amount
        if not total:
            raise Review('WEIGHT_DENOMINATOR_UNKNOWN')
        result = _aggregate(actual, total)
        result.update(denominator_minor=total, proxy=_aggregate(proxy, total) if proxy else None)
        if not result['disclosed_coverage']:
            result['status'] = 'DISCLOSURES_MISSING'
        elif proxy or result['unknown_weight'] or any(not f['disclosed_coverage'] for f, _ in actual):
            result['status'] = 'PARTIAL'
        else:
            result['status'] = 'READY'
        return result
