from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from pam.market.intraday_reference_contracts import bucket, request_url, source_spec
from pam.market.intraday_reference_models import IntradayReferenceAttempt as Attempt
from pam.market.intraday_reference_models import IntradayReferenceResult as Result
from pam.market.intraday_reference_models import IntradayReferenceSnapshot as Snapshot
from pam.market.intraday_reference_store import build_payload, digest
from tests.unit.test_intraday_references import FIXTURES


AT = datetime(2026, 11, 6, 15, tzinfo=timezone.utc)


def _attempt(feed, claimed_at=AT):
    return Attempt.objects.create(feed_key=feed, slot_at=bucket(claimed_at), claimed_at=claimed_at, token=uuid4(),
                                  host=source_spec(feed).host, request_url=request_url(feed))


def _snapshot(feed, filename):
    payload = build_payload(feed, request_url(feed), (FIXTURES / filename).read_bytes(), captured_at=AT)
    return Snapshot.objects.create(feed_key=feed, payload=payload, payload_hash=digest(payload), captured_at=AT)


@pytest.fixture
def formal(settings):
    settings.PAM_MANAGED_ACCOUNTS = True
    settings.ENVIRONMENT = 'formal'


@pytest.mark.django_db
def test_formal_projection_reads_the_four_independent_receipt_states(formal):
    from pam.market.formal_references import read_formal_reference_lanes

    later = AT + timedelta(minutes=30)
    finished = later + timedelta(seconds=1)
    us = _snapshot('SP500', 'sp500-quote.txt')
    xau = _snapshot('XAU_CFD', 'xau-quote.txt')
    Result.objects.create(attempt=_attempt('SP500'), status='SUCCEEDED', reason='INTRADAY_PUBLISHED',
                          snapshot=us, completed_at=AT)
    Result.objects.create(attempt=_attempt('XAU_CFD', later), status='SUCCEEDED', reason='INTRADAY_UNCHANGED',
                          snapshot=xau, completed_at=finished)
    Result.objects.create(attempt=_attempt('SGE_AU9999', later), status='FAILED', reason='INTRADAY_NETWORK_FAILED',
                          completed_at=finished)
    _attempt('NASDAQ100', later)

    rows = {row['lane']: row for row in read_formal_reference_lanes(at=finished)}

    assert {key: (row['status'], row['business_date']) for key, row in rows.items()} == {
        'SP500': ('CHANGED', '2026-11-05'),
        'NASDAQ100': ('UNKNOWN', None),
        'SGE_AU9999': ('FAILED', None),
        'XAU_CFD': ('UNCHANGED', '2026-11-06'),
    }
    assert rows['NASDAQ100']['reason'] == 'INTRADAY_ATTEMPT_INCOMPLETE'
    assert rows['NASDAQ100']['scheduled_slot'] == later
    assert rows['NASDAQ100']['checked_at'] is None
    assert rows['SGE_AU9999']['reason'] == 'INTRADAY_NETWORK_FAILED'
    assert rows['SGE_AU9999']['checked_at'] == finished
    assert rows['XAU_CFD']['checked_at'] == finished
    assert all(row['next_slot'] is None for row in rows.values())
    assert (Attempt.objects.count(), Result.objects.count(), Snapshot.objects.count()) == (4, 3, 2)


@pytest.mark.django_db
def test_formal_projection_preserves_cutoff_and_ignores_unlinked_prices(formal):
    from pam.market.formal_references import read_formal_reference_lanes

    price = _snapshot('SP500', 'sp500-quote.txt')
    _snapshot('XAU_CFD', 'xau-quote.txt')
    Result.objects.create(attempt=_attempt('SP500'), status='SUCCEEDED', reason='INTRADAY_PUBLISHED',
                          snapshot=price, completed_at=AT)
    later = AT + timedelta(minutes=30)
    terminal = later + timedelta(seconds=3)
    Result.objects.create(attempt=_attempt('SP500', later), status='FAILED', reason='INTRADAY_HTTP_REJECTED',
                          completed_at=terminal)
    _attempt('NASDAQ100', terminal + timedelta(seconds=5))

    known = read_formal_reference_lanes(at=AT)
    assert [(row['lane'], row['status']) for row in known] == [('SP500', 'CHANGED')]
    pending = {row['lane']: row for row in read_formal_reference_lanes(at=later)}
    assert pending['SP500']['status'] == 'UNKNOWN'
    assert pending['SP500']['checked_at'] is None
    assert pending['SP500']['business_date'] is None
    assert read_formal_reference_lanes(at=terminal)[0]['status'] == 'FAILED'


def test_formal_projection_rejects_trial_settings(settings):
    from pam.market.formal_references import read_formal_reference_lanes

    settings.PAM_MANAGED_ACCOUNTS = True
    settings.ENVIRONMENT = 'isolated_linux_test'
    with pytest.raises(ValueError, match='FORMAL_REFERENCE_MODE_REQUIRED'):
        read_formal_reference_lanes(at=AT)
