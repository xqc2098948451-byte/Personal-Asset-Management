from datetime import timedelta

from pam.market.dividend_live_collection import run_collection
from pam.market.dividend_live_nav import new_codes
from tests.collector.test_dividend_live_collection import detail, Reader, SLOT
from tests.collector.test_retention_foundation import env, market_template


def test_failed_parse_preserves_original_and_duplicate_slot_does_not_requery(env, monkeypatch):
    from pam.market import dividend_live_scope, dividend_live_collection
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnEvidence, FundReturnResult
    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT, raising=False)
    reader = Reader(b'<html>changed unsupported public page</html>')
    args = dict(slot=SLOT, codes=new_codes(), store=env['store'], owners=env['owners'],
                guard=lambda: None, write_guard=lambda: None, transport=reader)
    result = run_collection(**args)
    assert result['failed'] == 1
    assert FundReturnEvidence.objects.count() == 1
    outcome = FundReturnResult.objects.get()
    assert outcome.status == 'FAILED' and outcome.evidence is not None
    assert env['store'].read(outcome.evidence.body_id) == reader.body
    run_collection(**args)
    assert reader.calls == 1 and FundReturnAttempt.objects.count() == 1
