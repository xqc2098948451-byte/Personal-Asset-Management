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
        if self.profile_id == 'CHINABOND_ABC_0002' and (
                self.source_id, self.policy_id, self.host, self.port, self.method, self.path, self.validator_binding) != (
                'SOURCE05', 'bond_refresh', 'www.chinabond.com.cn', 443, 'POST',
                '/dbiw/getCashAndNewIssueBondQuotation', 'S05-REAL-OBSERVED-STRICT-v2'):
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
        if type(quotation_date) is not str or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', quotation_date, re.ASCII) is None:
            raise ValueError('One explicit quotation date is required.')
        date.fromisoformat(quotation_date)
        return json.dumps(dict(quotationDate=quotation_date, traderCode='0002', bondFeature='',
            bondNameAbbr='', remTerm='', sortInfoForFirstTab='', sortInfoForSecondTab=''),
            ensure_ascii=True, separators=(',', ':')).encode('ascii')


CHINABOND_ABC_0002 = RegisteredProfile('CHINABOND_ABC_0002', '1', 'SOURCE05', 'bond_refresh',
    'www.chinabond.com.cn', '/dbiw/getCashAndNewIssueBondQuotation', 'POST', 'S05-REAL-OBSERVED-STRICT-v2')
_PROFILES = MappingProxyType({CHINABOND_ABC_0002.profile_id: CHINABOND_ABC_0002})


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
