"""Trusted versioned network declarations, separate from current admitted routes.

Registration fixes a wire contract; it grants no source, storage or live-IO admission.
Only this module's reviewed registry is consumed by the production foundation.
"""
from dataclasses import dataclass
from datetime import date
import ipaddress
import json
import re
from types import MappingProxyType


DEFAULT_BOND_BANK = 'ABC'
QUOTE_SOURCE_VERSION = '2'
QUOTE_VALIDATOR = 'S05-REAL-OBSERVED-STRICT-v2'
QUOTE_HOST = 'www.chinabond.com.cn'
QUOTE_PATH = '/dbiw/getCashAndNewIssueBondQuotation'
_BANK_IDENTITIES = {
    'ICBC': ('0001', 'SOURCE05_ICBC', ('工商银行', '中国工商银行')),
    'ABC': ('0002', 'SOURCE05', ('农业银行',)),
    'BOC': ('0003', 'SOURCE05_BOC', ('中国银行',)),
    'CCB': ('0004', 'SOURCE05_CCB', ('建设银行', '中国建设银行')),
    'BOCOM': ('0171', 'SOURCE05_BOCOM', ('交通银行',)),
    'CMB': ('0172', 'SOURCE05_CMB', ('招商银行',)),
}
_QUOTE_IDENTITIES = {f'CHINABOND_{bank}_{trader}': (trader, source, names)
                     for bank, (trader, source, names) in _BANK_IDENTITIES.items()}


@dataclass(frozen=True, slots=True)
class RegisteredProfile:
    profile_id: str
    version: str
    source_id: str
    policy_id: str
    host: str
    path: str
    method: str
    validator_binding: str
    scheme: str = 'https'
    port: int = 443
    source_interval_seconds: int = 3600
    host_interval_seconds: int = 5
    dns_timeout: int = 5
    connect_timeout: int = 5
    read_timeout: int = 10
    total_timeout: int = 30
    max_bytes: int = 2 * 1024 * 1024
    redirect_policy: str = 'DENY'
    proxy_policy: str = 'DENY'
    cookie_policy: str = 'DENY'
    auth_policy: str = 'DENY'
    tls_policy: str = 'SYSTEM_VERIFIED_HOSTNAME_NO_KEYLOG'
    trader_code: str | None = None
    bank_names: tuple[str, ...] = ()

    def __post_init__(self):
        if (any(type(v) is not str or not v or len(v) > 180 for v in (
                self.profile_id, self.version, self.source_id, self.policy_id, self.validator_binding))
                or (self.policy_id not in {'fund_refresh', 'bond_refresh'} and re.fullmatch(r'bond_reference_[0-9]{6,9}',self.policy_id)is None)
                or self.scheme != 'https' or self.method not in {'GET', 'POST'}
                or type(self.host) is not str or re.fullmatch(r'[a-z0-9]+(?:[.-][a-z0-9]+)+', self.host) is None
                or self.host.endswith('.local') or type(self.port) is not int or not 1 <= self.port <= 65535
                or type(self.path) is not str or re.fullmatch(r'/[A-Za-z0-9/_.~-]*', self.path) is None
                or any(p in {'.', '..'} for p in self.path.split('/'))
                or (self.redirect_policy, self.proxy_policy, self.cookie_policy, self.auth_policy) != ('DENY',) * 4
                or self.tls_policy != 'SYSTEM_VERIFIED_HOSTNAME_NO_KEYLOG'):
            raise ValueError('Invalid fixed official profile.')
        try:
            ipaddress.ip_address(self.host)
        except ValueError:
            pass
        else:
            raise ValueError('DNS hostname required.')
        for value, limit in [(self.dns_timeout, 5), (self.connect_timeout, 5),
                             (self.read_timeout, 10), (self.total_timeout, 30), (self.max_bytes, 2 * 1024 * 1024)]:
            if type(value) is not int or not 1 <= value <= limit:
                raise ValueError('Invalid bounded profile resource policy.')
        if (type(self.source_interval_seconds) is not int or not 3600 <= self.source_interval_seconds <= 366 * 86400
                or type(self.host_interval_seconds) is not int or not 5 <= self.host_interval_seconds <= 86400):
            raise ValueError('Invalid source/host floor.')
        quote_identity = _QUOTE_IDENTITIES.get(self.profile_id)
        if quote_identity is not None or self.trader_code is not None or self.bank_names:
            if ((self.trader_code, self.source_id, self.bank_names) != quote_identity
                    or (self.version, self.policy_id, self.host, self.port, self.method, self.path,
                        self.validator_binding, self.max_bytes) != (
                        '1', 'bond_refresh', QUOTE_HOST, 443, 'POST', QUOTE_PATH, QUOTE_VALIDATOR, 2097152)):
                raise ValueError('ChinaBond exact profile cannot be widened.')

    @property
    def request_schema(self):
        return 'EXACT_CHINABOND_SEVEN_STRINGS_V1' if self.method == 'POST' else 'EMPTY_GET_V1'

    @property
    def host_id(self):
        return f'{self.host}:{self.port}'

    def request_body(self, quotation_date):
        if self.method == 'GET':
            if quotation_date is not None:
                raise ValueError('Unregistered request shape.')
            return b''
        if (self.trader_code is None or type(quotation_date) is not str
                or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', quotation_date, re.ASCII) is None):
            raise ValueError('One explicit quotation date is required.')
        date.fromisoformat(quotation_date)
        return json.dumps(dict(quotationDate=quotation_date, traderCode=self.trader_code, bondFeature='',
            bondNameAbbr='', remTerm='', sortInfoForFirstTab='', sortInfoForSecondTab=''),
            ensure_ascii=True, separators=(',', ':')).encode('ascii')


BANK_PROFILES = MappingProxyType({
    bank: RegisteredProfile(f'CHINABOND_{bank}_{trader}', '1', source, 'bond_refresh',
        QUOTE_HOST, QUOTE_PATH, 'POST', QUOTE_VALIDATOR, trader_code=trader, bank_names=names)
    for bank, (trader, source, names) in _BANK_IDENTITIES.items()
})
CHINABOND_ABC_0002 = BANK_PROFILES[DEFAULT_BOND_BANK]
_PROFILES = MappingProxyType({profile.profile_id: profile for profile in BANK_PROFILES.values()})
QUOTE_SOURCE_PROFILES = MappingProxyType({profile.source_id: profile for profile in BANK_PROFILES.values()})


def quote_profile(*, profile_id=None, source_id=None):
    if profile_id is None and source_id is None:
        return CHINABOND_ABC_0002
    if any(value is not None and type(value) is not str for value in (profile_id, source_id)):
        raise ValueError('ChinaBond quote profile identities must be strings.')
    profile = _PROFILES.get(profile_id) if profile_id is not None else QUOTE_SOURCE_PROFILES.get(source_id)
    if profile is None or (source_id is not None and source_id != profile.source_id):
        raise ValueError('Unknown or mismatched ChinaBond quote profile.')
    return profile


def candidate_quote_profile(candidate):
    profile = quote_profile(profile_id=candidate.profile_id, source_id=candidate.source_id)
    if ((candidate.source_id, candidate.profile_id, candidate.profile_version, candidate.validator_version)
            != (profile.source_id, profile.profile_id, profile.version, profile.validator_binding)):
        raise ValueError('ChinaBond quote candidate profile mismatch.')
    return profile


def registered_profile(profile_id):
    if type(profile_id)is str and re.fullmatch(r'CHINABOND_REFERENCE_[0-9]{6,9}',profile_id):
        return reference_profile(profile_id.removeprefix('CHINABOND_REFERENCE_'))
    if type(profile_id) is not str or profile_id not in _PROFILES:
        raise ValueError('Unknown registered profile.')
    return _PROFILES[profile_id]


class ReferenceProfile(RegisteredProfile):
    @property
    def request_schema(self):return 'EXACT_BOND_CODE_FORM_V1'
    def request_body(self,quotation_date=None):
        if quotation_date is not None:raise ValueError('Reference requests have no quotation date.')
        return ('bondCode='+self.profile_id.removeprefix('CHINABOND_REFERENCE_')).encode('ascii')

def reference_profile(code):
    if type(code)is not str or re.fullmatch(r'[0-9]{6,9}',code)is None:raise ValueError('Exact reference code required.')
    return ReferenceProfile('CHINABOND_REFERENCE_'+code,'1','SOURCE06_REFERENCE_'+code,'bond_reference_'+code,
        'www.chinabond.com.cn','/cbiw/GetBase/queryBondByCode','POST','CHINABOND_CODE_REFERENCE_V1')
