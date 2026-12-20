from datetime import datetime, timezone
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import connection, DatabaseError, IntegrityError
import pytest
from pam.market import intraday_reference_runtime as runtime
from pam.market.intraday_reference_models import IntradayReferenceAttempt as Attempt, IntradayReferenceSnapshot as Snapshot
from pam.market.intraday_reference_store import read_intraday_references
from tests.unit.test_intraday_references import FIXTURES

AT=datetime(2026,11,6,15,tzinfo=timezone.utc)


@pytest.mark.parametrize('formal,feed_keys', [
    (True, None), (False, None),
    *[(False, (key,)) for key in ('SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD')],
])
def test_retired_workers_do_not_claim_or_fetch(formal, feed_keys):
    def forbidden(*args):
        pytest.fail('Retired feed reached the request guard or HTTP transport')

    result = runtime.run_intraday_references(at=AT, guard=forbidden, transport=forbidden,
                                             formal=formal, feed_keys=feed_keys)
    assert result == dict(status='SKIPPED', reason='INTRADAY_REFERENCE_RETIRED', requests=0, items=[])


def test_database_guards_immutable_and_halfhour_unique(strategy_disk):
    from tests.market.test_formal_references import _attempt, _snapshot

    old = _attempt('SP500')
    _snapshot('SP500', 'sp500-quote.txt')
    with connection.cursor() as cursor,pytest.raises(DatabaseError):
        cursor.execute('UPDATE market_intradayreferencesnapshot SET feed_key=%s',['NASDAQ100'])
    with pytest.raises((ValidationError, IntegrityError)):
        Attempt.objects.create(feed_key=old.feed_key,slot_at=old.slot_at,claimed_at=old.claimed_at,
            token=uuid4(),host=old.host,request_url=old.request_url)


def test_old_sge_source_date_cannot_be_hidden_by_fresh_capture(strategy_disk):
    from pam.market.intraday_reference_store import build_payload,digest
    from pam.market.intraday_reference_contracts import request_url
    body=(FIXTURES/'sge-live.html').read_bytes().replace('2026年11月06日'.encode(),'2026年11月04日'.encode())
    payload=build_payload('SGE_AU9999',request_url('SGE_AU9999'),body,captured_at=AT)
    Snapshot.objects.create(feed_key='SGE_AU9999',payload=payload,payload_hash=digest(payload),captured_at=AT)
    sge=read_intraday_references(at=AT)['items'][2]
    assert sge['status']=='STALE' and sge['issue']=='INTRADAY_SOURCE_LAG'
