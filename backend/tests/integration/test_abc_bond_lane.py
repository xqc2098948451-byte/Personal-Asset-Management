import pytest
from pam.jobs.collection_entry import serial_bond
from pam.jobs.scheduler import JobOutcome
from pam.jobs.market_refresh import MarketJobFailure


def test_quote_then_inventory_and_missing_reference_phase():
    calls=[]
    def quotes(ctx):calls.append('quotes');return JobOutcome(True)
    def refs(ctx):calls.extend(['whole-inventory','missing-only-http']);return JobOutcome(True)
    serial_bond(quotes,refs)(object())
    assert calls==['quotes','whole-inventory','missing-only-http']


def test_reference_failure_does_not_rollback_completed_quote():
    committed=[]
    def quotes(ctx):committed.append('quote-publication');return JobOutcome(True)
    def refs(ctx):raise MarketJobFailure('SOURCE_FAILED')
    with pytest.raises(MarketJobFailure):serial_bond(quotes,refs)(object())
    assert committed==['quote-publication']


def test_quote_source_failure_may_drain_existing_reference_but_revocation_never_does():
    calls=[]
    def failed(ctx):raise MarketJobFailure('SOURCE_FAILED')
    with pytest.raises(MarketJobFailure):serial_bond(failed,lambda ctx:calls.append('existing-pending'))(None)
    assert calls==['existing-pending']
    def revoked(ctx):raise PermissionError('revoked')
    with pytest.raises(PermissionError):serial_bond(revoked,lambda ctx:calls.append('bad'))(None)
    assert calls==['existing-pending']
