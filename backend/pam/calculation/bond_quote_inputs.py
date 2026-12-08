"""Exact bank and instrument binding for captured holding prices."""
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_VERSION


def holding_quote_key(entity):
    profile = BANK_PROFILES[entity.get('bank_code', DEFAULT_BOND_BANK)]
    return profile.source_id, entity['bond_code']


def captured_sell_quote(entity, leaves):
    source_id, code = holding_quote_key(entity)
    # Historical captures predate bank metadata and contain ABC quotes only.
    legacy_source = BANK_PROFILES[DEFAULT_BOND_BANK].source_id if 'bank_code' not in entity else None
    matches = [leaf for leaf in leaves if leaf['model'] == 'bond_quote_side'
        and leaf['data']['instrument_code'] == code and leaf['data']['side'] == 'CLIENT_SELL'
        and leaf.get('source_identifier', legacy_source) == source_id
        and leaf.get('source_version', QUOTE_SOURCE_VERSION) == QUOTE_SOURCE_VERSION]
    return matches[0] if len(matches) == 1 else None
