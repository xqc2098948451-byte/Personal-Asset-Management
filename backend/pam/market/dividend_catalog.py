"""Configured exact identities only; never current prices, fees or report returns."""
from functools import lru_cache
from importlib.resources import files
import json
import re


@lru_cache(maxsize=1)
def identity_scope():
    value = json.loads(files('pam.market').joinpath('data/dividend-identity-scope-v2.json').read_bytes())
    if (value['schema_version'] != 2 or len(value['parents']) != 67
            or len(value['shares']) != 149 or len(value['methods']) != 24 or len(value['leads']) != 74):
        raise ValueError('DIVIDEND_IDENTITY_SCOPE')
    indices = {row['index_code'] for row in value['methods']}
    for code, row in value['shares'].items():
        if (not re.fullmatch(r'[0-9]{6}', code) or row['parent_code'] not in value['parents']
                or row['index_code'] not in indices or 'nav' in row or 'fee' in row
                or not re.fullmatch('[A-Z]', row['share_class'])):
            raise ValueError('DIVIDEND_IDENTITY_SCOPE')
    return value
