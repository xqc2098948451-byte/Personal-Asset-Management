from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from tests.collector.test_fund_disclosures import detail


@pytest.mark.parametrize('legacy', [True, False])
def test_metadata_original_replay_preserves_each_saved_schema_and_detects_fabrication(legacy):
    from pam.market.fund_disclosures import parse_metadata
    from pam.market.fund_disclosure_store import VERSION
    from pam.backup.split_all_sources_contract import validate_metadata_original
    from pam.backup.restore import RestoreInvalid
    body=detail()+b'<span id="sp_directSalesEligibility">old qualification text</span>'
    payload=dict(parse_metadata('000834',body,legacy_replay=legacy),
                 body_sha256=sha256(body).hexdigest(),parser_version=VERSION)
    original=deepcopy(payload)
    row=SimpleNamespace(parent_code='000834',payload=payload,evidence=SimpleNamespace(body_id=sha256(body).hexdigest()))
    validate_metadata_original(row,body)
    assert row.payload==original
    row.payload['fund_name']='fabricated official name'
    with pytest.raises(RestoreInvalid):validate_metadata_original(row,body)


def test_backup_replays_original_single_share_metadata_before_parent_name_fallback():
    from pam.backup.split_all_sources_contract import validate_metadata_original
    from pam.market.fund_disclosure_store import VERSION
    from pam.market.fund_disclosures import parse_metadata

    body = '<span id="sp_fundCode">160213</span><span id="sp_fundName">国泰纳斯达克100</span>'.encode()
    body_hash = sha256(body).hexdigest()
    old = parse_metadata('160213', body, legacy_manager=True, legacy_parent_name=True)
    assert old['shares']['160213']['share_name'] is None
    row = SimpleNamespace(parent_code='160213',
                          payload=dict(old, body_sha256=body_hash, parser_version=VERSION),
                          evidence=SimpleNamespace(body_id=body_hash))
    validate_metadata_original(row, body)
