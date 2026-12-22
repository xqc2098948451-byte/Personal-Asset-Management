"""Finite display resource identities; history and command bases are excluded."""
from dataclasses import dataclass, field

BOND_TRIAL_CONTEXT_PATH = '/api/v1/bonds/trial/context/'


@dataclass(frozen=True)
class Spec:
    path: str
    scope: str
    max_age: int = 300
    defaults: dict = field(default_factory=dict)
    choices: dict = field(default_factory=dict)
    page_field: tuple | None = None
    mixed: str | None = None

    def normalize(self, query):
        value = {k: v for k, v in query.items() if k not in ('limit', 'offset')}
        if set(value) - set(self.choices):
            return None
        value = {**self.defaults, **value}
        if any(v not in self.choices[k] for k, v in value.items()):
            return None
        return value


_SPECS = [Spec('/api/v1/' + name + '/', 'ACCOUNT') for name in
          ('overview', 'overview/bootstrap', 'equity', 'bonds', 'gold', 'cash', 'risk', 'goals', 'finance/coverage', 'system/fund-checks')]
_SPECS += [
    Spec('/_display/account-health/', 'ACCOUNT', max_age=120),
    Spec(BOND_TRIAL_CONTEXT_PATH, 'ACCOUNT', max_age=60),
    Spec('/api/v1/holdings/', 'ACCOUNT', page_field=('data',)),
    Spec('/api/v1/market-references/', 'PUBLIC', max_age=60),
    Spec('/api/v1/calendars/', 'PUBLIC', max_age=60),
    Spec('/api/v1/bonds/market-data/', 'PUBLIC', max_age=60),
    Spec('/api/v1/equity/dividend-research/', 'PUBLIC'),
    Spec('/api/v1/system/health/', 'SYSTEM', max_age=30),
    Spec('/api/v1/system/settings/', 'SYSTEM', max_age=60),
    Spec('/api/v1/equity/fund-pool/', 'PUBLIC', max_age=120,
         choices={'bucket': ('sp500', 'nasdaq100')}, page_field=('data', 'members'), mixed='fund_pool'),
    Spec('/api/v1/bonds/quotes/', 'PUBLIC', max_age=60, page_field=('data',), mixed='quotes'),
    Spec('/api/v1/equity/fund-returns/', 'PUBLIC',
         choices={'index': ('SP500', 'NASDAQ100'), 'kind': ('quarter', 'year')}),
    Spec('/api/v1/equity/dividend-returns/', 'PUBLIC', defaults={'kind': 'quarter', 'mode': 'TRACKED_TOTAL_RETURN'},
         choices={'kind': ('quarter', 'year'), 'mode': ('TRACKED_TOTAL_RETURN', 'COMMON_TOTAL_RETURN')}),
    Spec('/api/v1/gold/fund-pool/', 'PUBLIC', defaults={'kind': 'quarter'},
         choices={'kind': ('quarter', 'annual')}),
]


def get_spec(path):
    return next((s for s in _SPECS if s.path == path), None)


def specs():
    from pam.market.fund_fee_contracts import fee_codes
    codes = tuple(fee_codes())
    return tuple(_SPECS) + tuple(Spec('/api/v1/' + name + '/', 'PUBLIC', choices={'code': codes})
        for name in ('fund-product-summary', 'fund-fees'))


def resolve_spec(path):
    return next((s for s in specs() if s.path == path), None)


def queries(spec):
    """Bounded warm set, never an arbitrary URL or pagination offset."""
    from itertools import product
    if not spec.choices:
        return ({},)
    keys = tuple(spec.choices)
    optional = not spec.defaults and 'code' not in spec.choices
    result = [{k: v for k, v in zip(keys, values) if v is not None} for values in
        product(*((None, *spec.choices[k]) if optional else spec.choices[k] for k in keys))]
    return tuple(result)
