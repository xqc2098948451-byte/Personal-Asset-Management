"""Exact candidate identities; research NAVs, fees and returns are never runtime data."""
from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
import re

from .fund_return_store import digest

GROUPS = {'domestic_gold': '国内黄金', 'shanghai_gold': '上海金', 'gold_qdii': '黄金QDII'}
COMBINED_FEE_VERSION = 'GOLD_COMBINED_SHARE_RATE_V1'
COMBINED_FEE_V2 = 'GOLD_COMBINED_SHARE_RATE_V2'
COMBINED_FEE_VERSIONS = (COMBINED_FEE_VERSION, COMBINED_FEE_V2)
COMBINED_FEE_SHARES = {
    '009198': ('009198', '021740'),
    '320013': ('320013', '027784'),
}
CATALOG_SHA256 = 'a757b3075286926e3702927d623e783359e7ffcf48f390fbf28fa39cf593f063'
_resource_root = None


@lru_cache(maxsize=1)
def _catalog():
    import json
    resource = (_resource_root / 'gold-otc-scope-v1.json' if _resource_root is not None
                else files('pam.market').joinpath('data/gold-otc-scope-v1.json'))
    value = json.loads(resource.read_bytes())
    content = {k: v for k, v in value.items() if k != 'scope_sha256'}
    if (value['schema_version'] != 1 or len(value['parents']) != 18 or len(value['shares']) != 43
            or digest(content) != value['scope_sha256'] or value['scope_sha256'] != CATALOG_SHA256):
        raise ValueError('GOLD_CATALOG_IDENTITY')
    for code, row in value['shares'].items():
        if (re.fullmatch(r'[0-9]{6}', code) is None or row['parent_code'] not in value['parents']
                or row['currency'] != 'CNY' or row['group'] not in GROUPS
                or row['share_class'] not in ('A', 'C', 'D', 'E', 'F', 'I', 'BASE')
                or (row['share_class'] == 'BASE') != (code == '160719')
                or set(row) != {'parent_code', 'share_class', 'currency', 'classification', 'share_name', 'group', 'route'}):
            raise ValueError('GOLD_CATALOG_SHARE')
    return value


def catalog() -> dict:
    return deepcopy(_catalog())
