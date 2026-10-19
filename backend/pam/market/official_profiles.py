"""Trusted versioned network declarations, separate from current admitted routes.

Registration fixes a wire contract; it grants no source, storage or live-IO admission.
Only this module's reviewed registry is consumed by the production foundation.
"""
from dataclasses import dataclass
from datetime import date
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

    @property
    def host_id(self):
        return f'{self.host}:{self.port}'

    def request_body(self, quotation_date):
        if self.profile_id != 'CHINABOND_ABC_0002':
            if self.method != 'GET' or quotation_date is not None:
                raise ValueError('Unregistered request shape.')
            return b''
        if type(quotation_date) is not str or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', quotation_date, re.ASCII) is None:
            raise ValueError('One explicit quotation date is required.')
        date.fromisoformat(quotation_date)
        return json.dumps(dict(quotationDate=quotation_date, traderCode='0002', bondFeature='',
            bondNameAbbr='', remTerm='', sortInfoForFirstTab='', sortInfoForSecondTab=''),
            ensure_ascii=True, separators=(',', ':')).encode('ascii')


CHINABOND_ABC_0002 = RegisteredProfile('CHINABOND_ABC_0002', '1', 'SOURCE05', 'bond_refresh',
    'www.chinabond.com.cn', '/dbiw/getCashAndNewIssueBondQuotation', 'POST', 'S05-REAL-OBSERVED-STRICT-v1')
_PROFILES = MappingProxyType({CHINABOND_ABC_0002.profile_id: CHINABOND_ABC_0002})


def registered_profile(profile_id):
    if type(profile_id) is not str or profile_id not in _PROFILES:
        raise ValueError('Unknown registered profile.')
    return _PROFILES[profile_id]
