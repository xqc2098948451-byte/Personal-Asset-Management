"""Exact bank and instrument binding for captured holding prices."""
from .adapters.market import quote_source


def holding_quote_key(entity):
    source_id, _ = quote_source(entity)
    return source_id, entity['bond_code']


def captured_sell_quote(entity, leaves):
    source_id, version = quote_source(entity)
    code = entity['bond_code']
    # Historical captures predate bank metadata and contain ABC quotes only.
    legacy_source = source_id if 'bank_code' not in entity else None
    matches = [leaf for leaf in leaves if leaf['model'] == 'bond_quote_side'
        and leaf['data']['instrument_code'] == code and leaf['data']['side'] == 'CLIENT_SELL'
        and leaf.get('source_identifier', legacy_source) == source_id
        and leaf.get('source_version', version) == version]
    return matches[0] if len(matches) == 1 else None
