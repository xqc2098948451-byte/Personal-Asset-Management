"""Exact independently admitted held-fund contracts; no universe or calendar inference."""
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.resources import files
import json
from types import MappingProxyType

from .contracts import canonical
from .registry import SourceSpec

SOURCE_REVIEW_SHA256 = '30008cc7a5448d7d3c01ca109c52f7ba26b65fc504c8b99b58c60d12e80980df'
CONTRACT_VERSION = 'SOURCE01-WU013-v1'
PARSER_VERSION = 'WU013-NAV-v1'
_contract_bytes = files('pam.market').joinpath('data/source01-v1.json').read_bytes()
_data = json.loads(_contract_bytes)
# Git text checkouts may use LF or CRLF; bind deterministic semantic JSON bytes.
if sha256(canonical(_data).encode()).hexdigest() != '2611ea558da9f822f8f0799fcc4a73cb76255bc009d2c71fe8be695754565d0a':
    raise ValueError('The admitted SOURCE01 resource changed without a reviewed contract version.')
assert _data['review_sha256'] == SOURCE_REVIEW_SHA256

@dataclass(frozen=True)
class NAVContract:
    code: str
    share_class: str
    currency: str
    parser: str
    spec: SourceSpec
    metadata: dict

    @property
    def digest(self):
        return sha256(canonical(asdict(self)).encode()).hexdigest()

    @property
    def key(self):
        from .contracts import SemanticKey
        return SemanticKey('nav', (self.code, self.share_class, self.currency, 'UNIT_NAV')).serialize()

_contracts = {}
for item in _data['funds']:
    host, _, path = item['source_url'].removeprefix('https://').partition('/')
    code = item['code']
    parser = 'SOUTH_BIFF8' if code == '016452' else 'EFUND_HTML' if code in ('000307','020602') \
             else 'FULLGOAL_HTML' if code == '021707' else 'MORGAN_XML'
    mimes = ('application/vnd.ms-excel', 'application/octet-stream') if parser == 'SOUTH_BIFF8' \
            else ('text/xml','application/xml') if parser == 'MORGAN_XML' else ('text/html',)
    spec = SourceSpec(f'official-nav-{code}', CONTRACT_VERSION, host, ('/'+path,), mimes,
        8*1024*1024, _data['terms'], 30 if host == 'www.cifm.com' else 5,
        f'fund-{code}-disclosure', 'Asia/Shanghai')
    _contracts[code] = NAVContract(code, item['share_class'], item['currency'], parser, spec, item['metadata'])
NAV_CONTRACTS = MappingProxyType(_contracts)
# Bind pristine content, not mutable dictionaries exposed by a caller.
ADMITTED_CONTRACT_DIGESTS = MappingProxyType({code:c.digest for code,c in _contracts.items()})
NAV_SOURCES = tuple(c.spec for c in _contracts.values())
MORGAN_IDENTITIES = MappingProxyType({'019172':('摩根纳斯达克100人民币A','QDII'),
                                     '017641':('摩根标普500人民币','QDII')})

def require_contract(contract):
    if (not isinstance(contract, NAVContract) or contract.code not in ADMITTED_CONTRACT_DIGESTS
            or contract.digest != ADMITTED_CONTRACT_DIGESTS[contract.code]):
        raise ValueError('Unreviewed NAV contract or edited identity/metadata.')
    return contract
